"""Publish, check and replay the key cases the two local R4 sessions hand to each other.

  make    CASES.jsonl EXCHANGE ROLE VERSION   replay, then publish data first and ready last
  put     FILE EXCHANGE ROLE NAME COUNT       publish any finished file the same way
  check   EXCHANGE ROLE VERSION [--out JSONL] verify ready, digest, count, ids; then replay

Each case runs in its own fresh private copy with the host's learning on, so no case can change
the next. Case files are data: keys are typed and event names are passed to the player, nothing
is executed. `learn` is a statement of intent by the author and cannot be observed here.
A published name is never overwritten.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = '0f2cac0fecffff5d573ea05436b21e07ec03290c'
R3 = '\nmixed_input:\n  revise_cut: both\n  revise_partial: true\n'
FIELDS = {'id': str, 'keys': str, 'events': list, 'expect_commits': list, 'expect_input': str, 'learn': bool, 'profile': str}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_cases(path):
    rows = [json.loads(x) for x in Path(path).read_text(encoding='utf-8').splitlines() if x.strip()]
    for r in rows:
        for k, t in FIELDS.items():
            if not isinstance(r.get(k), t):
                raise SystemExit(f"{r.get('id')}: field {k} is not a {t.__name__}")
        if r['profile'] not in ('stock', 'r3') or not (r['keys'].isascii() and all(isinstance(e, str) and ' ' not in e for e in r['events'])):
            raise SystemExit(f"{r['id']}: bad profile, keys or events")
    if len({r['id'] for r in rows}) != len(rows):
        raise SystemExit('duplicate ids')
    return rows


def one(case, extra=''):
    """Replay one case in a fresh copy; returns the trace record."""
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / 'c.json', Path(tmp) / 'o.jsonl'
        src.write_text(json.dumps([{'id': case['id'], 'keys': case['keys'], 'script': ' '.join(case['events'])}]), encoding='utf-8')
        cmd = [sys.executable, '-B', str(HERE / 'r3_edit_replay.py'), 'proto', str(src), str(out)]
        if case['profile'] == 'r3':
            cmd += ['--settings', R3 + extra, '--params', str(HERE / 'r3_typo_params/cand.params')]
        elif extra:
            cmd += ['--settings', '\nmixed_input:\n' + extra]
        done = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True, encoding='utf-8')
        if done.returncode:
            return {'commits': None, 'errors': [done.stderr[-300:]], 'trace': [{}]}
        return json.loads(out.read_text(encoding='utf-8'))


def replay(rows, extra=''):
    out = []
    for r in rows:
        got = one(r, extra)
        left = got['trace'][-1].get('input') or ''
        ok = not got['errors'] and got['commits'] == r['expect_commits'] and left == r['expect_input']
        out.append({'id': r['id'], 'ok': ok, 'commits': got['commits'], 'input': left, 'errors': got['errors'],
                    'learn_claimed': r['learn'], 'learn_observed': None, 'preedit': got['trace'][-1].get('preedit')})
        print('ok  ' if ok else 'DIFF', r['id'], got['commits'], repr(left), got['errors'] or '', flush=True)
    return out


def place(data, dest):
    """Write beside the target, flush, verify, then rename; refuses to replace a published file."""
    if dest.exists():
        if dest.read_bytes() == data:
            return
        raise SystemExit(f'{dest.name} is already published with other content; use a new version')
    fd, tmp = tempfile.mkstemp(prefix=f'.{dest.name}.', suffix='.tmp', dir=dest.parent)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if Path(tmp).read_bytes() != data:
        raise SystemExit('short write')
    os.rename(tmp, dest)  # on Windows this fails rather than replaces


def publish(source, box, role, name, version, count):
    """Data first, ready last, so a reader never sees a ready that points at half a file."""
    dest = box / f'{role}-{name}{Path(source).suffix}'
    place(Path(source).read_bytes(), dest)
    ready = {'base': BASE, 'role': role, 'version': version, 'file': dest.name, 'sha256': sha(dest), 'count': count}
    if os.environ.get('R4_STOP_BEFORE_READY'):  # the interruption drill
        os._exit(3)
    place((json.dumps(ready, ensure_ascii=False) + '\n').encode(), box / f'{role}-{name}.ready.json')
    print(json.dumps(ready))


def receive(box, role, name):
    """(ready, path) of a complete, unwithdrawn delivery, or None when nothing usable is there."""
    path = box / f'{role}-{name}.ready.json'
    if not path.is_file() or (box / f'{role}-{name}.withdrawn.json').exists():
        return None
    ready = json.loads(path.read_text(encoding='utf-8'))
    file = box / ready['file']
    if ready['base'] != BASE or ready['role'] != role or Path(ready['file']).name != ready['file'] or sha(file) != ready['sha256']:
        raise SystemExit(f'{path.name} does not match its file or base')
    return ready, file


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest='cmd', required=True)
    m = s.add_parser('make')
    m.add_argument('file', type=Path)
    q = s.add_parser('put')
    q.add_argument('file', type=Path)
    c = s.add_parser('check')
    for x in (m, q, c):
        x.add_argument('box', type=Path)
        x.add_argument('role', choices=('desktop', 'cli'))
        x.add_argument('version')
    q.add_argument('count', type=int)
    q.add_argument('--name')
    c.add_argument('--out', type=Path)
    c.add_argument('--extra', default='', help='more lines for mixed_input, e.g. to try another switch')
    a = p.parse_args()
    if a.cmd == 'put':
        return publish(a.file, a.box, a.role, a.name or a.version, a.version, a.count)
    if a.cmd == 'make':
        rows = read_cases(a.file)
        if not all(r['ok'] for r in replay(rows)):
            raise SystemExit('not published: a case does not do what it says')
        return publish(a.file, a.box, a.role, a.version, a.version, len(rows))
    got = receive(a.box, a.role, a.version)
    if not got:
        raise SystemExit('nothing to check')
    ready, file = got
    rows = read_cases(file)
    if len(rows) != ready['count']:
        raise SystemExit(f"count {ready['count']} but {len(rows)} rows")
    print(json.dumps(ready))
    res = replay(rows, a.extra)
    if a.out:
        a.out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in res), encoding='utf-8')
    print(sum(r['ok'] for r in res), 'of', len(res))


if __name__ == '__main__':
    main()
