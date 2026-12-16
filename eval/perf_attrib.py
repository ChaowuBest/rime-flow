"""Attribute plugin time per step from a perf_replay.py --probe run.

For every step: RimeProcessKey and read time from the replay, and from the probe the plugin
translator's own running time, the native split, host queries for the whole input and for
chunks, candidate fetches, and the filter's own time without upstream pulls. Times are not
nested sums: translator = split + queries + fetches + the rest of the Lua code.

  python -B eval/perf_attrib.py RUN.jsonl [--trace CASE_ID]
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from perf_bench import bucket, load, pct


def parse_probe(path):
    """{seq: {'split': us, 'split_n', 'whole': us, 'whole_n', 'chunk': us, 'chunk_n', 'chunk_len',
    'translator': us, 'fetch': us, 'filter': us, 'filter_up': us}}"""
    last = {}
    steps = defaultdict(lambda: defaultdict(float))
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        f = line.split('\t')
        if len(f) != 6 or not f[0] or f[0] == '-':
            continue
        tag, event, n_len, us, us2, n = f[0], f[1], int(f[2]), float(f[3]), float(f[4]), int(f[5])
        seq = int(tag.rstrip('r'))
        if '#' in event:  # running totals per coroutine call: keep the last
            last[(seq, event)] = (n_len, us, us2, n)
            continue
        s = steps[seq]
        if event == 'split':
            s['split'] += us
            s['split_n'] += 1
        elif event == 'query':
            s['queries'] += 1
            s.setdefault('query_lens', []).append((n_len, us))
    for (seq, event), (n_len, us, us2, n) in last.items():
        s = steps[seq]
        name = event.split('#')[0]
        if name == 'translator':
            s['translator'] += us
            s['nested'] += us2
        elif name == 'filter':
            s['filter_total'] += us
        elif name == 'filter_inner':
            s['filter_up'] += us2
    return steps


def attribute(rows, steps):
    out = []
    for r in rows:
        s = steps.get(r['seq'], {})
        lens = s.get('query_lens', [])
        whole = [us for n, us in lens if n == r['typed']] if r['typed'] else []
        chunk = [us for n, us in lens if n != r['typed']]
        nested = s.get('nested', 0)
        out.append({**r, 'translator_ms': s.get('translator', 0) / 1000, 'split_ms': s.get('split', 0) / 1000,
                    'whole_ms': sum(whole) / 1000, 'whole_n': len(whole), 'chunk_ms': sum(chunk) / 1000,
                    'chunk_n': len(chunk), 'fetch_ms': (nested - s.get('split', 0) - sum(us for _, us in lens)) / 1000,
                    'lua_self_ms': (s.get('translator', 0) - nested) / 1000,
                    'filter_self_ms': (s.get('filter_total', 0) - s.get('filter_up', 0)) / 1000,
                    'total_ms': r['key_ms'] + r['read_ms']})
    return out


FIELDS = ('total_ms', 'translator_ms', 'split_ms', 'whole_ms', 'chunk_ms', 'fetch_ms', 'lua_self_ms', 'filter_self_ms')


def table(rows):
    groups = defaultdict(list)
    for r in rows:
        if len(r['key']) == 1 and r['key'].isalpha():
            groups[(r['kind'], bucket(r['typed']))].append(r)
            groups[('all', bucket(r['typed']))].append(r)
    lines = ['| kind | letters | n | ' + ' | '.join(f.removesuffix('_ms') + ' mean / P95' for f in FIELDS) +
             ' | whole queries per key | chunk queries per key |', '|---|---|---:|' + '---|' * (len(FIELDS) + 2)]
    for k in sorted(groups):
        g = groups[k]
        cells = [f'{sum(r[f] for r in g) / len(g):.2f} / {pct([r[f] for r in g], .95):.2f}' for f in FIELDS]
        lines.append(f'| {k[0]} | {k[1]} | {len(g)} | ' + ' | '.join(cells) +
                     f" | {sum(r['whole_n'] for r in g) / len(g):.2f} | {sum(r['chunk_n'] for r in g) / len(g):.2f} |")
    return '\n'.join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run', type=Path)
    p.add_argument('--trace', action='append', default=[], help='print every step of this case')
    args = p.parse_args()
    meta, rows = load(args.run)
    if not meta.get('probe'):
        raise SystemExit('not a --probe run')
    rows = attribute(rows, parse_probe(args.run.with_suffix('.probe.tsv')))
    print(table(rows))
    for case in args.trace:
        print(f'\n{case}: step key letters total translator split whole(n) chunk(n) fetch lua filter | first')
        for r in rows:
            if r['case'] == case:
                print(f"{r['step']:>3} {r['key']:>5} {r['typed']:>3} {r['total_ms']:6.2f} {r['translator_ms']:6.2f} "
                      f"{r['split_ms']:5.2f} {r['whole_ms']:5.2f}({r['whole_n']}) {r['chunk_ms']:5.2f}({r['chunk_n']}) "
                      f"{r['fetch_ms']:5.2f} {r['lua_self_ms']:5.2f} {r['filter_self_ms']:5.2f} | {(r.get('top') or [''])[0]}")


if __name__ == '__main__':
    main()
