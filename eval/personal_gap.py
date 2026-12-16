"""Why first candidates are loosely but not strictly right, and what personal terms could fix.

Reads a file written by run.py. `--terms-out` writes an oracle list that holds every English
name of the expected outputs in its most common spelling: an upper limit, because it has
seen the answers.
"""
import argparse
import collections
import json
import re
from pathlib import Path

from personal_common import loose
from report import load

RUN = re.compile('[A-Za-z]+')


def classify(want, got):
    """Exactly one label per sentence."""
    if got == want:
        return 'exact'
    if loose(got) == loose(want):
        case = re.sub(r'\s', '', got) != re.sub(r'\s', '', want)
        space = [m.start() for m in re.finditer(r'\s', got)] != [m.start() for m in re.finditer(r'\s', want)]
        return 'case and space' if case and space else 'case' if case else 'space'
    if not RUN.search(got):
        return 'wrong: no English offered first'
    w, g = (''.join(RUN.findall(x)).lower() for x in (want, got))
    if w != g:
        return 'wrong: English letters or boundary'
    return 'wrong: Chinese homophone'


def names(rows):
    """Lowercase key -> counter of spellings in the expected outputs."""
    out = collections.defaultdict(collections.Counter)
    for r in rows:
        for w in RUN.findall(r['expect'][0]):
            out[w.lower()][w] += 1
    return out


def oracle(rows, shortest):
    lines = []
    for key, spellings in sorted(names(rows).items()):
        word, n = spellings.most_common(1)[0]
        if word != key and shortest <= len(key) <= 24:
            lines.append(f'{word}\t{key}\t{min(n, 1000)}\n')
    return ''.join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs', nargs='+', type=Path)
    p.add_argument('--set', default='docs-mixed')
    p.add_argument('--terms-out', type=Path)
    p.add_argument('--shortest', type=int, default=4, help='prepare.py accepts 4 letters or more, terms.tsv 3')
    args = p.parse_args()
    for path in args.runs:
        rows = [r for r in load(path)[1].values() if r['set'] == args.set]
        labels = collections.Counter(classify(r['expect'][0], (r['top'] or [''])[0]) for r in rows)
        seen = sum(loose(r['expect'][0]) in map(loose, r['top'][:6]) for r in rows)
        case = [r for r in rows if classify(r['expect'][0], (r['top'] or [''])[0]) in ('case', 'case and space')]
        words = collections.Counter()
        for r in case:
            pairs = list(zip(RUN.findall(r['expect'][0]), RUN.findall(r['top'][0])))
            words.update({w for w, g in pairs if w != g and w.lower() == g.lower()})
        print(json.dumps({'file': path.name, 'sentences': len(rows), 'labels': labels,
                          'in first six': seen, 'names behind case errors': len(words),
                          'most common': words.most_common(12)}, ensure_ascii=False, indent=1))
    if args.terms_out:
        rows = [r for r in load(args.runs[0])[1].values() if r['set'] == args.set]
        mixed = {k: dict(v) for k, v in names(rows).items() if len(v) > 1}
        print('names spelled in more than one way:', json.dumps(mixed))
        args.terms_out.write_text(oracle(rows, args.shortest), encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
