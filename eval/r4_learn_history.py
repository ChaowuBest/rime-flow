"""C1/C2: how many explicit choices it takes to turn one input around after a history.

For each history strength N a fresh box chooses the old habit N times, then the new target
until it leads (`first`), then the old habit again until it leads (`back`). Each choice finds
the text where it is at that moment. A restart is a new engine process on the same box. A
count of None means the cap was reached: not recovered, never "just in time".

Pairs: with the n/l rule `l` offers 你 and 了; without it 你 is gone from `l`, so the competitor
fixture is 来, the second same-code candidate there (recorded in the output, not assumed).
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from r4_learn_common import PROJECT, boot, box  # noqa: E402
from r4_learn_variants import VARIANTS  # noqa: E402


def one(variant, nl, host, n, cap, keys='l', target='了'):
    kw = VARIANTS[variant]
    with box(nl=nl, host=host, **kw) as root:
        first = boot(root, [{'op': 'menu', 'keys': keys}], deploy=True)
        if not first[0]['plugin'] == kw.get('plugin_on', True):
            raise SystemExit('deployed schema does not match the variant')
        rows = first[1]['rows']
        old = '你' if '你' in rows[:6] else None
        if old is None or target not in rows[:6]:
            # No competitor in this configuration: use the first other same-code candidate.
            old = next(r for r in rows if r != target)
        t = time.perf_counter()
        a = boot(root, [{'op': 'train', 'keys': keys, 'text': old, 'n': n},
                        {'op': 'menu', 'keys': keys},
                        {'op': 'until', 'keys': keys, 'text': target, 'cap': cap},
                        {'op': 'session'},
                        {'op': 'menu', 'keys': keys}])
        b = boot(root, [{'op': 'menu', 'keys': keys},
                        {'op': 'until', 'keys': keys, 'text': old, 'cap': cap},
                        {'op': 'menu', 'keys': 'li'}, {'op': 'menu', 'keys': 'ni'}])
        c = boot(root, [{'op': 'menu', 'keys': keys}])
        bad = [p for p in a[0]['picks'] if p[1] != old]
        return {'variant': variant, 'nl': nl, 'host': host, 'n': n, 'old': old, 'target': target,
                'fresh': rows[:6], 'trained': a[1]['rows'][:3], 'bad_picks': len(bad),
                'first': a[2].get('n'), 'after_session': a[4]['rows'][:3],
                'after_restart': b[0]['rows'][:3], 'back': b[1].get('n'),
                'li': b[2]['rows'][:3], 'ni': b[3]['rows'][:3], 'after_restart2': c[0]['rows'][:3],
                'seconds': round(time.perf_counter() - t, 1)}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--variants', default='host')
    p.add_argument('--strengths', default='0,1,3,5,12,30,60')
    p.add_argument('--nl', default='on,off')
    p.add_argument('--host', default='on')
    p.add_argument('--cap', type=int, default=40)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open('x', encoding='utf-8', newline='\n') as out:
        for variant in a.variants.split(','):
            for nl in a.nl.split(','):
                for host in a.host.split(','):
                    for n in map(int, a.strengths.split(',')):
                        row = one(variant, nl == 'on', host == 'on', n, a.cap)
                        out.write(json.dumps(row, ensure_ascii=False) + '\n')
                        out.flush()
                        print(f"{variant:10} nl={nl:3} host={host:3} N={n:3} old={row['old']} first={row['first']} "
                              f"restart={''.join(row['after_restart'])} back={row['back']} li={row['li'][0]} ni={row['ni'][0]}",
                              flush=True)


if __name__ == '__main__':
    main()
