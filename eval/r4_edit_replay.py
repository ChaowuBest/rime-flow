"""Replay CASES.json ([{id, keys, script}], tokens as in r3_edit_replay.py) with the R4 options.

Usage: r4_edit_replay.py CASES.json OUT.jsonl [--mode word] [--r3] [--learning] [--page-size N]
       [--set NAME=VALUE] [--lua FILE]     (--lua: another mixed_split.lua, e.g. the base one)
Each record is the one revision_replay.run_case makes, plus the processor order.
"""
import argparse
import json
from pathlib import Path

import r3_edit_replay  # noqa: F401  ('_' stands for a space in #pick:)
import r4_edit_env as e
from revision_replay import Player, run_case


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cases', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--mode', default='')
    p.add_argument('--r3', action='store_true')
    p.add_argument('--learning', action='store_true')
    p.add_argument('--page-size', type=int)
    p.add_argument('--set', action='append', default=[], metavar='NAME=VALUE')
    p.add_argument('--lua', type=Path)
    a = p.parse_args()
    if a.lua:
        e.rs.lua_source = lambda variant, tmp: a.lua.resolve()
    cases = json.loads(a.cases.read_text(encoding='utf-8'))
    with e.engine(a.mode, a.r3, learning=a.learning, page_size=a.page_size, **dict(x.split('=') for x in a.set)) as (rime, root), \
            a.out.open('w', encoding='utf-8') as out:
        player = Player(rime)
        for case in cases:
            out.write(json.dumps({**run_case(player, case), 'order': e.order(root)}, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
