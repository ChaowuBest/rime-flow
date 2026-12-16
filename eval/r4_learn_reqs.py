"""`reqs` kept as typed or expanded, with and without the recent-choice layer.

The plugin offers `reqs` itself once the personal list has it. Neither expansion is a candidate
for the letters `reqs` in this build, so a SIMULATED menu adds `requests` and `requirements` as
custom phrases of the code `reqs` in the private copy. Rows from it are labelled simulated in the
output: they test learning, not recall, and are never a real first candidate.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from r4_learn_common import boot, box  # noqa: E402
from r4_learn_variants import VARIANTS  # noqa: E402

SIMULATED = ('requests', 'requirements')
SENTENCES = ['reqs', 'reqsni', 'haoxiangmuqianhaibunengshurureqs', 'worenweiyinggailuodingreqsni', 'requests',
             'requirements', 'ni', 'zhenglixuqiu']


def run(variant, tmp):
    terms = Path(tmp) / 'terms.tsv'
    terms.write_text('reqs\treqs\t2\n', encoding='utf-8', newline='\n')
    with box(**VARIANTS[variant], files={'mixed-input/terms.tsv': terms}) as root:
        phrase = root / 'custom_phrase.dict.yaml'
        phrase.write_text(phrase.read_text(encoding='utf-8') + ''.join(f'\n{w}\treqs\t5' for w in SIMULATED) + '\n',
                          encoding='utf-8', newline='\n')
        look = [{'op': 'menu', 'keys': k} for k in SENTENCES]
        steps = [*look,
                 {'op': 'until', 'keys': 'reqs', 'text': 'requirements', 'cap': 12}, *look,
                 {'op': 'until', 'keys': 'reqs', 'text': 'reqs', 'cap': 12},
                 {'op': 'until', 'keys': 'reqs', 'text': 'requests', 'cap': 12}]
        rows = boot(root, [], deploy=True) + boot(root, steps)
        after = boot(root, look)
    return rows, after


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--variants', default='host,count3c-file')
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    import tempfile
    with tempfile.TemporaryDirectory() as tmp, a.out.open('x', encoding='utf-8', newline='\n') as out:
        for v in a.variants.split(','):
            rows, after = run(v, tmp)
            n = len(SENTENCES)
            res = {'variant': v, 'simulated': list(SIMULATED),
                   'before': {r['keys']: r['rows'][:4] for r in rows[1:1 + n]},
                   'to_requirements': rows[1 + n]['n'],
                   'after_requirements': {r['keys']: r['rows'][:4] for r in rows[2 + n:2 + 2 * n]},
                   'back_to_reqs': rows[2 + 2 * n]['n'], 'to_requests': rows[3 + 2 * n]['n'],
                   'after_restart': {r['keys']: r['rows'][:4] for r in after}}
            out.write(json.dumps(res, ensure_ascii=False) + '\n')
            print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
