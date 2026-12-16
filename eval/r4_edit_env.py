"""Engine sessions for the R4 editing study: the isolated Wanxiang copy plus the processor
order a daily install compiles to (a harmless `slash_direct` first, then mixed_hooks*P, then
Wanxiang's own processors).

`mode` is the value of mixed_input/revise_arrows ('' leaves every R4 option out of the schema).
`r3` also switches on revise_cut: both and revise_partial: true.
"""
import contextlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import revision_session as rs  # noqa: E402
from revision_bench import no_learning  # noqa: E402
from workspace import SCHEMA  # noqa: E402

FIRST = '    - "lua_processor@*mixed_hooks*P"\n'
SLASH = '''-- Placeholder with the shape of a personal "slash goes straight to the application" processor.
return function(key, env)
    if key:repr() == 'slash' and not env.engine.context:is_composing() then
        env.engine:commit_text('/')
        return 1
    end
    return 2
end
'''


def slash_first(root):
    path = root / SCHEMA
    text = path.read_text(encoding='utf-8')
    if text.count(FIRST) != 1:
        raise SystemExit('mixed_hooks*P is not registered exactly once')
    path.write_text(text.replace(FIRST, '    - "lua_processor@*slash_direct"\n' + FIRST), encoding='utf-8', newline='\n')
    (root / 'lua/slash_direct.lua').write_text(SLASH, encoding='utf-8', newline='\n')


def order(root):
    """Processors as compiled, for the record."""
    text = (root / SCHEMA).read_text(encoding='utf-8')
    return re.findall(r'- "?([^"\n]+)', text.split('  processors:\n', 1)[1].split('  segmentors:\n', 1)[0])


def settings(mode='', r3=False, page_size=None, **more):
    rows = {}
    if r3:
        rows.update(revise_cut='both', revise_partial='true')
    if mode:
        rows['revise_arrows'] = mode
    rows.update(more)
    return '\nmixed_input:\n' + ''.join(f'  {k}: {v}\n' for k, v in rows.items()) if rows else ''


@contextlib.contextmanager
def engine(mode='', r3=False, variant='proto', learning=False, slash=True, page_size=None, env=None, **more):
    def prepare(root):
        if not learning:
            no_learning(root)
        if page_size:
            path = root / SCHEMA
            text = path.read_text(encoding='utf-8')
            path.write_text(re.sub(r'(\nmenu:\n  page_size: )\d+', rf'\g<1>{page_size}', text), encoding='utf-8', newline='\n')
        if slash and variant == 'proto':
            slash_first(root)
    kw = {'env': env} if env else {}
    with rs.engine(variant, settings=settings(mode, r3, **more), prepare=prepare, **kw) as (rime, root):
        yield rime, root
