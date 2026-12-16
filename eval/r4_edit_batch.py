"""Run several r4_edit_bench.py arms side by side under one hold of the shared mutex.

Usage: r4_edit_batch.py [--jobs 8] SPEC...   SPEC = CASES|PREFIX|ARM,ARM...[|FLAGS]
Writes PREFIX-ARM.jsonl. Key counts do not depend on load; per-key times from a parallel run do
and are only good for spotting outliers (see r4_edit_latency.py for timings).
"""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from perf_lock import bench_lock

HERE = Path(__file__).resolve().parent


def one(job):
    cases, out, arm, flags = job
    done = subprocess.run([sys.executable, '-B', str(HERE / 'r4_edit_bench.py'), arm, cases, out, *flags],
                          env={**os.environ, 'R4_LOCK_HELD': '1'}, capture_output=True, text=True, encoding='utf-8')
    return f'{"ok  " if done.returncode == 0 else "FAIL"} {out}', done.stderr[-1500:] if done.returncode else ''


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--jobs', type=int, default=8)
    p.add_argument('spec', nargs='+')
    a = p.parse_args()
    jobs = []
    for spec in a.spec:
        cases, prefix, arms, *flags = spec.split('|')
        jobs += [(cases, f'{prefix}-{arm}.jsonl', arm, flags[0].split() if flags else []) for arm in arms.split(',')]
    bad = 0
    with bench_lock(), ThreadPoolExecutor(a.jobs) as pool:
        for line, err in pool.map(one, jobs):
            print(line, err, flush=True)
            bad += bool(err)
    sys.exit(bool(bad))


if __name__ == '__main__':
    main()
