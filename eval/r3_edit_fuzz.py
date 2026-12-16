"""Random revision sessions in a real librime, checked against invariants; failures shrunk.

Each trial types one input from the case sets, may pick a prefix, enters revision with
Control+r and then presses a random sequence of keys and host events (focus letters, cut key,
paging, selection, Escape, BackSpace, Control+r, host commit or clear, ascii/mixed switches,
a second session). The sequence is drawn from a fixed seed, so a trial id is a reproduction.

Invariants (checked after every event):
  cover    while revising, the pieces of mixed_input.revision cover the revised letters with no
           gap or overlap and end at the end of the input (no letter lost or doubled)
  outside  a pick in a focused span leaves every piece beyond its immediate neighbours as it was
           (letters and text); a neighbour row may move the boundary into the piece next door
           (counted as `reach`)
  pick     after a pick the sentence view shows exactly the row that was picked
  commit   a commit leaves no input behind, and a session commits at most once per sentence
  shown    space in the sentence view commits exactly the shown preedit
  session  another session's context and revision view do not change while this one works
  alive    no key raises a Lua error (run with stderr kept and grep it for lua errors)

A failing sequence is shrunk by dropping single events while the same invariant still fails.
An engine that aborts (librime throws out of a C++ call) ends its process; the trials run in
child processes, and such a trial is recorded as `crash` and the run continues with the next.

Usage: r3_edit_fuzz.py VARIANT OUT.jsonl [--seed 20261216] [--trials 300] [--steps 24]
       [--cut both] [--partial on] [--params eval/typo_main.params]
"""
import argparse
import tempfile
import json
import random
import subprocess
import sys
from pathlib import Path

import revision_bench as rb
import revision_session as rs
from revision_rime import choice_labels

BASE = '2ab55f3e7c24f9c86b0ea380090341970e413c31'
VIEW = 'mixed_input.revision'
SELECT = '1234567890'


def base_lua(variant, tmp):
    if variant == 'proto':
        return rs.PROJECT / 'lua/mixed_split.lua'
    path = Path(tmp) / 'mixed_split.base.lua'
    path.write_bytes(subprocess.run(['git', 'show', f'{BASE}:lua/mixed_split.lua'], cwd=rs.PROJECT,
                                    capture_output=True, check=True).stdout)
    return path


rs.lua_source = base_lua

EVENTS = (['#letter'] * 6 + ['apostrophe'] * 4 + ['1', '2', '3', '4', '5'] * 2 +
          ['Left', 'Right', 'Shift+Left', 'Shift+Right', 'Home', 'End', 'Tab'] +
          ['Page_Down', 'Page_Up', 'minus', 'equal', 'Down', 'Up'] +
          ['Escape'] * 2 + ['BackSpace'] * 2 + ['Control+r'] * 2 + ['space'] +
          ['#commit', '#clear', '#ascii', '#mixed_off', '#session', '#type'])


class Broken(Exception):
    def __init__(self, rule, detail):
        super().__init__(f'{rule}: {detail}')
        self.rule, self.detail = rule, detail


def parse_view(text):
    if not text:
        return None
    lines = text.split('\n')
    head = lines[0].split()
    pieces = []
    for line in lines[1:]:
        if not line:
            continue
        a, b, t = line.split('\t', 2)
        pieces.append((int(a), int(b), t))
    focus = (int(head[1]), int(head[2])) if len(head) >= 3 and head[0] == 'focus' and head[1] != '0' else None
    return {'head': lines[0], 'pieces': pieces, 'focus': focus}


class Trial:
    def __init__(self, rime, sids):
        self.rime, self.sids = rime, sids
        self.reach = 0

    def ctx(self, sid):
        return self.rime.context(sid) or {}

    def view(self, sid):
        return parse_view(self.rime.property(sid, VIEW))

    def state(self, sid):
        c = self.ctx(sid)
        return ({k: c.get(k) for k in ('input', 'preedit', 'sel', 'page_no', 'highlighted', 'candidates')},
                self.rime.property(sid, VIEW))

    def run(self, case, events, rng_letters):
        r = self.rime
        for sid in self.sids:
            r.option(sid, 'ascii_mode', False)
            r.option(sid, 'mixed_input_off', False)
            r.clear(sid)
            r.commit(sid)
        other_keys = 'nihaoshijie'
        cur, other = self.sids
        for ch in other_keys:
            r.key(other, ch)
        for ch in case['keys']:
            r.key(cur, ch)
        commits = {sid: [] for sid in self.sids}
        revised = {sid: False for sid in self.sids}
        log = []
        for n, ev in enumerate(events):
            v = self.view(cur)
            ctx = self.ctx(cur)
            watch = self.state(other)
            letters = rng_letters[n]
            key = ev
            if ev == '#letter':
                inp = ctx.get('input') or ''
                key = inp[letters % len(inp)] if inp else 'a'
            if ev == '#type':
                key = 'abcdefghijklmnopqrstuvwxyz'[letters % 26]
            if ev == '#commit':
                r.api.commit_composition(cur)
            elif ev == '#clear':
                r.clear(cur)
            elif ev == '#ascii':
                r.option(cur, 'ascii_mode', not r.option(cur, 'ascii_mode'))
            elif ev == '#mixed_off':
                r.option(cur, 'mixed_input_off', not r.option(cur, 'mixed_input_off'))
            elif ev == '#session':
                cur, other = other, cur
                log.append(ev)
                continue
            else:
                r.key(cur, key)
            log.append(key)
            commit = r.commit(cur)
            after = self.ctx(cur)
            nv = self.view(cur)
            if nv:
                revised[cur] = True
                check_cover(nv, after.get('input') or '', log)
                if v and v['focus'] and key in SELECT and commit is None and nv['pieces'] != v['pieces']:
                    if check_outside(v, nv, len(after.get('input') or '') - len(ctx.get('input') or '')):
                        self.reach += 1
                    rows = ctx.get('candidates') or []
                    at = SELECT.index(key)
                    if at < len(rows) and nv['focus'] is None:
                        shown = (after.get('preedit') or '').replace('‸', '')
                        if shown.replace(' ', '') != rows[at].replace(' ', ''):
                            raise Broken('pick', f'picked {rows[at]!r}, sentence now {shown!r}')
            if commit is not None:
                commits[cur].append(commit)
                if after.get('input'):
                    raise Broken('commit', f'input {after.get("input")!r} left after committing {commit!r}')
                if revised[cur] and len(commits[cur]) > 1:
                    raise Broken('commit', f'second commit {commit!r} after {commits[cur][:-1]!r}')
                if v and v['focus'] is None and key == 'space' and not v['head'].count('retype'):
                    shown = (ctx.get('preedit') or '').replace('‸', '')
                    if commit.strip() != shown.strip():
                        raise Broken('shown', f'committed {commit!r}, shown {shown!r}')
                revised[cur] = False
                commits[cur] = []
            if not after.get('input'):
                # a new sentence: type it again so the trial keeps going
                for ch in case['keys']:
                    r.key(cur, ch)
            if self.state(other) != watch:
                raise Broken('session', f'other session changed after {key!r}')
        return log


def check_cover(v, inp, log):
    ps = v['pieces']
    if not ps:
        raise Broken('cover', 'no pieces')
    for (a1, b1, _), (a2, b2, _) in zip(ps, ps[1:]):
        if b1 != a2:
            raise Broken('cover', f'gap or overlap {a1}-{b1} / {a2}-{b2}')
    if any(a >= b for a, b, _ in ps):
        raise Broken('cover', f'empty piece in {ps}')
    if ps[-1][1] != len(inp):
        raise Broken('cover', f'pieces end at {ps[-1][1]}, input has {len(inp)} letters')


def check_outside(v, nv, delta):
    """Pieces left of the focus stay put; pieces right of it move by the change in input
    length (a retyped span may be shorter or longer) and keep their text.

    A neighbour row moves the boundary between the focus and the piece next to it, so that
    one piece on each side may change; the `pick` rule then checks that the sentence is the
    row that was shown. Pieces beyond those neighbours never change. Returns True when a
    neighbour changed (counted as `reach` in the run summary)."""
    i, j = v['focus']
    old = v['pieces']
    lo, hi = old[i - 1][0], old[j - 1][1]
    lo2 = old[i - 2][0] if i >= 2 else lo
    hi2 = old[j][1] if j < len(old) else hi
    keep = [p for p in old if p[1] <= lo2] + [(a + delta, b + delta, t) for a, b, t in old if a >= hi2]
    now = [p for p in nv['pieces'] if p[1] <= lo2 or p[0] >= hi2 + delta]
    if keep != now:
        raise Broken('outside', f'focus {i}-{j} [{lo},{hi}) changed {keep} -> {now}')
    near = [p for p in old if p[1] <= lo] + [(a + delta, b + delta, t) for a, b, t in old if a >= hi]
    return near != [p for p in nv['pieces'] if p[1] <= lo or p[0] >= hi + delta]


def draw(seed, steps):
    rng = random.Random(seed)
    n = rng.randint(4, steps)
    return [rng.choice(EVENTS) for _ in range(n)] + ['space'], [rng.randrange(1 << 16) for _ in range(n + 1)]


def attempt(trial, case, events, letters):
    try:
        trial.run(case, events, letters)
        return None
    except Broken as e:
        return e


def shrink(trial, case, events, letters, rule):
    changed = True
    while changed:
        changed = False
        for k in range(len(events)):
            ev2, le2 = events[:k] + events[k + 1:], letters[:k] + letters[k + 1:]
            e = attempt(trial, case, ev2, le2)
            if e and e.rule == rule:
                events, letters, changed = ev2, le2, True
                break
    return events, letters


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('variant', choices=('base', 'proto'))
    p.add_argument('out', type=Path)
    p.add_argument('--seed', type=int, default=20261216)
    p.add_argument('--trials', type=int, default=300)
    p.add_argument('--steps', type=int, default=24)
    p.add_argument('--cut', default='both')
    p.add_argument('--early', default='off', choices=('on', 'off'),
                   help='mixed_input/revise_cut_early: on puts the new rows before the host rows of page 1')
    p.add_argument('--partial', default='on')
    p.add_argument('--params', type=Path)
    p.add_argument('--lib', type=Path)
    p.add_argument('--env', type=Path)
    p.add_argument('--start', type=int, default=0)
    p.add_argument('--child', action='store_true', help=argparse.SUPPRESS)
    a = p.parse_args()
    if not a.child:
        with tempfile.TemporaryDirectory() as tmp:
            return parent(a, Path(tmp) / 'trials.jsonl')
    import r3_edit_bench as rb3
    cases = rb3.load('all', None) + rb3.load('r3', str(rs.PROJECT / 'eval/r3_edit_cases.json'))
    settings = ''
    if a.variant == 'proto':
        settings = (f"\nmixed_input:\n  revise_cut: {a.cut}\n"
                    f"  revise_partial: {'true' if a.partial == 'on' else 'false'}\n"
                    f"  revise_cut_early: {'true' if a.early == 'on' else 'false'}\n")
    kwargs = {'lib': a.lib, 'prepare': rb.no_learning, 'settings': settings, 'params': a.params}
    if a.env:
        kwargs['env'] = a.env
    found = {}
    with rs.engine('proto' if a.variant == 'proto' else 'base_lua', **kwargs) as (rime, root), \
            a.out.open('w', encoding='utf-8') as out:
        trial = Trial(rime, [rime.session(), rime.session()])
        for t in range(a.start, a.trials):
            seed = a.seed * 1000 + t
            rng = random.Random(seed)
            case = rng.choice(cases)
            events, letters = draw(seed + 7, a.steps)
            trial.reach = 0
            e = attempt(trial, case, events, letters)
            row = {'trial': t, 'seed': seed, 'case': case['id'], 'events': len(events), 'ok': e is None,
                   'reach': trial.reach}
            if e:
                small, sl = shrink(trial, case, events, letters, e.rule)
                e2 = attempt(trial, case, small, sl)
                row.update(rule=e.rule, detail=e.detail, minimal=small, minimal_letters=sl,
                           minimal_detail=e2 and e2.detail)
                found.setdefault(e.rule, 0)
                found[e.rule] += 1
            out.write(json.dumps(row, ensure_ascii=False) + '\n')
            out.flush()
    print(json.dumps(found), file=sys.stderr)


def parent(a, part):
    """Run the trials in child processes; a child that dies marks its current trial a crash."""
    rest = []
    for k in ('seed', 'trials', 'steps', 'cut', 'early', 'partial', 'params', 'lib', 'env'):
        v = getattr(a, k)
        if v is not None:
            rest += [f'--{k}', str(v)]
    rows, start = [], a.start
    while start < a.trials:
        part.unlink(missing_ok=True)
        cmd = [sys.executable, '-B', __file__, a.variant, str(part), *rest, '--child', '--start', str(start)]
        proc = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace')
        done = [json.loads(x) for x in part.read_text(encoding='utf-8').splitlines()] if part.exists() else []
        rows += done
        nxt = done[-1]['trial'] + 1 if done else start
        if proc.returncode != 0 and nxt < a.trials:
            tail = [x for x in (proc.stderr or '').strip().splitlines() if x][-2:]
            rows.append({'trial': nxt, 'seed': a.seed * 1000 + nxt, 'ok': False, 'rule': 'crash',
                         'detail': ' | '.join(tail)})
            nxt += 1
        if nxt <= start:
            raise RuntimeError('trial runner made no progress')
        start = nxt
    part.unlink(missing_ok=True)
    found = {}
    for r in rows:
        if not r['ok']:
            found[r['rule']] = found.get(r['rule'], 0) + 1
    with a.out.open('w', encoding='utf-8') as out:
        for r in rows:
            out.write(json.dumps(r, ensure_ascii=False) + '\n')
        out.write(json.dumps({'summary': True, 'variant': a.variant, 'seed': a.seed, 'trials': a.trials,
                              'start': a.start, 'cut': a.cut, 'partial': a.partial,
                              'params': str(a.params) if a.params else None, 'failures': found}) + '\n')
    print(json.dumps(found), file=sys.stderr)


if __name__ == '__main__':
    main()
