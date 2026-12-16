"""Per-key cost of the recent-choice layer, and the size of what it keeps.

Each variant types the same inputs key by key in its own box and times processing the key plus
reading the context, as a candidate window would. The layer's file is filled beforehand with
choices for 256 inputs (its limit), so the lookups run against a full table; the timed inputs
also include contested short codes that it reorders. Variants run in A B B A order; keys from
the 21st on are pooled (as in docs/schema-comparison.md). No window drawing is included.
"""
import argparse
import json
import random
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from r4_learn_common import PROJECT, boot, box  # noqa: E402
from r4_learn_variants import VARIANTS  # noqa: E402

SHORT = ['ta', 'de', 'zai', 'ba', 'na', 'l']


def fill_file(root, n=256):
    rng = random.Random(7)
    syll = ['ta', 'de', 'zai', 'ba', 'na', 'l', 'shi', 'ji', 'yi', 'li', 'ni', 'wo', 'ni', 'ma', 'ke', 'ye']
    rows, codes = ['# mixed_recent v1'], set()
    while len(codes) < n:
        codes.add(''.join(rng.choice(syll) for _ in range(rng.randint(1, 3))))
    t = 1797000000
    for k, code in enumerate(sorted(codes)):
        for j in range(5):
            text = '她' if code == 'ta' else '吧' if code == 'ba' else '测试'[: 1 + j % 2]
            rows.append('\t'.join([f'{t}-{k}-{j}', str(t), code, text, '+', '.']))
    (root / 'mixed-input').mkdir(exist_ok=True)
    (root / 'mixed-input/recent.tsv').write_text('\n'.join(rows) + '\n', encoding='utf-8', newline='\n')
    return (root / 'mixed-input/recent.tsv').stat().st_size


def inputs(limit):
    rows = [json.loads(x) for x in (PROJECT / '.work/data/usage.jsonl').read_text(encoding='utf-8').splitlines()]
    pool = sorted({r['keys'] for r in rows if 24 <= len(r['keys']) <= 48})
    random.Random(42).shuffle(pool)
    return pool[:limit]


def timed(variant, keys):
    with box(**VARIANTS[variant]) as root:
        size = fill_file(root) if VARIANTS[variant].get('recent') is not None else 0
        boot(root, [], deploy=True)
        rows = boot(root, [{'op': 'time', 'keys': k} for k in keys])
    return [ms for r in rows for ms in r['ms'][20:]], [ms for r in rows if len(r['ms']) <= 2 for ms in r['ms']], size


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--variants', default='host,count3c-file')
    p.add_argument('--sentences', type=int, default=24)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    keys = inputs(a.sentences) + SHORT * 20
    a_, b_ = a.variants.split(',')
    got = {a_: ([], [], 0), b_: ([], [], 0)}
    for v in (a_, b_, b_, a_):
        long_, short, size = timed(v, keys)
        got[v] = (got[v][0] + long_, got[v][1] + short, size)
    out = {}
    for v, (long_, short, size) in got.items():
        q = lambda xs, f: sorted(xs)[int(f * (len(xs) - 1))]
        out[v] = {'n_long': len(long_), 'p50_long': statistics.median(long_), 'p95_long': q(long_, .95),
                  'n_short': len(short), 'p50_short': statistics.median(short), 'p95_short': q(short, .95),
                  'file_bytes': size}
        print(v, json.dumps({k: round(x, 3) if isinstance(x, float) else x for k, x in out[v].items()}))
    a.out.write_text(json.dumps(out) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
