"""Sort the misses of one typo_run.py result by where the first candidate went wrong.

This bounds what Chinese reranking could still win once segmentation is fixed:
- in-top6: the expected text is among the first six candidates, so reordering alone fixes it.
- han-only: same ASCII words in the same order and the same number of Han characters, so
  only the choice of characters differs (homophones or the host's language model).
- ascii: the English words differ (an English word kept, dropped or misread).
- length: same English words but a different number of Han characters (a chunk read
  as other syllables, or letters left out).
- residue: Space left letters in the input box.
- empty: no candidate at all.
A miss is put in the first class that fits, in the order above.
"""

import argparse
import json
import re
from collections import Counter, defaultdict

ASCII = re.compile(r'[A-Za-z][A-Za-z0-9+#.\-]*')
HAN = re.compile(r'[㐀-鿿]')


def norm(s):
    return ''.join(s.split()).lower()


def kind(r):
    if not r['top']:
        return 'empty'
    want = {norm(e) for e in r['expect']}
    if norm(r['top'][0]) in want:
        return 'hit'
    if any(norm(t) in want for t in r['top'][:6]):
        return 'in-top6'
    if r.get('left'):
        return 'residue'
    got, exp = r['top'][0], r['expect'][0]
    if [w.lower() for w in ASCII.findall(got)] != [w.lower() for w in ASCII.findall(exp)]:
        return 'ascii'
    if len(HAN.findall(got)) == len(HAN.findall(exp)):
        return 'han-only'
    return 'length'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs', nargs='+')
    p.add_argument('--examples', type=int, default=0)
    args = p.parse_args()
    classes = ['hit', 'in-top6', 'han-only', 'ascii', 'length', 'residue', 'empty']
    print('| variant | stratum | n | ' + ' | '.join(classes) + ' |')
    print('|---|---|---|' + '---|' * len(classes))
    for path in args.runs:
        with open(path, encoding='utf-8') as f:
            lines = [json.loads(line) for line in f if line.strip()]
        meta, rows = lines[0]['meta'], lines[1:]
        by = defaultdict(Counter)
        examples = defaultdict(list)
        for r in rows:
            typo = r['set'].startswith('typo-') or r['set'].endswith('-typo')
            stratum = ('typo ' if typo else 'clean ') + ('mixed' if r['kind'] != 'zh' else 'zh')
            k = kind(r)
            by[stratum][k] += 1
            if k != 'hit' and len(examples[k]) < args.examples:
                examples[k].append((r['keys'], r['expect'][0], r['top'][:1]))
        for stratum in sorted(by):
            c = by[stratum]
            cells = ' | '.join(str(c[k]) for k in classes)
            print(f'| {meta["variant"]} | {stratum} | {sum(c.values())} | {cells} |')
        for k, items in examples.items():
            for keys, want, got in items:
                print(f'[{meta["variant"]}] {k} {keys} | want {want} | got {got}')


if __name__ == '__main__':
    main()
