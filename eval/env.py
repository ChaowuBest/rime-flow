"""Deploy a stock Wanxiang schema into an isolated Rime user directory for evaluation.

The directory never contains user dictionaries or learning records. Wanxiang (CC BY 4.0)
comes from its v18.4.0 release; the LTS grammar file is copied from a given path.
"""
import argparse
import shutil
import time
from pathlib import Path

from rime import Rime


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weasel', type=Path, default=Path(r'C:\Program Files\Rime\weasel-0.17.4'))
    p.add_argument('--src', type=Path, default=Path('.work/wanxiang-src'))
    p.add_argument('--gram', type=Path, required=True)
    p.add_argument('--out', type=Path, default=Path('.work/env/stock'))
    args = p.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists; remove it to redeploy')
    shutil.copytree(args.src, args.out)
    shutil.copyfile(args.gram, args.out / args.gram.name)
    start = time.perf_counter()
    rime = Rime(args.weasel, args.out)
    rime.deploy()
    rime.finalize()
    schema = args.out / 'build/wanxiang.schema.yaml'
    shutil.copyfile(schema, schema.with_suffix('.yaml.orig'))
    print(f'deployed in {time.perf_counter() - start:.1f}s')


if __name__ == '__main__':
    main()
