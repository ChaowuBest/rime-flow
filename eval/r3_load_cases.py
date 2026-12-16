"""Replay list cases: each list and its `same_as` list in their own private copies, same keys.

A case is {id, terms, same_as, keys, check, learned?}; only these fields are read, as data.
Prints, per case, whether the first page of every key matches, and the first candidates.
"""
import argparse
import json
import sys
from pathlib import Path

from personal_common import STOCK, User, engine
from r3_load_repro import use_dll


def pages(terms, keys, learned, env):
    with engine(env, policy='common', terms=terms, remember=learned is not None, learned=learned) as (rime, _):
        user = User(rime)
        return [user.look(k) for k in keys]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('cases', type=Path)
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--dll', type=Path, help='plugin DLL to install instead of target/release')
    args = p.parse_args()
    if args.dll:
        use_dll(args.dll)
    failed = 0
    for case in json.loads(args.cases.read_text(encoding='utf-8')):
        keys, learned = [str(k) for k in case['keys']], case.get('learned')
        got = pages(str(case['terms']), keys, learned, args.env)
        want = pages(str(case['same_as']), keys, learned, args.env)
        same = got == want
        failed += not same
        print(json.dumps({'id': case['id'], 'same_page': same,
                          'first': {k: (g or [''])[0] for k, g in zip(keys, got)},
                          **({} if same else {'want': {k: w[:3] for k, w in zip(keys, want)},
                                              'got': {k: g[:3] for k, g in zip(keys, got)}})},
                         ensure_ascii=False))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
