"""R3-B scorer for r3_typo_run.py outputs. The first run is the reference.

Per stratum: n cases, o independent clauses (origins), g groups, then
- top1 / strict / top6 / commit as in typo_report.py (loose = spaces and ASCII case ignored);
- rec: top1 among cases whose clean clause (same origin, set `clean`) is top1-right in the
  same run, i.e. recovery when the host could read the clean letters;
- en+: Chinese clauses whose first candidate gained ASCII letters that the clean expectation
  does not have; left: Space left letters (only when commits were recorded);
- +/- against the reference (top1), and the 95% CI of (+ minus -) per 100 cases from a
  bootstrap over groups.
Strata: --by set, set:cls, set:kind, band (letters 1-20/21-40/41-64/65+), dist (letters from
the slip to the nearest English word).
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from typo_report import boot, load, loose, ok  # noqa: E402


def band(n):
    return '1-20' if n <= 20 else '21-40' if n <= 40 else '41-64' if n <= 64 else '65+'


def dist(r):
    d = r.get('dist')
    return 'none' if d is None else '0-2' if d <= 2 else '3-6' if d <= 6 else '7+'


KEYS = {
    'set': lambda r: r['set'],
    'set:cls': lambda r: f"{r['set']}:{r.get('cls', '-')}",
    'set:kind': lambda r: f"{r['set']}:{r['kind']}",
    'band': lambda r: f"{r['set'].split('-')[0]}:{band(r['letters'])}",
    'dist': lambda r: f"{r['set']}:{dist(r)}",
    'slip': lambda r: f"{r['set']}:{r.get('slip', '-')}",
    'pool': lambda r: pool(r['set']),
}

TARGET = {'miss', 'legal'}
PROTECT = {'clean', 'abbrev', 'prefix', 'entypo', 'long21', 'long41', 'long65'}


def pool(name):
    """Primary pools of the frozen criterion: slips under study, protection, the rest."""
    return 'target' if name in TARGET else 'protect' if name in PROTECT else 'other'


def intrude(r):
    top = (r['top'] or [''])[0]
    return bool(re.search('[A-Za-z]', top)) and not re.search('[A-Za-z]', r['expect'][0])


def summarise(runs, by, sets=None):
    ref_meta, ref = runs[0]
    out = []
    keyf = KEYS[by]
    for meta, rows in runs:
        clean_ok = {r['origin']: ok((r['top'] or [''])[0], r) for r in rows.values() if r['set'] in ('clean',) or r['set'] in ('long21', 'long41', 'long65')}
        strata = defaultdict(list)
        for r in rows.values():
            if sets and r['set'] not in sets:
                continue
            strata[keyf(r)].append(r)
        for name, rs in sorted(strata.items()):
            n = len(rs)
            top1 = sum(ok((r['top'] or [''])[0], r) for r in rs)
            strict = sum((r['top'] or [''])[0].strip() == r['expect'][0] for r in rs)
            top6 = sum(any(ok(c, r) for c in (r['top'] or [])[:6]) for r in rs)
            com = [r for r in rs if r.get('commit') is not None or r.get('left') is not None]
            commit = sum(ok(r.get('commit') or '', r) for r in com)
            left = sum(bool(r.get('left')) for r in com)
            base = [r for r in rs if clean_ok.get(r['origin'])]
            rec = sum(ok((r['top'] or [''])[0], r) for r in base)
            en = sum(intrude(r) for r in rs if r['kind'] == 'zh')
            plus = minus = 0
            by_group = defaultdict(lambda: [0, 0])
            for r in rs:
                q = ref.get(r['id'])
                if q is None:
                    continue
                a, b = ok((r['top'] or [''])[0], r), ok((q['top'] or [''])[0], q)
                plus += a and not b
                minus += b and not a
                by_group[r['source']][0] += int(a) - int(b)
                by_group[r['source']][1] += 1
            lo, hi = boot({g: tuple(v) for g, v in by_group.items()})
            out.append({'variant': meta['variant'], 'stratum': name, 'n': n,
                        'origins': len({r['origin'] for r in rs}), 'groups': len({r['source'] for r in rs}),
                        'top1': top1, 'strict': strict, 'top6': top6, 'commit': commit if com else None,
                        'left': left if com else None, 'rec': rec, 'rec_n': len(base), 'en_plus': en,
                        'plus': plus, 'minus': minus, 'ci': [round(lo, 1), round(hi, 1)]})
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs', nargs='+', type=Path)
    p.add_argument('--by', default='set', choices=sorted(KEYS))
    p.add_argument('--sets', default='')
    p.add_argument('--json', type=Path, help='also write the rows as JSON lines')
    args = p.parse_args()
    runs = [load(r) for r in args.runs]
    rows = summarise(runs, args.by, set(args.sets.split(',')) if args.sets else None)
    print('| variant | stratum | n | orig | grp | top1 | strict | top6 | commit | left | rec | en+ | + | - | CI(+-)/100 |')
    print('|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|')
    for x in rows:
        print(f"| {x['variant']} | {x['stratum']} | {x['n']} | {x['origins']} | {x['groups']} | {x['top1']} | {x['strict']} "
              f"| {x['top6']} | {x['commit'] if x['commit'] is not None else '-'} | {x['left'] if x['left'] is not None else '-'} "
              f"| {x['rec']}/{x['rec_n']} | {x['en_plus']} | {x['plus']} | {x['minus']} | {x['ci'][0]}..{x['ci'][1]} |")
    if args.json:
        with args.json.open('w', encoding='utf-8') as f:
            for x in rows:
                f.write(json.dumps(x, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
