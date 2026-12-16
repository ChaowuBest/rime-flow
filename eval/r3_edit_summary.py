"""Paired before/after tables from r3_edit_bench.py (or revision_bench.py) result files.

Usage: r3_edit_summary.py BEFORE.jsonl AFTER.jsonl [--md OUT.md] [--label NAME]

Cases are paired by id. Groups: the set, and within it the first tag (the sentence kind).
For each group: cases, cases needing an edit, successes before/after, new successes,
regressions, keys after the sentence is shown (median and P95 over cases that succeed;
also the paired difference over cases that succeed in both), pages turned, cases where text
outside the edit changed, premature commits, fallbacks, and the largest host query count of
one key. Every failure of either side is listed with its reason, not only the changes.
"""
import argparse
import json
import statistics
from pathlib import Path


def load(path):
    return {r['id']: r for r in map(json.loads, Path(path).read_text(encoding='utf-8').splitlines()) if 'id' in r}


def pct(xs, q):
    if not xs:
        return '-'
    xs = sorted(xs)
    k = max(0, min(len(xs) - 1, int(round(q * (len(xs) - 1)))))
    return xs[k]


def med(xs):
    return statistics.median(xs) if xs else '-'


def group_of(r):
    kind = (r.get('tags') or ['?'])[0]
    return f"{r.get('set', '?')}/{kind}"


def nkeys(r):
    return len(r.get('keys') or [])


def row(name, pairs):
    a = [p[0] for p in pairs]
    b = [p[1] for p in pairs]
    both = [(x, y) for x, y in pairs if x['ok'] and y['ok']]
    diff = [nkeys(y) - nkeys(x) for x, y in both if x.get('needs_edit')]
    ka = [nkeys(x) for x in a if x['ok'] and x.get('needs_edit')]
    kb = [nkeys(y) for y in b if y['ok'] and y.get('needs_edit')]
    return {
        'group': name, 'n': len(pairs), 'edit': sum(1 for x in a if x.get('needs_edit')),
        'ok_before': sum(x['ok'] for x in a), 'ok_after': sum(y['ok'] for y in b),
        'new': sum(1 for x, y in pairs if y['ok'] and not x['ok']),
        'lost': sum(1 for x, y in pairs if x['ok'] and not y['ok']),
        'keys_med_before': med(ka), 'keys_p95_before': pct(ka, .95),
        'keys_med_after': med(kb), 'keys_p95_after': pct(kb, .95),
        'paired_diff_sum': sum(diff), 'paired_fewer': sum(d < 0 for d in diff), 'paired_more': sum(d > 0 for d in diff),
        'pages_before': sum(x.get('pages', 0) for x in a), 'pages_after': sum(y.get('pages', 0) for y in b),
        'unrelated_before': sum(1 for x in a if x.get('unrelated')), 'unrelated_after': sum(1 for y in b if y.get('unrelated')),
        'premature_before': sum(x.get('premature', 0) for x in a), 'premature_after': sum(y.get('premature', 0) for y in b),
        'fallback_before': sum(1 for x in a if x.get('fallback')), 'fallback_after': sum(1 for y in b if y.get('fallback')),
        'maxq_before': max((x.get('max_queries') or 0 for x in a), default=0),
        'maxq_after': max((y.get('max_queries') or 0 for y in b), default=0),
    }


COLS = [('group', '组'), ('n', '例'), ('edit', '需改'), ('ok_before', '前成功'), ('ok_after', '后成功'),
        ('new', '新成功'), ('lost', '回归'), ('keys_med_before', '前键中位'), ('keys_p95_before', '前键P95'),
        ('keys_med_after', '后键中位'), ('keys_p95_after', '后键P95'), ('paired_fewer', '配对少键'),
        ('paired_more', '配对多键'), ('paired_diff_sum', '配对键差和'), ('pages_before', '前翻页'),
        ('pages_after', '后翻页'), ('unrelated_before', '前误改'), ('unrelated_after', '后误改'),
        ('premature_before', '前早提交'), ('premature_after', '后早提交'), ('fallback_before', '前回退'),
        ('fallback_after', '后回退'), ('maxq_before', '前单键查询'), ('maxq_after', '后单键查询')]


def table(rows):
    out = ['| ' + ' | '.join(h for _, h in COLS) + ' |', '|' + '---|' * len(COLS)]
    for r in rows:
        out.append('| ' + ' | '.join(str(r[k]) for k, _ in COLS) + ' |')
    return '\n'.join(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('before')
    p.add_argument('after')
    p.add_argument('--md', type=Path)
    p.add_argument('--label', default='')
    a = p.parse_args()
    A, B = load(a.before), load(a.after)
    ids = [i for i in A if i in B]
    groups = {}
    for i in ids:
        groups.setdefault(group_of(A[i]), []).append((A[i], B[i]))
    rows = [row(g, groups[g]) for g in sorted(groups)]
    rows.append(row('全部', [(A[i], B[i]) for i in ids]))
    lines = [f'## {a.label or Path(a.after).stem}', '', f'前：`{a.before}`  后：`{a.after}`', '', table(rows), '']
    lines.append('### 变化与失败（全部列出）')
    for i in ids:
        x, y = A[i], B[i]
        if x['ok'] and y['ok']:
            if nkeys(x) != nkeys(y) and x.get('needs_edit'):
                lines.append(f"- {i}：都成功，键 {nkeys(x)} → {nkeys(y)}；后 {' '.join(y['keys'])}")
            continue
        tag = '新成功' if y['ok'] else ('回归' if x['ok'] else '都失败')
        lines.append(f"- {i} [{tag}] 目标 `{x['target']}` 初始 `{x['initial']}`；前 ok={x['ok']} "
                     f"{x.get('reason', '')!r} 提交 {x.get('commits')}；后 ok={y['ok']} {y.get('reason', '')!r} "
                     f"提交 {y.get('commits')} 键 {' '.join(y.get('keys') or [])}")
    text = '\n'.join(lines) + '\n'
    if a.md:
        a.md.parent.mkdir(parents=True, exist_ok=True)
        a.md.write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
