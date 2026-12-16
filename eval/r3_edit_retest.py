"""Minimal R3 retest: replay eval/r3_edit_retest.json and compare the commits with the expected ones.

Each case is typed, then its script is played (tokens as in revision_replay.py; in #pick:TEXT an
underscore stands for a space). `expect` is checked against the work-tree Lua with R3 on (the
benchmark settings; a case with "settings": "early" runs with mixed_input/revise_cut_early: true),
`expect_base_lua`, where given and not null, against the Lua of the study's base commit.
Numbered picks follow the menu of this study's engine (fixed Wanxiang data, learning off); a
different librime build or dictionary may order rows differently, so the `-label` cases, which
pick by text, are the ones to trust when only the numbered ones differ.

Usage: r3_edit_retest.py [--lib PATH] [--env PATH] [--shared PATH] [--cases eval/r3_edit_retest.json]
Exit status 1 when any expected commit differs.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


ON = '\nmixed_input:\n  revise_cut: both\n  revise_partial: true\n'
EARLY = ON + '  revise_cut_early: true\n'


def replay(variant, cases, a, settings=''):
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / 'cases.json', Path(tmp) / 'out.jsonl'
        src.write_text(json.dumps([{k: c[k] for k in ('id', 'keys', 'script')} for c in cases],
                                  ensure_ascii=False), encoding='utf-8')
        cmd = [sys.executable, '-B', str(HERE / 'r3_edit_replay.py'), variant, str(src), str(out)]
        for k in ('lib', 'env', 'shared'):
            if getattr(a, k):
                cmd += [f'--{k}', str(getattr(a, k).resolve())]
        if settings:
            cmd += ['--settings', settings]
        subprocess.run(cmd, cwd=HERE, check=True)
        return {r['id']: r for r in map(json.loads, out.read_text(encoding='utf-8').splitlines())}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--cases', type=Path, default=HERE / 'r3_edit_retest.json')
    p.add_argument('--lib', type=Path)
    p.add_argument('--env', type=Path)
    p.add_argument('--shared', type=Path)
    a = p.parse_args()
    cases = json.loads(a.cases.read_text(encoding='utf-8'))
    plain = [c for c in cases if not c.get('settings')]
    early = [c for c in cases if c.get('settings') == 'early']
    got = {'proto': {**replay('proto', plain, a, ON), **(replay('proto', early, a, EARLY) if early else {})},
           'base_lua': replay('base_lua', plain, a)}
    bad = 0
    print('| case | variant | expected | got | |')
    print('|---|---|---|---|---|')
    for c in cases:
        for variant, key in (('proto', 'expect'), ('base_lua', 'expect_base_lua')):
            r = got[variant].get(c['id'], {})
            commits = r.get('commits')
            want = c.get(key)
            ok = want is not None and commits == want and not r.get('errors') and not r['trace'][-1]['input']
            mark = '' if want is None else ('ok' if ok else 'DIFF')
            bad += mark == 'DIFF'
            print(f"| {c['id']} | {variant} | {want} | {commits} | {mark} |")
    print(f'\n{bad} difference(s)')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
