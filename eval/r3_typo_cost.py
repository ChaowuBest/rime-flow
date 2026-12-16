"""R3-B cost runner: key-by-key latency, startup and memory of Duet B variants on Linux librime.

Each (round, variant) runs in a fresh process with its own private copy of the deployed
schema (user dictionary off, MIXED_NO_LEARN). Rounds interleave the variants and rotate their
order, so drift on the machine hits every variant alike. Per key the time of `key` and of the
first-page `candidates(6)` fetch are recorded separately. Memory (USS) is sampled after the
session starts, after every input, and at the end; "stable" is the median of the second half.

  python eval/r3_typo_cost.py --variant def=- --variant old=eval/typo_main.params \
      --cases .work/r3/cases.jsonl --split dev --out-dir .work/r3/cost
then `--summary .work/r3/cost` prints the tables.
"""
import argparse
import json
import os
import random
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import typo_probe  # noqa: E402
from typo_rime import ESCAPE, RimeLinux  # noqa: E402
from typo_run import LIB, memory, no_user_dict  # noqa: E402
from workspace import PROJECT, digest, install, private_copy  # noqa: E402

SETS = {'clean': 30, 'miss': 30, 'legal': 30, 'long21': 20, 'long41': 20, 'long65': 20,
        'long21-miss': 20, 'long41-miss': 20, 'long65-miss': 20}


def band(n):
    return '1-20' if n <= 20 else '21-40' if n <= 40 else '41-64' if n <= 64 else '65+'


def pick(cases, split, seed):
    rows = [json.loads(x) for x in Path(cases).read_text(encoding='utf-8').splitlines()]
    rows = [r for r in rows if r['split'] == split and r['set'] in SETS]
    rng = random.Random(seed)
    out = []
    for s, k in SETS.items():
        rs = sorted((r for r in rows if r['set'] == s), key=lambda r: r['id'])
        rng.shuffle(rs)
        rs = rs[:k]
        out += rs
    return out


def child(args):
    os.environ['MIXED_NO_LEARN'] = '1'
    cases = pick(args.cases, args.split, args.seed)
    params = None if args.params == '-' else args.params
    translator, files = typo_probe.files_for('b1', args.lua, params, shim=args.shim)
    meta = {'variant': args.name, 'round': args.round, 'params': Path(params).read_text().strip() if params else '',
            'files': {d: digest(s) for d, s in files.items()}, 'cases': len(cases), 'seed': args.seed}
    with private_copy(args.env) as root:
        install(root, translator, files)
        no_user_dict(root)
        mem = {'start': memory()['uss_mib']}
        t0 = time.perf_counter()
        rime = RimeLinux(args.lib, root)
        sid = rime.session()
        rime.candidates(sid, 6)
        meta['startup_ms'] = (time.perf_counter() - t0) * 1000
        mem['session'] = memory()['uss_mib']
        rows, samples = [], []
        for case in cases:
            key_ms, cand_ms = [], []
            for ch in case['keys']:
                k0 = time.perf_counter()
                rime.key(sid, ord(ch))
                k1 = time.perf_counter()
                rime.candidates(sid, 6)
                k2 = time.perf_counter()
                key_ms.append((k1 - k0) * 1000)
                cand_ms.append((k2 - k1) * 1000)
            top = rime.candidates(sid, 1)
            rime.key(sid, ESCAPE)
            rime.clear(sid)
            samples.append(memory()['uss_mib'])
            rows.append({'id': case['id'], 'set': case['set'], 'letters': len(case['keys']),
                         'key_ms': key_ms, 'cand_ms': cand_ms, 'top': top[:1]})
        mem['peak'] = max(samples)
        mem['stable'] = statistics.median(samples[len(samples) // 2:])
        mem['end'] = memory()['uss_mib']
        meta['memory_uss_mib'] = mem
        rime.close(sid)
        rime.finalize()
    with args.out.open('w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps({'meta': meta}, ensure_ascii=False) + '\n')
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * (len(xs) - 1) + 0.5))] if xs else float('nan')


def summary(d):
    runs = defaultdict(list)
    for f in sorted(Path(d).glob('*.jsonl')):
        lines = f.read_text(encoding='utf-8').splitlines()
        meta = json.loads(lines[0])['meta']
        runs[meta['variant']].append((meta, [json.loads(x) for x in lines[1:]]))
    print('| variant | rounds | startup ms (mean) | USS session | USS stable | USS peak | inputs |')
    print('|---|---|---|---|---|---|---|')
    for v, rs in runs.items():
        m = [r[0] for r in rs]
        print(f"| {v} | {len(rs)} | {statistics.mean(x['startup_ms'] for x in m):.0f} | "
              f"{statistics.mean(x['memory_uss_mib']['session'] for x in m):.1f} | "
              f"{statistics.mean(x['memory_uss_mib']['stable'] for x in m):.1f} | "
              f"{max(x['memory_uss_mib']['peak'] for x in m):.1f} | {m[0]['cases']} |")
    print()
    print('| variant | band (letters at the key) | keys | key P50/P95/P99 ms | candidates P50/P95/P99 ms |')
    print('|---|---|---|---|---|')
    slow = {}
    for v, rs in runs.items():
        key, cand = defaultdict(list), defaultdict(list)
        per = defaultdict(list)
        for _, rows in rs:
            for r in rows:
                for i, (a, b) in enumerate(zip(r['key_ms'], r['cand_ms'])):
                    bd = band(i + 1)
                    key[bd].append(a)
                    cand[bd].append(b)
                per[r['id']].append(max(a + b for a, b in zip(r['key_ms'], r['cand_ms'])))
        for bd in ('1-20', '21-40', '41-64', '65+'):
            if key[bd]:
                k, c = key[bd], cand[bd]
                print(f"| {v} | {bd} | {len(k)} | {pct(k, .5):.2f} / {pct(k, .95):.2f} / {pct(k, .99):.2f} | "
                      f"{pct(c, .5):.2f} / {pct(c, .95):.2f} / {pct(c, .99):.2f} |")
        slow[v] = sorted(((statistics.median(x), i) for i, x in per.items()), reverse=True)[:3]
    print()
    print('| variant | slowest inputs (median over rounds of the slowest key+fetch, ms) |')
    print('|---|---|')
    for v, s in slow.items():
        print(f"| {v} | " + '; '.join(f'{i} {t:.1f}' for t, i in s) + ' |')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--variant', action='append', default=[], help='name=params file (or - for none), optionally @native module')
    p.add_argument('--cases', type=Path)
    p.add_argument('--split', default='dev')
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--seed', type=int, default=20261216)
    p.add_argument('--lib', default=LIB)
    p.add_argument('--env', type=Path, default=PROJECT / '.work/env/stock')
    p.add_argument('--lua', default=str(PROJECT / 'lua/mixed_split.lua'))
    p.add_argument('--shim', default=str(typo_probe.SHIM))
    p.add_argument('--out-dir', type=Path)
    p.add_argument('--summary', type=Path)
    p.add_argument('--child', action='store_true')
    p.add_argument('--name')
    p.add_argument('--params')
    p.add_argument('--round', type=int)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    if args.summary:
        return summary(args.summary)
    if args.split in ('held', 'held2'):
        raise SystemExit('cost runs use dev inputs only')
    if args.child:
        return child(args)
    args.out_dir.mkdir(parents=True, exist_ok=False)
    variants = []
    for v in args.variant:
        name, rest = v.split('=', 1)
        params, _, shim = rest.partition('@')
        variants.append((name, params, shim or args.shim))
    for r in range(args.rounds):
        order = variants[r % len(variants):] + variants[:r % len(variants)]
        for name, params, shim in order:
            out = args.out_dir / f'r{r}-{name}.jsonl'
            subprocess.run([sys.executable, '-B', __file__, '--child', '--name', name, '--params', params,
                            '--round', str(r), '--out', str(out), '--cases', str(args.cases), '--split', args.split,
                            '--seed', str(args.seed), '--lib', args.lib, '--env', str(args.env), '--lua', args.lua,
                            '--shim', shim], check=True)
            print(f'round {r} {name} done', file=sys.stderr)
    summary(args.out_dir)


if __name__ == '__main__':
    main()
