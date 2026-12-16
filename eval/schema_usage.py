"""Compare a Wanxiang copy or Weasel's Luna Pinyin Simplified on build_usage.py cases.

Each invocation deploys a private copy without prior learning. No commits. Use
--type for actual key events, otherwise set the full input at once. Only counts
are printed. --details writes per-case hit flags or timings, never candidate strings.
"""
import argparse
import contextlib
import json
import random
import statistics
import time
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from revision_rime import Rime, default_library
from typo_report import ok
from workspace import PROJECT, digest, private_copy

sys.path.insert(0, str(PROJECT))
from tools import install as plugin  # noqa: E402


@contextlib.contextmanager
def engine(args):
    with contextlib.ExitStack() as stack:
        schema = 'wanxiang'
        if args.luna:
            schema = 'luna_pinyin_simp'
            runs = PROJECT / '.work/runs'
            runs.mkdir(parents=True, exist_ok=True)
            root = Path(stack.enter_context(tempfile.TemporaryDirectory(dir=runs)))
            plugin.write(root / 'default.custom.yaml', f'patch:\n  schema_list:\n    - schema: {schema}\n')
        else:
            root = stack.enter_context(private_copy(args.env or PROJECT / '.work/env/stock'))
        custom = root / (schema + '.custom.yaml')
        if args.env:
            text = plugin.read(custom).replace('\r\n', '\n')
            stripped = plugin.drop_block(text)
            if stripped is not None:
                text = stripped
        else:
            text = 'patch:\n  menu/page_size: 6\n  mixed_input/revise_cut: both\n  mixed_input/revise_partial: true\n'
        if args.no_nl:
            line = '      - wanxiang_algebra:/模糊音_nl\n'
            if text.count(line) != 1:
                raise SystemExit('expected one explicit n/l rule in the supplied Wanxiang patch')
            text = text.replace(line, '')
        if not args.base:
            text = plugin.add_block(text, plugin.LINES)
            for name, src in plugin.plan(args.terms).items():
                (root / name).parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(src, root / name)
            shutil.copyfile(PROJECT / 'eval/r3_typo_params/cand.params', root / 'mixed-input/segment.params')
        plugin.write(custom, text)
        rime = Rime(default_library(), root)
        stack.callback(rime.finalize)
        rime.deploy()
        compiled = root / 'build' / (schema + '.schema.yaml')
        if ('mixed_hooks*P' in plugin.read(compiled)) != (not args.base) or not compiled.is_file():
            raise RuntimeError('deployed schema does not match the requested variant')
        sid = rime.session(schema)
        stack.callback(rime.close, sid)
        print(schema, rime.version, 'schema digest', digest(compiled), 'cases digest', digest(args.cases))
        yield rime, sid


def candidates(rime, sid, keys, typed):
    rime.clear(sid)
    rime.commit(sid)
    if typed:
        for k in keys:
            rime.key(sid, k)
    elif not rime.api.set_input(sid, keys.encode('ascii')):
        raise RuntimeError('librime rejected input')
    ctx = rime.context(sid)
    if not ctx or ctx['input'] != keys or ctx['page_size'] != 6 or rime.commit(sid) is not None:
        raise RuntimeError('expected uncommitted letters and a six-row menu')
    return ctx['candidates'][:6]


def score(rows, query):
    seen = {}
    for row in rows:
        keys = row['keys']
        if keys not in seen:
            seen[keys] = query(keys)
        top = seen[keys]
        yield dict(id=row['id'], set=row['set'], hit=bool(top and ok(top[0], row)),
                   page=any(ok(x, row) for x in top), strict=bool(top and top[0] == row['target']),
                   token=bool(row.get('short') and any(row['short'] in t.lower().split() for t in top)))


def latency(rime, sid, rows):
    """Time the same 24 sentences separately from scoring. No UI or commit key."""
    sample = []
    for group in ('mixed', 'acronym', 'full', 'zh'):
        pool = [r for r in rows if (r['set'] == group or r['kind'] == group == 'zh')
                and 24 <= len(r['keys']) <= 48]
        if len(pool) < 6:
            raise ValueError(f'not enough {group} examples for the latency sample')
        sample.extend(sorted(pool, key=lambda x: x['id'])[:6])
    random.Random(42).shuffle(sample)
    results = []
    for row in sample[:2] + sample:
        rime.clear(sid)
        rime.commit(sid)
        ms = []
        for k in row['keys']:
            t = time.perf_counter_ns()
            rime.key(sid, k)
            ctx = rime.context(sid)
            commit = rime.commit(sid)
            ms.append((time.perf_counter_ns() - t) / 1e6)
            if commit is not None:
                raise RuntimeError('premature commit')
        if not ctx or ctx['input'] != row['keys']:
            raise RuntimeError('input changed')
        results.append(dict(id=row['id'], ms=ms, kind=row['kind']))
    return results[2:]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument('--env', type=Path, help='deployed Wanxiang directory with a six-row menu')
    group.add_argument('--luna', action='store_true')
    p.add_argument('--no-nl', action='store_true', help='omit the n/l fuzzy rule from the private copy')
    p.add_argument('--base', action='store_true', help='disable the mixed-input plugin')
    p.add_argument('--terms', type=Path, help='optional English terms.tsv for this isolated run')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--latency', action='store_true', help='time a fixed sample instead of scoring')
    mode.add_argument('--type', action='store_true', help='type every key instead of setting the full input')
    p.add_argument('--cases', type=Path, default=PROJECT / '.work/data/usage.jsonl')
    p.add_argument('--details', type=Path)
    args = p.parse_args()
    if args.base and args.terms:
        p.error('--terms needs the plugin')
    rows = [json.loads(line) for line in args.cases.read_text(encoding='utf-8').splitlines()]
    if not rows or len({r['id'] for r in rows}) != len(rows):
        p.error('need cases with unique IDs')
    with engine(args) as (rime, sid):
        if args.latency:
            results = latency(rime, sid, rows)
        else:
            results = list(score(rows, lambda keys: candidates(rime, sid, keys, args.type)))
    if args.details:
        with args.details.open('x', encoding='utf-8', newline='\n') as out:
            for row in results:
                out.write(json.dumps(row) + '\n')
    if args.latency:
        values = sorted(ms for row in results for ms in row['ms'][20:])
        print('keys 21+, n', len(values), 'p50 ms', statistics.median(values),
              'p95 ms', values[(95 * len(values) - 1) // 100])
        return
    counts = defaultdict(Counter)
    for row in results:
        counts[row['set']].update(n=1, **{k: int(row[k]) for k in ('hit', 'page', 'strict', 'token')})
    print(json.dumps(counts, indent=2))


if __name__ == '__main__':
    main()
