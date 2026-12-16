"""C2: long simulated habits on real engines, paired across learning variants.

Generator (all draws come from the seed, so every variant meets the same intentions and slips):
  - six codes with same-code competitors; per code an old habit used H times, then a new habit
    used NEW times, where the new habit wants its text with probability `share` and the old
    one otherwise (people use both 了 and 你 after `l`);
  - uses of all codes are shuffled together; the engine restarts between the two phases;
  - with probability `slip` the user first commits a neighbouring row by mistake (the second
    row when the wanted one leads), then notices and does it again.
Costs per use: 1 when the wanted text is not first (a choice is needed), 1 more per slip.
The new-habit phase is scored; the old phase is the same for every variant up to learning.
Probes: first rows of inputs never trained, with the layer on and with mixed_recent_off.
Simulated time is not a person's long-term use.
"""
import argparse
import json
import random
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from r4_learn_common import boot, box  # noqa: E402
from r4_learn_variants import VARIANTS  # noqa: E402

# code: (old habit, new habit), all on the first page of a fresh nl-on box.
CODES = {'l': ('你', '了'), 'ta': ('他', '她'), 'de': ('的', '得'), 'zai': ('在', '再'),
         'ba': ('把', '吧'), 'na': ('那', '哪')}
# Held out: chosen before any run, used once after the freeze (docs/r4-learn.md), seeds 101 on.
HELD = {'zuo': ('做', '作'), 'shi': ('是', '事'), 'dao': ('到', '道'), 'ma': ('吗', '嘛'),
        'ne': ('了', '呢'), 'xiang': ('想', '像')}
PROBES = ['li', 'ni', 'n', 'le', 'lai', 'nihao', 'nide', 'zheli', 'woyaoqunale', 'ninalile',
          'tade', 'zaijian', 'bazhege', 'nage', 'dedao', 'in', 'is', 'the']
CONDITIONS = {  # name: (old uses H, new uses, share, slip)
    'h0': (0, 20, 1.0, 0.03), 'h5': (5, 20, 1.0, 0.03), 'h30': (30, 20, 1.0, 0.03),
    'h30-noslip': (30, 20, 1.0, 0.0), 'h30-slip10': (30, 20, 1.0, 0.10),
    'h30-mix80': (30, 20, 0.8, 0.03), 'h5-mix80-slip10': (5, 20, 0.8, 0.10),
    # No switch at all: the new phase keeps the old habit, so every slip is pure noise.
    'stable-slip3': (0, 60, 0.0, 0.03), 'stable-slip10': (0, 60, 0.0, 0.10),
}


def stream(cond, seed, codes=CODES):
    old_n, new_n, share, slip = CONDITIONS[cond]
    rng = random.Random(f'{cond}/{seed}')
    phases = []
    for want_new, n in ((False, old_n), (True, new_n)):
        uses = []
        for code, (old, new) in codes.items():
            for _ in range(n):
                text = (new if rng.random() < share else old) if want_new else old
                s = rng.random()
                uses.append({'op': 'use', 'keys': code, 'text': text,
                             'slip': rng.random() if s < slip else None})
        rng.shuffle(uses)
        phases.append(uses)
    return phases


def one(variant, cond, seed, codes=CODES):
    old, new = stream(cond, seed, codes)
    with box(**VARIANTS[variant]) as root:
        boot(root, [], deploy=True)
        a = boot(root, old)
        b = boot(root, new + [{'op': 'probe', 'keys': PROBES}])
    rows, probe = b[:-1], b[-1]['menus']
    cost = sum((r['index'] or 0) > 0 or r['index'] is None for r in rows) + sum(r['slipped'] is not None for r in rows)
    # Uses after the switch until the new text led three times in a row, per code.
    settle = {}
    for code, (_, text) in codes.items() if CONDITIONS[cond][2] > 0 else ():
        mine = [r for r in rows if r['keys'] == code and r['text'] == text]
        run = 0
        for k, r in enumerate(mine):
            run = run + 1 if r['index'] == 0 else 0
            if run == 3:
                settle[code] = k - 2
                break
        else:
            settle[code] = None
    wrong = [r for r in a + rows if (r.get('commit') or '').strip() != r.get('text')]
    return {'variant': variant, 'cond': cond, 'seed': seed, 'cost': cost, 'uses': len(rows),
            'chosen': sum((r['index'] or 0) > 0 for r in rows), 'slips': sum(r['slipped'] is not None for r in rows),
            'settle': settle, 'failed_commits': len(wrong),
            'probe_changed': {k: v for k, v in probe.items() if v[0] != v[1]}}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--variants', default='host,count3-file,count3c-file,count2-file,streak3-file')
    p.add_argument('--conds', default=','.join(CONDITIONS))
    p.add_argument('--seeds', type=int, default=8)
    p.add_argument('--jobs', type=int, default=4)
    p.add_argument('--set', choices=('dev', 'held'), default='dev')
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    codes, first = (HELD, 101) if a.set == 'held' else (CODES, 1)
    jobs = [(v, c, s, codes) for c in a.conds.split(',') for s in range(first, first + a.seeds) for v in a.variants.split(',')]
    t = time.perf_counter()
    with a.out.open('x', encoding='utf-8', newline='\n') as out, ThreadPoolExecutor(a.jobs) as pool:
        for row in pool.map(lambda j: one(*j), jobs):
            out.write(json.dumps(row, ensure_ascii=False) + '\n')
            out.flush()
    rows = [json.loads(x) for x in a.out.read_text(encoding='utf-8').splitlines()]
    print(f'{len(rows)} runs in {time.perf_counter() - t:.0f}s')
    base = {(r['cond'], r['seed']): r for r in rows if r['variant'] == 'host'}
    print('| condition | variant | mean cost / uses | paired better, worse vs host | mean settle (uses), unsettled | probes changed by the layer |')
    print('|---|---|---:|---:|---:|---:|')
    for c in a.conds.split(','):
        for v in a.variants.split(','):
            mine = [r for r in rows if r['cond'] == c and r['variant'] == v]
            if not mine:
                continue
            d = [r['cost'] - base[c, r['seed']]['cost'] for r in mine if (c, r['seed']) in base]
            settles = [x for r in mine for x in r['settle'].values()]
            done = [x for x in settles if x is not None]
            print(f"| {c} | {v} | {statistics.mean(r['cost'] for r in mine):.1f} / {mine[0]['uses']} | "
                  f"{sum(x < 0 for x in d)}, {sum(x > 0 for x in d)} | "
                  f"{statistics.mean(done) if done else float('nan'):.1f}, {len(settles) - len(done)} | "
                  f"{sum(len(r['probe_changed']) for r in mine)} |")


if __name__ == '__main__':
    main()
