"""Faults in the personal list and in the base files, each in its own private copy of the stock schema.

The list is installed, then the copy is damaged the way the condition says, and only then does
the first session load the plugin. Prints the first candidate per key and which reference it
matches: `none` (no list), `good` (the valid rows), or `off` (mixed input switched off).
Only synthetic words are used.
"""
import argparse
import contextlib
import ctypes
import getpass
import itertools
import json
import string
import subprocess
from pathlib import Path

from personal_common import STOCK, User, engine
from r3_load_repro import use_dll

GOOD = 'herdr\therdr\t2\nQivora\tqivora\t2\n'
KEYS = ('wozaiyongherdr', 'dakaiqivorashishi', 'bangwocheckyixia', 'nihao')


def filler(n):
    """`n` valid English rows of invented words that no pinyin test input contains."""
    words = (''.join(p) for p in itertools.product('vxz', string.ascii_lowercase, string.ascii_lowercase,
                                                     'vxz'))
    return ''.join(f'{w}\t{w}\t1\n' for w in itertools.islice(words, n))


@contextlib.contextmanager
def locked(path):
    """Open `path` with no sharing, as an editor or sync tool holding it would."""
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    h = k32.CreateFileW(str(path), 0x80000000, 0, None, 3, 0x80, None)
    if h in (None, ctypes.c_void_p(-1).value):
        raise OSError(ctypes.get_last_error(), 'cannot lock')
    try:
        yield
    finally:
        k32.CloseHandle(ctypes.c_void_p(h))


@contextlib.contextmanager
def unreadable(path):
    who = getpass.getuser()
    subprocess.run(['icacls', str(path), '/deny', f'{who}:(RD)'], check=True, capture_output=True)
    try:
        yield
    finally:
        subprocess.run(['icacls', str(path), '/remove:d', who], check=True, capture_output=True)


def write(name, data):
    def tamper(root):
        path = root / 'mixed-input' / name
        path.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8'))
        return contextlib.nullcontext()
    return tamper


def directory(root):
    path = root / 'mixed-input/terms.tsv'
    path.unlink()
    path.mkdir()
    return contextlib.nullcontext()


# name: (terms.tsv text, tamper after install, expected reference)
CONDITIONS = {
    'none': ('', None, 'none'),
    'good': (GOOD, None, 'good'),
    'bad row': (GOOD + 'bad\n', None, 'good'),
    'weight 0 row': ('herdr\therdr\t0\nQivora\tqivora\t2\n', None, 'qivora only'),
    'BOM and CRLF': ('﻿' + GOOD.replace('\n', '\r\n'), None, 'good'),
    'long row': (GOOD + 'x' * 200_000 + '\n', None, 'good'),
    '2000 rows': (GOOD + filler(1998), None, 'good'),
    '2001 rows': (GOOD + filler(1999), None, 'none'),
    'over 1 MiB': (GOOD, write('terms.tsv', GOOD + '\n' * (1024 * 1024)), 'none'),
    'GBK': (GOOD, write('terms.tsv', (GOOD + '云翎\tyunling\t2\n').encode('gbk')), 'none'),
    'locked': (GOOD, lambda root: locked(root / 'mixed-input/terms.tsv'), 'none'),
    'no read access': (GOOD, lambda root: unreadable(root / 'mixed-input/terms.tsv'), 'none'),
    'directory': (GOOD, directory, 'none'),
    'english.tsv broken': (GOOD, write('english.tsv', 'check 5000\n'), 'off'),
    'segment.params broken': (GOOD, write('segment.params', 'nosuch=1'), 'off'),
}


def first(terms, tamper, env):
    with engine(env, policy='common', terms=terms) as (rime, root):
        with tamper(root) if tamper else contextlib.nullcontext():
            user = User(rime)
        return [(user.look(k) or [''])[0] for k in KEYS]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--env', type=Path, default=STOCK)
    p.add_argument('--dll', type=Path, help='plugin DLL to install instead of target/release')
    p.add_argument('--only', help='comma-separated condition names')
    args = p.parse_args()
    if args.dll:
        use_dll(args.dll)
    names = args.only.split(',') if args.only else list(CONDITIONS)
    refs = {'none': first('', None, args.env), 'good': first(GOOD, None, args.env)}
    # Mixed input off: only the host's own sentences remain.
    refs['off'] = first(GOOD, write('pinyin.tsv', 'broken'), args.env)
    refs['qivora only'] = [refs['none'][0], *refs['good'][1:]]
    wrong = 0
    for name in names:
        terms, tamper, want = CONDITIONS[name]
        got = first(terms, tamper, args.env)
        match = [r for r in ('good', 'none', 'qivora only', 'off') if refs[r] == got]
        wrong += want not in match
        print(json.dumps({'condition': name, 'expected': want, 'matches': match, 'first': got},
                         ensure_ascii=False))
    raise SystemExit(1 if wrong else 0)


if __name__ == '__main__':
    main()
