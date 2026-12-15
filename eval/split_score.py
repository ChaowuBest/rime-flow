"""Score the segmenter alone, without Rime, against the expected Chinese/English spans.

A mixed case is "right" when the first-candidate split has the expected English letters
in the expected places (consecutive English words are merged, so "time out" equals
"timeout"); "offered" counts a correct split that is only a fallback candidate.
For zh cases, "intrude" counts splits that would take the first candidate and "offered"
counts any fallback mixed candidate. Use --params to try parameter overrides.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_sets import HAN, TOKEN, keys_for  # noqa: E402


def merged(tags):
    out = []
    for kind, text in tags:
        if out and out[-1][0] == kind:
            out[-1] = (kind, out[-1][1] + text)
        else:
            out.append((kind, text))
    return out


def expected_tags(case):
    if case['keys'] != keys_for(case['expect'][0]):
        # Deliberate misspellings: only the English words can be compared.
        return [(k, t) for k, t in expected_tags({**case, 'keys': keys_for(case['expect'][0])}) if k == 'E']
    return merged([('Z', keys_for(t)) if HAN.match(t) else ('E', t.lower()) for t in TOKEN.findall(case['expect'][0])])


def got_tags(parts, english_only):
    tags = merged([('Z', p[1:-1]) if p.startswith('[') else ('E', p.lower()) for p in parts.split(' ')])
    return [t for t in tags if t[0] == 'E'] if english_only else tags


def run(exe, data, params, cases):
    out = subprocess.run([exe, data, '--split', params], input='\n'.join(c['keys'] for c in cases) + '\n',
                         capture_output=True, text=True, encoding='utf-8', check=True).stdout.splitlines()
    assert len(out) == len(cases)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cases', type=Path, default=Path('.work/data/public-cases.jsonl'))
    p.add_argument('--split', default='dev')
    p.add_argument('--exe', default=str(Path('target/release/mixed-query.exe').resolve()))
    p.add_argument('--data', default='private')
    p.add_argument('--params', nargs='*', default=[''])
    p.add_argument('--show', default='', help='set name whose failures to print')
    args = p.parse_args()
    cases = [json.loads(line) for line in args.cases.read_text(encoding='utf-8').splitlines()]
    cases = [c for c in cases if c['split'] == args.split]
    sets = sorted({c['set'] for c in cases})
    for params in args.params:
        lines = run(args.exe, args.data, params, cases)
        stats = {s: [0, 0, 0] for s in sets}
        for c, line in zip(cases, lines):
            st = stats[c['set']]
            st[0] += 1
            if not line:
                continue
            parts, primary, _ = line.split('\t')
            if c['kind'] == 'zh':
                st[1] += primary == '1'
                st[2] += 1
                if args.show == c['set'] and primary == '1':
                    print('  intrude', c['keys'], '->', parts)
                continue
            want = expected_tags(c)
            ok = got_tags(parts, want and all(k == 'E' for k, _ in want)) == want
            st[1] += ok and primary == '1'
            st[2] += ok
            if args.show == c['set'] and not (ok and primary == '1'):
                print('  miss', c['keys'], '->', parts, primary, '| want', c['expect'][0])
        cells = []
        for s in sets:
            n, a, b = stats[s]
            label = 'intrude/offered' if s.endswith('zh') else 'right/offered'
            cells.append(f'{s} {label} {a / n:.1%}/{b / n:.1%}')
        print(params or 'default', '|', ' | '.join(cells))


if __name__ == '__main__':
    main()
