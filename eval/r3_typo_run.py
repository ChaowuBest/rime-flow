"""R3-B runner: eval/typo_run.py with the formal Lua by default and a chosen native module.

Each call runs one variant in its own process and its own private copy of the deployed
schema (user dictionary off). `--shim` picks the Linux build of the native module, so a
frozen baseline module and a candidate module are never confused. The held-out split is
refused unless `--open-held` is given; the flag is recorded in the output header.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import typo_probe  # noqa: E402
import typo_run  # noqa: E402
from workspace import PROJECT, digest  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lib', default=typo_run.LIB)
    p.add_argument('--env', type=Path, default=PROJECT / '.work/env/stock')
    p.add_argument('--variant', default='b1', help='base or b1')
    p.add_argument('--name', required=True)
    p.add_argument('--lua', default=str(PROJECT / 'lua/mixed_split.lua'))
    p.add_argument('--shim', default=str(typo_probe.SHIM))
    p.add_argument('--params')
    p.add_argument('--cases', type=Path, required=True)
    p.add_argument('--split', default='dev')
    p.add_argument('--sets', default='')
    p.add_argument('--limit', type=int, default=0)
    p.add_argument('--mode', default='set', choices=('set', 'keys'))
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--no-commit', action='store_true')
    p.add_argument('--open-held', action='store_true')
    p.add_argument('--child', action='store_true')
    args = p.parse_args()
    if args.split in ('held', 'held2') and not args.open_held:
        raise SystemExit('the held-out split is frozen; pass --open-held once the candidate is frozen')
    if args.out.exists():
        raise SystemExit(f'{args.out} exists; results are never overwritten')
    if not args.child:
        env = {**os.environ, 'MIXED_NO_LEARN': '1'}
        subprocess.run([sys.executable, '-B', __file__, '--child', *sys.argv[1:]], check=True, env=env)
        return
    shim = args.shim
    typo_run.files_for = lambda v, lua, params: typo_probe.files_for(v, lua, params, shim=shim)
    args.w_fix = ''
    args.open_test = args.open_held
    typo_run.child(args)
    print('shim', digest(shim) if Path(shim).exists() else 'none', file=sys.stderr)


if __name__ == '__main__':
    main()
