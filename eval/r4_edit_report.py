"""Tables for r4_edit_bench.py results: totals, groups and case-by-case pairs. Markdown on stdout.

Usage: r4_edit_report.py PREFIX ARM,ARM[,ARM...] [--pairs OUT.jsonl] [--hide SOURCE]

Every case stays in the denominator. Extra keys of failed cases are what was pressed until the
player gave up. KSPC = all keys pressed (letters, editing, the final space) per character of the
target, spaces included. `shortest` knows the answer of every arm and takes the cheapest that
works, so it is a bound and not a way of typing. --hide leaves sentences of one source out of
the pairs file (text it may not redistribute); digests keep the rows checkable.
"""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path


def q(values, p):
    s = sorted(values)
    return s[max(0, int(round(p * len(s))) - 1)] if s else '-'


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('prefix')
    p.add_argument('arms')
    p.add_argument('--pairs', type=Path)
    p.add_argument('--cases', type=Path, help='the case file, for the source of each row')
    p.add_argument('--hide', default='')
    a = p.parse_args()
    arms = a.arms.split(',')
    got = {}
    for arm in arms:
        rows = [json.loads(x) for x in Path(f'{a.prefix}-{arm}.jsonl').read_text(encoding='utf-8').splitlines()]
        got[arm] = {r['id']: r for r in rows}
        assert len(got[arm]) == len(rows) and list(got[arm]) == list(got[arms[0]]), arm
    ids = list(got[arms[0]])
    first = got[arms[0]]
    print(f"{len(ids)} cases, {len({first[i].get('origin') or first[i]['typed'] for i in ids})} origins, "
          f"{sum(first[i]['needs'] for i in ids)} need a change\n")
    print('| arm | right commits | wrong commits | no commit | extra keys | extra of successes P50 / P95 | extra of failures | '
          'physical extra | KSPC | pages | Control+r | Escape |\n|---|---|---|---|---|---|---|---|---|---|---|---|')
    for arm in arms:
        r = [got[arm][i] for i in ids]
        good = [x['extra'] for x in r if x['ok'] and x['needs']]
        print(f"| {arm} | {sum(x['ok'] for x in r)} | {sum(not x['ok'] and x['final'] is not None for x in r)} | "
              f"{sum(x['final'] is None for x in r)} | {sum(x['extra'] for x in r)} | {q(good, .5)} / {q(good, .95)} | "
              f"{sum(x['extra'] for x in r if not x['ok'])} | {sum(x['physical'] for x in r)} | "
              f"{sum(x['letters'] + len(x['keys']) for x in r) / sum(x['chars'] for x in r):.3f} | {sum(x['pages'] for x in r)} | "
              f"{sum(x['modes'] for x in r)} | {sum(x['escapes'] for x in r)} |")
    works = [min((got[m][i]['extra'] for m in arms if got[m][i]['ok']), default=None) for i in ids]
    print(f"| shortest | {sum(w is not None for w in works)} | | | {sum(w for w in works if w is not None)} (successes only) | | | | | | | |\n")
    groups = defaultdict(list)
    for i in ids:
        groups[' / '.join(dict.fromkeys(str(x) for x in (first[i]['set'], (first[i]['tags'] or [''])[-1])))].append(i)
    print('| group | n | ' + ' | '.join(f'{m}: right, extra' for m in arms) + ' |\n|---|---|' + '---|' * len(arms))
    for g, part in groups.items():
        print(f'| {g} | {len(part)} | ' + ' | '.join(
            f"{sum(got[m][i]['ok'] for i in part)}, {sum(got[m][i]['extra'] for i in part)}" for m in arms) + ' |')
    print('\n| pair | newly right | newly wrong | both right and needed | extra keys there | fewer / same / more keys |\n|---|---|---|---|---|---|')
    last = arms[-1]
    for m in arms[:-1]:
        x, y = got[last], got[m]
        both = [i for i in ids if x[i]['ok'] and y[i]['ok'] and x[i]['needs']]
        d = [x[i]['extra'] - y[i]['extra'] for i in both]
        print(f"| {last} vs {m} | {sum(x[i]['ok'] and not y[i]['ok'] for i in ids)} | {sum(y[i]['ok'] and not x[i]['ok'] for i in ids)} | "
              f"{len(both)} | {sum(x[i]['extra'] for i in both)} vs {sum(y[i]['extra'] for i in both)} | "
              f"{sum(v < 0 for v in d)} / {sum(v == 0 for v in d)} / {sum(v > 0 for v in d)} |")
    if a.pairs:
        source = {}
        if a.cases:
            source = {r['id']: r.get('source', '') for r in map(json.loads, a.cases.read_text(encoding='utf-8').splitlines())}
        with a.pairs.open('w', encoding='utf-8', newline='\n') as f:
            for i in ids:
                r, src = first[i], source.get(i, '')
                row = {'id': i, 'group': [r['set'], *(r['tags'] or [])], 'source': src,
                       'target_sha256': hashlib.sha256(r['target'].encode()).hexdigest()[:16]}
                if not (a.hide and src.startswith(a.hide)):
                    row.update(typed=r['typed'], target=r['target'], initial=r['initial'])
                for m in arms:
                    x = got[m][i]
                    row[m] = {'ok': x['ok'], 'extra': x['extra'], 'physical': x['physical'], 'keys': ' '.join(x['keys'])}
                f.write(json.dumps(row, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
