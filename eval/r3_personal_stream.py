"""A long invented typing day per learning rule: names, Chinese, and now and then a wrong pick.

Every choice is a real key press in one engine whose learning is never reset. The script
counts how often the first candidate was not what the user wanted. The same seed gives every
rule the same inputs and the same slips. Streams (seeds) are the samples, not the events.
"""
import argparse
import json
import random
import statistics
import subprocess
import sys
from pathlib import Path

from perf_lock import bench_lock
from r3_personal_common import PROJECT, lab, loose
from r3_personal_data import FRAMES, NAMES, TEACH, chinese, keys, spaced, terms
from r3_personal_events import LATIN, chinese_only, has
from r3_personal_policies import POLICIES, patches

KINDS = ('acro', 'case', 'word', 'inv', 'func')


def stream(half, seed, tatoeba, size, slip, share):
    rng = random.Random(f'r3-stream-{half}-{seed}')
    names = [n for k in KINDS for n in NAMES[half][k]]
    rng.shuffle(names)
    weights = [1 / (i + 2) for i in range(len(names))]
    frames = [f for g in FRAMES[half].values() for f in g] + TEACH[half]
    zh = chinese(half, tatoeba)
    pools = {k: [r for r in zh if r['kind'] == k] for k in ('zh-full', 'zh-short', 'zh-slip')}
    out = []
    for _ in range(size):
        if rng.random() < share:
            name = rng.choices(names, weights)[0]
            want = spaced(rng.choice(frames), name)
            out.append({'name': name, 'kind': 'name', 'keys': keys(want), 'want': want})
        else:
            # Everyday Chinese repeats itself, so some clauses come back.
            kind = rng.choices(list(pools), (6, 3, 1))[0]
            out.append(dict(pools[kind][int(rng.random() ** 2 * len(pools[kind]))]))
        out[-1]['slip'] = rng.random() < slip
    return out


def run(user, events, host):
    user.teach()
    total = {'name wrong': 0, 'names': 0, 'zh English first': 0, 'zh': 0, 'picks': 0, 'zh right lost': 0}
    for e in events:
        page = user.quick(e['keys'], 9)
        if not page:
            continue
        ok = loose(page[0]) == loose(e['want'])
        if e['kind'] == 'name':
            total['names'] += 1
            total['name wrong'] += not ok
            wanted = [lambda t, i: loose(t) == loose(e['want']), lambda t, i: has(t, e['name'])]
        else:
            total['zh'] += 1
            total['zh English first'] += bool(LATIN.search(page[0]))
            total['zh right lost'] += bool(LATIN.search(page[0])) and e['want'] in page
            # With the host learning, committing wrong Chinese would teach it; a person retypes instead.
            wanted = [lambda t, i: t == e['want']] + [chinese_only] * (not host)
        if e['slip']:
            # The finger lands on another line than the wanted one.
            user.choose(e['keys'], lambda t, i: i > 0 and loose(t) != loose(e['want']))
            continue
        total['picks'] += not ok
        for want in wanted:
            if user.choose(e['keys'], want):
                break
    return total


def child(args):
    base, extra = patches(args.child)
    text = terms(args.half) if args.imported else ''
    made = [stream(args.half, s, args.tatoeba, args.size, args.slip, args.share) for s in range(args.seeds)]
    out = []
    # With the host learning, every stream starts from an empty user dictionary.
    for group in [[m] for m in made] if args.host else [made]:
        with lab(base, terms=text, pack=text, patches=extra, host_learning=args.host) as (user, _):
            out += [run(user, events, args.host) for events in group]
    args.out.write_text(json.dumps(out) + '\n', encoding='utf-8', newline='\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--half', choices=('dev', 'test'), default='dev')
    p.add_argument('--policies', default='off,common,patient,soft,place')
    p.add_argument('--seeds', type=int, default=10)
    p.add_argument('--size', type=int, default=600)
    p.add_argument('--slip', type=float, default=0.03)
    p.add_argument('--share', type=float, default=0.4, help='share of sentences with a name')
    p.add_argument('--imported', action='store_true')
    p.add_argument('--host', action='store_true', help="let Rime's user dictionary learn too")
    p.add_argument('--tatoeba', type=Path, default=PROJECT / '.work/data/tatoeba-cmn.tsv')
    p.add_argument('--dir', type=Path, default=PROJECT / '.work/r3')
    p.add_argument('--out', type=Path)
    p.add_argument('--child')
    args = p.parse_args()
    if args.child:
        return child(args)
    files, runs = {}, []
    with bench_lock():
        for policy in args.policies.split(','):
            files[policy] = args.dir / f"{args.half}-stream-{policy}{'-imp' if args.imported else ''}{'-host' if args.host else ''}-{args.slip}-{args.share}.json"
            cmd = [sys.executable, '-X', 'utf8', '-B', __file__, '--half', args.half, '--tatoeba', str(args.tatoeba), '--seeds', str(args.seeds),
                   '--size', str(args.size), '--slip', str(args.slip), '--share', str(args.share), '--out', str(files[policy]), '--child', policy]
            runs.append(subprocess.Popen(cmd + ['--imported'] * args.imported + ['--host'] * args.host))
        if any([r.wait() for r in runs]):
            raise SystemExit('a worker failed')
    data = {k: json.loads(f.read_text(encoding='utf-8')) for k, f in files.items()}
    base = data.get('common') or next(iter(data.values()))
    n = base[0]
    print(f"\n{args.seeds} streams of {args.size}, about {n['names']} with a name; slips {args.slip:.0%}; {'imported' if args.imported else 'nothing imported'}{'; host dictionary on' if args.host else ''}\n")
    print('| rule | names not first, mean | Chinese with English first, mean | and the right text was in the menu | extra choices, mean | change to common, mean (min, max) | streams better/worse |')
    print('|---|---:|---:|---:|---:|---|---:|')
    for k, rows in data.items():
        mean = lambda f: statistics.mean(r[f] for r in rows)
        diff = [a['picks'] - b['picks'] for a, b in zip(rows, base)]
        print(f"| {k} | {mean('name wrong'):.1f} | {mean('zh English first'):.1f} | {mean('zh right lost'):.1f} | {mean('picks'):.1f} | "
              f"{statistics.mean(diff):+.1f} ({min(diff):+d}, {max(diff):+d}) | {sum(d < 0 for d in diff)}/{sum(d > 0 for d in diff)} |")


if __name__ == '__main__':
    main()
