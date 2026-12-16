"""Random plain-key editing sessions in a real librime, checked after every key; failures shrunk.

A trial types one sentence and presses keys a person might: arrows, Home, End, digits, paging,
letters, BackSpace, Escape, punctuation, space, and now and then Control+r, a forced commit, a
clear, a mode switch or the other session. The sequence comes from the seed and the trial number.

Rules
  cover    during a revision the pieces cover the letters without gap or overlap
  letter   outside the focus a letter typed at the end is never lost; in a focus it goes into that word
  word     a letter or BackSpace on an unchanged word changes the letters at the end of that word
  erase    BackSpace at the end of the letters changes something (punctuation is the host's affair)
  keep     after typing on from a changed sentence, its text stays in front until a pick, undo,
           Escape, clear, commit or '' (Wanxiang then rewrites all letters, picked parts included)
  same     End from a walk that changed nothing gives back the exact menu it started from
  shown    a space that ends the sentence commits what was shown, once, and leaves no letters
  idle     with nothing composed, caret keys, space, BackSpace and Return go to the application
  exit     from the last state a few Escapes leave the revision, and the box still takes `ni` space
  session  the other session does not change
  alive    no key makes librime log a Lua error

Usage: r4_edit_fuzz.py OUT.jsonl [--seed N] [--trials 300] [--steps 30] [--mode word] [--r3]
       [--set NAME=VALUE]
"""
import argparse
import contextlib
import json
import os
import random
import sys
import tempfile
from pathlib import Path

import revision_bench as rb
import r4_edit_env as env4
from perf_lock import bench_lock
from r3_edit_fuzz import VIEW, Broken, check_cover, parse_view

EVENTS = (['Left'] * 10 + ['Right'] * 6 + ['Home', 'End', 'End'] + ['1', '2', '3', '4', '5', '6'] * 2 +
          ['Page_Down'] * 2 + ['Page_Up', 'Down', 'Down', 'Up', 'minus', 'equal'] + ['#letter'] * 10 + ['BackSpace'] * 5 +
          ['Delete'] + ['Escape'] * 3 + ['comma', '/', 'apostrophe', 'Return'] + ['space'] * 3 +
          ['Control+r', 'Tab', 'Shift+Left', 'Shift+Right', 'A'] + ['#commit', '#clear', '#ascii', '#mixed_off', '#session', '#session'])
IDLE = {'Left', 'Right', 'Home', 'End', 'BackSpace', 'space', 'Return', 'Escape', 'Page_Down', 'Page_Up'}
LETTERS = 'nihaowdeszgj'


class Tail:
    """Reads what was appended to a file whose descriptor is shared with the writer."""

    def __init__(self, f):
        self.fd, self.at = f.fileno(), 0
        self.keep = f

    def read(self):
        size = os.fstat(self.fd).st_size
        if size == self.at:
            return ''
        os.lseek(self.fd, self.at, os.SEEK_SET)
        data = os.read(self.fd, size - self.at)
        os.lseek(self.fd, 0, os.SEEK_END)
        self.at = size
        return data.decode('utf-8', 'replace')


def draw(rng):
    """One random key, or every fourth time what people do on purpose: change a word, or change a
    word and type on. Single random keys alone almost never get that far."""
    if rng.random() < 0.25:
        change = [rng.choice(['Left', 'Left', 'Right'])] * rng.randint(1, 4) + [rng.choice('2345')]
        return change + [rng.choice(LETTERS) for _ in range(rng.randint(0, 3))]
    ev = rng.choice(EVENTS)
    return [rng.choice(LETTERS) if ev == '#letter' else ev]


def bare(text):
    return (text or '').replace('〔', '').replace('〕', '').replace('‸', '')


class Trial:
    def __init__(self, rime, sids, errors):
        self.rime, self.sids, self.errors = rime, sids, errors

    def complaint(self):
        """What the engine wrote to its error log since the last call."""
        return self.errors.read().strip()

    def look(self, sid):
        ctx = self.rime.context(sid) or {}
        return ctx, parse_view(self.rime.property(sid, VIEW))

    def menu(self, ctx):
        return {k: ctx.get(k) for k in ('input', 'caret', 'preedit', 'sel', 'page_no', 'highlighted', 'candidates', 'comments')}

    def run(self, keys, events):
        r = self.rime
        self.complaint()
        for sid in self.sids:
            r.option(sid, 'ascii_mode', False)
            r.option(sid, 'mixed_input_off', False)
            r.clear(sid)
            r.commit(sid)
        cur, other = self.sids
        for ch in 'nihaoshijie':
            r.key(other, ch)
        for ch in keys:
            r.key(cur, ch)
        origin = {cur: None, other: None}  # menu before a walk that has changed nothing yet
        direct = {cur: False, other: False}  # this revision was entered with an arrow
        held = {cur: None, other: None}    # changed sentence that was typed past
        for ev in events:
            ctx, v = self.look(cur)
            watch = (self.menu(self.look(other)[0]), r.property(other, VIEW))
            plain = not r.option(cur, 'ascii_mode') and not r.option(cur, 'mixed_input_off')
            if ev == '#session':
                cur, other = other, cur
                continue
            taken = None
            if ev in ('#ascii', '#mixed_off'):
                name = 'ascii_mode' if ev == '#ascii' else 'mixed_input_off'
                r.option(cur, name, not r.option(cur, name))
            elif ev == '#commit':
                r.api.commit_composition(cur)
            elif ev == '#clear':
                r.clear(cur)
            else:
                taken = r.key(cur, ev)
            commit = r.commit(cur)
            now, nv = self.look(cur)
            said = self.complaint()
            if 'error' in said.lower():
                raise Broken('alive', f'{ev}: {said[-300:]}')
            inp, was = now.get('input') or '', ctx.get('input') or ''
            if nv:
                check_cover(nv, inp, None)
            if not was and ev in IDLE and taken:
                raise Broken('idle', f'{ev} taken with nothing composed')
            if commit is not None and ev in ('space', '#commit') and inp and (v or held[cur]):
                raise Broken('shown', f'{inp!r} left after {commit!r}')
            if v and ev == 'space' and commit is not None and commit != bare(ctx['preedit']):
                raise Broken('shown', f'committed {commit!r}, shown {ctx["preedit"]!r}')
            if plain and len(ev) == 1 and ev in LETTERS and was and ctx['caret'] == len(was):
                if not (v and v['focus']):
                    by_key = v and not direct[cur]
                    if not by_key and inp != was + ev and commit is None:
                        raise Broken('letter', f'{ev} after {was!r} gave {inp!r}')
                elif ' retype ' in v['head'] and direct[cur] and nv and len(nv['head']) != len(v['head']) + 1:
                    raise Broken('letter', f'{ev} not in {nv["head"]!r}')
            if ev == 'BackSpace' and plain and was.isalpha() and not v and not nv and ctx['caret'] == len(was) and self.menu(now) == self.menu(ctx):
                raise Broken('erase', f'BackSpace does nothing after {was!r}')
            if v and v['focus'] and not nv and direct[cur] and plain and commit is None \
                    and (ev == 'BackSpace' or len(ev) == 1 and ev in LETTERS):
                b = v['pieces'][v['focus'][1] - 1][1]
                if inp != (was[:b - 1] if ev == 'BackSpace' else was[:b] + ev) + was[b:]:
                    raise Broken('word', f'{ev} at {ctx["preedit"]!r} turned {was!r} into {inp!r}')
            # bookkeeping
            if ev == 'Control+r':
                direct[cur] = False
            if not v and nv and ev in ('Left', 'Right', 'Home'):
                origin[cur], direct[cur] = (self.menu(ctx) if held[cur] is None else None), True
            if v and not nv and ev == 'End' and origin[cur] and commit is None and inp and self.menu(now) != origin[cur]:
                raise Broken('same', f'{self.menu(now)} instead of {origin[cur]}')
            if ev in '123456' or ev in ('space', 'BackSpace', 'Escape', 'Delete') or len(ev) == 1 or ev.startswith('#'):
                origin[cur] = None
            if held[cur] and commit is None and inp and not nv and ev not in ('Escape', 'BackSpace', '#clear', 'apostrophe') \
                    and not bare(now['preedit']).startswith(held[cur]):
                raise Broken('keep', f'{held[cur]!r} became {now["preedit"]!r} after {ev}')
            if v and not nv and not v['focus'] and plain and direct[cur] and len(ev) == 1 and ev in LETTERS and inp:
                shown = bare(ctx['preedit'])
                held[cur] = shown if bare(now['preedit']).startswith(shown) else None
                # an unchanged sentence is read again as a whole, so only a changed one must stay
            elif nv or commit is not None or not inp or ev in ('Escape', 'BackSpace', '#clear', 'apostrophe'):
                held[cur] = None
            if (self.menu(self.look(other)[0]), r.property(other, VIEW)) != watch:
                raise Broken('session', f'the other session changed after {ev}')
            if not inp:
                for ch in keys:
                    r.key(cur, ch)
                r.commit(cur)
        for sid in self.sids:
            r.option(sid, 'ascii_mode', False)
            r.option(sid, 'mixed_input_off', False)
        for _ in range(8):
            if not self.look(cur)[1]:
                break
            r.key(cur, 'Escape')
        else:
            raise Broken('exit', 'Escape does not leave the revision')
        r.clear(cur)
        r.commit(cur)
        for ch in 'ni':
            r.key(cur, ch)
        r.key(cur, 'space')
        if (r.commit(cur) or '') not in ('你', '呢', '泥', '尼') or (self.look(cur)[0].get('input') or ''):
            raise Broken('exit', 'the box no longer takes ni + space')


def shrink(trial, keys, events, rule):
    k = 0
    while k < len(events):
        shorter = events[:k] + events[k + 1:]
        try:
            trial.run(keys, shorter)
        except Broken as e:
            if e.rule == rule:
                events = shorter
                continue
        k += 1
    return events


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('out', type=Path)
    p.add_argument('--seed', type=int, default=20261216)
    p.add_argument('--trials', type=int, default=300)
    p.add_argument('--steps', type=int, default=30)
    p.add_argument('--mode', default='word')
    p.add_argument('--r3', action='store_true')
    p.add_argument('--lua', type=Path, help='another mixed_split.lua, to see that a known fault is caught')
    p.add_argument('--set', action='append', default=[], metavar='NAME=VALUE')
    a = p.parse_args()
    cases = rb.load_cases('all') + json.loads((rb.PROJECT / 'eval/r3_edit_partial_heldout.json').read_text(encoding='utf-8'))
    if a.lua:
        env4.rs.lua_source = lambda variant, tmp: a.lua.resolve()
    bad = 0
    lock = contextlib.nullcontext() if os.environ.get('R4_LOCK_HELD') else bench_lock()
    with lock, env4.engine(a.mode, a.r3, **dict(x.split('=') for x in a.set)) as (rime, _), a.out.open('w', encoding='utf-8') as out:
        log = tempfile.TemporaryFile('w+', encoding='utf-8', errors='replace')
        os.dup2(log.fileno(), 2)
        reader = open(os.dup(log.fileno()), encoding='utf-8', errors='replace')
        trial = Trial(rime, [rime.session(), rime.session()], Tail(reader))
        for n in range(a.trials):
            rng = random.Random(f'{a.seed}:{n}')
            keys = rng.choice(cases)['keys']
            events = []
            while len(events) < a.steps:
                events += draw(rng)
            row = {'trial': n, 'seed': a.seed, 'keys': keys, 'ok': True}
            try:
                trial.run(keys, events)
            except Broken as e:
                bad += 1
                small = shrink(trial, keys, events, e.rule)
                detail = str(e)
                try:
                    trial.run(keys, small)
                except Broken as e2:
                    detail = str(e2)
                row.update(ok=False, rule=e.rule, detail=detail, events=' '.join(small))
                print(json.dumps(row, ensure_ascii=False), flush=True)
            out.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(f'{a.trials} trials, {bad} failed')
    sys.exit(bool(bad))


if __name__ == '__main__':
    main()
