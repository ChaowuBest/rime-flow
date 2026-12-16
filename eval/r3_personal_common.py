"""Round 3 personal-term laboratory: private engines with switchable learning rules.

Nothing here changes lua/mixed_split.lua. A policy is a text patch on the copy that lives in a
private Rime directory. LAB adds a test entry to that copy, so one engine can be put into a
known learning state without a restart; tests/test_r3_personal_engine.py checks that this gives
the same candidates as learned.tsv in a fresh engine.
"""
import contextlib
import ctypes as c
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from personal_common import (ACCEPT, ESCAPE, HOST_DICT, PATIENT, REJECT, REMEMBER, RETURN,  # noqa: E402,F401
                             SPACE, STOCK, WEASEL, User, counts, loose, patched)
from rime import Rime  # noqa: E402
from run import variant_files  # noqa: E402
from workspace import PROJECT, SCHEMA, add_pack, install, private_copy  # noqa: E402

from tools.build_pack import build as build_pack  # noqa: E402

LAB = [("""function M.func(input, seg, env)
    local ctx = env.engine.context
""", """local lab_seen
function M.func(input, seg, env)
    local ctx = env.engine.context
    local wanted = ctx:get_property('r3.set')
    if wanted ~= '' and wanted ~= lab_seen then
        lab_seen, learned, learned_size = wanted, {}, 0
        if lab_reset then lab_reset() end
        for word, n in wanted:gmatch('([a-z]+)=(-?%d)') do learned[word], learned_size = tonumber(n), learned_size + 1 end
    end
    do
        local out = {}
        for word, n in pairs(learned) do out[#out + 1] = word .. '=' .. n end
        table.sort(out)
        ctx:set_property('r3.state', table.concat(out, ' '))
        ctx:set_property('r3.splits', '')
    end
"""), ("""    table.sort(splits, function(a, b) return a.score < b.score end)
""", """    table.sort(splits, function(a, b) return a.score < b.score end)
    do
        local out = {}
        for _, s in ipairs(splits) do out[#out + 1] = ('%.3f %s'):format(s.score, table.concat(s.words, ' ')) end
        ctx:set_property('r3.splits', (whole == nil and 'certain' or whole and 'whole' or 'unread') .. '\\n' .. table.concat(out, '\\n'))
    end
""")]


def replace(text, patches):
    for old, new in patches:
        if text.count(old) != 1:
            raise SystemExit(f'expected exactly one {old!r}')
        text = text.replace(old, new)
    return text


@contextlib.contextmanager
def lab(policy='common', *, terms=b'', pack='', learned=None, remember=False, host_learning=False,
        patches=(), hook=True, env=STOCK, weasel=WEASEL):
    """Yield (Lab, root). `terms` are the exact bytes of terms.tsv, so broken files can be tested."""
    if isinstance(terms, str):
        terms = terms.encode()
    with private_copy(env) as root:
        if any(p.is_dir() for p in root.rglob('*.userdb')) or (root / 'user.yaml').exists():
            raise SystemExit('the copy contains user records')
        if pack:
            path = root.parent / 'mixed_terms.dict.yaml'
            path.write_text(build_pack(pack.splitlines())[0], encoding='utf-8', newline='\n')
            add_pack(Rime, weasel, root, path)
        install(root, *variant_files('b1', None))
        text = replace(patched(policy), [*patches, *(LAB if hook else [])])
        (root / 'lua/mixed_split.lua').write_text(text, encoding='utf-8', newline='\n')
        if terms:
            (root / 'mixed-input/terms.tsv').write_bytes(terms)
        if learned is not None:
            (root / 'mixed-input/learned.tsv').write_text(learned, encoding='utf-8', newline='\n')
        schema = (root / SCHEMA).read_text(encoding='utf-8')
        if not host_learning:
            schema, n = HOST_DICT.subn(r'\1false', schema)
            if n != 1:
                raise SystemExit('cannot find the switch of the host user dictionary')
        (root / SCHEMA).write_text(schema + (REMEMBER if remember else ''), encoding='utf-8', newline='\n')
        rime = Rime(weasel, root)
        try:
            user = Lab(rime)
            # A copy whose Lua fails to load looks exactly like "learning changes nothing".
            if hook and 'check' not in ''.join(user.look('bangwocheckyixia')):
                raise SystemExit('the plugin is not active in this copy')
            yield user, root
        finally:
            rime.finalize()


class Lab(User):
    """A User that can also set and read the plugin's learning table."""
    serial = 0

    def __init__(self, rime):
        super().__init__(rime)
        rime.api.RimeSetProperty.argtypes = [c.c_size_t, c.c_char_p, c.c_char_p]
        rime.api.RimeSetInput.argtypes = [c.c_size_t, c.c_char_p]
        rime.api.RimeGetProperty.argtypes = [c.c_size_t, c.c_char_p, c.c_char_p, c.c_size_t]

    def teach(self, **words):
        """Replace the whole learning table. Needs LAB."""
        Lab.serial += 1
        text = f'#{Lab.serial} ' + ' '.join(f'{w}={n}' for w, n in words.items())
        self.rime.api.RimeSetProperty(self.sid, b'r3.set', text.encode())
        self.look('ni')

    def prop(self, name):
        out = c.create_string_buffer(65536)
        self.rime.api.RimeGetProperty(self.sid, name, out, len(out))
        return out.value.decode()

    def learned(self):
        self.look('ni')
        return {w: int(n) for w, n in (x.split('=') for x in self.prop(b'r3.state').split())}

    def quick(self, keys, n=6):
        """Same candidates as look(), without the intermediate keys (checked on 200 inputs)."""
        self.rime.api.RimeSetInput(self.sid, keys.encode())
        page = self.page(n)
        self.reset()
        return page

    def choose(self, keys, want, n=9):
        """Type `keys`, commit the candidate for which want(text, index) holds; its text or None."""
        self.rime.api.RimeSetInput(self.sid, keys.encode())
        for i, text in enumerate(self.page(n)):
            if want(text, i):
                self.rime.key(self.sid, SPACE if i == 0 else ord(str(i + 1)))
                done = self.rime.commit(self.sid)
                self.reset()
                if done == text:
                    return done
                # A candidate for part of the input; nothing was committed, so nothing was learned.
                self.rime.api.RimeSetInput(self.sid, keys.encode())
        self.reset()
        return None

    def splits(self):
        """[(score, [words])] of the last input with a mixed reading, best first. Needs LAB."""
        rows = [x.split(' ') for x in self.prop(b'r3.splits').split('\n')[1:] if x]
        return [(float(s), words) for s, *words in rows]
