"""Where a choice survives: the same session, another session, another process, with and without remember."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

from personal_common import STOCK, User, counts, engine


def child(args):
    with engine(args.env, args.policy, remember=args.remember, learned=args.learned or None) as (rime, root):
        first = User(rime)
        out = {'start': first.look('gpuyouwenti')[0]}
        if args.teach:
            first.press('gpubugouyong', '2')
            out['same session'] = first.look('gpuyouwenti')[0]
            out['other session'] = User(rime).look('gpuyouwenti')[0]
        out['file'] = ''.join(f'{w}\t{n}\n' for w, n in counts(root).items())
    print(json.dumps(out, ensure_ascii=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--policy', default='stock')
    for flag in ('--child', '--teach', '--remember'):
        p.add_argument(flag, action='store_true')
    p.add_argument('--learned', default='')
    args = p.parse_args()
    if args.child:
        return child(args)

    def run(*more):
        done = subprocess.run([sys.executable, '-X', 'utf8', '-B', __file__, '--child', '--env', str(args.env), '--policy', args.policy, *more],
                              capture_output=True, text=True, encoding='utf-8', check=True)
        return json.loads(done.stdout.splitlines()[-1])

    for remember in ([], ['--remember']):
        a = run('--teach', *remember)
        # The next process gets exactly what the first one left on disk.
        b = run(*remember, '--learned', a['file'])
        print('remember on ' if remember else 'remember off', a, '| next process:', b['start'])


if __name__ == '__main__':
    main()
