"""Type every case into an isolated Rime session and record candidates, latency and memory.

Each case is typed key by key. After every key the first page is fetched, as a candidate
window would do, and the time of both steps is recorded. Nothing is committed, so the
cases cannot teach the user dictionary and the order of cases does not matter.
"""
import argparse
import json
import shutil
import time
from pathlib import Path

import psutil

from rime import ESCAPE, Rime

PROJECT = Path(__file__).resolve().parents[1]
MARKER = '  translators:\n'


def install_plugin(root, translator, files):
    schema = root / 'build/wanxiang.schema.yaml'
    src = (root / 'build/wanxiang.schema.yaml.orig').read_text(encoding='utf-8')
    if translator:
        if src.count(MARKER) != 1:
            raise ValueError('unexpected schema layout')
        src = src.replace(MARKER, MARKER + f'    - {translator}\n')
    schema.write_text(src, encoding='utf-8', newline='\n')
    data = root / 'mixed-input'
    shutil.rmtree(data, ignore_errors=True)
    for dest, source in files.items():
        (root / dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, root / dest)


def variant_files(name, lexicon):
    if name == 'base':
        return None, {}
    if name == 'v0':
        return 'lua_translator@*mixed_input', {
            'lua/mixed_input.lua': PROJECT / 'lua/mixed_input.lua',
            'mixed-input/rime_mixed_input.dll': PROJECT / 'target/release/rime_mixed_input.dll',
            'mixed-input/merged_lexicon.bin': lexicon,
        }
    if name == 'b1':
        return 'lua_translator@*mixed_split', {
            'lua/mixed_split.lua': PROJECT / 'lua/mixed_split.lua',
            'mixed-input/rime_mixed_input.dll': PROJECT / 'target/release/rime_mixed_input.dll',
            'mixed-input/english.tsv': PROJECT / 'private/english.tsv',
            'mixed-input/pinyin.tsv': PROJECT / 'private/pinyin.tsv',
        }
    raise SystemExit(f'unknown variant {name}')


def memory():
    m = psutil.Process().memory_full_info()
    return {'private_mib': m.private / 2**20, 'working_set_mib': m.rss / 2**20,
            'uss_mib': m.uss / 2**20}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--weasel', type=Path, default=Path(r'C:\Program Files\Rime\weasel-0.17.4'))
    p.add_argument('--env', type=Path, default=Path('.work/env/stock'))
    p.add_argument('--variant', default='base')
    p.add_argument('--lexicon', type=Path, default=Path('private/merged_lexicon.bin'))
    p.add_argument('--cases', type=Path, default=Path('.work/data/public-cases.jsonl'))
    p.add_argument('--split', default='dev')
    p.add_argument('--sets', default='')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--top', type=int, default=10)
    args = p.parse_args()

    root = args.env.resolve()
    for db in root.glob('*.userdb'):
        shutil.rmtree(db)
    translator, files = variant_files(args.variant, args.lexicon)
    install_plugin(root, translator, files)
    sets = set(filter(None, args.sets.split(',')))
    cases = [json.loads(line) for line in args.cases.read_text(encoding='utf-8').splitlines()]
    cases = [c for c in cases if c['split'] == args.split and (not sets or c['set'] in sets)]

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
    meta = {'variant': args.variant, 'split': args.split, 'sets': sorted(sets), 'cases': len(results),
            'startup_ms': startup_ms, 'memory': mem}
    with args.out.open('w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps({'meta': meta}, ensure_ascii=False) + '\n')
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')
    print(json.dumps(meta, indent=1))


if __name__ == '__main__':
    main()
