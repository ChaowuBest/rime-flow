"""What the R3 rows cost in the menu: page 1 of every focus, before and after.

For each case input: type it, press Control+r, then Tab through every piece. At each focus the
labels on page 1 are recorded. Run once per variant, then compare: a label that is on page 1
in the base Lua but not in the candidate was pushed off page 1 by the new rows (it now costs a
page turn); the new labels are what took its place. Foci are compared only when both variants
cut the sentence into the same pieces.

Usage: r3_edit_menu.py run VARIANT OUT.jsonl [--set all|r3|both] [--cases FILE ...]
       r3_edit_menu.py compare BASE.jsonl PROTO.jsonl [--md OUT.md]
"""
import argparse
import json
import sys
from pathlib import Path

import revision_bench as rb
import revision_session as rs
import r3_edit_bench as rb3
from revision_rime import choice_labels

VIEW = 'mixed_input.revision'


def pieces(view):
    lines = (view or '').splitlines()[1:]
    return [tuple(x.split('\t')[:2]) for x in lines]


def run(a):
    cases = []
    if a.set in ('all', 'both'):
        cases += rb3.load('all', None)
    if a.set in ('r3', 'both'):
        cases += rb3.load('r3', str(rs.PROJECT / 'eval/r3_edit_cases.json'))
    for f in a.cases or []:
        cases += rb3.load('r3', f)
    seen = set()
    rs.lua_source = rb3.counted_lua
    settings = f"\nmixed_input:\n  revise_cut: both\n  revise_partial: true\n  revise_cut_early: {'true' if a.early == 'on' else 'false'}\n"
    with rs.engine('proto' if a.variant == 'proto' else 'base_lua', prepare=rb.no_learning,
                   settings=settings) as (rime, root), \
            a.out.open('w', encoding='utf-8') as out:
        sid = rime.session()
        for c in cases:
            if c['keys'] in seen:
                continue
            seen.add(c['keys'])
            rime.clear(sid)
            rime.commit(sid)
            for ch in c['keys']:
                rime.key(sid, ch)
            rime.key(sid, 'Control+r')
            view = rime.property(sid, VIEW)
            row = {'id': c['id'], 'keys': c['keys'], 'pieces': pieces(view), 'foci': []}
            for _ in range(len(row['pieces'])):
                rime.key(sid, 'Tab')
                ctx = rime.context(sid) or {}
                q = rime.property(sid, 'mixed_input.revision_queries')
                row['foci'].append({'labels': [x.strip() for x in choice_labels(ctx)],
                                    'last_page': ctx.get('last_page'),
                                    'queries': int(q) if q and q.isdigit() else None})
            rime.clear(sid)
            rime.commit(sid)
            out.write(json.dumps(row, ensure_ascii=False) + '\n')


def compare(a):
    load = lambda p: {r['keys']: r for r in map(json.loads, Path(p).read_text(encoding='utf-8').splitlines())}
    base, proto = load(a.base), load(a.proto)
    foci = same = pushed_foci = pushed = added = 0
    worst = []
    qs = []
    for k, b in base.items():
        p = proto.get(k)
        if not p or not b['pieces']:
            continue
        qs += [f['queries'] for f in p['foci'] if f['queries'] is not None]
        if b['pieces'] != p['pieces']:
            continue
        same += 1
        for n, (fb, fp) in enumerate(zip(b['foci'], p['foci'])):
            foci += 1
            gone = [x for x in fb['labels'] if x not in fp['labels']]
            new = [x for x in fp['labels'] if x not in fb['labels']]
            added += len(new)
            if gone:
                pushed_foci += 1
                pushed += len(gone)
                worst.append((b['id'], n + 1, gone, new))
    lines = [f'- sentences with the same pieces in both: {same}; foci compared: {foci}',
             f'- foci where a base page-1 row left page 1: {pushed_foci} ({pushed} rows); new rows on page 1: {added}',
             f'- host queries per Tab (candidate): median {sorted(qs)[len(qs) // 2] if qs else "-"}, max {max(qs) if qs else "-"}',
             '', '| case | focus | left page 1 | took its place |', '|---|---|---|---|']
    lines += [f'| {i} | {n} | {" / ".join(g)} | {" / ".join(w)} |' for i, n, g, w in worst]
    text = '\n'.join(lines)
    print(text)
    if a.md:
        Path(a.md).write_text(text + '\n', encoding='utf-8')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='cmd', required=True)
    r = sub.add_parser('run')
    r.add_argument('variant', choices=('base_lua', 'proto'))
    r.add_argument('out', type=Path)
    r.add_argument('--set', default='both', choices=('all', 'r3', 'both', 'none'))
    r.add_argument('--cases', nargs='*')
    r.add_argument('--early', default='off', choices=('on', 'off'), help='mixed_input/revise_cut_early')
    c = sub.add_parser('compare')
    c.add_argument('base')
    c.add_argument('proto')
    c.add_argument('--md')
    a = p.parse_args()
    (run if a.cmd == 'run' else compare)(a)


if __name__ == '__main__':
    main()
