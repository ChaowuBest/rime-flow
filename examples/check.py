"""Run the public splitter examples against a built mixed-query binary."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cli', type=Path,
                        default=ROOT / ('target/release/mixed-query.exe' if sys.platform == 'win32'
                                        else 'target/release/mixed-query'))
    parser.add_argument('--data', type=Path, default=ROOT / 'private')
    parser.add_argument('--inputs', type=Path, default=ROOT / 'examples/inputs.tsv')
    args = parser.parse_args()
    if not args.cli.is_file():
        raise SystemExit(f'build mixed-query first: {args.cli} is missing')
    rows = []
    for line in args.inputs.read_text(encoding='utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        keys, expected = line.split('\t')
        rows.append((keys, expected))
    proc = subprocess.run(
        [str(args.cli), str(args.data), '--split'],
        input=''.join(keys + '\n' for keys, _ in rows), text=True,
        encoding='utf-8', stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if proc.returncode:
        raise SystemExit(proc.stderr.strip() or f'{args.cli} exited {proc.returncode}')
    outputs = proc.stdout.splitlines()
    if len(outputs) != len(rows):
        raise SystemExit(f'expected {len(rows)} lines, got {len(outputs)}')
    failed = 0
    for (keys, expected), output in zip(rows, outputs):
        got = output.split('\t', 1)[0]
        ok = got == expected
        print(f'{"ok" if ok else "FAIL"}  {keys}  ->  {got}')
        failed += not ok
    if failed:
        raise SystemExit(f'{failed} of {len(rows)} examples failed')
    print(f'{len(rows)} examples passed.')


if __name__ == '__main__':
    main()
