"""First candidates for a few inputs with no terms.tsv, a valid one and one with an added bad row.

Each list runs in its own private copy of the stock schema; only synthetic words are used.
"""
import argparse
import json
import sys
from pathlib import Path

import personal_common
from personal_common import STOCK, User, engine

GOOD = 'herdr\therdr\t2\n'
LISTS = {'none': '', 'good': GOOD, 'bad': GOOD + 'bad\n'}
KEYS = ('wozaiyongherdr', 'bangwocheckyixia', 'nihao')


def use_dll(dll):
    """Install `dll` instead of this checkout's build, e.g. one built from the baseline commit."""
    files = personal_common.variant_files

    def swapped(*args, **kw):
        translator, chosen = files(*args, **kw)
        return translator, {**chosen, 'mixed-input/rime_mixed_input.dll': Path(dll)}
    personal_common.variant_files = swapped


def first(terms, keys, policy='common', env=STOCK):
    with engine(env, policy=policy, terms=terms) as (rime, _):
        user = User(rime)
        return {k: (user.look(k) or [''])[0] for k in keys}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--dll', type=Path, help='plugin DLL to install instead of target/release')
    args = p.parse_args()
    if args.dll:
        use_dll(args.dll)
    out = {name: first(terms, KEYS, env=args.env) for name, terms in LISTS.items()}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == '__main__':
    main()
