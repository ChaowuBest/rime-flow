"""Time several builds on the same key scripts and report latency, memory and behaviour changes.

Each --run is NAME=VARIANT[:BUILD]; VARIANT is base, off or on as in perf_replay.py and BUILD a
checkout with lua/ and target/release/ (default: this one). Every round starts each run once,
in a fresh process and a random order, while holding the shared benchmark mutex. Per key the
median over rounds is taken first, then percentiles over keys. Paired differences are taken
per key against --ref. Behaviour (first page, page number, highlight, preedit, commit) is
compared per step with --ref in round 0; only compare runs of the same variant.

  python -B eval/perf_bench.py --env DIR --cases FILE --out DIR --run base=base --run on=on
  python -B eval/perf_bench.py --out DIR --report-only
"""
import argparse
import json
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

import psutil

from perf_lock import bench_lock

HERE = Path(__file__).resolve().parent
BUCKETS = ((1, 10), (11, 20), (21, 64), (65, 999))


def pct(values, p):
    """Nearest-rank percentile, the method of the earlier latency tables."""
    xs = sorted(values)
    return xs[min(int(p * len(xs)), len(xs) - 1)] if xs else float('nan')


def load(path):
    lines = Path(path).read_text(encoding='utf-8').splitlines()
    return json.loads(lines[0])['meta'], [json.loads(x) for x in lines[1:]]


def bucket(n):
    return next(f'{lo}-{hi}' if hi < 999 else f'{lo}+' for lo, hi in BUCKETS if lo <= n <= hi)


def merge_rounds(rounds):
    """Rows of round 0 with key_ms, read_ms and total replaced by the median over rounds."""
    base = rounds[0]
    for r in rounds[1:]:
        if [(x['case'], x['step']) for x in r] != [(x['case'], x['step']) for x in base]:
            raise SystemExit('rounds replayed different steps; use the same case file')
    out = []
    for i, row in enumerate(base):
        keys = [r[i]['key_ms'] for r in rounds]
        reads = [r[i]['read_ms'] for r in rounds]
        totals = [r[i]['key_ms'] + r[i]['read_ms'] for r in rounds]
        out.append({**row, 'key_ms': statistics.median(keys), 'read_ms': statistics.median(reads),
                    'total_ms': statistics.median(totals), 'spread_ms': max(totals) - min(totals)})
    return out


def summarize(rows, field='total_ms', kinds=None):
    """{(kind, bucket): (n, p50, p95, p99)} over letter steps, keyed by typed length."""
    groups = {}
    for r in rows:
        if len(r['key']) != 1 or not r['key'].isalpha() or (kinds and r['kind'] not in kinds):
            continue
        groups.setdefault((r['kind'], bucket(r['typed'])), []).append(r[field])
        groups.setdefault(('all', bucket(r['typed'])), []).append(r[field])
    return {k: (len(v), pct(v, .5), pct(v, .95), pct(v, .99)) for k, v in sorted(groups.items())}


VIEW = ('top', 'page', 'hl', 'preedit', 'commit')


def behaviour_diff(a, b, top=6):
    if len(a) != len(b):
        raise SystemExit('runs replayed different numbers of steps')
    diffs = []
    for x, y in zip(a, b):
        if any(x[k] != y[k] for k in ('case', 'step', 'key')):
            raise SystemExit('runs replayed different steps')
        for f in VIEW:
            u, v = x.get(f), y.get(f)
            if f == 'top':
                u, v = (u or [])[:top], (v or [])[:top]
            if u != v:
                diffs.append({'case': x['case'], 'step': x['step'], 'key': x['key'], 'field': f, 'ref': u, 'run': v})
    return diffs


def report(out, ref, runs_order):
    runs = {}
    for f in sorted(out.glob('*-r*.jsonl')):
        name, rnd = f.stem.rsplit('-r', 1)
        runs.setdefault(name, {})[int(rnd)] = load(f)
    if not runs:
        raise SystemExit(f'no results in {out}')
    names = [n for n in runs_order if n in runs] + sorted(set(runs) - set(runs_order))
    ref = ref if ref in runs else names[0]
    merged = {n: merge_rounds([runs[n][k][1] for k in sorted(runs[n])]) for n in names}
    lines = [f'# Latency report\n', f'Reference run: `{ref}`. Times in ms; key = RimeProcessKey, '
             f'total = key plus the read of the same step; per-step median over rounds, then percentiles.\n']
    lines.append('## Runs\n\n| run | variant | read | rounds | build commit | lua | dll | startup ms (min–max) '
                 '| private MiB after session | at end | after finalize | handles end |\n|---|---|---|---:|---|---|---|---|---|---|---|---|')
    for n in names:
        metas = [runs[n][k][0] for k in sorted(runs[n])]
        m = metas[0]
        files = m['files']
        lua = files.get('lua/mixed_split_real.lua', files.get('lua/mixed_split.lua', '-'))
        dll = files.get('mixed-input/rime_mixed_input.dll', '-')
        st = [x['startup_ms'] for x in metas]
        mem = lambda key: statistics.median(x['memory'][key]['private_mib'] for x in metas)
        lines.append(f"| {n} | {m['variant']} | {m['read']} | {len(metas)} | {m.get('commit')} | {lua} | {dll} | "
                     f"{statistics.median(st):.0f} ({min(st):.0f}–{max(st):.0f}) | {mem('session'):.1f} | {mem('end'):.1f} | "
                     f"{mem('finalized'):.1f} | {metas[0]['memory']['end']['handles']} |")
    for field in ('total_ms', 'key_ms'):
        lines.append(f'\n## {field} by kind and typed length (n, P50 / P95 / P99)\n')
        sums = {n: summarize(merged[n], field) for n in names}
        keys = sorted(set().union(*sums.values()))
        lines.append('| kind | letters | n | ' + ' | '.join(names) + ' |\n|---|---|---:|' + '---|' * len(names))
        for k in keys:
            n0 = next(s[k][0] for s in sums.values() if k in s)
            cells = [f'{s[k][1]:.1f} / {s[k][2]:.1f} / {s[k][3]:.1f}' if k in s else '-' for s in sums.values()]
            lines.append(f'| {k[0]} | {k[1]} | {n0} | ' + ' | '.join(cells) + ' |')
    lines.append(f'\n## Paired difference per step against `{ref}` (total_ms, run − ref; negative is faster)\n')
    lines.append('| run | kind | letters | n | mean | P05 | P50 | P95 | share slower |\n|---|---|---|---:|---:|---:|---:|---:|---:|')
    for n in names:
        if n == ref:
            continue
        groups = {}
        for x, y in zip(merged[ref], merged[n]):
            if len(x['key']) == 1 and x['key'].isalpha():
                d = y['total_ms'] - x['total_ms']
                groups.setdefault((x['kind'], bucket(x['typed'])), []).append(d)
                groups.setdefault(('all', bucket(x['typed'])), []).append(d)
        for k, v in sorted(groups.items()):
            lines.append(f'| {n} | {k[0]} | {k[1]} | {len(v)} | {sum(v) / len(v):+.2f} | {pct(v, .05):+.2f} | '
                         f'{pct(v, .5):+.2f} | {pct(v, .95):+.2f} | '
                         f'{sum(d > 0 for d in v) / len(v):.0%} |')
    lines.append('\n## Slowest steps per run (total_ms, median over rounds; spread = max − min over rounds)\n')
    for n in names:
        slow = sorted(merged[n], key=lambda r: -r['total_ms'])[:5]
        lines.append(f'- `{n}`: ' + '; '.join(f"{r['case']} step {r['step']} ({r['typed']} letters) "
                                             f"{r['total_ms']:.1f} spread {r['spread_ms']:.1f}" for r in slow))
    lines.append(f'\n## Behaviour against `{ref}` (round 0, first six candidates, page, highlight, preedit, commit)\n')
    rows0 = {n: runs[n][min(runs[n])][1] for n in names}
    for n in names:
        if n == ref:
            continue
        d = behaviour_diff(rows0[ref], rows0[n])
        cases = sorted({x['case'] for x in d})
        lines.append(f'- `{n}`: {len(d)} differing fields in {len(cases)} of {len({r["case"] for r in rows0[ref]})} cases')
        for x in d[:8]:
            lines.append(f"  - {x['case']} step {x['step']} `{x['key']}` {x['field']}: {x['ref']} → {x['run']}")
    text = '\n'.join(lines) + '\n'
    (out / 'report.md').write_text(text, encoding='utf-8', newline='\n')
    return text


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--env', type=Path)
    p.add_argument('--cases', type=Path)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--run', action='append', default=[], help='NAME=VARIANT[:BUILD]')
    p.add_argument('--ref', help='run to compare against (default: the first)')
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--read', default='menu')
    p.add_argument('--warmup', type=int, default=0)
    p.add_argument('--probe', action='store_true')
    p.add_argument('--weasel', type=Path)
    p.add_argument('--report-only', action='store_true')
    args = p.parse_args()
    order = [r.split('=', 1)[0] for r in args.run]
    if not args.report_only:
        if not (args.env and args.cases and args.run):
            raise SystemExit('--env, --cases and at least one --run are needed')
        args.out.mkdir(parents=True, exist_ok=True)
        jobs = []
        for spec in args.run:
            name, rest = spec.split('=', 1)
            variant, _, build = rest.partition(':')
            for rnd in range(args.rounds):
                jobs.append((rnd, name, variant, build))
        rng = random.Random(args.seed)
        # Rounds stay in order; inside a round the runs are shuffled.
        jobs = [j for rnd in range(args.rounds) for j in rng.sample([j for j in jobs if j[0] == rnd],
                                                                     len(args.run))]
        log = []
        with bench_lock():
            for rnd, name, variant, build in jobs:
                cmd = [sys.executable, '-B', str(HERE / 'perf_replay.py'), '--env', str(args.env),
                       '--cases', str(args.cases), '--variant', variant, '--read', args.read,
                       '--warmup', str(args.warmup), '--out', str(args.out / f'{name}-r{rnd}.jsonl')]
                if build:
                    cmd += ['--build', build]
                if args.probe:
                    cmd.append('--probe')
                if args.weasel:
                    cmd += ['--weasel', str(args.weasel)]
                load_before = psutil.cpu_percent(interval=0.5)
                t = time.perf_counter()
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
                log.append({'round': rnd, 'run': name, 'seconds': round(time.perf_counter() - t, 1),
                            'cpu_percent_before': load_before})
                print(f'round {rnd} {name}: {log[-1]["seconds"]}s, machine CPU {load_before}% before start',
                      file=sys.stderr)
        (args.out / 'jobs.json').write_text(json.dumps(log, indent=1), encoding='utf-8')
    print(report(args.out, args.ref, order))


if __name__ == '__main__':
    main()
