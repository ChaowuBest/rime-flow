"""Print revision_replay.py traces as Markdown tables: one row per key.

    python revision_trace_md.py TRACE.jsonl [...] > trace.md
"""
import json
import sys


def cell(text):
    return (text or '').replace('|', '\\|') or ' '


def main():
    for path in sys.argv[1:]:
        for line in open(path, encoding='utf-8'):
            r = json.loads(line)
            print(f"## {r['id']}（{r['variant']}，librime {r['librime']}）\n")
            print('| # | 按键 | 输入框 | 高亮 | 本页候选 | 上屏 | 耗时 ms |')
            print('|---|---|---|---|---|---|---|')
            n = 0
            for ev in r['trace']:
                if ev['token'] is None or len(ev['token']) == 1 and ev['token'].islower() and not n:
                    continue  # the typed sentence itself
                n += 1
                rows = ' / '.join(c.strip() for c in ev.get('candidates') or [])
                commit = ev.get('commit') or ''
                print(f"| {n} | {cell(ev['token'])} | {cell(ev['preedit'])} | {ev['highlighted']} "
                      f"| {cell(rows)} | {cell(commit)} | {ev['ms']} |")
            print(f"\n上屏 {len(r['commits'])} 次：{r['commits']}\n")


if __name__ == '__main__':
    main()
