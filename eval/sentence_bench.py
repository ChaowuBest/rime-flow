"""Whole-sentence accuracy and time per key of a deployed Rime directory (see docs/sentence-model.md).

--cases is a JSON list of {"want": text, "clean": keys, "near": keys with one mistyped, "set": name}.
"near" is optional. Every worker types into its own temporary copy without the user dictionary, and
nothing is committed. Times are only comparable with --jobs 1 on an idle machine.
"""
import argparse
import json
import multiprocessing
import os
import shutil
import tempfile
import time
from pathlib import Path

from typo_rime import RimeLinux


def work(args):
    lib, env, cases, queue = args
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / 'rime'
        shutil.copytree(env, root, symlinks=True, ignore=shutil.ignore_patterns('*.userdb', '.logs', 'sync'))
        rime = RimeLinux(lib, str(root), log_level=3)
        session, rows, times = rime.session(), [], []
        for case in cases:
            for kind in ('clean', 'near'):
                if not case.get(kind):
                    continue
                for ch in case[kind]:
                    start = time.perf_counter()
                    rime.key(session, ord(ch))
                    rime.candidates(session, 1)
                    times.append((time.perf_counter() - start) * 1e3)
                texts = [c.replace(' ', '') for c in rime.candidates(session, 3)]
                rows.append((case.get('set', ''), kind, texts[:1] == [case['want']], case['want'] in texts))
                rime.clear(session)
        queue.put((rows, times))
        queue.close()
        queue.join_thread()
    # librime with Lua does not always survive interpreter shutdown.
    os._exit(0)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--lib', default='/usr/lib/librime.so')
    p.add_argument('--env', type=Path, required=True, help='deployed Rime directory; only read')
    p.add_argument('--cases', type=Path, required=True)
    p.add_argument('--jobs', type=int, default=1)
    args = p.parse_args()
    cases = json.loads(args.cases.read_text(encoding='utf-8'))
    context = multiprocessing.get_context('spawn')
    queue = context.Queue()
    workers = [context.Process(target=work, args=((args.lib, args.env, cases[i::args.jobs], queue),))
               for i in range(args.jobs)]
    for w in workers:
        w.start()
    rows, times = [], []
    for _ in workers:
        r, t = queue.get(timeout=1800)
        rows += r
        times += t
    for w in workers:
        w.join()
    for key in sorted({r[:2] for r in rows}):
        part = [r for r in rows if r[:2] == key]
        print(f'{key[0]}/{key[1]}: {len(part)} sentences, first {100 * sum(r[2] for r in part) / len(part):.1f}%, '
              f'top 3 {100 * sum(r[3] for r in part) / len(part):.1f}%')
    times.sort()
    n = len(times)
    print(f'{n} keys, mean {sum(times) / n:.1f} ms, p50 {times[n // 2]:.1f}, p95 {times[n * 95 // 100]:.1f}, '
          f'p99 {times[n * 99 // 100]:.1f}')


if __name__ == '__main__':
    main()
