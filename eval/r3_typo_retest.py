"""R3-B retest check: compare runs of eval/r3_typo_windows_cases.jsonl with the expected file.

  python -B eval/r3_typo_retest.py EXPECTED.jsonl RUN.jsonl [RUN.jsonl ...]

EXPECTED holds one line per case: {"id", "keys", "expect", "first": {variant: first candidate}}.
Each RUN is a run.py or r3_typo_run.py output (`--cases eval/r3_typo_windows_cases.jsonl --split retest`);
its variant name or segment.params digest picks the column. Prints every case whose first candidate differs (spaces and
ASCII case ignored) and a count per variant; exit status 1 when anything differs.

A RUN may also be a hand-typed record from Weasel: `<variant>.tsv` with one `id<TAB>first
candidate` line per typed case (the file name picks the column).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from typo_report import loose  # noqa: E402
from workspace import PROJECT, digest  # noqa: E402


def variant(meta):
    if meta['variant'] != 'b1':
        return meta['variant']
    key = meta['files'].get('mixed-input/segment.params')
    if key is None:
        return 'def'
    for name in ('old', 'cand', 'cand-globalbound'):
        path = 'typo_main.params' if name == 'old' else f'r3_typo_params/{name}.params'
        if digest(PROJECT / 'eval' / path) == key:
            return name
    raise SystemExit(f'unknown parameter digest: {key}')


def main():
    exp = [json.loads(x) for x in Path(sys.argv[1]).read_text(encoding='utf-8').splitlines()]
    if len(sys.argv) < 3 or not exp or len({e['id'] for e in exp}) != len(exp):
        raise SystemExit('need unique expected cases and at least one run')
    exp = {e['id']: e for e in exp}
    bad = 0
    for path in sys.argv[2:]:
        lines = Path(path).read_text(encoding='utf-8-sig').splitlines()
        if not lines:
            raise SystemExit(f'{path}: empty run')
        if path.endswith('.tsv'):
            name = Path(path).stem
            rows = []
            for x in lines:
                if x.strip():
                    i, sep, first = x.partition('\t')
                    if not sep or i.strip() not in exp:
                        raise SystemExit(f'{path}: invalid TSV record')
                    rows.append({'id': i.strip(), 'keys': exp[i.strip()]['keys'], 'top': [first.strip()]})
        else:
            name = variant(json.loads(lines[0])['meta'])
            rows = [json.loads(x) for x in lines[1:]]
        ids = {r['id'] for r in rows}
        if not ids or len(ids) != len(rows) or not ids <= exp.keys():
            raise SystemExit(f'{path}: empty, duplicate or unknown case IDs')
        if ids != exp.keys():
            if not path.endswith('.tsv'):
                raise SystemExit(f'{path}: incomplete run ({len(ids)}/{len(exp)})')
            print(f'{name}: manual subset ({len(ids)}/{len(exp)})')
        diff = same = 0
        for r in rows:
            want = exp[r['id']]['first'].get(name)
            if want is None or r['keys'] != exp[r['id']]['keys']:
                raise SystemExit(f"{path}: unknown variant or wrong keys for {r['id']}")
            got = (r['top'] or [''])[0]
            if loose(got) == loose(want):
                same += 1
            else:
                diff += 1
                print(f"{name}\t{r['id']}\t{r['keys']}\texpected {want}\tgot {got}")
        print(f'{name}: {same} same, {diff} different')
        bad += diff
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
