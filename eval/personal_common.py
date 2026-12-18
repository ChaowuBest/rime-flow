"""Shared harness of the personal-term and choice-learning experiments.

Everything runs in private copies made by workspace.private_copy, with public or invented
words only. `POLICIES` are text patches applied to the copy of lua/mixed_split.lua inside
such a directory; the file in the repository is never changed.
"""
import contextlib
import re
import sys
from pathlib import Path

from rime import ESCAPE, RETURN, SPACE, Rime
from workspace import PROJECT, SCHEMA, add_pack, install, private_copy
from run import variant_files

sys.path.insert(0, str(PROJECT))
from tools.build_pack import build as build_pack  # noqa: E402
from report import loose  # noqa: E402

WEASEL = Path(r'C:\Program Files\Rime\weasel-0.17.4')
STOCK = PROJECT / '.work/env/stock'
REMEMBER = '\nmixed_input:\n  remember: true\n'
PAGE = 6
# The host's own user dictionary; turned off when only the plugin's learning is measured.
HOST_DICT = re.compile(r'(?m)^(translator:\n(?:  .*\n)*?  enable_user_dict: )true$')

LEARN = 'local function learn(words, change)\n'
ACCEPT = """    for _, o in ipairs(offer) do
        if plain(o.text) == text then return learn(o.words, 1) end
"""
REJECT = '    if offer.primary and cand._end == #offer.typed then learn(offer[1].words, -1) end\n'
WORD = '        local word = spelling:lower()\n        local old = learned[word] or 0\n        if old ~= 0 or'
OFF = [(LEARN, LEARN + '    do return end\n'), ("    local f = io.open(path, 'r')\n", '    local f = nil\n')]
# Taking the first candidate with a space says nothing new: only a choice below it counts.
EXPLICIT = [(ACCEPT, """    for i, o in ipairs(offer) do
        if plain(o.text) == text then
            if i > 1 or not offer.primary then learn(o.words, 1) end
            return
        end
""")]
# Common short words (in, can, I, at) gain nothing; names such as GPU and longer words do.
SHAPE = [(WORD, """        local name = #spelling >= 4 or spelling:find('^%u%u')
        local word = spelling:lower()
        local old = learned[word] or 0
        if change > 0 and old >= 0 and not name then
            -- A short common word may lose a penalty but never gains a bonus.
        elseif old ~= 0 or""")]
# English function words (a closed class listed by grammar, not by failures) gain nothing.
FUNCTION_WORDS = '''a an the i me my we us our you your he him his she her it its they them their this that these
those who what which when where how why and or but if so as at by for from in into of off on out over to up with
without is am are was were be been do does did has have had can could will would shall should may might must not no
yes too very then than just here there'''
# Replay the pre-integration baseline for historical policies. Integrated Lua
# already implements the common-word guard, so avoid injecting a second list.
COMMON = [('local guard_common = false', 'local guard_common = true')]
# One refusal may be about the Chinese part or a slip, so it only cancels a bonus; two lower a word.
PATIENT = [('    for _, word in ipairs(words) do sum = sum + (learned[word:lower()] or 0) end\n',
            '    for _, word in ipairs(words) do\n        local n = learned[word:lower()] or 0\n'
            '        sum = sum + (n < 0 and n + 1 or n)\n    end\n')]
NO_REJECT = [(REJECT, '')]
POLICIES = {'stock': [], 'off': OFF, 'explicit': EXPLICIT, 'shape': SHAPE, 'no-reject': NO_REJECT,
            'explicit+shape': EXPLICIT + SHAPE, 'common': COMMON, 'explicit+common': EXPLICIT + COMMON,
            'patient': PATIENT, 'common+patient': COMMON + PATIENT}

def patched(policy):
    text = (PROJECT / 'lua/mixed_split.lua').read_text(encoding='utf-8')
    text = text.replace('local guard_common = true', 'local guard_common = false')
    for old, new in POLICIES[policy]:
        if text.count(old) != 1:
            raise SystemExit(f'policy {policy}: expected exactly one {old!r}')
        text = text.replace(old, new)
    return text


@contextlib.contextmanager
def engine(env=STOCK, policy='stock', terms='', pack='', remember=False, host_learning=False,
           learned=None, weasel=WEASEL):
    """Yield (Rime, user directory). `terms` is terms.tsv text; `pack` the rows to compile."""
    with private_copy(env) as root:
        leftover = [p.name for p in root.rglob('*.userdb') if p.is_dir()]
        if leftover or (root / 'user.yaml').exists():
            raise SystemExit(f'the copy contains user records: {leftover}')
        box = root.parent
        if pack:
            path = box / 'mixed_terms.dict.yaml'
            path.write_text(build_pack(pack.splitlines())[0], encoding='utf-8', newline='\n')
            add_pack(Rime, weasel, root, path)
        tsv = None
        if terms:
            tsv = box / 'terms.tsv'
            tsv.write_text(terms, encoding='utf-8', newline='\n')
        install(root, *variant_files('b1', None, tsv))
        (root / 'lua/mixed_split.lua').write_text(patched(policy), encoding='utf-8', newline='\n')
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
            yield rime, root
        finally:
            rime.finalize()


class User:
    """Types keys and chooses candidates the way a person would. Fetches pages like a window."""

    def __init__(self, rime):
        self.rime, self.sid = rime, rime.session()

    def type(self, keys):
        for ch in keys:
            self.rime.key(self.sid, ord(ch))

    def page(self, n=PAGE):
        return self.rime.candidates(self.sid, n)

    def reset(self):
        self.rime.key(self.sid, ESCAPE)
        self.rime.clear(self.sid)
        self.rime.commit(self.sid)

    def look(self, keys, n=PAGE):
        """Candidates for `keys` without committing anything."""
        self.type(keys)
        page = self.page(n)
        self.reset()
        return page

    def press(self, keys, *codes):
        self.type(keys)
        for code in codes:
            self.rime.key(self.sid, ord(code) if isinstance(code, str) else code)
        text = self.rime.commit(self.sid)
        self.reset()
        return text

    def write(self, keys, want):
        """Choose candidates until `want` is committed, taking the longest fitting one each time.

        Returns (committed text or None, extra choices, first page). Extra is 0 when one space was
        enough, otherwise every choice made. Nothing is committed when no shown candidate
        continues the wanted text.
        """
        self.type(keys)
        rest, picks, first = loose(want), 0, None
        while True:
            page = self.page()
            first = first or page
            fits = [(len(loose(c)), -i) for i, c in enumerate(page) if c.strip() and rest.startswith(loose(c))]
            if not fits or picks > 12:
                self.reset()
                return None, picks, first
            size, i = max(fits)
            self.rime.key(self.sid, SPACE if i == 0 else ord(str(1 - i)))
            picks += 1
            rest = rest[size:]
            text = self.rime.commit(self.sid)
            if text is not None:
                self.reset()
                return (text if loose(text) == loose(want) else None), 0 if picks == 1 and i == 0 else picks, first


def counts(root):
    path = root / 'mixed-input/learned.tsv'
    if not path.exists():
        return {}
    return {w: int(n) for w, n in (row.split('\t') for row in path.read_text(encoding='utf-8').splitlines())}


__all__ = ['RETURN', 'SPACE', 'ESCAPE', 'PAGE', 'POLICIES', 'PROJECT', 'STOCK', 'User', 'counts', 'engine', 'loose']
