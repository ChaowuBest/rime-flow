"""Break typo_run.py results down by stratum: real-word vs non-word typos and input length.

The first file is the reference for rescued (+) and broken (-). Typo cases carry `nonword`
from typo_build.py: true when the slipped string can no longer be read as a run of whole
pinyin syllables near the slip, false when the slip happens to spell other valid pinyin
(a real-word error, which this prototype does not try to fix unless zh_real is finite).
Length bins follow the segmenter's limit of 64 letters.
"""

import argparse
import json
from collections import defaultdict


def load(path):
    with open(path, encoding='utf-8') as f:
        lines = [json.loads(line) for line in f if line.strip()]
    return lines[0]['meta'], {r['id']: r for r in lines[1:]}


def norm(s):
    return ''.join(s.split()).lower()


def hit(r):
    return bool(r['top']) and norm(r['top'][0]) in {norm(e) for e in r['expect']}


def length_bin(n):
    for hi in (20, 40, 63, 64):
        if n <= hi:
            return f'<={hi}'
    return '65+'


def strata(r):
    out = []
    kind = 'typo' if r['set'].startswith('typo-') or r['set'].endswith('-typo') else 'clean'
    out.append(f'{kind} len {length_bin(len(r["keys"]))}')
    if 'nonword' in r:
        out.append(f'typo {"non-word" if r["nonword"] else "real-word"}')
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs', nargs='+')
    args = p.parse_args()
    ref_meta, ref = load(args.runs[0])
    print('| stratum | variant | n | top1 | + | - |')
    print('|---|---|---|---|---|---|')
    rows = defaultdict(list)
    for path in args.runs:
        meta, res = load(path)
        count = defaultdict(lambda: [0, 0, 0, 0])
        for cid, r in res.items():
            base = ref.get(cid)
            for s in strata(r):
                c = count[s]
                c[0] += 1
                c[1] += hit(r)
                if base is not None:
                    c[2] += hit(r) and not hit(base)
                    c[3] += hit(base) and not hit(r)
        for s, c in count.items():
            rows[s].append((meta['variant'], c))
    for s in sorted(rows):
        for variant, c in rows[s]:
            print(f'| {s} | {variant} | {c[0]} | {c[1]} | {c[2]} | {c[3]} |')


if __name__ == '__main__':
    main()
