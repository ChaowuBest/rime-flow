"""What real choices cost and repair, per learning rule. Every event is a real key press.

names  accept a name 0, 1 or 3 times in one sentence, refuse it once or twice in another, look
       at the other frames, then choose the name again until they are right again.
zh     refuse the mixed first candidate of a Chinese clause until Chinese leads there; and
       choose a wrong mixed candidate 1 or 3 times, then count refusals until it is undone.
"""
import argparse
import collections
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

from perf_lock import bench_lock
from r3_personal_common import PROJECT, lab, loose
from r3_personal_data import FRAMES, NAMES, TEACH, chinese, keys, spaced, terms
from r3_personal_policies import POLICIES, patches

LATIN = re.compile('[A-Za-z]')


def has(text, name):
    return name.lower() in [w.lower() for w in re.findall('[A-Za-z]+', text)]


def chinese_only(text, _=0):
    return not LATIN.search(text)


def names(user, args, out):
    frames = [f for g in FRAMES[args.half].values() for f in g]
    for kind in ('acro', 'case', 'word', 'inv'):
        for name in NAMES[args.half][kind]:
            probe = [(keys(spaced(f, name)), spaced(f, name)) for f in frames]
            teach = [(keys(spaced(f, name)), spaced(f, name)) for f in TEACH[args.half]]

            def good():
                return {k for k, want in probe if loose((user.quick(k) or [''])[0]) == loose(want)}

            for accepts in (0, 1, 3):
                for refusals in (1, 2):
                    user.teach()
                    done = sum(bool(user.choose(teach[0][0], lambda t, i: has(t, name))) for _ in range(accepts))
                    if done < accepts:
                        continue
                    before, hit = good(), 0
                    # Refuse where the name leads; two refusals use two sentences if they can.
                    for k, _ in (teach[1:] + teach[1:])[:4]:
                        if hit < refusals and has((user.quick(k) or [''])[0], name) and user.choose(k, chinese_only):
                            hit += 1
                    if hit < refusals or not before:
                        continue
                    after, picks, stuck = good(), 0, False
                    while before - good() and not stuck:
                        k = sorted(before - good())[0]
                        stuck = not user.choose(k, lambda t, i: has(t, name)) or picks >= 8
                        picks += not stuck
                    out.append({'what': 'refuse', 'kind': kind, 'name': name, 'accepts': accepts, 'refusals': refusals,
                                'right': len(before), 'lost': len(before - after), 'picks': None if stuck else picks})


def clauses(user, args, out):
    data = chinese(args.half, args.tatoeba)
    for row in data:
        user.teach()
        page = user.quick(row['keys'], 9)
        if not page:
            continue
        if LATIN.search(page[0]):
            n, stuck = 0, False
            right = lambda t, i: t == row['want']
            while LATIN.search(user.quick(row['keys'])[0]) and not stuck:
                stuck = n >= 6 or not (user.choose(row['keys'], right) or user.choose(row['keys'], chinese_only))
                n += not stuck
            out.append({'what': 'legit', 'kind': row['kind'], 'keys': row['keys'], 'first': page[0], 'refusals': None if stuck else n,
                        'right': user.quick(row['keys'])[0] == row['want'], 'could': row['want'] in page})
        elif any(LATIN.search(t) for t in page):
            for times in (1, 3):
                user.teach()
                wrong = [user.choose(row['keys'], lambda t, i: LATIN.search(t)) for _ in range(times)]
                if not all(wrong):
                    continue
                n, stuck, took = 0, False, bool(LATIN.search(user.quick(row['keys'])[0]))
                while LATIN.search(user.quick(row['keys'])[0]) and not stuck:
                    stuck = n >= 9 or not user.choose(row['keys'], lambda t, i: t == page[0])
                    n += not stuck
                out.append({'what': 'slip', 'kind': row['kind'], 'keys': row['keys'], 'wrong': wrong[0], 'times': times,
                            'took': took, 'refusals': None if stuck else n})


def child(args):
    base, extra = patches(args.child)
    text = terms(args.half) if args.imported else ''
    out = []
    with lab(base, terms=text, pack=text, patches=extra) as (user, _):
        names(user, args, out)
        if not args.imported:
            clauses(user, args, out)
    args.out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in out), encoding='utf-8', newline='\n')


def report(args, files):
    data = {p: [json.loads(x) for x in f.read_text(encoding='utf-8').splitlines()] for p, f in files.items()}
    print('\nnames: a refused name elsewhere\n\n| rule | accepts | refusals | names | right before | lost | names hit | picks to repair (median, max) | not repaired |')
    print('|---|---:|---:|---:|---:|---:|---:|---|---:|')
    for p, rows in data.items():
        for a in (0, 1, 3):
            for r in (1, 2):
                here = [x for x in rows if x['what'] == 'refuse' and (x['accepts'], x['refusals']) == (a, r)]
                if here:
                    fix = [x['picks'] for x in here if x['lost'] and x['picks'] is not None]
                    print(f"| {p} | {a} | {r} | {len(here)} | {sum(x['right'] for x in here)} | {sum(x['lost'] for x in here)} | {sum(x['lost'] > 0 for x in here)} | "
                          f"{f'{statistics.median(fix):g}, {max(fix)}' if fix else '-'} | {sum(x['picks'] is None for x in here)} |")
    if args.imported:
        return
    print('\nclauses\n\n| rule | English first | Chinese leads after 1 / 2 / 3+ refusals | never | right sentence first | wrong picks | took the first place after 1 / 3 | refusals to undo after 1 / 3 (mean) | never |')
    print('|---|---:|---|---:|---:|---:|---|---|---:|')
    for p, rows in data.items():
        legit = [x for x in rows if x['what'] == 'legit']
        n = collections.Counter(min(x['refusals'], 3) for x in legit if x['refusals'] is not None)
        slip = {t: [x for x in rows if x['what'] == 'slip' and x['times'] == t] for t in (1, 3)}
        undo = {t: [x['refusals'] for x in slip[t] if x['took'] and x['refusals'] is not None] for t in slip}
        mean = lambda v: f'{sum(v) / len(v):.2f}' if v else '-'
        print(f"| {p} | {len(legit)} | {n[1]} / {n[2]} / {n[3]} | {sum(x['refusals'] is None for x in legit)} | {sum(x['right'] for x in legit)} | {len(slip[1])} | "
              f"{sum(x['took'] for x in slip[1])} / {sum(x['took'] for x in slip[3])} | {mean(undo[1])} / {mean(undo[3])} | "
              f"{sum(x['refusals'] is None for t in slip for x in slip[t])} |")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--half', choices=('dev', 'test'), default='dev')
    p.add_argument('--policies', default='common,patient,soft,diff,diff+soft,place,diff+place')
    p.add_argument('--imported', action='store_true')
    p.add_argument('--tatoeba', type=Path, default=PROJECT / '.work/data/tatoeba-cmn.tsv')
    p.add_argument('--dir', type=Path, default=PROJECT / '.work/r3')
    p.add_argument('--out', type=Path)
    p.add_argument('--child')
    args = p.parse_args()
    if args.child:
        return child(args)
    files = {}
    with bench_lock():
        runs = []
        for policy in args.policies.split(','):
            if policy not in POLICIES:
                raise SystemExit(f'unknown rule {policy}')
            files[policy] = args.dir / f"{args.half}-events-{policy}{'-imp' if args.imported else ''}.jsonl"
            cmd = [sys.executable, '-X', 'utf8', '-B', __file__, '--half', args.half, '--tatoeba', str(args.tatoeba), '--out', str(files[policy]), '--child', policy]
            runs.append(subprocess.Popen(cmd + (['--imported'] if args.imported else [])))
        if any([r.wait() for r in runs]):
            raise SystemExit('a worker failed')
    report(args, files)


if __name__ == '__main__':
    main()
