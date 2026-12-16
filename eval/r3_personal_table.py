"""What one learned or refused word does to every sentence, measured in the real engine.

names: each name in each frame, with and without importing it, for the states refused (-1),
       neutral (0) and chosen (+1).
zh:    each Chinese clause, then once more for every English word its mixed readings contain,
       with that word chosen or refused.
The word under test is the only learned one. Output is JSON lines for r3_personal_report.py.
"""
import argparse
import tempfile
import json
import subprocess
import sys
from pathlib import Path

from perf_lock import bench_lock
from r3_personal_common import PROJECT, lab
from r3_personal_data import chinese, rows, terms

TATOEBA = PROJECT / '.work/data/tatoeba-cmn.tsv'


def child(args):
    part, of = map(int, args.child.split('/'))
    text = terms(args.half) if args.imported else ''
    data = (rows(args.half) if args.what == 'names' else chinese(args.half, args.tatoeba, args.n))[part::of]
    with lab(args.policy, terms=text, pack=text) as (user, _), args.out.open('w', encoding='utf-8', newline='\n') as f:
        for row in data:
            user.teach()
            page = user.quick(row['keys'])
            row.update(imported=args.imported, page=page, splits=user.splits())
            words = {w.lower() for _, ws in row['splits'] for w in ws}
            if args.what == 'names':
                words = [row['name'].lower()] if row['name'].isascii() else []
            row['states'] = {}
            for word in sorted(words):
                for n in (-1, 1):
                    user.teach(**{word: n})
                    row['states'][f'{word}={n}'] = user.quick(row['keys'])
            f.write(json.dumps(row, ensure_ascii=False) + '\n')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--half', choices=('dev', 'test'), default='dev')
    p.add_argument('--what', choices=('names', 'zh'), required=True)
    p.add_argument('--imported', action='store_true')
    p.add_argument('--policy', default='common')
    p.add_argument('--tatoeba', type=Path, default=TATOEBA)
    p.add_argument('--n', type=int, default=1000)
    p.add_argument('--jobs', type=int, default=6)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--child')
    args = p.parse_args()
    if args.child:
        return child(args)
    if args.jobs < 1:
        p.error('--jobs must be positive')
    with tempfile.TemporaryDirectory() as tmp, bench_lock():
        parts = [Path(tmp) / f'part{i}' for i in range(args.jobs)]
        runs = []
        for i, part in enumerate(parts):
            cmd = [sys.executable, '-X', 'utf8', '-B', __file__, '--half', args.half, '--what', args.what, '--policy', args.policy,
                   '--tatoeba', str(args.tatoeba), '--n', str(args.n), '--out', str(part), '--child', f'{i}/{args.jobs}']
            runs.append(subprocess.Popen(cmd + (['--imported'] if args.imported else [])))
        if any([r.wait() for r in runs]):
            raise SystemExit('a worker failed')
        args.out.write_text(''.join(q.read_text(encoding='utf-8') for q in parts), encoding='utf-8', newline='\n')
    print(f'{args.out}: {len(args.out.read_text(encoding="utf-8").splitlines())} rows')


if __name__ == '__main__':
    main()
