"""Turn revision_bench.py records into the tables of the report.

    python revision_bench_report.py BENCH_DIR > tables.md

BENCH_DIR holds {dev,indep}-{b1,proto}-{strict,loose}.jsonl. Every key count here is a simulated
key cost: an oracle that knows the target and the menus presses the fewest keys it finds, so a
real user pays at least this much. A failed case stays in the denominator; in the key columns it
counts as worse than any success, so a P95 reads "失败" once more than 5% of the cases fail.
"""
import json
import math
import sys
from pathlib import Path

VARIANTS = (('b1', 'B1（基线）'), ('proto', '原型'))
GROUPS = (
    ('全部', lambda r: True),
    ('需要改的', lambda r: r.get('needs_edit')),
    ('句首', lambda r: 'start' in r['tags']),
    ('句中', lambda r: 'middle' in r['tags']),
    ('句尾', lambda r: 'end' in r['tags']),
    ('重复词', lambda r: 'repeat' in r['tags']),
    ('连续两个英文', lambda r: 'two-english' in r['tags']),
    ('已选前缀', lambda r: 'prefix' in r['tags']),
    ('中文同音', lambda r: 'homophone' in r['tags'] and r.get('needs_edit')),
    ('错字母', lambda r: 'letters' in r['tags'] or 'typo' in r['tags']),
    ('大小写', lambda r: 'case' in r['tags']),
    ('63/64/65 字母', lambda r: 'length' in r['tags']),
    ('对照（不该动）', lambda r: 'control' in r['tags']),
)


def load(folder, name):
    path = Path(folder) / f'{name}.jsonl'
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line]


def quantile(values, q):
    """Nearest-rank quantile; inf stands for a failed case."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


def fmt(v):
    if v is None:
        return '—'
    if v == math.inf:
        return '失败'
    return f'{v:g}' if isinstance(v, (int, float)) else str(v)


def extra_keys(r):
    """Keys beyond the one that confirms; inf for a failure."""
    return len(r['keys']) - 1 if r['ok'] else math.inf


def row(rows):
    n = len(rows)
    ok = sum(r['ok'] for r in rows)
    extra = [extra_keys(r) for r in rows]
    pages = [r['pages'] for r in rows]
    cancels = [r['cancel_ok'] for r in rows if r.get('cancel_ok') is not None]
    return {
        'n': n,
        'ok': f'{ok}/{n}',
        'extra_med': fmt(quantile(extra, 0.5)),
        'extra_p95': fmt(quantile(extra, 0.95)),
        'pages': sum(pages),
        'reselected': sum(r.get('reselected') or 0 for r in rows),
        'unrelated': sum(r.get('unrelated') or 0 for r in rows),
        'premature': sum(r.get('premature') or 0 for r in rows),
        'cancel': (f"{sum(c['exact'] for c in cancels)}/{len(cancels)}"
                   f" ({sum(c['text'] for c in cancels)})") if cancels else '—',
        'fallback': sum(bool(r.get('fallback')) for r in rows),
    }


HEAD = ('| 类别 | 方案 | 成功 | 额外按键中位 | 额外按键 P95 | 翻页 | 重选未变的词 | 改坏无关字 '
        '| 提前上屏 | 撤销完全复原（文字未变） | 退回 B1 |\n'
        '|---|---|---|---|---|---|---|---|---|---|---|')


def table(folder, which, compare):
    lines = [HEAD]
    data = {v: load(folder, f'{which}-{v}-{compare}') for v, _ in VARIANTS}
    for title, pred in GROUPS:
        for v, label in VARIANTS:
            rows = [r for r in data[v] if pred(r)]
            if not rows:
                continue
            c = row(rows)
            lines.append(f"| {title} | {label} | {c['ok']} | {c['extra_med']} | {c['extra_p95']} "
                         f"| {c['pages']} | {c['reselected']} | {c['unrelated']} | {c['premature']} "
                         f"| {c['cancel']} | {c['fallback']} |")
    return '\n'.join(lines)


def failures(folder, which, compare):
    out = []
    for v, label in VARIANTS:
        for r in load(folder, f'{which}-{v}-{compare}'):
            if not r['ok']:
                got = r['commits'][-1] if r['commits'] else '（未上屏）'
                out.append(f"| {label} | {r['id']} | {r['initial']} | {r['target']} | {got} "
                           f"| {r['reason'][:60]} |")
    if not out:
        return '（无）'
    return '| 方案 | 用例 | 首选整句 | 目标 | 实际上屏 | 停在哪 |\n|---|---|---|---|---|---|\n' + '\n'.join(out)


def latency(folder):
    lines = ['| 方案 | 打字按键数 | 打字 P50 ms | 打字 P95 ms | 改词按键数 | 改词 P50 ms | 改词 P95 ms |',
             '|---|---|---|---|---|---|---|']
    for v, label in VARIANTS:
        typing, edit = [], []
        for which in ('dev', 'indep'):
            for r in load(folder, f'{which}-{v}-strict'):
                typing += r.get('ms_typing') or []
                edit += r.get('ms_edit') or []
        lines.append(f'| {label} | {len(typing)} | {fmt(round(quantile(typing, .5), 2))} '
                     f'| {fmt(round(quantile(typing, .95), 2))} | {len(edit)} '
                     f'| {fmt(round(quantile(edit, .5), 2))} | {fmt(round(quantile(edit, .95), 2))} |')
    return '\n'.join(lines)


def main():
    folder = sys.argv[1]
    parts = []
    for which, name in (('dev', '开发集（28 句合成用例）'), ('indep', '独立样本（tech 留出 59 句）')):
        for compare, cname in (('strict', '严格：逐字相同，含空格与大小写'),
                               ('loose', '宽松：同项目 top-1，忽略空格与英文大小写')):
            parts.append(f'### {name}，{cname}\n\n{table(folder, which, compare)}\n\n'
                         f'未成功的用例：\n\n{failures(folder, which, compare)}\n')
    parts.append('### 每键耗时（真实 librime，本机 Linux，严格口径两集合并）\n\n' + latency(folder) + '\n')
    sys.stdout.write('\n'.join(parts))


if __name__ == '__main__':
    main()
