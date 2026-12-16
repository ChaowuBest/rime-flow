"""Linux test layer: run Duet B cases through a real librime (Linux) and record results.

Each case gets its input in one step (`--mode set`, librime's set_input) or key by key with
the first page fetched after every key, as run.py does on Windows (`--mode keys`, for
latency). The first 10 candidates are recorded, then Space is pressed: `commit` is what it
committed and `left` the letters still in the input box (non-empty means letters remained).

Independence: the private copy has the host's user dictionary switched off, and plugin
variants run the experiment copy of the Lua script with MIXED_NO_LEARN, so no case teaches
another. Variants and the test split are recorded in the output header.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

from typo_rime import ESCAPE, SPACE, RimeLinux
from typo_probe import files_for
from workspace import PROJECT, SCHEMA, digest, install, private_copy

LIB = str(PROJECT / '.work/deps/rime/lib/librime.so')


def no_user_dict(root):
    path = root / SCHEMA
    text = path.read_text(encoding='utf-8')
    head, sep, tail = text.partition('\ntranslator:\n')
    if not sep or '  enable_user_dict: true\n' not in tail:
        raise SystemExit('cannot find translator/enable_user_dict in the compiled schema')
    path.write_text(head + sep + tail.replace('  enable_user_dict: true\n', '  enable_user_dict: false\n', 1),
                    encoding='utf-8', newline='\n')


def memory():
    m = psutil.Process().memory_full_info()
    return {'uss_mib': m.uss / 2**20, 'rss_mib': m.rss / 2**20}


def git(*a):
    return subprocess.run(['git', *a], cwd=PROJECT, capture_output=True, text=True, check=True).stdout.strip()


def child(args):
    cases = [json.loads(x) for x in Path(args.cases).read_text(encoding='utf-8').splitlines()]
    cases = [c for c in cases if c['split'] == args.split and (not args.sets or c['set'] in args.sets.split(','))]
    if args.limit:
        cases = cases[:args.limit]
    translator, files = files_for(args.variant, args.lua, args.params)
    meta = {'variant': args.name, 'plugin': args.variant, 'env': str(args.env), 'split': args.split,
            'mode': args.mode, 'commit': git('rev-parse', '--short', 'HEAD'), 'dirty': bool(git('status', '--porcelain')),
            'cases_file': digest(args.cases), 'files': {d: digest(s) for d, s in files.items()},
            'w_fix': os.environ.get('MIXED_W_FIX', ''), 'params': Path(args.params).read_text().strip() if args.params else ''}
    with private_copy(args.env) as root:
        install(root, translator, files)
        no_user_dict(root)
        mem = {'start': memory()}
        t0 = time.perf_counter()
        rime = RimeLinux(args.lib, root)
        sid = rime.session()
        meta['startup_ms'] = (time.perf_counter() - t0) * 1000
        meta['librime'] = rime.version()
        mem['session'] = memory()
        out = []
        for case in cases:
            lat = []
            if args.mode == 'keys':
                for ch in case['keys']:
                    k0 = time.perf_counter()
                    rime.key(sid, ord(ch))
                    rime.candidates(sid, 6)
                    lat.append((time.perf_counter() - k0) * 1000)
            else:
                k0 = time.perf_counter()
                rime.set_input(sid, case['keys'])
                rime.candidates(sid, 6)
                lat.append((time.perf_counter() - k0) * 1000)
            top = rime.candidates(sid, 10)
            commit = left = None
            if not args.no_commit:
                rime.key(sid, SPACE)
                commit = rime.commit(sid)
                left = rime.input(sid)
            rime.key(sid, ESCAPE)
            rime.clear(sid)
            out.append({**case, 'top': top, 'commit': commit, 'left': left, 'lat_ms': lat})
        mem['end'] = memory()
        meta['memory'] = mem
        rime.close(sid)
        rime.finalize()
    meta['cases'] = len(out)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open('w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps({'meta': meta}, ensure_ascii=False) + '\n')
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(args.name, len(out), f"{meta['startup_ms']:.0f}ms", file=sys.stderr)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lib', default=LIB)
    p.add_argument('--env', type=Path, default=PROJECT / '.work/env/stock')
    p.add_argument('--variant', default='base', help='base or b1')
    p.add_argument('--name', required=True, help='label written to the results')
    p.add_argument('--lua', default=str(PROJECT / 'eval/typo_lua/mixed_split.lua'))
    p.add_argument('--params')
    p.add_argument('--w-fix', default='')
    p.add_argument('--cases', type=Path, required=True)
    p.add_argument('--split', default='dev')
    p.add_argument('--sets', default='')
    p.add_argument('--limit', type=int, default=0)
    p.add_argument('--mode', default='set', choices=('set', 'keys'))
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--no-commit', action='store_true', help='record candidates only, never press Space')
    p.add_argument('--open-test', action='store_true', help='required for --split test')
    p.add_argument('--child', action='store_true')
    args = p.parse_args()
    if args.split == 'test' and not args.open_test:
        raise SystemExit('the test split is frozen; pass --open-test once the parameters are fixed')
    if args.out.exists():
        raise SystemExit(f'{args.out} exists; results are never overwritten')
    if args.child:
        return child(args)
    env = {**os.environ, 'MIXED_NO_LEARN': '1'}
    if args.w_fix:
        env['MIXED_W_FIX'] = args.w_fix
    subprocess.run([sys.executable, '-B', __file__, '--child', *sys.argv[1:]], check=True, env=env)


if __name__ == '__main__':
    main()
