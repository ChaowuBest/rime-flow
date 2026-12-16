"""revision_replay.py with the study's base Lua available as a variant.

  base_lua   the plugin's Lua at the base commit of this study (git show, never the tree)
  proto      lua/mixed_split.lua in the work tree (as in revision_replay.py)
  base       no plugin (as in revision_replay.py)

Same script tokens, output and options as revision_replay.py, except that in #pick:TEXT an
underscore stands for a space (tokens are split on spaces), so #pick:VS_Code picks "VS Code".
Usage: r3_edit_replay.py VARIANT CASES.json OUT.jsonl [--settings YAML] [--lib --env --shared]
"""
import sys

import revision_replay as rr
import revision_session as rs
import r3_edit_bench  # noqa: F401  (installs the base_lua source for every non-proto variant)


_step = rr.Player.step


def step(self, token):
    if token.startswith('#pick:'):
        token = token.replace('_', ' ')
    return _step(self, token)


rr.Player.step = step


def main():
    argv = sys.argv[1:]
    if argv and argv[0] == 'base_lua':
        # revision_replay accepts b1; with r3_edit_bench loaded, b1 would be the older b1 Lua,
        # so route base_lua through a private name that maps to the study's base commit.
        rs.lua_source = lambda variant, tmp: r3_edit_bench.base_lua('base', tmp)
        argv[0] = 'b1'
    sys.argv[1:] = argv
    rr.main()


if __name__ == '__main__':
    main()
