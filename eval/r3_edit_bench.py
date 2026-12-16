"""R3 local re-cutting: the revision bench with a player that knows the new operations.

Same simulation and verdicts as revision_bench.py (an oracle that knows the target presses
keys in a real librime; a case counts once, whatever happens), with two additions:

Variants
  base     the plugin's Lua at the fixed base commit of this study (git show, never the tree)
  proto    lua/mixed_split.lua in the work tree; --cut picks mixed_input/revise_cut
           (auto | key | both | off) and --partial mixed_input/revise_partial (on | off)

Players
  orig     revision_bench.play_proto, unchanged
  r3       orig's options plus: pick a row that re-cuts the focused piece with its neighbour
           without widening first ("narrow"); split the focused span with the cut key
           (apostrophe, pressed until a row reads the needed text, at most 12 times); and pick a
           row whose letters equal the needed text in another case, leaving the case to a later
           edit ("loose"). Options are tried by replaying from scratch; the cheapest that brings
           the sentence closer to the target is pressed, as orig does.
A player never looks at the target while the plugin makes its candidates; the plugin never
sees the target.

Every edit key's host query count is read from mixed_input.revision_queries (a read-only
measurement property) and the largest is kept as `max_queries`.

Usage: r3_edit_bench.py VARIANT OUT.jsonl [--player orig|r3] [--cut both] [--partial on]
       [--set dev|indep|all|r3] [--cases FILE] [--compare strict|loose] [--only IDS]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import revision_bench as rb
import revision_session as rs
from revision_bench import Sim, Stop, distance, jump, pick_on_pages, replay, runs_of, sentence
from revision_rime import choice_labels

BASE = '2ab55f3e7c24f9c86b0ea380090341970e413c31'
COST = 'mixed_input.revision_queries'
CUT_PRESSES = 12


def base_lua(variant, tmp):
    if variant == 'proto':
        return rs.PROJECT / 'lua/mixed_split.lua'
    path = Path(tmp) / f'mixed_split.{variant}.lua'
    rev = 'ab837fb' if variant == 'b1' else BASE
    path.write_bytes(subprocess.run(['git', 'show', f'{rev}:lua/mixed_split.lua'], cwd=rs.PROJECT,
                                    capture_output=True, check=True).stdout)
    return path


def counted_lua(variant, tmp):
    # Instrument the isolated copy only. Neither installed Lua nor normal replay needs a counter.
    src = base_lua(variant, tmp).read_text(encoding='utf-8')
    def once(s, a, b):
        assert s.count(a) == 1, a
        return s.replace(a, b)
    src = once(src, 'local function query(env, code)\n',
               'local queries = 0\nlocal function query(env, code)\n    queries = queries + 1\n')
    src = once(src, 'local function readings(env, code, limit)\n',
               'local function readings(env, code, limit)\n    queries = queries + 1\n')
    src = once(src, 'function M.P.func(key, env)\n', 'local function process(key, env)\n')
    src += ('\nfunction M.P.func(key, env)\n    queries = 0\n    local res = process(key, env)\n'
            f"    if editing(env.engine.context) then env.engine.context:set_property('{COST}', tostring(queries)) end\n"
            '    return res\nend\n')
    # M is returned at the end of the module; move the return after the new function.
    src = src.replace('\nreturn M\n', '\n', 1) + '\nreturn M\n'
    path = Path(tmp) / 'mixed_split.counted.lua'
    path.write_text(src, encoding='utf-8')
    return path


rs.lua_source = base_lua


CREATED = []


class CostSim(Sim):
    """Sim that also reads how many host queries each pressed key cost."""

    def __init__(self, *args):
        super().__init__(*args)
        self.queries, self.ops = 0, []
        CREATED.append(self)

    def press(self, key):
        super().press(key)
        try:
            n = int(self.rime.property(self.sid, COST) or 0)
        except ValueError:
            n = 0
        self.queries = max(self.queries, n)


def label_rows(sim):
    return [sim.key_of(c) for c in choice_labels(sim.ctx())]


def pick_letters(sim, want):
    """Page until a row has the letters of `want` in any case (and the same spaces when strict)."""
    ctx = sim.ctx()
    target = sim.key_of(want).lower()
    for _ in range(rb.MAX_PAGES):
        rows = label_rows(sim)
        hits = [i for i, r in enumerate(rows) if r.lower() == target]
        if hits:
            sim.press(rb.SELECT[hits[0]])
            return
        if ctx.get('last_page'):
            break
        sim.press('Page_Down')
        ctx = sim.ctx()
    raise Stop(f'no row spells {want!r}')


def r3_edit(sim, case, kind, i, j, text):
    view, inp = sim.view(), sim.ctx().get('input', '')
    if kind == 'narrow':
        # Focus one end only; the menu may re-cut it with its neighbour. The trial runs on the
        # same engine session, so it is replayed from the saved keys before each attempt.
        saved = list(sim.keys)
        for k in (i, j):
            replay(sim, case, saved)
            try:
                jump(sim, sim.view(), inp, k)
                pick_on_pages(sim, text)
                return
            except Stop:
                continue
        raise Stop('no narrow row')
    jump(sim, view, inp, i)
    for _ in range(j - i):
        sim.press('Shift+Right')
    if kind == 'loose':
        pick_letters(sim, text)
        return
    if kind == 'cut':
        want = sim.key_of(text)
        for _ in range(CUT_PRESSES):
            sim.press('apostrophe')
            v = sim.view()
            if not v or ' cut ' not in sim.rime.property(sim.sid, rb.VIEW).split('\n')[0] + ' ':
                raise Stop('cut key did nothing')
            if want in label_rows(sim):
                pick_on_pages(sim, text)
                return
        raise Stop('no cut reads the text')
    raise ValueError(kind)


def r3_options(texts, i, j, needed):
    out = [[('orig', a, b, t) for a, b, t in plan] for plan in rb.options(texts, i, j, needed)]
    if j == i + 1:
        out.append([('narrow', i, j, needed)])
    out.append([('cut', i, j, needed)])
    if needed.lower() != ' '.join(texts[i:j + 1]).lower():
        out.append([('loose', i, j, needed)])
    return out


def play_r3(sim, case, target):
    """revision_bench.play_proto with r3_options; same planning rule."""
    keys, reselected = ['Control+r'], 0
    for _ in range(rb.MAX_EDITS):
        probe = replay(CostSim(sim.rime, sim.sid, sim.compare), case, keys)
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
        for opt in r3_options(texts, i, j, needed):
            trial = replay(CostSim(sim.rime, sim.sid, sim.compare), case, keys)
            try:
                for kind, a, b, text in opt:
                    if kind == 'orig':
                        rb.edit_once(trial, case, a, b, text)
                    else:
                        r3_edit(trial, case, kind, a, b, text)
            except Stop as e:
                why = str(e)
                continue
            if trial.commits or not trial.view():
                continue
            gain = before - distance(trial.key_of(sentence(trial)), trial.key_of(target))
            extra = trial.keys[len(keys):]
            if gain > 0 and (best is None or (len(extra), -gain) < (len(best[0]), -best[2])):
                kinds = sorted({o[0] for o in opt})
                best = (extra, max(0, sum(o[2] - o[1] + 1 for o in opt) - (j - i + 1)), gain, kinds)
        if best is None:
            raise Stop(f'{needed!r}: {why or "no way found"}')
        keys += best[0]
        reselected += best[1]
        sim.ops = sim.ops + best[3]
    else:
        raise Stop('too many edits')
    replay(sim, case, keys + ['space'])
    return reselected


def load(which, cases_file):
    if which == 'r3':
        return [{**c, 'set': c.get('set', 'r3')} for c in json.loads(Path(cases_file).read_text(encoding='utf-8'))]
    return rb.load_cases(which)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('variant', choices=('base', 'proto'))
    p.add_argument('out', type=Path)
    p.add_argument('--player', default='r3', choices=('orig', 'r3'))
    p.add_argument('--cut', default='both', choices=('auto', 'key', 'both', 'off'))
    p.add_argument('--early', default='off', choices=('on', 'off'),
                   help='mixed_input/revise_cut_early: on puts the new rows before the host rows of page 1')
    p.add_argument('--partial', default='on', choices=('on', 'off'))
    p.add_argument('--set', default='all', choices=('dev', 'indep', 'all', 'r3'))
    p.add_argument('--cases', default=str(rs.PROJECT / 'eval/r3_edit_cases.json'))
    p.add_argument('--compare', default='strict', choices=('strict', 'loose'))
    p.add_argument('--only')
    p.add_argument('--lib', type=Path)
    p.add_argument('--shared', type=Path)
    p.add_argument('--env', type=Path)
    a = p.parse_args()
    cases = load(a.set, a.cases)
    if a.only:
        cases = [c for c in cases if c['id'] in a.only.split(',')]
    settings = ''
    if a.variant == 'proto':
        settings = (f"\nmixed_input:\n  revise_cut: {a.cut}\n"
                    f"  revise_partial: {'true' if a.partial == 'on' else 'false'}\n"
                    f"  revise_cut_early: {'true' if a.early == 'on' else 'false'}\n")
    if a.player == 'r3':
        rb.play_proto = play_r3
    rs.lua_source = counted_lua
    rb.Sim = CostSim
    kwargs = {'lib': a.lib, 'shared': a.shared, 'prepare': rb.no_learning, 'settings': settings}
    if a.env:
        kwargs['env'] = a.env
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with rs.engine('proto' if a.variant == 'proto' else 'base_lua', **kwargs) as (rime, root), \
            a.out.open('w', encoding='utf-8') as out:
        sid = rime.session()
        for case in cases:
            CREATED.clear()
            res = rb.run_case(rime, sid, case, 'proto', a.compare)
            main = CREATED[0]
            res.update(max_queries=main.queries, ops=main.ops,
                       variant=a.variant, player=a.player, cut=a.cut if a.variant == 'proto' else None,
                       partial=a.partial if a.variant == 'proto' else None, librime=rime.version)
            out.write(json.dumps(res, ensure_ascii=False) + '\n')
            out.flush()
    print(f'{len(cases)} cases -> {a.out}', file=sys.stderr)


if __name__ == '__main__':
    main()
