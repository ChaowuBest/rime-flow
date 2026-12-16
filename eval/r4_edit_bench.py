"""What changing a sentence costs a user who sees only the current menu.

The player knows the sentence it wants and what is on the screen: the preedit with its brackets and the
rows of the current page. It never asks what a later page or another focus would offer; a page it
turns in vain, or a word it walks to in vain, is paid for. (The oracle players in
revision_bench.py and r3_edit_bench.py plan with replays, so they are an upper bound.)

Arms
  native    arrows off, no revision: pieces picked from the start of the sentence, page by page
  ctrlr     Control+r, jump by first letters (+Tab) or arrows, Shift+Right to widen, then pick
  word      revise_arrows: word; only arrows, digits, PageDown, BackSpace, letters, End, Escape, space
Arms other than native fall back to Escape and native picking when the sentence cannot be
revised or a needed text is not found within --pages pages; everything pressed until then counts.

A case is {id, keys, target[, intended_keys, set, tags]}. With intended_keys the letters were
mistyped and the player corrects them first. `extra` = keys after the last letter until the
commit, minus the one space a right first sentence needs. Chords also count as physical keys.

Usage: r4_edit_bench.py ARM CASES.json|jsonl OUT.jsonl [--r3] [--compare strict|loose] [--pages 4]
"""
import argparse
import contextlib
import functools
import json
import os
import sys
from pathlib import Path

import r4_edit_env as env4
import revision_bench as rb
from build_sets import HAN, TOKEN
from perf_lock import bench_lock
from pypinyin import Style, pinyin
from revision_bench import Sim, Stop
from revision_rime import choice_labels

MAX_WALK = 40


def letter_map(target, keys):
    """{letter offset: character offset} of every place where `target` can be cut, or None.

    A Chinese character takes its pinyin (any reading) or a beginning of it (zhge for zhege);
    an English word takes its letters. The reading with the most full syllables wins.
    """
    units = []
    for m in TOKEN.finditer(target):
        for n, ch in enumerate(m.group(), m.start() + 1):
            if HAN.match(ch):
                full = {x for x in pinyin(ch, style=Style.NORMAL, heteronym=True)[0] if x.isascii()}
                units.append((n, sorted(((x[:k], k == len(x)) for x in full for k in range(1, len(x) + 1)),
                                        key=lambda o: (not o[1], -len(o[0])))))
            else:
                units.append((n, [(ch.lower(), True)]))

    @functools.lru_cache(None)
    def best(u, at):
        if u == len(units):
            return (0, ()) if at == len(keys) else None
        found = None
        for code, full in units[u][1]:
            if keys.startswith(code, at):
                rest = best(u + 1, at + len(code))
                if rest and (found is None or rest[0] + full > found[0]):
                    found = (rest[0] + full, ((at + len(code), units[u][0]),) + rest[1])
        return found
    got = best(0, 0)
    return {0: 0, **dict(got[1])} if got else None


class Player:
    def __init__(self, sim, case, arm):
        self.sim, self.case, self.arm = sim, case, arm
        self.target = ' '.join(case['target'].split())
        self.log = []
        self.letters = case.get('intended_keys') or case['keys']
        self.cuts = letter_map(self.target, self.letters)

    # what the user sees -----------------------------------------------------------------
    def shown(self):
        """The whole sentence on the screen (outside a revision, what the first row would commit)."""
        ctx = self.sim.ctx()
        rows = ctx.get('candidates') or ['']
        if self.sim.view():
            rows = [ctx['preedit'].replace('〔', '').replace('〕', '').replace('‸', '')]
            return rows[0]
        return ctx.get('preedit', '')[:ctx.get('sel', [0])[0]] + rows[0]

    def want(self, pieces, i, j):
        """Target text for the letters of pieces i..j, or None when the target has no cut there."""
        a, b = pieces[i]['a'], pieces[j]['b']
        if not self.cuts or a not in self.cuts or b not in self.cuts:
            return None
        x, y = self.cuts[a], self.cuts[b]
        return self.target[x:y].strip()

    def wrong(self, view):
        """Indices of pieces whose text differs from the target, or None when not comparable."""
        if not self.cuts or view['pieces'][-1]['b'] != len(self.letters):
            return None
        out = []
        for k, p in enumerate(view['pieces']):
            w = self.want(view['pieces'], k, k)
            if w is None or not self.sim.same(w, p['text']):
                out.append(k)
        return out

    def rows(self):
        return [self.sim.key_of(c) for c in choice_labels(self.sim.ctx())]

    # actions ----------------------------------------------------------------------------
    def walk(self, k):
        """Press arrows until piece k carries the brackets, looking only at the brackets."""
        sim = self.sim
        for _ in range(MAX_WALK):
            view = sim.view()
            at = view['focus'][0] - 1 if view else -1
            if at == k:
                return
            if at >= 0:
                sim.press('Left' if at > k else 'Right')
                continue
            # no brackets: start from the nearer end as the text looks, or from the last word
            last = self.last
            if view and last is not None:
                sim.press('Left' if k < last else 'Right')
                if k == last:  # the word itself: one step away and back
                    continue
                self.last = None
                continue
            left = self.first_wrong_left
            sim.press('Right' if left else 'Left')
            if not sim.view():
                raise Stop('arrow not taken')
        raise Stop('walk too long')

    def pick(self, wanted):
        """Page forward until a row shows one of `wanted`; every page turned is paid for."""
        sim, want = self.sim, [sim_key for sim_key in wanted if sim_key]
        for page in range(self.pages):
            rows = self.rows()
            for w in want:
                if w in rows:
                    sim.press(rb.SELECT[rows.index(w)])
                    self.log.append(f'page{page + 1}')
                    return True
            if sim.ctx().get('last_page') or page == self.pages - 1:
                break
            sim.press('Page_Down')
        return False

    def focus(self, view, k):
        if self.arm == 'ctrlr':
            rb.jump(self.sim, view, self.sim.ctx()['input'], k)
        else:
            self.walk(k)

    def fix_letters(self):
        """Correct the one stretch of mistyped letters at the word that holds it."""
        sim, inp, new = self.sim, self.sim.ctx()['input'], self.letters
        a, b, a2, b2 = rb.letter_edit(inp, new)
        view = sim.view()
        pieces = view['pieces'] if view else self.pieces
        # The word whose end is nearest after the mistake; one letter missing at a word's end
        # belongs to the word before it.
        k = next((k for k, p in enumerate(pieces) if p['a'] < b <= p['b'] or (a == b and p['a'] < a <= p['b'])), 0)
        self.first_wrong_left = k < len(pieces) / 2
        self.focus({'pieces': pieces}, k)
        p = pieces[k]
        back = p['b'] - a
        if a < p['a'] and self.arm == 'ctrlr':  # letters are kept inside one word there
            raise Stop('mistake crosses a word')
        tail = inp[b:p['b']]
        if back == 0:                       # letters are missing after this word
            for ch in new[a2:b2]:
                sim.press(ch)
        else:
            for _ in range(back):
                sim.press('BackSpace')
            for ch in new[a2:b2] + tail:
                sim.press(ch)
        if self.arm == 'ctrlr':
            fixed = {'pieces': [{'a': p['a'], 'b': p['b'] + len(new) - len(inp)}]}
            w = self.want(fixed['pieces'], 0, 0)
            if not w or not self.pick([sim.key_of(w)]):
                # take the first reading; the neighbours are looked at next
                sim.press('1')
            self.last = k
        else:
            sim.press('End')
            self.last = None

    def play(self, pages):
        sim, self.pages = self.sim, pages
        self.last, self.first_wrong_left = None, False
        if sim.same(self.shown(), self.target) and not self.case.get('intended_keys'):
            sim.press('space')
            return
        if self.arm == 'native':
            rb.MAX_PAGES = pages
            rb.play_b1(sim, self.case, self.target)
            return
        page = [sim.key_of(c) for c in sim.ctx().get('candidates') or []]
        if not self.case.get('intended_keys') and sim.key_of(self.target) in page:
            sim.press(rb.SELECT[page.index(sim.key_of(self.target))])  # offered as a whole already
            self.log.append('whole')
            return
        self.pieces = pieces_of(sim, self.case, self.arm)
        try:
            self.revise()
        except Stop as e:
            self.log.append(f'fallback: {e}')
            if sim.commits:
                raise
            for _ in range(6):  # out of the revision, the host's own menu back
                if not sim.view():
                    break
                sim.press('Escape')
            if sim.view():
                raise Stop('Escape does not leave')
            case = dict(self.case)
            if sim.ctx().get('input') == self.letters:
                case.pop('intended_keys', None)
            rb.MAX_PAGES = pages
            before, sim.begin = sim.keys, lambda *_: sim.ctx()
            # play_b1 measures the caret by typing the case again; not in the session being edited
            stops = rb.caret_stops
            rb.caret_stops = lambda _, c: stops(Sim(sim.rime, sim.other, sim.compare), c)
            try:
                rb.play_b1(sim, case, self.target)
            finally:
                del sim.begin
                rb.caret_stops = stops
            assert sim.keys is before

    def revise(self):
        sim = self.sim
        if self.arm == 'ctrlr':
            sim.press('Control+r')
            if not sim.view():
                raise Stop('refused')
        if not self.pieces:
            raise Stop('refused')
        if self.case.get('intended_keys'):
            self.fix_letters()
        failed = set()
        for _ in range(12):
            view = sim.view()
            if sim.same(self.shown(), self.target):
                break
            if not view:
                self.pieces = pieces_of(sim, self.case, self.arm, list(sim.keys))
                view = {'pieces': self.pieces, 'focus': (0, 0)}
                if not self.pieces:
                    raise Stop('refused')
            bad = self.wrong(view)
            if bad is None:
                raise Stop('letters differ from the target')
            bad = [k for k in bad if (view['pieces'][k]['a'], view['pieces'][k]['b']) not in failed]
            if not bad:
                raise Stop('needed text not offered')
            n = len(view['pieces'])
            if self.last is not None:
                k = min(bad, key=lambda x: abs(x - self.last))
            else:
                k = min(bad, key=lambda x: min(x + 1, n - x))
            self.first_wrong_left = k + 1 < n - k
            self.focus(view, k)
            ps = view['pieces']
            span = [(k, k)] + [(k, k + 1)] * (k + 1 < n) + [(k - 1, k)] * (k > 0)
            wanted = [sim.key_of(w) for w in (self.want(ps, i, j) for i, j in span) if w]
            done = wanted and self.pick(wanted)
            if not done and self.arm == 'ctrlr' and k + 1 < n:
                # widen to the next place where the target can be cut
                for j in range(k + 1, n):
                    sim.press('Shift+Right')
                    w = self.want(ps, k, j)
                    if w:
                        done = self.pick([sim.key_of(w)])
                        break
            if done:
                self.last = k
                failed.clear()
            else:
                failed.add((ps[k]['a'], ps[k]['b']))
        else:
            raise Stop('too many edits')
        sim.press('space')


def pieces_of(sim, case, arm, keys=()):
    """Word boundaries as the brackets would show them, read on a second session so that looking
    costs no key of the case and changes nothing in it."""
    probe = Sim(sim.rime, sim.other, sim.compare)
    probe.begin(case)
    for k in keys:
        probe.raw(k)
    probe.raw('Control+r' if arm == 'ctrlr' else 'Left')
    view = probe.view()
    probe.rime.clear(probe.sid)
    probe.rime.commit(probe.sid)
    return view and view['pieces']


def run(sim, case, arm, pages):
    first = sim.begin(case)
    initial = (first.get('candidates') or [''])[0]
    swap = case.get('swap')
    if swap and swap[0] in initial:
        case = {**case, 'target': initial.replace(swap[0], swap[1], 1)}
    player = Player(sim, case, arm)
    reason = ''
    try:
        player.play(pages)
    except Stop as e:
        reason = str(e)
    final = sim.commits[-1] if sim.commits else None
    ok = len(sim.commits) == 1 and sim.same(final, case['target']) and not (sim.ctx().get('input') or '')
    chords = sum(k.count('+') for k in sim.keys)
    out = {'id': case['id'], 'set': case.get('set'), 'tags': case.get('tags', []), 'origin': case.get('origin'),
           'arm': arm, 'typed': case['keys'], 'target': case['target'], 'initial': initial, 'final': final, 'ok': ok,
           'reason': reason, 'keys': sim.keys, 'extra': len(sim.keys) - 1, 'physical': len(sim.keys) + chords - 1,
           'letters': len(case['keys']), 'chars': len(case['target']),
           'pages': sum(k == 'Page_Down' for k in sim.keys), 'modes': sum(k == 'Control+r' for k in sim.keys),
           'escapes': sum(k == 'Escape' for k in sim.keys), 'fallback': any(x.startswith('fallback') for x in player.log),
           'log': player.log, 'commits': len(sim.commits), 'ms': [round(ms, 2) for _, ms in sim.ms],
           'needs': not sim.same(initial, case['target']) or bool(case.get('intended_keys'))}
    sim.rime.clear(sim.sid)
    sim.rime.commit(sim.sid)
    return out


def load(path):
    text = Path(path).read_text(encoding='utf-8')
    return json.loads(text) if text.lstrip().startswith('[') else [json.loads(x) for x in text.splitlines() if x.strip()]


ARMS = {'native': {}, 'ctrlr': {}, 'word': {'mode': 'word'}}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('arm', choices=ARMS)
    p.add_argument('cases')
    p.add_argument('out', type=Path)
    p.add_argument('--r3', action='store_true')
    p.add_argument('--compare', default='strict', choices=('strict', 'loose'))
    p.add_argument('--pages', type=int, default=4)
    p.add_argument('--only')
    a = p.parse_args()
    cases = rb.load_cases('all') if a.cases == 'old87' else load(a.cases)
    if a.only:
        cases = [c for c in cases if c['id'] in a.only.split(',')]
    rb.MAX_KEYS = 200
    a.out.parent.mkdir(parents=True, exist_ok=True)
    lock = contextlib.nullcontext() if os.environ.get('R4_LOCK_HELD') else bench_lock()
    with lock, env4.engine(r3=a.r3, **ARMS[a.arm]) as (rime, _), a.out.open('w', encoding='utf-8') as out:
        sim = Sim(rime, rime.session(), a.compare)
        sim.other = rime.session()
        for case in cases:
            out.write(json.dumps({**run(sim, case, a.arm, a.pages), 'r3': a.r3, 'compare': a.compare}, ensure_ascii=False) + '\n')
    print(f'{len(cases)} cases -> {a.out}', file=sys.stderr)


if __name__ == '__main__':
    main()
