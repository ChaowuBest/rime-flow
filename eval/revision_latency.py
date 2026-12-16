"""Per-key latency of normal typing and of revision keys, as a host pays it.

    python revision_latency.py VARIANT OUT.json [--rounds 3] [--lib --shared --env]

VARIANT is base (stock Wanxiang, no plugin), b1 (the plugin at ab837fb) or proto. One key
costs RimeProcessKey plus RimeGetContext, which is what a candidate window calls after every
key. Sentences are the typed letters of the dev cases and the independent tech rows; the user
dictionary stays on, as in a real install. For proto every sentence is then revised with a fixed
script (enter, jump, move, widen, page, retype one letter, back out, cancel) and those keys are
timed apart. The first round only warms caches and is not counted.
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from revision_bench import load_cases
from revision_session import engine

EDIT = ['Control+r', 'Tab', 'Right', 'Shift+Right', 'Page_Down', 'Page_Up', 'Left',
        'BackSpace', 'Escape', 'Home', 'End', 'Escape']


def timed(rime, sid, key):
    t = time.perf_counter()
    rime.key(sid, key)
    rime.context(sid)
    rime.commit(sid)
    return (time.perf_counter() - t) * 1000


def quantile(values, q):
    ordered = sorted(values)
    return ordered[max(0, int(round(q * len(ordered))) - 1)] if ordered else None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('variant', choices=('base', 'b1', 'proto'))
    p.add_argument('out', type=Path)
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--lib', type=Path)
    p.add_argument('--shared', type=Path)
    p.add_argument('--env', type=Path)
    a = p.parse_args()
    keys = [c['keys'] for c in load_cases('all')]
    kwargs = {'lib': a.lib, 'shared': a.shared}
    if a.env:
        kwargs['env'] = a.env
    typing, edit = [], []
    with engine(a.variant, **kwargs) as (rime, root):
        sid = rime.session()
        for rnd in range(a.rounds + 1):
            for letters in keys:
                rime.clear(sid)
                t = [timed(rime, sid, ch) for ch in letters]
                e = [timed(rime, sid, k) for k in EDIT] if a.variant == 'proto' else []
                if rnd:
                    typing += t
                    edit += e
        version = rime.version
    res = {'variant': a.variant, 'librime': version, 'sentences': len(keys), 'rounds': a.rounds}
    for name, values in (('typing', typing), ('edit', edit)):
        if values:
            res[name] = {'n': len(values), 'p50': round(statistics.median(values), 2),
                         'p95': round(quantile(values, 0.95), 2), 'max': round(max(values), 2)}
    a.out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False), file=sys.stderr)


if __name__ == '__main__':
    main()
