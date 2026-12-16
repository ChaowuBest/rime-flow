"""Simulated key cost of turning the first sentence into the intended one: B1 against the prototype.

This measures what a scripted user (an oracle that knows the target) must press in a real
librime after the letters are typed and the first sentence is shown, until the intended
sentence is committed. It is a key count from a simulation, not a measurement of people.

Players
  b1     piecewise picking as at ab837fb: on each page from the first, take the candidate
         that equals the rest of the target, else the longest one that starts it; Page_Down
         when the page has none (at most 8 pages). Wrong letters are fixed first, with Left,
         BackSpace, the new letters and End, or BackSpace and retyping, whichever is shorter.
  proto  Control+r, then for each wrong stretch from left to right: jump to its first piece
         with letters (plus Tab) or arrows, whichever is shorter, widen with Shift+Right,
         and pick the needed text from the focused choices (paging as needed); retype the
         piece's letters when the needed text is not offered and the case gives the
         intended letters. space commits the sentence.
Both players use the same engine build, schema copy and letters. Learning is switched off in
the copy (translator/enable_user_dict) so one case cannot change the next.

Every case stays in the denominator: a player that cannot reach the target within its limits
counts as a failure with its keys so far, and whatever it committed is kept.

Usage: revision_bench.py VARIANT OUT.jsonl [--set dev|indep|all] [--compare strict|loose]
"""
import argparse
import difflib
import json
import re
import sys
import time
from pathlib import Path

from build_sets import keys_for, normalize, stable_split
from revision_session import engine
from revision_rime import choice_labels
from workspace import PROJECT, SCHEMA

CASES = PROJECT / 'eval/revision_cases.json'
TECH = PROJECT / 'eval/cases/tech.tsv'
SELECT = '123456'
PAGING = {'Page_Down', 'Page_Up', 'equal', 'minus'}
MAX_PAGES, MAX_KEYS, MAX_EDITS = 8, 80, 6
VIEW = 'mixed_input.revision'


def strip(text):
    return ''.join((text or '').split())


def load_cases(which):
    out = []
    if which in ('dev', 'all'):
        for c in json.loads(CASES.read_text(encoding='utf-8')):
            out.append({**c, 'set': 'dev'})
    if which in ('indep', 'all'):
        for n, line in enumerate(TECH.read_text(encoding='utf-8').splitlines()):
            if not line or line.startswith('#'):
                continue
            text, keys, kind = line.split('\t')
            if kind != 'mixed' or stable_split(text) != 'holdout':
                continue
            target = normalize(text)
            out.append({'id': f'tech-{n}', 'set': 'indep', 'keys': keys or keys_for(text), 'target': target,
                        'tags': ['tech', 'typo' if keys else 'clean']})
    return out


class Sim:
    """One case on one session; every key after the sentence is shown is counted."""

    def __init__(self, rime, sid, compare):
        self.rime, self.sid, self.compare = rime, sid, compare
        self.keys, self.ms, self.commits = [], [], []
        self.typing_ms = []

    def same(self, a, b):
        """strict: the exact text, spaces and case included; loose: the project's top-1 rule
        (spaces and ASCII case ignored)."""
        if self.compare == 'loose':
            return strip(a).lower() == strip(b).lower()
        return (a or '').strip() == (b or '').strip()

    def key_of(self, text):
        """Text as compared while planning: spaces kept (collapsed) when strict."""
        if self.compare == 'loose':
            return strip(text).lower()
        return ' '.join((text or '').split())

    def similar(self, a, b):
        """Same letters, spaces aside: used while planning, never for the verdict."""
        return self.norm(a) == self.norm(b)

    def norm(self, text):
        text = strip(text)
        return text.lower() if self.compare == 'loose' else text

    def ctx(self):
        return self.rime.context(self.sid) or {}

    def raw(self, key):
        t = time.perf_counter()
        self.rime.key(self.sid, key)
        ms = (time.perf_counter() - t) * 1000
        commit = self.rime.commit(self.sid)
        if commit is not None:
            self.commits.append(commit)
        return ms

    def press(self, key):
        if len(self.keys) >= MAX_KEYS:
            raise Stop('key limit')
        self.ms.append((key, self.raw(key)))
        self.keys.append(key)

    def begin(self, case):
        self.keys, self.ms, self.commits, self.typing_ms = [], [], [], []
        self.rime.clear(self.sid)
        self.rime.commit(self.sid)
        for ch in case['keys']:
            self.typing_ms.append(self.raw(ch))
        for token in case.get('prefix', []):
            page = [strip(c) for c in self.ctx().get('candidates', [])]
            if token not in page:
                raise Stop(f'prefix {token} not on the page')
            self.raw(SELECT[page.index(token)])
        ctx = self.ctx()
        return ctx

    def view(self):
        text = self.rime.property(self.sid, VIEW)
        if not text:
            return None
        lines = text.split('\n')
        head = lines[0].split()
        pieces = []
        for line in lines[1:]:
            a, b, t = line.split('\t', 2)
            pieces.append({'a': int(a), 'b': int(b), 'text': t})
        return {'focus': (int(head[1]), int(head[2])), 'retype': head[4] if len(head) > 4 else None,
                'pieces': pieces}


class Stop(Exception):
    pass


def pick_on_pages(sim, want, prefix_ok=False):
    """Page from the current page until a row equals `want` (or, with prefix_ok, starts it); press it.

    Piecewise picking (prefix_ok) ignores spaces, as the spaces between picked pieces are the
    plugin's; a whole replacement must match with its spaces when strict.
    """
    ctx = sim.ctx()
    key = sim.norm if prefix_ok else sim.key_of
    for _ in range(MAX_PAGES):
        rows = [key(c) for c in choice_labels(ctx)]
        full = [i for i, r in enumerate(rows) if r and r == key(want)]
        part = [i for i, r in enumerate(rows) if prefix_ok and r and key(want).startswith(r)]
        choice = full[0] if full else (max(part, key=lambda i: len(rows[i])) if part else None)
        if choice is not None:
            sim.press(SELECT[choice])
            return choice_labels(ctx)[choice]
        if ctx.get('last_page'):
            break
        sim.press('Page_Down')
        ctx = sim.ctx()
    raise Stop(f'{want!r} not within {MAX_PAGES} pages')


def letter_edit(current, intended):
    """(a, b, a2, b2): the one stretch of letters to change, or None when they agree."""
    if current == intended:
        return None
    ops = [o for o in difflib.SequenceMatcher(None, current, intended, autojunk=False).get_opcodes() if o[0] != 'equal']
    return ops[0][1], ops[-1][2], ops[0][3], ops[-1][4]


# --- B1 -------------------------------------------------------------------------------------

def caret_stops(sim, case):
    """Where Left puts the caret, from the end, in this schema (Wanxiang moves by syllable)."""
    sim.begin(case)
    n, stops = len(case['keys']), []
    for _ in range(len(case['keys']) + 1):
        sim.raw('Left')
        caret = sim.ctx().get('caret')
        if caret is None or caret == n or caret in stops:
            break
        stops.append(caret)
    sim.rime.clear(sim.sid)
    return stops


def play_b1(sim, case, target):
    picked = []
    edit = case.get('intended_keys') and letter_edit(case['keys'], case['intended_keys'])
    if edit:
        a, b, a2, b2 = edit
        new, n = case['intended_keys'], len(case['keys'])
        stops = caret_stops(Sim(sim.rime, sim.sid, sim.compare), case)
        # Stop at a caret position c >= b, delete back to a, type the new letters up to c, End.
        plans = [(n - a + len(new) - a2, None)]
        for presses, c in enumerate(stops, 1):
            if c >= b:
                plans.append((presses + (c - a) + (b2 + (c - b) - a2) + 1, (presses, c)))
        cost, how = min(plans, key=lambda x: x[0])
        sim.begin(case)
        if how is None:
            for _ in range(n - a):
                sim.press('BackSpace')
            for ch in new[a2:]:
                sim.press(ch)
        else:
            presses, c = how
            for _ in range(presses):
                sim.press('Left')
            for _ in range(c - a):
                sim.press('BackSpace')
            for ch in new[a2:b2 + (c - b)]:
                sim.press(ch)
            sim.press('End')
        if sim.ctx().get('input') != new:
            raise Stop('letters not as intended after editing')
    for _ in range(40):
        if sim.commits:
            break
        ctx = sim.ctx()
        if not ctx.get('input'):
            break
        done = sim.norm(ctx['preedit'][:ctx['sel'][0]])
        whole = sim.norm(target)
        if not whole.startswith(done):
            raise Stop('picked text is not the start of the target')
        rest = strip(target)[len(done):]
        picked.append(strip(pick_on_pages(sim, rest, prefix_ok=True)))
    return picked


# --- prototype ------------------------------------------------------------------------------

def mapper(a, b):
    """Map positions in string a to string b through difflib's alignment (equal runs exact)."""
    ops = difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes()

    def to_b(x, end=False):
        for tag, i1, i2, j1, j2 in ops:
            if i1 <= x <= i2 and (tag != 'equal' or x < i2 or (end and x == i2)):
                if tag == 'equal':
                    return j1 + (x - i1)
                return j2 if end else j1
        return len(b)
    return to_b


def runs_of(texts, target, sim):
    """Fewest pieces to change so that the sentence reads `target`: [(i, j, needed text)].

    Pieces are laid over the target in order; spaces between pieces are free (they are the
    separators), spaces inside a piece must match when strict.
    """
    strict = sim.compare == 'strict'
    want = ' '.join(target.split()) if strict else strip(target)
    tc = want if strict else want.lower()
    pieces = [sim.key_of(t) for t in texts]
    n, size = len(pieces), len(tc)

    def skip(t):
        while strict and t < size and tc[t] == ' ':
            t += 1
        return t

    # Word gaps of the target, as positions in tc (loose mode drops the spaces themselves).
    gaps, x = set(), 0
    for ch in ' '.join(target.split()):
        if ch == ' ':
            gaps.add(x)
            x += strict
        elif not ch.isspace():
            x += 1

    def cuts(a, b):
        # A piece boundary inside an English word ('先 g' + 'it') is never what a user means;
        # it costs more than changing one more whole piece.
        def inside(y):
            return 0 < y < size and y not in gaps and tc[y - 1].isascii() and tc[y - 1].isalnum() \
                and tc[y].isascii() and tc[y].isalnum()
        return 2 * (inside(a) + inside(b))
    best = {(0, 0): (0, None)}
    for k in range(n):
        for t in range(size + 1):
            if (k, t) not in best:
                continue
            cost, s0 = best[(k, t)][0], skip(t)
            moves = []
            if tc.startswith(pieces[k], s0):
                e = s0 + len(pieces[k])
                moves.append((e, cost + cuts(s0, e), (t, s0, False)))
            for t2 in range(s0, size + 1):
                chunk = tc[s0:t2]
                if chunk != pieces[k] and not chunk.endswith(' '):
                    moves.append((t2, cost + 1 + cuts(s0, t2), (t, s0, True)))
            for t2, c, back in moves:
                if (k + 1, t2) not in best or c < best[(k + 1, t2)][0]:
                    best[(k + 1, t2)] = (c, back)
    end = max((t for (k, t) in best if k == n and skip(t) == size), default=None,
              key=lambda t: -best[(n, t)][0])
    if end is None:
        return None
    chunks, t = [], end
    for k in range(n, 0, -1):
        prev, s0, changed = best[(k, t)][1]
        chunks.append((k - 1, s0, t, changed))
        t = prev
    chunks.reverse()
    runs = []
    for k, t1, t2, changed in chunks:
        if not changed:
            continue
        if runs and runs[-1][1] == k - 1:
            runs[-1] = (runs[-1][0], k, runs[-1][2], t2)
        else:
            runs.append((k, k, t1, t2))
    return [(i, j, want[a:b]) for i, j, a, b in runs]


def distance(a, b):
    row = list(range(len(b) + 1))
    for x, ca in enumerate(a, 1):
        prev, row[0] = row[0], x
        for y, cb in enumerate(b, 1):
            prev, row[y] = row[y], min(row[y] + 1, row[y - 1] + 1, prev + (ca != cb))
    return row[-1]


def jump(sim, view, inp, k):
    """Focus piece k (0-based) from the sentence view by the shortest of letters(+Tab) or arrows."""
    n = len(view['pieces'])
    plans = [['Right'] * (k + 1), ['Left'] * (n - k)]
    start = view['pieces'][k]['a']
    for size in range(1, 7):
        prefix = inp[start:start + size]
        if len(prefix) < size:
            break
        matches = [m for m, p in enumerate(view['pieces']) if inp[p['a']:p['a'] + size] == prefix]
        first = matches[0]
        order = [m for m in range(first, n) if m in matches] + [m for m in range(0, first) if m in matches]
        plans.append(list(prefix) + ['Tab'] * order.index(k))
    for key in min(plans, key=len):
        sim.press(key)
    if sim.view()['focus'][0] != k + 1:
        raise Stop('jump did not land on the piece')


def edit_once(sim, case, i, j, text):
    """Replace pieces i..j (0-based) with `text`, retyping letters where they must change."""
    view, inp = sim.view(), sim.ctx().get('input', '')
    pa, pb = view['pieces'][i]['a'], view['pieces'][j]['b']
    intended = case.get('intended_keys')
    jump(sim, view, inp, i)
    for _ in range(j - i):
        sim.press('Shift+Right')
    edit = intended and letter_edit(inp, intended)
    if edit and edit[0] < pb and edit[1] > pa:
        code = inp[pa:pb]
        if pa <= edit[0] and edit[1] <= pb:
            new = inp[pa:edit[0]] + intended[edit[2]:edit[3]] + inp[edit[1]:pb]
        else:
            to_new = mapper(inp, intended)
            new = intended[to_new(pa):to_new(pb, True)]
        base, keep = code[:-1], 0
        while keep < len(base) and keep < len(new) and base[keep] == new[keep]:
            keep += 1
        sim.press('BackSpace')  # opens the letters without their last one
        for _ in range(len(base) - keep):
            sim.press('BackSpace')
        for ch in new[keep:]:
            sim.press(ch)
    pick_on_pages(sim, text)


def options(texts, i, j, needed):
    """Ways to make pieces i..j read `needed`: as one span, split per piece, or one wider."""
    out = [[(i, j, needed)]]
    if j > i and j - i <= 2 and len(needed) <= 14:
        sizes = range(1, len(needed))
        if j - i == 1:
            cuts = [(c,) for c in sizes]
        else:
            cuts = [(c1, c2) for c1 in sizes for c2 in sizes if c1 < c2]
        for cut in cuts:
            bounds = (0, *cut, len(needed))
            parts = [needed[bounds[m]:bounds[m + 1]].strip() for m in range(len(bounds) - 1)]
            if not all(parts):
                continue
            # right to left, so that indices on the left stay valid
            out.append([(i + m, i + m, parts[m]) for m in reversed(range(len(parts)))
                        if parts[m] != texts[i + m].strip()])
    def joined(left, right):
        ascii_edge = left[-1:].isascii() or right[:1].isascii()
        return left + (' ' if ascii_edge and left[-1:].isalnum() and right[:1].isalnum() else '') + right
    if i > 0:
        out.append([(i - 1, j, joined(texts[i - 1].strip(), needed))])
    if j + 1 < len(texts):
        out.append([(i, j + 1, joined(needed, texts[j + 1].strip()))])
    return out


def replay(sim, case, keys):
    sim.begin(case)
    for k in keys:
        sim.press(k)
    return sim


def sentence(sim):
    """The sentence the revision shows now (its sentence view's only row)."""
    rows = sim.ctx().get('candidates') or ['']
    return rows[0]


def play_proto(sim, case, target):
    """Plan with scratch replays (an expert who knows the menus), then press the plan once.

    Each step takes the leftmost stretch of pieces that must change and keeps the cheapest way
    that brings the sentence closer to the target. A refused Control+r (it is swallowed and
    changes nothing) leaves the user with B1's piecewise picking, which is what is played then.
    """
    keys, reselected = ['Control+r'], 0
    for _ in range(MAX_EDITS):
        probe = replay(Sim(sim.rime, sim.sid, sim.compare), case, keys)
        view = probe.view()
        if not view:
            if keys == ['Control+r']:
                return None
            raise Stop('revision left early')
        texts = [p['text'] for p in view['pieces']]
        now = sentence(probe)
        if probe.same(now, target):
            break
        runs = runs_of(texts, target, probe)
        if not runs:
            raise Stop('target cannot be laid over the pieces')
        i, j, needed = runs[0]
        before = distance(probe.key_of(now), probe.key_of(target))
        best, why = None, ''
        for opt in options(texts, i, j, needed):
            if not opt:
                continue
            trial = replay(Sim(sim.rime, sim.sid, sim.compare), case, keys)
            try:
                for a, b, text in opt:
                    edit_once(trial, case, a, b, text)
            except Stop as e:
                why = str(e)
                continue
            if trial.commits or not trial.view():
                continue
            gain = before - distance(trial.key_of(sentence(trial)), trial.key_of(target))
            extra = trial.keys[len(keys):]
            if gain > 0 and (best is None or (len(extra), -gain) < (len(best[0]), -best[2])):
                best = (extra, max(0, sum(o[1] - o[0] + 1 for o in opt) - (j - i + 1)), gain)
        if best is None:
            # Press what a user would: the single-span attempt, to show where it stops.
            try:
                replay(sim, case, keys)
                edit_once(sim, case, i, j, needed)
            except Stop as e:
                raise Stop(f'{needed!r}: {e}') from None
            raise Stop(f'{needed!r}: {why or "no way found"}')
        keys += best[0]
        reselected += best[1]
    else:
        raise Stop('too many edits')
    replay(sim, case, keys + ['space'])
    return reselected


def cancel_check(sim, case, variant):
    """Make a first change, take it back the variant's own way, and compare with before.

    exact: input, preedit, rows, highlight and page are as before; text: nothing was committed
    and the input and first row are as before. None when the variant offers nothing to undo.
    """
    before = sim.begin(case)
    keep = {k: before.get(k) for k in ('input', 'preedit', 'candidates', 'highlighted', 'page_no')}
    try:
        if variant == 'proto':
            sim.press('Control+r')
            view = sim.view()
            if view:  # refused: the key was swallowed and nothing changed, compared below
                jump(sim, view, before['input'], len(view['pieces']) // 2)
                sim.press('2')
                sim.press('Escape')
        else:
            rows = [strip(c) for c in before.get('candidates', [])]
            idx = next((i for i, r in enumerate(rows) if 0 < i and r and len(r) < len(rows[0])), None)
            if idx is None:
                return None
            sim.press(SELECT[idx])
            sim.press('BackSpace')
    except Stop:
        return {'exact': False, 'text': False}
    after = sim.ctx()
    return {'exact': not sim.commits and all(after.get(k) == v for k, v in keep.items()),
            'text': not sim.commits and after.get('input') == keep['input']
            and (after.get('candidates') or [None])[0] == (keep['candidates'] or [None])[0]}


def run_case(rime, sid, case, variant, compare):
    sim = Sim(rime, sid, compare)
    out = {'id': case['id'], 'set': case['set'], 'tags': case.get('tags', []), 'variant': variant,
           'compare': compare, 'keys_typed': case['keys'], 'target': case['target']}
    try:
        ctx = sim.begin(case)
        initial = (ctx.get('candidates') or [''])[0]
        out['initial'] = initial
        # A case may ask for one word of the first sentence to be swapped (the task's 吧/把); when
        # that word is not there the written target stands.
        swap = case.get('swap')
        if swap and swap[0] in initial:
            case = {**case, 'target': initial.replace(swap[0], swap[1], 1)}
            out['target'] = case['target']
        out['needs_edit'] = not sim.same(initial, case['target']) or bool(case.get('intended_keys'))
        if not out['needs_edit']:
            sim.press('space')
        elif variant == 'b1':
            out['picks'] = play_b1(sim, case, case['target'])
        else:
            out['reselected'] = play_proto(sim, case, case['target'])
            if out['reselected'] is None:
                # Control+r was refused, swallowed and changed nothing; it still cost a key.
                out['fallback'] = True
                sim.begin(case)
                out['picks'] = play_b1(sim, case, case['target'])
                sim.keys.insert(0, 'Control+r')
        out['reason'] = ''
    except Stop as e:
        out['reason'] = str(e)
    out['keys'] = sim.keys
    out['commits'] = sim.commits
    final = sim.commits[-1] if sim.commits else None
    out['ok'] = len(sim.commits) == 1 and final is not None and sim.same(final, case['target'])
    out['premature'] = max(0, len(sim.commits) - 1)
    out['pages'] = sum(k in PAGING for k in sim.keys)
    out['ms_edit'] = [round(ms, 3) for _, ms in sim.ms]
    out['ms_typing'] = [round(ms, 3) for ms in sim.typing_ms]
    if 'picks' in out:
        initial_n, target_n = strip(out.get('initial', '')), strip(case['target'])
        out['reselected'] = unchanged_picks(out['picks'], initial_n, target_n, sim)
    out['unrelated'] = unrelated(out.get('initial', ''), case['target'], final, sim) if final else None
    rime.clear(sid)
    rime.commit(sid)
    cancel = Sim(rime, sid, compare)
    out['cancel_ok'] = cancel_check(cancel, case, variant) if out.get('needs_edit') else None
    rime.clear(sid)
    rime.commit(sid)
    return out


def equal_ranges(a, b, sim):
    ops = difflib.SequenceMatcher(None, sim.norm(a), sim.norm(b), autojunk=False).get_opcodes()
    return [(i1, i2, j1, j2) for tag, i1, i2, j1, j2 in ops if tag == 'equal']


def unchanged_picks(picks, initial, target, sim):
    """Picked pieces of B1 that lie wholly in text that was already right."""
    eq = equal_ranges(initial, target, sim)
    count, pos = 0, 0
    for p in picks:
        if p and any(j1 <= pos and pos + len(p) <= j2 for _, _, j1, j2 in eq):
            count += 1
        pos += len(p)
    return count


def unrelated(initial, target, final, sim):
    """Characters of text that was already right in the first sentence and is not in the commit."""
    keep = equal_ranges(initial, target, sim)
    right = set()
    for _, _, j1, j2 in keep:
        right.update(range(j1, j2))
    got = equal_ranges(final, target, sim)
    covered = set()
    for _, _, j1, j2 in got:
        covered.update(range(j1, j2))
    return len(right - covered)


def no_learning(root):
    path = root / SCHEMA
    text = path.read_text(encoding='utf-8')
    text, n = re.subn(r'^(  enable_user_dict:) true$', r'\1 false', text, flags=re.M)
    path.write_text(text, encoding='utf-8', newline='\n')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('variant', choices=('b1', 'proto'))
    p.add_argument('out', type=Path)
    p.add_argument('--set', default='all', choices=('dev', 'indep', 'all'))
    p.add_argument('--compare', default='strict', choices=('strict', 'loose'))
    p.add_argument('--only', help='comma separated case ids')
    p.add_argument('--lib', type=Path)
    p.add_argument('--shared', type=Path)
    p.add_argument('--env', type=Path)
    a = p.parse_args()
    cases = load_cases(a.set)
    if a.only:
        cases = [c for c in cases if c['id'] in a.only.split(',')]
    kwargs = {'lib': a.lib, 'shared': a.shared, 'prepare': no_learning}
    if a.env:
        kwargs['env'] = a.env
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with engine(a.variant, **kwargs) as (rime, root), a.out.open('w', encoding='utf-8') as out:
        sid = rime.session()
        for case in cases:
            res = run_case(rime, sid, case, a.variant, a.compare)
            res['librime'] = rime.version
            out.write(json.dumps(res, ensure_ascii=False) + '\n')
            out.flush()
    print(f'{len(cases)} cases -> {a.out}', file=sys.stderr)


if __name__ == '__main__':
    main()
