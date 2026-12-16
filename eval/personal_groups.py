"""Compare replay files with a frozen control, per group and per term.

A sentence is not an independent sample: one name in eight sentences is one term. Term rows
therefore count terms that got better or worse, next to the sentence counts.
"""
import argparse
import collections
import json
import re
from pathlib import Path

from personal_common import loose


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def first(row):
    return (row['page'] or [''])[0]


def right(row, strict=False):
    return first(row) == row['want'] if strict else loose(first(row)) == loose(row['want'])


def english(row):
    return bool(re.search('[A-Za-z]', first(row)))


def table(control, runs):
    print('| group | run | sentences | terms | loose | strict | six | terms better/worse (strict) | newly English | right before, wrong now |')
    print('|---|---|---:|---:|---:|---:|---:|---|---:|---:|')
    for group in dict.fromkeys(r['set'] for r in control):
        for name, rows in [('control', control), *runs]:
            pairs = [(a, b) for a, b in zip(control, rows) if a['set'] == group]
            if any(a['keys'] != b['keys'] for a, b in pairs):
                raise SystemExit(f'{name}: probes differ from the control')
            by_term = collections.Counter()
            for a, b in pairs:
                by_term[b.get('term')] += right(b, True) - right(a, True)
            terms = len(by_term) if None not in by_term else 0
            moved = f'{sum(v > 0 for v in by_term.values())}/{sum(v < 0 for v in by_term.values())}' if terms else '-'
            n = len(pairs)
            print(f'| {group} | {name} | {n} | {terms or "-"} | {sum(right(b) for _, b in pairs)} | '
                  f'{sum(right(b, True) for _, b in pairs)} | {sum(loose(b["want"]) in map(loose, b["page"]) for _, b in pairs)} | {moved} | '
                  f'{sum(english(b) and not english(a) for a, b in pairs) if group.startswith("zh") or group.endswith("zh") else "-"} | '
                  f'{sum(right(a) and not right(b) for a, b in pairs)} |')


def effort(runs):
    print('\n| run | sentences to write | written with one space | extra choices | not writable | written in exact case | words learned |')
    print('|---|---:|---:|---:|---:|---:|---:|')
    for name, d in runs:
        s = [r for r in d['stream'] if r['do'] == 'write' and r['set'] != 'plain' and re.search('[A-Za-z一-鿿]', r['want'])]
        print(f"| {name} | {len(s)} | {sum(r['commit'] is not None and r['extra'] == 0 for r in s)} | "
              f"{sum(r['extra'] for r in s if r['commit'])} | {sum(r['commit'] is None for r in s)} | "
              f"{sum(r['commit'] == r['want'] for r in s)} | {len(d['learned'])} |")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('control', type=Path)
    p.add_argument('runs', nargs='+', type=Path)
    p.add_argument('--changes', type=int, default=0, help='print up to N Chinese first candidates that changed')
    args = p.parse_args()
    runs = [(f.stem, load(f)) for f in args.runs]
    control = load(args.control)
    table(control['probes'], [(n, d['probes']) for n, d in runs])
    effort([(args.control.stem, control), *runs])
    for name, d in runs if args.changes else ():
        rows = [(a, b) for a, b in zip(control['probes'], d['probes'])
                if 'term' not in a and first(a) != first(b)][:args.changes]
        for a, b in rows:
            print(f"{name}: {a['set']} {a['keys']} {first(a)} -> {first(b)}{'  BROKE' if right(a) and not right(b) else ''}")


if __name__ == '__main__':
    main()
