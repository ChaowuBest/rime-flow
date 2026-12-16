"""Key cases for what may teach a recent preference, replayable on the fixed baseline.

Each case is typed into a fresh private engine (revision_session.engine, the work-tree Lua, host
learning on as people run it), then its events run (tokens of revision_replay.py). The commits and
the letters left are what the baseline shows; `learn` says whether the case should add one recent
explicit choice. Every case uses its own input, so the order of cases does not matter either.

  r4_learn_cases.py --check FILE         replay FILE, exit 1 on any difference
  r4_learn_cases.py --write FILE         replay the built-in cases and write them with what was seen
  r4_learn_cases.py --check FILE --recent  also count recent choices with lua/mixed_recent.lua
  r4_learn_cases.py --check FILE --ready READY.json  first check a peer's release record

A peer's file is data: it is parsed as JSON and its keys are pressed, nothing in it is run.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hashlib  # noqa: E402
from r4_learn_common import PARAMS  # noqa: E402
from revision_replay import Player  # noqa: E402
from revision_session import engine  # noqa: E402
from workspace import PROJECT, SCHEMA  # noqa: E402

R3 = '\nmixed_input:\n  revise_cut: both\n  revise_partial: true\n'
FILE_ON = '  recent: true\n  recent_file: true\n'

# id, keys, events, learn, profile, note
CASES = [
    ('cli-pick-01', 'l', ['#pick:来'], True, 'stock', 'explicit choice of the second row, by its text'),
    ('cli-pick-02', 'ta', ['2'], True, 'stock', 'explicit choice by number: teaches whatever row 2 is now'),
    ('cli-space-01', 'de', ['space'], False, 'stock', 'space accepts the first row: no new evidence'),
    ('cli-one-01', 'zai', ['1'], False, 'stock', 'select key 1 on the first row is the default too'),
    ('cli-page-01', 'shi', ['Page_Down', 'Escape'], False, 'stock', 'paging, then cancel: nothing committed'),
    ('cli-page-02', 'yi', ['Page_Down', '2'], True, 'stock', 'choice on page 2 is explicit'),
    ('cli-page-03', 'ji', ['Page_Down', 'Page_Up', 'space'], False, 'stock', 'paging back and space: default'),
    ('cli-hl-01', 'na', ['Down', 'Escape'], False, 'stock', 'highlight (preview) then Escape'),
    ('cli-hl-02', 'xian', ['Down', 'space'], True, 'stock', 'highlight then confirm with space'),
    ('cli-hl-03', 'shu', ['Down', '#commit'], False, 'stock', 'highlight then focus loss commits: not a choice'),
    ('cli-clear-01', 'li', ['Down', '#clear'], False, 'stock', 'focus loss that clears: nothing committed'),
    ('cli-esc-01', 'dui', ['Escape'], False, 'stock', 'Escape clears the letters'),
    ('cli-return-01', 'hao', ['Return'], False, 'stock', 'Return commits the letters as typed'),
    ('cli-undo-01', 'woshi', ['#pick:我', 'BackSpace', '1'], False, 'stock',
     'choose a part, take it back with BackSpace, then the first row by number'),
    ('cli-undo-02', 'woshi', ['#pick:我', 'BackSpace', 'space', 'space'], True, 'stock',
     'BackSpace keeps the part highlighted, so space confirms it again: an explicit choice'),
    ('cli-part-01', 'tamen', ['#pick:他', '#pick:们'], True, 'stock',
     'two explicit parts; the first is below the first row'),
    ('cli-session-01', 'kan', ['#session:2', '#type:kan', '#pick:看', '#session:1', 'Escape'], False, 'stock',
     'session 2 commits the default; session 1 keeps its letters until Escape'),
    ('cli-session-02', 'ba', ['#session:2', '#type:ba', '#pick:吧', '#session:1', 'Escape'], True, 'stock',
     'a second-row choice in another session teaches once'),
    ('cli-cancel-01', 'wozaiyongvscode', ['Control+r', 'v', 'Escape'], False, 'stock',
     'revision started and cancelled: letters kept'),
    ('cli-revise-01', 'wozaiyongvscode', ['Control+r', 'Left', '#pick:vs_code', '#commit'], False, 'r3',
     'forced commit while revising: a revised sentence is not a choice to learn'),
    ('cli-revise-02', 'wozaiyongvscode', ['Control+r', 'Left', '#pick:vs_code', 'space'], True, 'r3',
     'revision confirmed: only the changed pieces count, once (needs the integration hook; v1 said false)'),
    ('cli-revise-03', 'wozaiyongvscode', ['Control+r', 'Left', '#pick:Vscode', 'Left', '#pick:vscode', 'space'], False,
     'r3', 'changed and changed back before confirming: no net change, nothing to learn'),
    ('cli-reenter-01', 'wozaiyongvscode', ['Control+r', 'Left', 'Escape', 'Control+r', 'Left', '#pick:vs_code',
                                           'space'], True, 'r3', 'cancelled, entered again and confirmed: learns once'),
    ('cli-reenter-02', 'wozaiyongvscode', ['Control+r', 'Left', '#pick:vs_code', 'Escape', 'Control+r', 'Escape',
                                           'space'], False, 'r3',
     'changed, cancelled, entered and left again, then space on the plain sentence: nothing to learn'),
    ('cli-repeat-01', 'shu', ['#pick:书', '#commit', '#commit'], True, 'stock',
     'one explicit choice, then the application asks to commit twice more: one record'),
]


BASE = '0f2cac0fecffff5d573ea05436b21e07ec03290c'
FIELDS = {'id', 'keys', 'events', 'expect_commits', 'expect_input', 'learn', 'profile'}


def accept(ready, data):
    """Rows of a peer's release, or SystemExit naming what does not match its record."""
    rec = json.loads(ready.read_text(encoding='utf-8'))
    if rec.get('base') != BASE or rec.get('file') != data.name or Path(rec['file']).name != rec['file']:
        raise SystemExit(f'{ready.name}: base or file does not match')
    if (ready.parent / rec['file'].replace('.jsonl', '.withdrawn.json')).exists():
        raise SystemExit(f'{rec["file"]} was withdrawn')
    raw = data.read_bytes()
    if hashlib.sha256(raw).hexdigest() != rec.get('sha256'):
        raise SystemExit(f'{data.name}: SHA-256 differs from {ready.name}')
    rows = [json.loads(x) for x in raw.decode('utf-8').splitlines()]
    if len(rows) != rec.get('count') or len({r['id'] for r in rows}) != len(rows):
        raise SystemExit(f'{data.name}: count or ids do not match')
    for r in rows:
        if not FIELDS <= r.keys() or r['profile'] not in ('stock', 'r3') or not isinstance(r['events'], list):
            raise SystemExit(f'{data.name}: malformed row {r.get("id")}')
    return rec, rows


def run(case, recent=False):
    settings = R3 if case['profile'] == 'r3' else ''
    if recent:
        settings = (settings or '\nmixed_input:\n') + FILE_ON

    def prepare(root):
        if case['profile'] == 'r3':
            (root / 'mixed-input/segment.params').write_bytes(PARAMS.read_bytes())
        if recent:
            (root / 'lua/mixed_recent.lua').write_bytes((PROJECT / 'lua/mixed_recent.lua').read_bytes())
            schema = (root / SCHEMA).read_text(encoding='utf-8')
            last = '    - "lua_filter@*mixed_hooks*F"\n'
            (root / SCHEMA).write_text(schema.replace(last, '    - "lua_filter@*mixed_hooks*R"\n' + last),
                                       encoding='utf-8', newline='\n')

    with engine('proto', settings=settings, prepare=prepare) as (rime, root):
        player = Player(rime)
        commits, errors = [], []
        for token in [f"#type:{case['keys']}"] + case['events']:
            if token.startswith('#pick'):
                token = token.replace('_', ' ')
            for ev in player.step(token):
                commits += [ev['commit']] if 'commit' in ev else []
                errors += [ev['error']] if 'error' in ev else []
        left = player.state().get('input') or ''
        path = root / 'mixed-input/recent.tsv'
        rows = path.read_text(encoding='utf-8').splitlines() if path.exists() else []
        learned = [x.split('\t')[2:4] for x in rows if x.endswith('\t.')]
    return {'commits': commits, 'input': left, 'errors': errors, 'recent_records': len(learned), 'records': learned}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument('--write', type=Path)
    g.add_argument('--check', type=Path)
    p.add_argument('--recent', action='store_true')
    p.add_argument('--ready', type=Path)
    a = p.parse_args()
    if a.write:
        rows = []
        for cid, keys, events, learn, profile, note in CASES:
            case = {'id': cid, 'keys': keys, 'events': events, 'profile': profile}
            got = run(case)
            if got['errors']:
                raise SystemExit(f'{cid}: {got["errors"]}')
            rows.append({'id': cid, 'keys': keys, 'events': events, 'expect_commits': got['commits'],
                         'expect_input': got['input'], 'learn': learn, 'profile': profile, 'note': note})
            print(cid, got['commits'], repr(got['input']), flush=True)
        with a.write.open('x', encoding='utf-8', newline='\n') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
        return 0
    bad = 0
    if a.ready:
        rec, rows = accept(a.ready, a.check)
        print(json.dumps({'release': rec['file'], 'sha256': rec['sha256'], 'count': rec['count']}))
    else:
        rows = [json.loads(line) for line in a.check.read_text(encoding='utf-8').splitlines()]
    for case in rows:
        got = run(case, a.recent)
        ok = got['commits'] == case['expect_commits'] and got['input'] == case['expect_input'] and not got['errors']
        if a.recent:
            ok = ok and (got['recent_records'] > 0) == case['learn']
        bad += not ok
        print(json.dumps({'id': case['id'], 'ok': ok, **got}, ensure_ascii=False), flush=True)
    print(f'{bad} difference(s)')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
