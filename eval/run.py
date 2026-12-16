"""Type every case into a private copy of a Rime directory and record candidates, latency and memory.

Each case is typed key by key. After every key the first page is fetched, as a candidate
window would do, and the time of both steps is recorded. Nothing is committed, so the
cases cannot teach the user dictionary and the order of cases does not matter.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import psutil

from rime import ESCAPE, Rime
from workspace import PROJECT, SCHEMA, add_pack, digest, install, private_copy

def variant_files(name, lexicon, terms=None, plugin=PROJECT):
    if name == 'base':
        return None, {}
    if name == 'v0':
        translator, files = 'lua_translator@*mixed_input', {
            'lua/mixed_input.lua': plugin / 'lua/mixed_input.lua',
            'mixed-input/rime_mixed_input.dll': plugin / 'target/release/rime_mixed_input.dll',
            'mixed-input/merged_lexicon.bin': lexicon,
        }
    elif name == 'b1':
        translator, files = 'lua_translator@*mixed_split', {
            'lua/mixed_split.lua': plugin / 'lua/mixed_split.lua',
            'mixed-input/rime_mixed_input.dll': plugin / 'target/release/rime_mixed_input.dll',
            'mixed-input/english.tsv': PROJECT / 'private/english.tsv',
            'mixed-input/pinyin.tsv': PROJECT / 'private/pinyin.tsv',
        }
    else:
        raise SystemExit(f'unknown variant {name}')
    if terms:
        files['mixed-input/terms.tsv'] = terms
    return translator, files


def memory():
    m = psutil.Process().memory_full_info()
    return {'private_mib': m.private / 2**20, 'working_set_mib': m.rss / 2**20,
            'uss_mib': m.uss / 2**20}


def git(*args):
    return subprocess.run(['git', *args], cwd=PROJECT, capture_output=True, text=True,
                          encoding='utf-8', check=True).stdout.strip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weasel', type=Path, default=Path(r'C:\Program Files\Rime\weasel-0.17.4'))
    p.add_argument('--env', type=Path, default=Path('.work/env/stock'),
                   help='deployed Rime directory; it is copied, never written')
    p.add_argument('--variant', default='base')
    p.add_argument('--lexicon', type=Path, default=Path('private/merged_lexicon.bin'))
    p.add_argument('--params', type=Path, help='optional segment.params for b1')
    p.add_argument('--terms', type=Path, help='reviewed personal terms to load')
    p.add_argument('--pack', type=Path, help='dictionary pack from tools/build_pack.py to deploy')
    p.add_argument('--plugin', type=Path, default=PROJECT, help='checkout that provides lua/ and target/release')
    p.add_argument('--cases', type=Path, default=Path('.work/data/public-cases.jsonl'))
    p.add_argument('--split', default='dev')
    p.add_argument('--sets', default='')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--top', type=int, default=10)
    args = p.parse_args()

    sets = set(filter(None, args.sets.split(',')))
    cases = [json.loads(line) for line in args.cases.read_text(encoding='utf-8').splitlines()]
    cases = [c for c in cases if c['split'] == args.split and (not sets or c['set'] in sets)]

    ids = [c['id'] for c in cases]
    if len(set(ids)) != len(ids):
        raise SystemExit('duplicate case ids; rebuild the cases with build_sets.py')
    translator, files = variant_files(args.variant, args.lexicon, args.terms, args.plugin)
    if args.params:
        if args.variant != 'b1':
            p.error('--params is only supported by b1')
        files['mixed-input/segment.params'] = args.params
    origin = {'commit': git('rev-parse', '--short', 'HEAD'), 'dirty': bool(git('status', '--porcelain')),
            'argv': sys.argv[1:], 'case_file': digest(args.cases),
            'files': {dest: digest(src) for dest, src in files.items()}}
    with private_copy(args.env) as root:
        if args.pack:
            origin['files'][args.pack.name] = digest(args.pack)
            add_pack(Rime, args.weasel, root, args.pack)
        install(root, translator, files)
        if (root / 'lua/mixed_hooks.lua').is_file():
            origin['files']['lua/mixed_hooks.lua'] = digest(root / 'lua/mixed_hooks.lua')
        origin['schema'] = digest(root / SCHEMA)
        mem = {'start': memory()}
        t0 = time.perf_counter()
        rime = Rime(args.weasel, root)
        sid = rime.session()
        mem['session'] = memory()
        startup_ms = (time.perf_counter() - t0) * 1000
        results = []
        for case in cases:
            lat = []
            for ch in case['keys']:
                k0 = time.perf_counter()
                rime.key(sid, ord(ch))
                rime.candidates(sid, 6)
                lat.append((time.perf_counter() - k0) * 1000)
            top = rime.candidates(sid, args.top)
            rime.key(sid, ESCAPE)
            rime.clear(sid)
            results.append({**case, 'top': top, 'lat_ms': lat})
        mem['end'] = memory()
        rime.close(sid)
        rime.finalize()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    meta = {**origin, 'variant': args.variant, 'split': args.split, 'sets': sorted(sets), 'cases': len(results),
            'startup_ms': startup_ms, 'memory': mem}
    with args.out.open('w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps({'meta': meta}, ensure_ascii=False) + '\n')
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(json.dumps(meta, indent=1))


if __name__ == '__main__':
    main()
