"""Per-key time of typing and of plain-arrow editing, as a candidate window pays it.

One key costs RimeProcessKey, RimeGetContext and the commit read. Runs, each in its own process and
taking turns under the shared mutex (released between turns):
  base   the plugin's Lua at the fixed base commit
  off    the Lua of the work tree, revise_arrows not set
  word   the Lua of the work tree, revise_arrows: word
All type the same sentences. Then base and off play a Control+r edit, word plays the same edit
with arrows. The first pass over the sentences only warms caches and is not counted.

Usage: r4_edit_latency.py CASES.jsonl OUT.json [--rounds 3] [--limit 60]
"""
import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import r4_edit_env as env4
from perf_lock import bench_lock
from r3_edit_latency import stats

BASE = '0f2cac0fecffff5d573ea05436b21e07ec03290c'
CTRL_R = ['Control+r', 'Left', 'Left', 'Left', 'Page_Down', 'Page_Up', 'Right', '2', 'Escape']
ARROWS = ['Left', 'Left', 'Left', 'Page_Down', 'Page_Up', 'Right', '2', 'Escape']
LETTERS = ['Left', 'Left', 'BackSpace', 'e', 'End']


def worker(arm, cases, limit):
    with tempfile.TemporaryDirectory() as tmp:
        if arm == 'base':
            lua = Path(tmp) / 'base.lua'
            lua.write_bytes(subprocess.run(['git', 'show', f'{BASE}:lua/mixed_split.lua'], cwd=env4.rs.PROJECT,
                                           capture_output=True, check=True).stdout)
            env4.rs.lua_source = lambda variant, _: lua
        rows = [json.loads(x)['keys'] for x in Path(cases).read_text(encoding='utf-8').splitlines()][:limit]
        out = {'type': [], 'edit': [], 'letters': []}
        with env4.engine('word' if arm == 'word' else '') as (rime, _):
            sid = rime.session()

            def press(key, into):
                t = time.perf_counter()
                rime.key(sid, key)
                rime.context(sid)
                rime.commit(sid)
                into.append((time.perf_counter() - t) * 1000)
            for n in range(2):
                into = out if n else {k: [] for k in out}
                for keys in rows:
                    for part, script in (('edit', ARROWS if arm == 'word' else CTRL_R), ('letters', LETTERS if arm == 'word' else [])):
                        rime.clear(sid)
                        for ch in keys:
                            press(ch, into['type'])
                        for key in script:
                            press(key, into[part])
                    rime.clear(sid)
                    rime.commit(sid)
        print(json.dumps(out))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cases')
    p.add_argument('out')
    p.add_argument('--rounds', type=int, default=3)
    p.add_argument('--limit', type=int, default=60)
    p.add_argument('--arm', help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.arm:
        return worker(a.arm, a.cases, a.limit)
    runs = {k: [] for k in ('base', 'off', 'word')}
    for n in range(a.rounds):
        for arm in list(runs)[::1 if n % 2 == 0 else -1]:
            with bench_lock():
                done = subprocess.run([sys.executable, '-B', __file__, a.cases, a.out, '--arm', arm, '--limit', str(a.limit)],
                                      capture_output=True, text=True, encoding='utf-8')
            if done.returncode:
                raise SystemExit(done.stderr[-2000:])
            runs[arm].append(json.loads(done.stdout))
    res = {arm: {'all': {k: stats([x for r in rs for x in r[k]]) for k in rs[0]},
                 'rounds_p50_p95': {k: [[s['p50'], s['p95']] for r in rs if (s := stats(r[k]))] for k in rs[0]}}
           for arm, rs in runs.items()}
    Path(a.out).write_text(json.dumps(res, indent=1), encoding='utf-8')
    for arm, r in res.items():
        print(arm, r['all'])


if __name__ == '__main__':
    main()
