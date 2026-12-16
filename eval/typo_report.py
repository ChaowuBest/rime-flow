"""Summarise typo_run.py outputs. The first file is the reference for rescued/broken.

Per set (n cases, g page groups):
- top1: first candidate equals the expected text ignoring spaces and ASCII case.
- strict: the same with spaces and case exact.
- top6: expected text among the first six candidates.
- commit: what Space committed equals the expected text (loose).
- left: Space left letters in the input box (letters remained uncommitted).
- intrude: zh cases whose first candidate holds ASCII letters while the reference's did not.
- +/-: cases this variant gets right (top1) that the reference got wrong, and the reverse.
- 95% CI of (+ minus -) per 100 cases, from a bootstrap over page groups, so clauses and
  variants of one page count as one unit.
"""
import argparse
import json
import random
import re
from collections import defaultdict
from pathlib import Path


def loose(s):
    return re.sub(r'\s+', '', s or '').casefold()


def ok(c, r):
    return loose(c) in {loose(e) for e in r['expect']}


def load(path):
    lines = Path(path).read_text(encoding='utf-8').splitlines()
    return json.loads(lines[0])['meta'], {r['id']: r for r in map(json.loads, lines[1:])}


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else float('nan')


def boot(diffs_by_group, reps=2000, seed=1):
    groups = list(diffs_by_group)
    if not groups:
        return (0.0, 0.0)
    rng = random.Random(seed)
    vals = []
    for _ in range(reps):
        tot = n = 0
        for g in (rng.choice(groups) for _ in groups):
            d, m = diffs_by_group[g]
            tot += d
            n += m
        vals.append(100 * tot / max(n, 1))
    vals.sort()
    return vals[int(0.025 * reps)], vals[int(0.975 * reps)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs', nargs='+', type=Path)
    p.add_argument('--fails', type=int, default=0)
    p.add_argument('--sets', default='')
    p.add_argument('--group', default='', help='comma list of set prefixes to pool, e.g. typo-zh,typo-mix')
    args = p.parse_args()
    runs = [load(r) for r in args.runs]
    ref = runs[0][1]
    for meta, rows in runs[1:]:
        if set(rows) != set(ref):
            raise SystemExit(f"{meta['variant']}: cases differ from the reference")
    sets = sorted({r['set'] for r in ref.values()})
    if args.sets:
        sets = [s for s in sets if s in args.sets.split(',')]
    pools = {}
    for s in sets:
        pools[s] = [i for i in ref if ref[i]['set'] == s]
    for prefix in filter(None, args.group.split(',')):
        pools['ALL ' + prefix] = [i for i in ref if ref[i]['set'].startswith(prefix)]
    print('| set | variant | n | g | top1 | strict | top6 | commit | left | intrude | + | - | CI(+−)/100 |')
    print('|---|---|---|---|---|---|---|---|---|---|---|---|---|')
    for s, ids in pools.items():
        if not ids:
            continue
        n, g = len(ids), len({ref[i]['source'] for i in ids})
        for meta, rows in runs:
            top1 = sum(ok(rows[i]['top'][0] if rows[i]['top'] else '', rows[i]) for i in ids)
            strict = sum(bool(rows[i]['top']) and rows[i]['top'][0] in rows[i]['expect'] for i in ids)
            top6 = sum(any(ok(c, rows[i]) for c in rows[i]['top'][:6]) for i in ids)
            commit = sum(ok(rows[i]['commit'], rows[i]) for i in ids)
            left = sum(bool(rows[i]['left']) for i in ids)
            intr = '-'
            if all(ref[i]['kind'] == 'zh' for i in ids):
                asc = lambda r: bool(re.search('[A-Za-z]', (r['top'] or [''])[0]))  # noqa: E731
                intr = sum(asc(rows[i]) and not asc(ref[i]) for i in ids)
            plus = minus = 0
            by_group = defaultdict(lambda: [0, 0])
            for i in ids:
                a = ok(ref[i]['top'][0] if ref[i]['top'] else '', ref[i])
                b = ok(rows[i]['top'][0] if rows[i]['top'] else '', rows[i])
                plus += b and not a
                minus += a and not b
                by_group[ref[i]['source']][0] += int(b) - int(a)
                by_group[ref[i]['source']][1] += 1
            lo, hi = boot(by_group) if meta is not runs[0][0] else (0, 0)
            ci = f'{lo:+.1f}..{hi:+.1f}' if meta is not runs[0][0] else '-'
            print(f"| {s} | {meta['variant']} | {n} | {g} | {top1} | {strict} | {top6} | {commit} | {left} | {intr} | "
                  f"{plus} | {minus} | {ci} |")
    print('\n| variant | mode | startup ms | USS MiB session/end | per-call p50 | p95 | p99 | max |')
    print('|---|---|---|---|---|---|---|---|')
    for meta, rows in runs:
        lat = [x for r in rows.values() for x in r['lat_ms']]
        m = meta['memory']
        print(f"| {meta['variant']} | {meta['mode']} | {meta['startup_ms']:.0f} | {m['session']['uss_mib']:.0f}/{m['end']['uss_mib']:.0f} | "
              f"{pct(lat, .5):.2f} | {pct(lat, .95):.2f} | {pct(lat, .99):.2f} | {max(lat):.1f} |")
    if args.fails:
        for meta, rows in runs[1:]:
            for s in sets:
                shown = 0
                for i in pools[s]:
                    r = rows[i]
                    a = ok(ref[i]['top'][0] if ref[i]['top'] else '', ref[i])
                    b = ok(r['top'][0] if r['top'] else '', r)
                    if a != b and shown < args.fails:
                        shown += 1
                        tag = 'BROKE' if a else 'SAVED'
                        print(f"[{meta['variant']}] {tag} {s} {r['keys']} | want {r['expect'][0]} | got {r['top'][:1]} | ref {ref[i]['top'][:1]}")


if __name__ == '__main__':
    main()
