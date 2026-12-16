"""Linux test layer: deploy a stock Wanxiang into an isolated directory with a Linux librime.

Counterpart of eval/env.py, which needs Weasel's rime.dll. The output directory never holds
user dictionaries or learning records. The compiled schema is kept as *.orig, like env.py,
so workspace.private_copy() restores it in every copy.
"""
import argparse
import shutil
import time
from pathlib import Path

from typo_rime import RimeLinux


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lib', type=Path, required=True, help='path of librime.so')
    p.add_argument('--src', type=Path, required=True, help='unpacked rime-wanxiang-base.zip')
    p.add_argument('--gram', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--patch', type=Path, help='optional wanxiang.custom.yaml for a variant environment')
    args = p.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists; remove it to redeploy')
    shutil.copytree(args.src, args.out)
    shutil.copyfile(args.gram, args.out / args.gram.name)
    if args.patch:
        shutil.copyfile(args.patch, args.out / 'wanxiang.custom.yaml')
    start = time.perf_counter()
    rime = RimeLinux(args.lib, args.out)
    rime.deploy()
    rime.finalize()
    schema = args.out / 'build/wanxiang.schema.yaml'
    if not schema.is_file():
        raise SystemExit('deployment produced no wanxiang schema; see the .logs directory')
    shutil.copyfile(schema, schema.with_suffix('.yaml.orig'))
    print(f'deployed in {time.perf_counter() - start:.1f}s')


if __name__ == '__main__':
    main()
