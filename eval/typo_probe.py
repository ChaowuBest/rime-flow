"""Linux test layer: type key strings into private copies of a deployed Wanxiang and print
the first candidates and what Space commits, for the stock schema and for route B.

Variants: base (no plugin), b1 (lua/mixed_split.lua as shipped), or b1 with --lua pointing
at an isolated copy of the script and --params at a segment.params file. Nothing is learned
across variants: each one runs in its own fresh copy and its own process.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from typo_rime import ESCAPE, SPACE, RimeLinux
from workspace import PROJECT, SCHEMA, install, private_copy

SHIM = PROJECT / 'eval/revision_native/target/release/librime_mixed_input.so'


def files_for(variant, lua=None, params=None, data=PROJECT / 'private', shim=SHIM):
    if variant == 'base':
        return None, {}
    files = {
        'lua/mixed_split.lua': Path(lua or PROJECT / 'lua/mixed_split.lua'),
        'mixed-input/rime_mixed_input.dll': Path(shim),
        'mixed-input/english.tsv': Path(data) / 'english.tsv',
        'mixed-input/pinyin.tsv': Path(data) / 'pinyin.tsv',
    }
    if params:
        files['mixed-input/segment.params'] = Path(params)
    return 'lua_translator@*mixed_split', files


def child(args):
    translator, files = files_for(args.variant, args.lua, args.params)
    keys = [k.strip() for k in Path(args.keys).read_text(encoding='utf-8').split() if k.strip()]
    with private_copy(args.env) as root:
        install(root, translator, files)
        if args.schema_patch:
            with (root / SCHEMA).open('a', encoding='utf-8', newline='\n') as f:
                f.write(Path(args.schema_patch).read_text(encoding='utf-8'))
        rime = RimeLinux(args.lib, root)
        sid = rime.session()
        for opt in args.option:
            name, _, val = opt.partition('=')
            rime.api.RimeSetOption(sid, name.encode(), int(val))
        for k in keys:
            for ch in k:
                rime.key(sid, ord(ch))
            top = rime.candidates(sid, args.top)
            rime.key(sid, SPACE)
            commit = rime.commit(sid)
            left = rime.input(sid)
            rime.key(sid, ESCAPE)
            rime.clear(sid)
            print(json.dumps({'keys': k, 'top': top, 'commit': commit, 'left': left}, ensure_ascii=False), flush=True)
        rime.close(sid)
        rime.finalize()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lib', default=str(PROJECT / '.work/deps/rime/lib/librime.so'))
    p.add_argument('--env', type=Path, default=PROJECT / '.work/env/stock')
    p.add_argument('--variant', default='base')
    p.add_argument('--lua')
    p.add_argument('--params')
    p.add_argument('--schema-patch', help='YAML appended to the compiled schema (no redeploy)')
    p.add_argument('--option', action='append', default=[], help='name=0|1 set on the session')
    p.add_argument('--top', type=int, default=6)
    p.add_argument('--keys', required=True, help='file with one key string per line')
    p.add_argument('--child', action='store_true')
    args = p.parse_args()
    if args.child:
        return child(args)
    subprocess.run([sys.executable, '-B', __file__, '--child', *sys.argv[1:]], check=True)


if __name__ == '__main__':
    main()
