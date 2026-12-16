"""Key-by-key table of what a window would show: preedit with its selection, page, commit.

Usage: r4_edit_trace.py [--mode MODE] [--r3] [--variant proto|b1|base] [--learning] KEYS EVENTS...
Each EVENTS argument is one run of space separated tokens, as in revision_replay.py.
"""
import argparse

import r3_edit_replay  # noqa: F401  ('_' stands for a space in #pick:)
import r4_edit_env as e
from revision_replay import Player


def row(ev):
    menu = ' '.join(f'{i + 1}{c or t}' for i, (t, c) in enumerate(zip(ev.get('candidates') or [], ev.get('comments') or []))) \
        if any(ev.get('comments') or []) else ' '.join(f'{i + 1}{t}' for i, t in enumerate(ev.get('candidates') or []))
    return (f"| {ev['token']} | {'插件/宿主' if ev.get('accepted', True) else '应用'} | {ev.get('preedit') or ''} | {ev.get('caret')} "
            f"| {ev.get('page_no')}:{ev.get('highlighted')} | {menu} | {ev.get('commit', '')} |" + (f" {ev['error']}" if 'error' in ev else ''))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--mode', default='')
    p.add_argument('--r3', action='store_true')
    p.add_argument('--variant', default='proto')
    p.add_argument('--learning', action='store_true')
    p.add_argument('--set', action='append', default=[], metavar='NAME=VALUE', help='one more mixed_input option')
    p.add_argument('keys')
    p.add_argument('events', nargs='+')
    a = p.parse_args()
    with e.engine(a.mode, a.r3, a.variant, a.learning, **dict(x.split('=') for x in a.set)) as (rime, root):
        print('processors:', ' > '.join(e.order(root)))
        player = Player(rime)
        for events in a.events:
            player.reset()
            for ch in a.keys:
                ev = player.key(ch)
            print(f'\n### {a.keys} · {events}\n\n| 键 | 去向 | 预编辑 | 光标 | 页:高亮 | 菜单 | 上屏 |\n|---|---|---|---|---|---|---|')
            print(row({**ev, 'token': '(打完)'}))
            for token in events.split():
                for ev in player.step(token):
                    print(row(ev) if 'error' not in ev else f"| {token} | ERROR {ev['error']} {ev['page']} |")


if __name__ == '__main__':
    main()
