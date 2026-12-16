"""Per-key latency and host query counts, before and after the R3 change, as a host pays them.

    python r3_edit_latency.py VARIANT OUT.json [--rounds 3] [--cut both] [--partial on] [--long]

VARIANT
  base_lua   the plugin's Lua at the study's base commit, with only a query counter added
             (three lines, the same counter as the candidate; it changes no behaviour)
  proto      lua/mixed_split.lua in the work tree, with mixed_input/revise_cut and revise_partial

One key costs RimeProcessKey plus RimeGetContext plus the commit read, which is what a candidate
window pays after every key. Sentences: the typed letters of the dev and independent cases and
the 72 R3 cases. Each sentence is typed (normal typing, timed apart), then revised with the
same fixed script in both variants: enter, jump by letter, move, widen, the cut key three
times (ignored by base_lua), Escape, page, retype one letter, back out, cancel. The first round
only warms caches and is not counted. Run the two variants one after the other, alternating,
on an otherwise idle machine (see REPRO.md); never in parallel with other runs.

Per key name the output keeps the p50/p95/max of milliseconds and the largest host query count
read from mixed_input.revision_queries; `slowest` lists the ten slowest edit keys with their
query counts.
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

import revision_session as rs
from revision_bench import load_cases

COST = 'mixed_input.revision_queries'
EDIT = ['Control+r', '#first', 'Tab', 'Right', 'Shift+Right', 'apostrophe', 'apostrophe', 'apostrophe',
        'Escape', 'Page_Down', 'Page_Up', 'Left', 'BackSpace', 'Escape', 'Home', 'End', 'Escape', 'Escape']
# --long: worst cases on 60-90 letter sentences; the focus is widened over many pieces before the
# cut key, which makes the menu of a wide span (the most host queries one key can cost).
EDIT_LONG = ['Control+r', '#first'] + ['Shift+Right'] * 6 + ['apostrophe'] * 3 + \
    ['Escape', 'Page_Down', 'Tab', 'Tab', 'Right', 'Escape', 'End', 'Escape', 'Escape']


def q(values, p):
    s = sorted(values)
    return s[max(0, int(round(p * len(s))) - 1)] if s else None


def stats(values):
    return {'n': len(values), 'p50': round(statistics.median(values), 2), 'p95': round(q(values, .95), 2),
            'max': round(max(values), 2)} if values else None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('variant', choices=('base_lua', 'proto'))
    p.add_argument('out', type=Path)
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--cut', default='both')
    p.add_argument('--partial', default='on')
    p.add_argument('--lib', type=Path)
    p.add_argument('--env', type=Path)
    p.add_argument('--long', action='store_true', help='eval/r3_edit_long.json with the EDIT_LONG script')
    a = p.parse_args()
    import r3_edit_bench as rb3
    rs.lua_source = rb3.counted_lua
    keys = [c['keys'] for c in load_cases('all')] + \
        [c['keys'] for c in rb3.load('r3', str(rs.PROJECT / 'eval/r3_edit_cases.json'))]
    script = EDIT
    if a.long:
        keys = [c['keys'] for c in json.loads((rs.PROJECT / 'eval/r3_edit_long.json').read_text(encoding='utf-8'))]
        script = EDIT_LONG
    settings = (f"\nmixed_input:\n  revise_cut: {a.cut}\n  revise_partial: {'true' if a.partial == 'on' else 'false'}\n"
                if a.variant == 'proto' else '')
    kwargs = {'lib': a.lib, 'settings': settings}
    if a.env:
        kwargs['env'] = a.env
    typing, edit, per_key, slow = [], [], {}, []
    with rs.engine('proto' if a.variant == 'proto' else 'counted', **kwargs) as (rime, root):
        sid = rime.session()

        def timed(key):
            t = time.perf_counter()
            rime.key(sid, key)
            rime.context(sid)
            rime.commit(sid)
            return (time.perf_counter() - t) * 1000

        for rnd in range(a.rounds + 1):
            for letters in keys:
                rime.clear(sid)
                rime.commit(sid)
                t = [timed(ch) for ch in letters]
                e = []
                for k in script:
                    k = letters[0] if k == '#first' else k
                    ms = timed(k)
                    cost = rime.property(sid, COST)
                    e.append((k, ms, int(cost) if cost else 0))
                if rnd:
                    typing += t
                    for k, ms, cost in e:
                        edit.append(ms)
                        d = per_key.setdefault(k if len(k) > 1 else 'letter', {'ms': [], 'queries': 0})
                        d['ms'].append(ms)
                        d['queries'] = max(d['queries'], cost)
                        slow.append((ms, k, cost, letters))
        version = rime.version
    slow.sort(reverse=True)
    res = {'variant': a.variant, 'long': a.long, 'cut': a.cut, 'partial': a.partial, 'librime': version,
           'sentences': len(keys), 'rounds': a.rounds, 'typing': stats(typing), 'edit': stats(edit),
           'per_key': {k: {**stats(v['ms']), 'max_queries': v['queries']} for k, v in per_key.items()},
           'slowest': [{'ms': round(ms, 2), 'key': k, 'queries': c, 'input': s} for ms, k, c, s in slow[:10]]}
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: res[k] for k in ('variant', 'typing', 'edit')}, ensure_ascii=False), file=sys.stderr)


if __name__ == '__main__':
    main()
