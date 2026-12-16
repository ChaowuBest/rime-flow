"""Private engine sessions for the revision experiments, on Linux librime or Weasel.

Variants:
  base   stock Wanxiang, no plugin
  b1     the plugin's Lua as of commit ab837fb (read with `git show`, never the work tree)
  proto  the plugin's Lua in the work tree (lua/mixed_split.lua), i.e. the prototype

The native splitter is `target/release/rime_mixed_input.dll` on Windows and the test-only
build in `eval/revision_native` on Linux; both read the same private/english.tsv and
private/pinyin.tsv. Every run works in a fresh copy made by workspace.private_copy.
"""
import contextlib
import subprocess
import sys
import tempfile
from pathlib import Path

from revision_rime import Rime, default_library
from workspace import PROJECT, SCHEMA, install, private_copy

NATIVE = (PROJECT / 'target/release/rime_mixed_input.dll' if sys.platform == 'win32'
          else PROJECT / 'eval/revision_native/target/release/librime_mixed_input.so')


def lua_source(variant, tmp):
    if variant == 'proto':
        return PROJECT / 'lua/mixed_split.lua'
    path = Path(tmp) / 'mixed_split.b1.lua'
    path.write_bytes(subprocess.run(['git', 'show', 'ab837fb:lua/mixed_split.lua'], cwd=PROJECT,
                                    capture_output=True, check=True).stdout)
    return path


@contextlib.contextmanager
def engine(variant, env=PROJECT / '.work/env/stock', lib=None, shared=None, settings='', terms=None, prepare=None, params=None):
    """Yield (rime, root) for one variant. One per process: librime initialises once.

    `prepare(root)` may change the private copy before the engine starts.
    """
    with tempfile.TemporaryDirectory() as tmp, private_copy(env) as root:
        if variant != 'base':
            files = {'lua/mixed_split.lua': lua_source(variant, tmp),
                     'mixed-input/rime_mixed_input.dll': NATIVE,
                     'mixed-input/english.tsv': PROJECT / 'private/english.tsv',
                     'mixed-input/pinyin.tsv': PROJECT / 'private/pinyin.tsv'}
            if terms:
                files['mixed-input/terms.tsv'] = terms
            if params:
                if variant != 'proto':
                    raise ValueError('Chinese typo correction requires the integrated Lua')
                files['mixed-input/segment.params'] = Path(params)
            missing = [str(p) for p in files.values() if not Path(p).is_file()]
            if missing:
                raise SystemExit('missing: ' + ', '.join(missing))
            install(root, 'lua_translator@*mixed_split', files)
        if settings:
            with (root / SCHEMA).open('a', encoding='utf-8', newline='\n') as f:
                f.write(settings)
        if prepare:
            prepare(root)
        rime = Rime(lib or default_library(), root, shared)
        try:
            yield rime, root
        finally:
            rime.finalize()
