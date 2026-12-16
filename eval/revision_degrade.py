"""Plain Chinese must keep working when parts of the plugin are missing or out of step.

Each mode builds one private copy of the deployed stock schema with the plugin installed the
way eval/revision_session.py does, then breaks one thing:
  full          prototype as intended (reference)
  no-native     the native splitter library is missing
  no-lists      english.tsv and pinyin.tsv are missing
  no-lua        the schema names the Lua components but lua/mixed_split.lua is missing
  old-lua       the base version's Lua (no key processor) under a schema that names one
  old-schema    the prototype's Lua under a schema without the key processor
  no-lua-old    no Lua file under the base version's schema (translator and filter only)
Prints one JSON line. One mode per process: librime initialises once.
Usage: revision_degrade.py MODE [--lib --shared --env]
"""
import argparse
import json
import shutil
import tempfile
from pathlib import Path

from revision_rime import Rime, default_library
from revision_session import NATIVE, lua_source
from workspace import PROJECT, install, private_copy

MODES = ('full', 'no-native', 'no-lists', 'no-lua', 'old-lua', 'old-schema', 'no-lua-old')
WORDS = ('nihao', 'womenyiqiquchifan', 'yongpythonxiegjiaobenbazhgeapiceyixia')


def typed(rime, s, text):
    for ch in text:
        rime.key(s, ch)
    return rime.context(s) or {}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode', choices=MODES)
    p.add_argument('--lib', type=Path, default=default_library())
    p.add_argument('--shared', type=Path)
    p.add_argument('--env', type=Path, default=PROJECT / '.work/env/stock')
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp, private_copy(a.env) as root:
        files = {'lua/mixed_split.lua': lua_source('proto', tmp),
                 'mixed-input/rime_mixed_input.dll': NATIVE,
                 'mixed-input/english.tsv': PROJECT / 'private/english.tsv',
                 'mixed-input/pinyin.tsv': PROJECT / 'private/pinyin.tsv'}
        drop = {'no-native': ['mixed-input/rime_mixed_input.dll'], 'no-lua': ['lua/mixed_split.lua'],
                'no-lua-old': ['lua/mixed_split.lua'],
                'no-lists': ['mixed-input/english.tsv', 'mixed-input/pinyin.tsv']}.get(a.mode, [])
        # Break an already registered installation, so hook detection cannot hide the failure.
        install(root, 'lua_translator@*mixed_split', files,
                hooks=a.mode not in ('old-schema', 'no-lua-old'))
        for name in drop:
            (root / name).unlink()
        if a.mode == 'old-lua':
            shutil.copyfile(lua_source('b1', tmp), root / 'lua/mixed_split.lua')
        rime = Rime(a.lib, root, a.shared)
        out = {'mode': a.mode, 'librime': rime.version, 'words': {}}
        try:
            s = rime.session()
            for word in WORDS:
                rime.clear(s)
                ctx = typed(rime, s, word)
                rime.key(s, 'Control+r')
                after = rime.context(s) or {}
                rime.key(s, 'space')
                out['words'][word] = {'first': (ctx.get('candidates') or [None])[0],
                                      'rows': len(ctx.get('candidates') or []),
                                      'after_entry': (after.get('candidates') or [None])[0],
                                      'commit': rime.commit(s)}
                rime.clear(s)
        finally:
            rime.finalize()
        print(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    main()
