"""Install into a private copy of a Rime user directory, type, uninstall and compare.

Prints counts only: candidates may contain words from the directory's own dictionaries.
"""
import argparse
import contextlib
import io
import json
import sys
from pathlib import Path

from report import hit
from rime import Rime
from workspace import PROJECT, private_copy

sys.path.insert(0, str(PROJECT))
from tools.install import CUSTOM, install, uninstall  # noqa: E402


def candidates(weasel, root, cases):
    rime = Rime(weasel, root)
    rime.deploy()
    sid = rime.session()
    out = []
    for c in cases:
        for ch in c['keys']:
            rime.key(sid, ord(ch))
        out.append(rime.candidates(sid, 6))
        rime.clear(sid)
    rime.close(sid)
    rime.finalize()
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('user', type=Path)
    p.add_argument('--weasel', type=Path, default=Path(r'C:\Program Files\Rime\weasel-0.17.4'))
    p.add_argument('--cases', type=Path, default=Path('.work/data/public-cases.jsonl'))
    p.add_argument('--split', default='dev2')
    p.add_argument('--per-set', type=int, default=60)
    p.add_argument('--terms', type=Path)
    args = p.parse_args()
    cases, seen = [], {}
    for c in map(json.loads, args.cases.read_text(encoding='utf-8').splitlines()):
        if c['split'] == args.split and seen.get(c['set'], 0) < args.per_set:
            seen[c['set']] = seen.get(c['set'], 0) + 1
            cases.append(c)
    with private_copy(args.user) as root:
        custom = (root / CUSTOM).read_bytes() if (root / CUSTOM).exists() else None
        before = candidates(args.weasel, root, cases)
        with contextlib.redirect_stdout(io.StringIO()):
            install(root, args.terms)
        during = candidates(args.weasel, root, cases)
        with contextlib.redirect_stdout(io.StringIO()):
            code = uninstall(root)
        after = candidates(args.weasel, root, cases)
        restored = ((root / CUSTOM).read_bytes() if (root / CUSTOM).exists() else None) == custom
    for name in seen:
        ix = [i for i, c in enumerate(cases) if c['set'] == name]
        right = [sum(hit(run[i][:1], cases[i]['expect']) for i in ix) for run in (before, during)]
        page = sum(hit(during[i], cases[i]['expect']) for i in ix)
        lost = sum(hit(before[i][:1], cases[i]['expect']) and not hit(during[i][:1], cases[i]['expect']) for i in ix)
        moved = sum(before[i][:1] != during[i][:1] for i in ix)
        print(f'{name}: n {len(ix)}, first right {right[0]} -> {right[1]}, page {page}, lost {lost}, first changed {moved}')
    differ = sum(a != b for a, b in zip(before, after))
    print(f'uninstall exit {code}, configuration restored {restored}, candidates still different {differ}/{len(cases)}')
    if code or not restored or differ:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
