"""Summarise run.py outputs side by side. The first file is the baseline for regressions.

Metrics (per set; n = cases in the set):
- top1: first candidate equals an expected output, ignoring spaces and ASCII case (n).
- strict: same, but spaces and case must match exactly (n).
- page: an expected output is among the first 6 candidates (n).
- regress: zh sets only; baseline top1 was right and this variant's top1 is wrong
  (denominator: cases the baseline got right).
- intrude: zh sets only; the first candidate contains ASCII letters the baseline's did not (n).
- key latency: ProcessKey plus fetching the first page, over every key typed.
"""
import argparse
import json
import re
import sys
from pathlib import Path


def loose(s):
    return re.sub(r'\s+', '', s).casefold()


def hit(cands, expect, strict=False):
    norm = (lambda s: s) if strict else loose
    want = {norm(e) for e in expect}
    return any(norm(c) in want for c in cands)


def load(path):
    """Rows by id. Files written before ids were unique get an occurrence number instead."""
    lines = Path(path).read_text(encoding='utf-8').splitlines()
    rows, seen = {}, {}
    for r in map(json.loads, lines[1:]):
        n = seen[r['id']] = seen.get(r['id'], 0) + 1
        rows[r['id'] if n == 1 else f"{r['id']}#{n}"] = r
    repeated = len(rows) - len(seen)
    if repeated:
        print(f'note: {path} repeats ids on {repeated} rows; paired by order of appearance', file=sys.stderr)
    return json.loads(lines[0])['meta'], rows


def check_pairs(runs):
    """Every run must hold the same cases for each set it covers."""
    base = runs[0][1]
    for meta, rows in runs[1:]:
        sets = {r['set'] for r in rows.values()}
        want = {i for i, r in base.items() if r['set'] in sets}
        if want != set(rows):
            raise SystemExit(f"{meta['variant']}: {len(want - set(rows))} cases missing, {len(set(rows) - want)} extra")
        for i, r in rows.items():
            if any(r[k] != base[i][k] for k in ('set', 'keys', 'expect')):
                raise SystemExit(f"{meta['variant']}: case {i} differs from the baseline")


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else float('nan')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs', nargs='+', type=Path)
    p.add_argument('--fails', type=int, default=0, help='print up to N failing cases per set')
    args = p.parse_args()
    runs = [load(r) for r in args.runs]
    check_pairs(runs)
    base = runs[0][1]
    sets = sorted({r['set'] for r in base.values()})
    print('| set | variant | n | top1 | strict | page | regress | intrude |')
    print('|---|---|---|---|---|---|---|---|')
    for s in sets:
        for meta, rows in runs:
            ids = [i for i, r in rows.items() if r['set'] == s]
            if not ids:
                continue
            n = len(ids)
            top1 = sum(hit(rows[i]['top'][:1], rows[i]['expect']) for i in ids)
            strict = sum(hit(rows[i]['top'][:1], rows[i]['expect'], True) for i in ids)
            page = sum(hit(rows[i]['top'][:6], rows[i]['expect']) for i in ids)
            reg = intr = '-'
            if rows[ids[0]]['kind'] == 'zh':
                ok = [i for i in ids if i in base and hit(base[i]['top'][:1], base[i]['expect'])]
                bad = sum(not hit(rows[i]['top'][:1], rows[i]['expect']) for i in ok)
                reg = f'{bad}/{len(ok)}'
                ascii_first = {i for i in ids if re.search('[A-Za-z]', (rows[i]['top'] or [''])[0])}
                new = [i for i in ascii_first if not re.search('[A-Za-z]', (base[i]['top'] or [''])[0])]
                intr = f'{len(new) / n:.1%}'
            print(f"| {s} | {meta['variant']} | {n} | {top1 / n:.1%} | {strict / n:.1%} | {page / n:.1%} | {reg} | {intr} |")
    print('\n| variant | cases | startup ms | private MiB (session/end) | working set MiB (end) | key p50 | p95 | p99 | max |')
    print('|---|---|---|---|---|---|---|---|---|')
    for meta, rows in runs:
        lat = [x for r in rows.values() for x in r['lat_ms']]
        m = meta['memory']
        print(f"| {meta['variant']} | {len(rows)} | {meta['startup_ms']:.0f} | "
              f"{m['session']['private_mib']:.0f}/{m['end']['private_mib']:.0f} | {m['end']['working_set_mib']:.0f} | "
              f"{pct(lat, .5):.2f} | {pct(lat, .95):.2f} | {pct(lat, .99):.2f} | {max(lat):.1f} |")
    if args.fails:
        for meta, rows in runs[1:]:
            for s in sets:
                shown = 0
                for i, r in rows.items():
                    if r['set'] == s and not hit(r['top'][:1], r['expect']) and shown < args.fails:
                        shown += 1
                        b = base.get(i, {}).get('top', [''])[:1]
                        print(f"[{meta['variant']}] {s} {r['keys']} | want {r['expect'][0]} | got {r['top'][:2]} | base {b}")


if __name__ == '__main__':
    main()
