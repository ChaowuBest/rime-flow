"""Recovery given the clean sentence works: for each typo case whose clean twin (same origin)
gets the first candidate right in the same run, does the typo case too?

This separates the cost of the slip from the host's own homophone and language-model
mistakes, which the clean twin already shows. Twins come from clean-zh for typo-zh-* and
clean-mixed for typo-mix-*; long sets pair long-56-64 with long-56-64-typo and so on.
"""
import argparse
import json
from collections import defaultdict


def norm(s):
    return ''.join(s.split()).lower()


def hit(r):
    return bool(r['top']) and norm(r['top'][0]) in {norm(e) for e in r['expect']}


def twin_set(name):
    if name.startswith('typo-zh-'):
        return 'clean-zh', 'typo-zh ' + name[8:]
    if name.startswith('typo-mix-'):
        return 'clean-mixed', 'typo-mix ' + name[9:]
    if name.endswith('-typo'):
        return name[:-5], name
    return None, None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs', nargs='+')
    args = p.parse_args()
    print('| variant | stratum | clean twin right | typo right too | rate |')
    print('|---|---|---|---|---|')
    for path in args.runs:
        with open(path, encoding='utf-8') as f:
            lines = [json.loads(line) for line in f if line.strip()]
        meta, rows = lines[0]['meta'], lines[1:]
        clean = {(r['set'], r['origin']): r for r in rows}
        count = defaultdict(lambda: [0, 0])
        for r in rows:
            base, label = twin_set(r['set'])
            if base is None:
                continue
            t = clean.get((base, r['origin']))
            if t is None or not hit(t):
                continue
            for key in (label, label.split()[0] + ' all'):
                count[key][0] += 1
                count[key][1] += hit(r)
        for key in sorted(count):
            a, b = count[key]
            print(f'| {meta["variant"]} | {key} | {a} | {b} | {b / a:.2f} |')


if __name__ == '__main__':
    main()
