"""Deploy a stock Wanxiang schema into an isolated directory with any librime (Linux or Weasel).

Same steps as eval/env.py, through the portable binding in revision_rime.py. The directory
gets no user dictionary or learning record. Never point --out at a daily Rime directory.
"""
import argparse
import shutil
import time
from pathlib import Path

from revision_rime import Rime, default_library


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lib', type=Path, default=default_library(), help='librime.so or Weasel rime.dll')
    p.add_argument('--shared', type=Path, help='shared data directory (Weasel: its data folder)')
    p.add_argument('--src', type=Path, required=True, help='unpacked rime-wanxiang-base.zip')
    p.add_argument('--gram', type=Path, help='Wanxiang grammar; without it a few sentences differ')
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists; remove it to redeploy')
    shutil.copytree(args.src, args.out)
    if args.gram:
        shutil.copyfile(args.gram, args.out / args.gram.name)
    start = time.perf_counter()
    rime = Rime(args.lib, args.out, args.shared, log_dir=args.out.parent / 'logs')
    rime.deploy()
    rime.finalize()
    schema = args.out / 'build/wanxiang.schema.yaml'
    shutil.copyfile(schema, schema.with_suffix('.yaml.orig'))
    print(f'librime {rime.version}; deployed in {time.perf_counter() - start:.1f}s')


if __name__ == '__main__':
    main()
