"""Choices when Rime's own user dictionary learns too, which is how people run it.

names    commit the wrong, all-Chinese reading of one sentence with a name once. Does the
         name lead that sentence again after the plugin's table is cleared (as an undo would),
         and how many choices of the name does it take otherwise (12 means never)? Then the
         remedy: Control+Delete on the wrong phrase, Rime's key for forgetting it.
clauses  commit a Chinese clause that also has a mixed reading, as its owner would, so that the
         host remembers it. Type it again twice with Space: which words does the plugin lower?
         Then let each of its English words be a word chosen elsewhere: does Chinese still lead?
"""
import argparse
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

from perf_lock import bench_lock
from r3_personal_common import PROJECT, SPACE, lab
from r3_personal_data import NAMES, TEACH, chinese, keys, spaced
from r3_personal_events import LATIN, chinese_only, has
from r3_personal_policies import patches

LIMIT = 12
KINDS = ('acro', 'word', 'case')
COMMON = set(re.findall('[a-z]+', re.search(r'for w in \(\[\[(.*?)\]\]', (PROJECT / 'lua/mixed_split.lua').read_text(encoding='utf-8'), re.S).group(1)))


def names(args, rule, part, of, host):
    base, extra = patches(rule)
    for name in [n for k in KINDS for n in NAMES[args.half][k]][part::of]:
        same = keys(spaced(TEACH[args.half][1], name))
        # A fresh user dictionary per name.
        with lab(base, patches=extra, host_learning=host) as (user, _):
            if not has((user.look(same) or [''])[0], name):
                continue
            wrong = user.choose(same, chinese_only)
            if not wrong:
                continue
            first = lambda: has(user.look(same)[0], name)
            user.teach()
            undone, picks = first(), 0
            user.teach(**{name.lower(): -1})
            while not first() and picks < LIMIT and user.choose(same, lambda t, i: has(t, name)):
                picks += 1
            row = {'what': 'names', 'name': name, 'wrong': wrong, 'undone': undone, 'picks': picks if first() else LIMIT}
            user.teach(**{name.lower(): -1})
            user.type(same)
            user.page()
            user.rime.api.RimeProcessKey(user.sid, 0xffff, 4)
            user.reset()
            after = 0
            while not first() and after < LIMIT and user.choose(same, lambda t, i: has(t, name)):
                after += 1
            yield {**row, 'picks after delete': after if first() else LIMIT}


def clauses(args, rule, part, of):
    base, extra = patches(rule)
    with lab(base, patches=extra, host_learning=True) as (user, _):
        for row in chinese(args.half, args.tatoeba)[part::of]:
            user.teach()
            page, splits = user.quick(row['keys'], 9), user.splits()
            if not splits or row['want'] not in page:
                continue
            if user.choose(row['keys'], lambda t, i: t == row['want']) is None:
                continue
            user.teach()
            kept = user.look(row['keys'])[0] == row['want']
            for _ in range(2):
                if user.look(row['keys'])[0] == row['want']:
                    user.press(row['keys'], SPACE)
            lowered = {w: n for w, n in user.learned().items() if n < 0}
            lost = []
            for word in sorted({w.lower() for _, ws in splits for w in ws} - COMMON):
                user.teach(**{word: 1})
                got = user.look(row['keys'])[0]
                if kept and LATIN.search(got):
                    lost.append([word, got])
            yield {'what': 'clauses', 'kind': row['kind'], 'keys': row['keys'], 'want': row['want'], 'kept': kept,
                   'was English': bool(LATIN.search(page[0])), 'lowered': lowered, 'lost': lost}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--half', choices=('dev', 'test'), default='dev')
    p.add_argument('--rules', default='common,shown,rise,shown+rise')
    p.add_argument('--tatoeba', type=Path, default=PROJECT / '.work/data/tatoeba-cmn.tsv')
    p.add_argument('--jobs', type=int, default=8)
    p.add_argument('--child')
    args = p.parse_args()
    if args.child:
        rule, host, part = args.child.split('/')
        rows = names(args, rule, int(part), args.jobs, host == 'on')
        for row in rows:
            print(json.dumps(row, ensure_ascii=False))
        if host == 'on':
            for row in clauses(args, rule, int(part), args.jobs):
                print(json.dumps(row, ensure_ascii=False))
        return
    print('| rule | host learning | names committed wrongly | right again after clearing the plugin | choices to repair: median, max | never | after Control+Delete: max choices, never | remembered clauses with a mixed reading | still first | words lowered by Space on Chinese | English takes it after a word was chosen elsewhere |')
    print('|---|---|---:|---:|---|---:|---|---:|---:|---:|---:|')
    for rule in args.rules.split(','):
        for host in ('off', 'on'):
            with bench_lock():
                cmd = [sys.executable, '-X', 'utf8', '-B', __file__, '--half', args.half, '--tatoeba', str(args.tatoeba), '--jobs', str(args.jobs), '--child']
                runs = [subprocess.Popen([*cmd, f'{rule}/{host}/{i}'], stdout=subprocess.PIPE, encoding='utf-8') for i in range(args.jobs)]
                rows = [json.loads(x) for r in runs for x in r.communicate()[0].splitlines()]
                if any(r.returncode for r in runs):
                    raise SystemExit('a worker failed')
            (PROJECT / '.work/r3' / f'{args.half}-host-{rule}-{host}.jsonl').write_text(
                ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8', newline='\n')
            n, c = ([r for r in rows if r['what'] == w] for w in ('names', 'clauses'))
            picks = [r['picks'] for r in n if r['picks'] < LIMIT]
            tail = (f"{len(c)} | {sum(r['kept'] for r in c)} | {sum(len(r['lowered']) for r in c)} | {sum(bool(r['lost']) for r in c)}" if c else '- | - | - | -')
            print(f"| {rule} | {host} | {len(n)} | {sum(r['undone'] for r in n)} | {f'{statistics.median(picks):g}, {max(picks)}' if picks else '-'} | "
                  f"{sum(r['picks'] == LIMIT for r in n)} | "
                  f"{max([r['picks after delete'] for r in n if r['picks after delete'] < LIMIT], default='-')}, {sum(r['picks after delete'] == LIMIT for r in n)} | {tail} |", flush=True)


if __name__ == '__main__':
    main()
