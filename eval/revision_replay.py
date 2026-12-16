"""Replay key scripts in a private engine and record what a candidate window would show.

After every event the full context is stored: input, caret, preedit and its selected range,
page number, highlighted row, the rows of the current page and any commit. Nothing is
inferred from enumerating candidates from the first one; the page is what RimeGetContext
returns. Use one process per variant (librime initialises once per process).

Script tokens (space separated):
  a key name             Control+r, Left, Page_Down, space, minus, 2, ...
  #type:LETTERS          type each letter
  #pick:TEXT             press the select key of TEXT on the current page (fails if absent)
  #pick-other:A/B        of A and B, pick the one on the page that is not the first row
  #session:N             switch to session N (created on first use)
  #option:NAME=0|1       set a runtime option, as a menu switch would
  #clear                 RimeClearComposition, as a host does when focus leaves
  #commit                RimeCommitComposition, as some hosts do when focus leaves

Usage: revision_replay.py VARIANT CASES.json OUT.jsonl [--settings YAML]
"""
import argparse
import json
import sys
import time
from pathlib import Path

from revision_session import engine
from revision_rime import choice_labels


class Player:
    def __init__(self, rime):
        self.rime, self.sessions, self.current = rime, {}, None
        self.use(1)

    def use(self, n):
        if n not in self.sessions:
            self.sessions[n] = self.rime.session()
        self.current = self.sessions[n]

    def state(self):
        return self.rime.context(self.current) or {}

    def press(self, name):
        start = time.perf_counter()
        accepted = self.rime.key(self.current, name)
        ms = (time.perf_counter() - start) * 1000
        return accepted, ms

    def step(self, token):
        """Run one token; return a list of events (one per key actually pressed)."""
        events = []
        if token.startswith('#type:'):
            for ch in token[6:]:
                events.append(self.key(ch))
        elif token.startswith('#pick:'):
            want = token[6:]
            page = [c.strip() for c in choice_labels(self.state())]
            if want not in page:
                return [{'token': token, 'error': f'{want!r} not on the current page', 'page': page}]
            events.append(self.key(str(page.index(want) + 1)))
        elif token.startswith('#pick-other:'):
            # Of two spellings, pick the one that is not shown first (the current text).
            page = choice_labels(self.state())
            pair = token[12:].split('/')
            want = [w for w in pair if w in page and page.index(w) > 0]
            if not want:
                return [{'token': token, 'error': f'neither of {pair} is a second choice', 'page': page}]
            events.append(self.key(str(page.index(want[0]) + 1)))
        elif token.startswith('#session:'):
            self.use(int(token[9:]))
            events.append({'token': token, **self.snapshot()})
        elif token.startswith('#option:'):
            name, value = token[8:].split('=')
            self.rime.option(self.current, name, value == '1')
            events.append({'token': token, **self.snapshot()})
        elif token == '#clear':
            self.rime.clear(self.current)
            events.append({'token': token, **self.snapshot()})
        elif token == '#commit':
            self.rime.api.commit_composition(self.current)
            events.append({'token': token, **self.snapshot()})
        else:
            events.append(self.key(token))
        return events

    def key(self, name):
        accepted, ms = self.press(name)
        return {'token': name, 'accepted': accepted, 'ms': round(ms, 3), **self.snapshot()}

    def snapshot(self):
        commit = self.rime.commit(self.current)
        st = self.state()
        out = {k: st.get(k) for k in ('input', 'caret', 'preedit', 'sel', 'page_no', 'highlighted',
                                      'candidates', 'comments', 'last_page')}
        if commit is not None:
            out['commit'] = commit
        return out

    def reset(self):
        for sid in self.sessions.values():
            self.rime.clear(sid)
            self.rime.commit(sid)
        self.use(1)


def run_case(player, case):
    player.reset()
    trace, commits, errors = [], [], []
    for token in (case.get('keys') and [f"#type:{case['keys']}"] or []) + case['script'].split():
        for ev in player.step(token):
            trace.append(ev)
            if 'error' in ev:
                errors.append(ev['error'])
            if 'commit' in ev:
                commits.append(ev['commit'])
        if errors:
            break
    return {'id': case['id'], 'commits': commits, 'errors': errors, 'trace': trace}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('variant', choices=('base', 'b1', 'proto'))
    p.add_argument('cases', type=Path)
    p.add_argument('out', type=Path)
    p.add_argument('--settings', default='')
    p.add_argument('--params', type=Path, help='optional segment.params for proto')
    p.add_argument('--lib', type=Path)
    p.add_argument('--shared', type=Path)
    p.add_argument('--env', type=Path)
    args = p.parse_args()
    cases = json.loads(args.cases.read_text(encoding='utf-8'))
    kwargs = {'settings': args.settings, 'params': args.params, 'lib': args.lib, 'shared': args.shared}
    if args.env:
        kwargs['env'] = args.env
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with engine(args.variant, **kwargs) as (rime, root), args.out.open('w', encoding='utf-8') as out:
        player = Player(rime)
        for case in cases:
            res = run_case(player, case)
            learned = root / 'mixed-input/learned.tsv'
            res.update(variant=args.variant, librime=rime.version,
                       learned=learned.read_text(encoding='utf-8') if learned.exists() else None)
            out.write(json.dumps(res, ensure_ascii=False) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
