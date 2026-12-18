"""Round 4 learning laboratory: isolated Wanxiang boxes that survive engine restarts.

A box is a private copy of `.work/env/stock` (workspace.private_copy, no user records) with a
`wanxiang.custom.yaml` that sets the spelling rules, the six-row menu, the host user dictionary
and optionally the plugin. librime initialises once per process, so every boot of a box runs in
its own child process; the box directory persists between boots, which is what a restart is.

A child gets a JSON plan of steps and prints one JSON line per step. Steps pick candidates by
their text at the position they have now; a candidate number is never reused between steps.
"""
import argparse
import contextlib
import json
import os
import shutil
import subprocess
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from revision_rime import Rime, default_library  # noqa: E402
from revision_session import NATIVE  # noqa: E402
from revision_replay import Player  # noqa: E402
from workspace import PROJECT, SCHEMA, private_copy  # noqa: E402

sys.path.insert(0, str(PROJECT))
from tools import install as plugin  # noqa: E402

NL = '      - wanxiang_algebra:/模糊音_nl\n'
PARAMS = PROJECT / 'eval/r3_typo_params/cand.params'
R3 = '  mixed_input/revise_cut: both\n  mixed_input/revise_partial: true\n'


RECENT = {'engine/filters/+': '[lua_filter@*mixed_recent]'}


def custom_text(nl=True, plugin_on=True, host=True, profile='stock', extra='', lines=None, recent=None):
    """wanxiang.custom.yaml of a box. `lines` replaces the plugin's registration lines.

    `recent` is None for no recent-choice layer, else the settings text added with it."""
    text = ('patch:\n  menu/page_size: 6\n'
            '  speller/algebra:\n    __patch:\n      - wanxiang_algebra:/base/全拼\n'
            + (NL if nl else '') + '      - wanxiang_algebra:/26jian\n')
    if not host:
        text += '  translator/enable_user_dict: false\n'
    if profile == 'r3':
        text += R3
    text += extra
    if recent is not None:
        text += ('' if 'mixed_input/recent:' in recent else '  mixed_input/recent: true\n') + recent
    lines = (lines or plugin.LINES) if plugin_on else {}
    # Once the installer registers the layer behind mixed_hooks (integration.patch), use that.
    wired = any('mixed_hooks*R' in v for v in lines.values())
    reg = {**lines, **(RECENT if recent is not None and not wired else {})}
    if reg:
        text = plugin.add_block(text, reg)
    return text


def fill(root, *, nl=True, plugin_on=True, host=True, profile='stock', extra='', files=None, lines=None,
         recent=None, recent_lua=None):
    """Write the box configuration and plugin files. Nothing is deployed here.

    `recent_lua` is the text of lua/mixed_recent.lua for this box (a patched copy), else the file."""
    if any(p.is_dir() for p in root.rglob('*.userdb')) or (root / 'user.yaml').exists():
        raise SystemExit('the copy contains user records')
    (root / 'wanxiang.custom.yaml').write_text(custom_text(nl, plugin_on, host, profile, extra, lines, recent),
                                               encoding='utf-8', newline='\n')
    if plugin_on:
        sources = plugin.plan(None)
        # The isolated 5.4 test host uses the Weasel filename even on Linux.
        del sources[f'mixed-input/{plugin.NATIVE}']
        sources['mixed-input/rime_mixed_input.dll'] = NATIVE
        for name, src in {**sources, **(files or {})}.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, root / name)
        if profile == 'r3':
            shutil.copyfile(PARAMS, root / 'mixed-input/segment.params')
    if recent is not None:
        lua = recent_lua or (PROJECT / 'lua/mixed_recent.lua').read_text(encoding='utf-8')
        (root / 'lua').mkdir(exist_ok=True)
        (root / 'lua/mixed_recent.lua').write_text(lua, encoding='utf-8', newline='\n')
        (root / 'mixed-input').mkdir(exist_ok=True)


@contextlib.contextmanager
def box(**kw):
    """Yield the root of a fresh configured box; deleted afterwards."""
    with private_copy(PROJECT / '.work/env/stock') as root:
        fill(root, **kw)
        yield root


def boot(root, plan, deploy=False, timeout=600):
    """Run `plan` in a new process on `root`; return its rows. One call is one engine start."""
    cmd = [sys.executable, '-X', 'utf8', '-B', __file__, '--child', str(root)] + (['--deploy'] if deploy else [])
    env = {**os.environ, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
    run = subprocess.run(cmd, input=json.dumps(plan, ensure_ascii=False), capture_output=True,
                         encoding='utf-8', errors='replace', timeout=timeout, env=env)
    if run.returncode:
        raise RuntimeError(f'child failed ({run.returncode}): {run.stderr[-2000:]}')
    return [json.loads(x) for x in run.stdout.splitlines() if x.startswith('{')]


class Box(Player):
    """A Player that finds candidates by text and pages through the menu like a person."""

    def reset(self):
        # Only the current session; Player.reset would also switch back to session 1.
        self.rime.clear(self.current)
        self.rime.commit(self.current)

    def menu(self, keys, pages=1):
        self.reset()
        self.typed(keys)
        rows = []
        for _ in range(pages):
            st = self.state()
            rows += [r.strip() for r in st.get('candidates') or []]
            if st.get('last_page') or not self.rime.key(self.current, 'Page_Down'):
                break
        self.reset()
        return rows

    def typed(self, keys):
        for ch in keys:
            self.rime.key(self.current, ch)

    def pick(self, keys, text, pages=3, via='digit'):
        """Type `keys`, page until `text` shows, choose it. Returns (absolute index, commit)."""
        self.reset()
        self.typed(keys)
        for page in range(pages):
            st = self.state()
            # Wanxiang may put a space before an English candidate; it is the same row.
            rows = [r.strip() for r in st.get('candidates') or []]
            if text in rows:
                i = rows.index(text)
                key = 'space' if via == 'space' and i == 0 and page == 0 else str(i + 1)
                if via == 'space' and key != 'space':
                    break
                self.rime.key(self.current, key)
                commit = self.rime.commit(self.current)
                self.reset()
                return page * (st.get('page_size') or 6) + i, commit
            if st.get('last_page') or not self.rime.key(self.current, 'Page_Down'):
                break
        self.reset()
        return None, None


def loose(text):
    return ''.join(text.split()).lower()


def run_plan(rime, plan):
    b = Box(rime)
    for step in plan:
        op = step['op']
        if op == 'menu':
            yield {'op': op, 'keys': step['keys'], 'rows': b.menu(step['keys'], step.get('pages', 1))}
        elif op == 'pick':
            i, commit = b.pick(step['keys'], step['text'], step.get('pages', 3), step.get('via', 'digit'))
            yield {'op': op, 'keys': step['keys'], 'text': step['text'], 'index': i, 'commit': commit}
        elif op == 'train':
            # Choose `text` `n` times, each time where it is now.
            got = []
            for _ in range(step['n']):
                i, commit = b.pick(step['keys'], step['text'], step.get('pages', 3))
                got.append([i, commit])
            yield {'op': op, 'keys': step['keys'], 'text': step['text'], 'picks': got}
        elif op == 'until':
            # Choose `text` until it leads the menu; stop at `cap` choices.
            n, trail = 0, []
            while True:
                rows = b.menu(step['keys'])
                trail.append(rows[:3])
                if rows and rows[0] == step['text']:
                    break
                if n >= step['cap']:
                    n = None
                    break
                i, commit = b.pick(step['keys'], step['text'], step.get('pages', 3))
                if (commit or '').strip() != step['text']:
                    yield {'op': op, 'error': f'could not choose {step["text"]}', 'index': i, 'commit': commit}
                    return
                n += 1
            yield {'op': op, 'keys': step['keys'], 'text': step['text'], 'n': n, 'trail': trail[-3:]}
        elif op == 'use':
            # One use of `keys` meaning `text`: space when it leads, else its row. With `slip`
            # (0..1) the user first commits the neighbouring row by mistake, then does it again.
            rows = b.menu(keys := step['keys'], step.get('pages', 3))
            i = rows.index(step['text']) if step['text'] in rows else None
            slipped = None
            if i is not None and step.get('slip') is not None:
                # Meaning space, a stray digit takes the second row.
                j = 1 if i == 0 else i - 1 if step['slip'] < 0.5 or i + 1 >= len(rows) else i + 1
                slipped = b.pick(keys, rows[j], step.get('pages', 3))[1]
            # Select key 1 on the first row is the same default choice as space.
            got = b.pick(keys, step['text'], step.get('pages', 3))[1] if i is not None else None
            yield {'op': op, 'keys': keys, 'text': step['text'], 'index': i, 'slipped': slipped, 'commit': got}
        elif op == 'choose':
            # Commit the row that reads as `text` ignoring spaces and case; None when absent.
            want = loose(step['text'])
            rows = b.menu(step['keys'], step.get('pages', 1))
            i = next((k for k, r in enumerate(rows) if loose(r) == want), None)
            commit = b.pick(step['keys'], rows[i], step.get('pages', 1))[1] if i is not None else None
            yield {'op': op, 'keys': step['keys'], 'index': i, 'first': rows[0] if rows else None, 'commit': commit}
        elif op == 'time':
            # Milliseconds per key: processing it and reading the context, nothing committed.
            b.reset()
            ms = []
            for ch in step['keys']:
                t = time.perf_counter_ns()
                rime.key(b.current, ch)
                rime.context(b.current)
                ms.append((time.perf_counter_ns() - t) / 1e6)
            b.reset()
            yield {'op': op, 'keys': step['keys'], 'ms': ms}
        elif op == 'probe':
            # First rows of each input with the layer on and with the runtime switch off.
            out = {}
            for keys in step['keys']:
                on = b.menu(keys)[:3]
                rime.option(b.current, 'mixed_recent_off', True)
                off = b.menu(keys)[:3]
                rime.option(b.current, 'mixed_recent_off', False)
                out[keys] = [on, off]
            yield {'op': op, 'menus': out}
        elif op == 'script':
            # Key tokens of revision_replay; records commits and the final state.
            b.reset()
            commits = []
            for token in ([f"#type:{step['keys']}"] if step.get('keys') else []) + step['events']:
                for ev in b.step(token):
                    if 'commit' in ev:
                        commits.append(ev['commit'])
                    if 'error' in ev:
                        commits.append({'error': ev['error']})
            st = b.state()
            yield {'op': op, 'id': step.get('id'), 'commits': commits, 'input': st.get('input'),
                   'rows': st.get('candidates')}
        elif op == 'session':
            # A new session, as when a window gets focus for the first time.
            old = b.current
            b.sessions = {k: v for k, v in b.sessions.items() if v != old}
            rime.close(old)
            b.sessions[step.get('n', 1)] = rime.session()
            b.use(step.get('n', 1))
            yield {'op': op}
        elif op == 'switch':
            b.use(step['n'])
            yield {'op': op, 'n': step['n']}
        else:
            raise SystemExit(f'unknown step {op}')


def child(root, deploy):
    plan = json.loads(sys.stdin.read())
    rime = Rime(default_library(), root)
    try:
        if deploy:
            rime.deploy()
            compiled = (root / SCHEMA).read_text(encoding='utf-8')
            print(json.dumps({'op': 'deploy', 'plugin': 'mixed_hooks*P' in compiled,
                              'recent': 'mixed_hooks*R' in compiled or 'lua_filter@*mixed_recent' in compiled, 'nl': 'derive/^l/n' in compiled}))
        for row in run_plan(rime, plan):
            print(json.dumps(row, ensure_ascii=False), flush=True)
    finally:
        rime.finalize()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--child', type=Path, required=True)
    p.add_argument('--deploy', action='store_true')
    a = p.parse_args()
    child(a.child, a.deploy)
