"""Load time and memory of the route B segmenter in two builds, with the same word lists.

Each run starts `mixed-query DIR --split` in a fresh process, sends one input and takes the time to
its answer (load plus one split) and the peak working set. Runs alternate between builds under
the shared benchmark mutex. Lists: none, a valid 2000-row list, and the same list with a bad row
appended (which the baseline refuses as a whole).
"""
import argparse
import itertools
import shutil
import statistics
import string
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

from perf_lock import bench_lock
from workspace import PROJECT

GOOD = 'herdr\therdr\t2\nQivora\tqivora\t2\n'


def filler(n):
    words = (''.join(p) for p in itertools.product('vxz', string.ascii_lowercase, string.ascii_lowercase, 'vxz'))
    return ''.join(f'{w}\t{w}\t1\n' for w in itertools.islice(words, n))


LISTS = {'none': None, '2000 rows': GOOD + filler(1998), '2000 rows + bad': GOOD + filler(1998) + 'bad\n'}


def once(exe, data):
    start = time.perf_counter()
    p = psutil.Popen([str(exe), str(data), '--split'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, text=True, encoding='utf-8')
    p.stdin.write('wozaiyongherdr\n')
    p.stdin.flush()
    line = p.stdout.readline().strip()
    took = time.perf_counter() - start
    peak = p.memory_info().peak_wset / 2**20 if line else 0
    p.stdin.close()
    err = p.stderr.read().strip()
    p.wait()
    return took, peak, line or f'exit {p.returncode}: {err}'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base', type=Path, default=PROJECT / '.work/runs/r3-base')
    p.add_argument('--rounds', type=int, default=10)
    args = p.parse_args()
    builds = {'base': args.base / 'target/release/mixed-query.exe', 'cand': PROJECT / 'target/release/mixed-query.exe'}
    with tempfile.TemporaryDirectory(dir=PROJECT / '.work/runs') as tmp:
        dirs = {}
        for name, text in LISTS.items():
            d = Path(tmp) / name.replace(' ', '_').replace('+', 'p')
            d.mkdir()
            for f in ('english.tsv', 'pinyin.tsv'):
                shutil.copyfile(PROJECT / 'private' / f, d / f)
            if text is not None:
                (d / 'terms.tsv').write_text(text, encoding='utf-8', newline='\n')
            dirs[name] = d
        results = {}
        for r in range(args.rounds):
            order = list(itertools.product(LISTS, builds))
            order = order[r % len(order):] + order[:r % len(order)]
            with bench_lock():
                for lst, build in order:
                    results.setdefault((lst, build), []).append(once(builds[build], dirs[lst]))
    print('| list | build | median ms | min ms | peak MiB | output |')
    print('| --- | --- | --- | --- | --- | --- |')
    for (lst, build), runs in results.items():
        times = [t * 1000 for t, _, _ in runs]
        print(f'| {lst} | {build} | {statistics.median(times):.0f} | {min(times):.0f} | '
              f'{statistics.median(m for _, m, _ in runs):.1f} | {runs[0][2]} |')


if __name__ == '__main__':
    main()
