"""Tables from r3_personal_table.py: who a learned word helps and whom it harms.

A name is one independent sample; its frames are not. Intervals resample names (bootstrap).
"""
import argparse
import collections
import json
import random
import re
from pathlib import Path

from r3_personal_common import loose


def load(path):
    return [json.loads(x) for x in Path(path).read_text(encoding='utf-8').splitlines()]


def english(page):
    return bool(page and re.search('[A-Za-z]', page[0]))


def right(page, want, strict=True):
    return bool(page) and (page[0] == want if strict else loose(page[0]) == loose(want))


def state(row, n):
    return row['page'] if n == 0 else row['states'].get(f"{row['name'].lower()}={n}", row['page'])


def interval(by_name, seed=3):
    """95 % bootstrap interval, in points, of the mean over names."""
    values, rng = list(by_name.values()), random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(2000))
    return 100 * means[49], 100 * means[1949]


def gain(pairs, strict=True):
    """Per-name change of the share of right first candidates. `pairs` is [(name, before, after, want)]."""
    per = collections.defaultdict(list)
    for name, a, b, want in pairs:
        per[name].append(right(b, want, strict) - right(a, want, strict))
    return {n: sum(v) / len(v) for n, v in per.items()}


def names(plain, imported):
    conditions = [('neither', plain, 0), ('learned', plain, 1), ('imported', imported, 0), ('both', imported, 1),
                  ('refused', plain, -1), ('imported, refused', imported, -1)]
    print('| kind | condition | names | sentences | strict | loose | in six | change per name, points (95 %) | names up/down | right to wrong |')
    print('|---|---|---:|---:|---:|---:|---:|---|---:|---:|')
    for kind in dict.fromkeys(r['kind'] for r in plain):
        base = [r for r in plain if r['kind'] == kind]
        for label, rows, n in conditions:
            here = [r for r in rows if r['kind'] == kind]
            pairs = [(a['name'], state(a, 0), state(b, n), a['want']) for a, b in zip(base, here, strict=True)]
            per = gain(pairs)
            lo, hi = interval(per)
            print(f"| {kind} | {label} | {len(per)} | {len(here)} | {sum(right(p[2], p[3]) for p in pairs)} | "
                  f"{sum(right(p[2], p[3], False) for p in pairs)} | {sum(loose(p[3]) in map(loose, p[2]) for p in pairs)} | "
                  f"{100 * sum(per.values()) / len(per):+.1f} ({lo:+.1f}, {hi:+.1f}) | {sum(v > 0 for v in per.values())}/{sum(v < 0 for v in per.values())} | "
                  f"{sum(right(p[1], p[3]) and not right(p[2], p[3]) for p in pairs)} |")
    print('\nWithout the strongest name and the strongest frame (all kinds except func and zh):')
    for label, rows, n in conditions[1:]:
        pairs = [(a['name'], state(a, 0), state(b, n), a['want'], a['frame']) for a, b in zip(plain, rows, strict=True)
                 if a['kind'] not in ('func', 'zh')]
        full = gain([p[:4] for p in pairs])
        worst = max(full, key=lambda k: abs(full[k]))
        frames = collections.Counter()
        for p in pairs:
            frames[p[4]] += right(p[2], p[3]) - right(p[1], p[3])
        frame = max(frames, key=lambda k: abs(frames[k]))
        less = gain([p[:4] for p in pairs if p[0] != worst and p[4] != frame])
        mean = lambda d: 100 * sum(d.values()) / len(d)
        print(f'- {label}: {mean(full):+.1f} points over {len(full)} names; without {worst} and {frame}: {mean(less):+.1f}')


def chinese(rows, title):
    print(f'\n{title}\n\n| clauses | n | right | English first | word pairs | chosen: newly English (words) | chosen: right to wrong | refused: English gone | refused: wrong to right |')
    print('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for kind in dict.fromkeys(r['kind'] for r in rows):
        here = [r for r in rows if r['kind'] == kind]
        up = [(r, w, p) for r in here for w, p in r['states'].items() if w.endswith('=1')]
        down = [(r, w, p) for r in here for w, p in r['states'].items() if w.endswith('=-1')]
        new = [(r, w) for r, w, p in up if english(p) and not english(r['page'])]
        print(f"| {kind} | {len(here)} | {sum(right(r['page'], r['want']) for r in here)} | {sum(english(r['page']) for r in here)} | {len(up)} | "
              f"{len(new)} ({len({w for _, w in new})}) | {sum(right(r['page'], r['want']) and not right(p, r['want']) for r, _, p in up)} | "
              f"{sum(english(r['page']) and not english(p) for r, _, p in down)} | "
              f"{sum(right(p, r['want']) and not right(r['page'], r['want']) for r, _, p in down)} |")
    by = collections.Counter(w[:-2] for r in rows for w, p in r['states'].items()
                             if w.endswith('=1') and english(p) and not english(r['page']))
    print('\nWords that take over most clauses once chosen:', ', '.join(f'{w} {n}' for w, n in by.most_common(40)))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dir', type=Path)
    p.add_argument('--half', default='dev')
    args = p.parse_args()
    names(load(args.dir / f'{args.half}-names.jsonl'), load(args.dir / f'{args.half}-names-imp.jsonl'))
    chinese(load(args.dir / f'{args.half}-zh.jsonl'), 'Chinese clauses, nothing imported')
    chinese(load(args.dir / f'{args.half}-zh-imp.jsonl'), 'Chinese clauses, names imported')


if __name__ == '__main__':
    main()
