"""Time the public splitter examples in one warm mixed-query process.

This measures `mixed-query --split` on the command line: it includes pipe and Python I/O,
and excludes Rime conversion, candidate rendering and window drawing. Use the full
`eval/perf_bench.py` for the engine benchmark described in docs/verification.md.
"""
import argparse
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def percentile(values, p):
    ordered = sorted(values)
    return ordered[min(int(p * len(ordered)), len(ordered) - 1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path,
                        default=ROOT / ('target/release/mixed-query.exe' if sys.platform == 'win32'
                                        else 'target/release/mixed-query'))
    parser.add_argument('--data', type=Path, default=ROOT / 'private')
    parser.add_argument('--inputs', type=Path, default=ROOT / 'examples/inputs.tsv')
    parser.add_argument('--repeats', type=int, default=100)
    args = parser.parse_args()
    if not args.cli.is_file():
        raise SystemExit(f'build mixed-query first: {args.cli} is missing')
    keys = [line.split('\t', 1)[0] for line in
            args.inputs.read_text(encoding='utf-8').splitlines()
            if line and not line.startswith('#')]
    if not keys:
        raise SystemExit('no inputs')
    proc = subprocess.Popen([str(args.cli), str(args.data), '--split'],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            text=True, encoding='utf-8', bufsize=1)
    assert proc.stdin is not None and proc.stdout is not None
    try:
        for _ in range(10):
            proc.stdin.write(keys[0] + '\n')
            proc.stdin.flush()
            proc.stdout.readline()
        times = []
        for _ in range(args.repeats):
            for key in keys:
                start = time.perf_counter_ns()
                proc.stdin.write(key + '\n')
                proc.stdin.flush()
                if not proc.stdout.readline():
                    raise SystemExit('mixed-query stopped early')
                times.append((time.perf_counter_ns() - start) / 1e6)
    finally:
        proc.stdin.close()
        proc.wait()
    print(f'{len(times)} queries, {len(keys)} distinct inputs, {args.repeats} repeats')
    print(f'mean {statistics.mean(times):.3f} ms, P50 {percentile(times, .5):.3f} ms, '
          f'P95 {percentile(times, .95):.3f} ms')
    print('scope: mixed-query --split, including pipe and Python I/O; no Rime conversion or drawing')


if __name__ == '__main__':
    main()
