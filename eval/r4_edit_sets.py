"""Sentences for the editing study, grouped by where the host's first sentence goes wrong.

  first   POOL.jsonl OUT.jsonl     type every row once and record the first sentence shown
  select  FIRST.jsonl OUT.jsonl    stratify by the position of the mistake, one row per origin
  blind   DOCS_DIR OUT.jsonl       pool from sources no earlier round has read: a docs project
                                   given by its directory, and Tatoeba sentences outside
                                   usage.jsonl and public-cases.jsonl

Groups of `select`: head, middle, tail (all wrong text inside that third), several (more than
one third), right (nothing to fix), typo (a right sentence with one letter of one word left
out, doubled, swapped with the next or replaced by a neighbour on the keyboard).
Groups are read off the engine's output, so counts per group are quotas, not frequencies; the
share of each group in the pool is printed.
"""
import argparse
import difflib
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from build_sets import keys_for, normalize

NEAR = dict(zip('qwertyuiopasdfghjklzxcvbnm',
                'wqwertyuiosaasdfghjkxzxcvb'))


def rows_of(path):
    return [json.loads(x) for x in Path(path).read_text(encoding='utf-8').splitlines() if x.strip()]


def dump(rows, path):
    Path(path).write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8', newline='\n')
    print(len(rows), 'rows', hashlib.sha256(Path(path).read_bytes()).hexdigest())


def order(text, salt):
    return hashlib.sha256(f'{salt}:{text}'.encode()).digest()


def first(a):
    import r4_edit_env as env4
    from perf_lock import bench_lock
    rows = [r for r in rows_of(a.pool) if a.shortest <= len(r['keys']) <= 64]
    rows.sort(key=lambda r: order(r['origin'], a.seed))
    seen, pool = set(), []
    for r in rows:
        if r['keys'] not in seen and r['origin'] not in seen:
            seen.update((r['keys'], r['origin']))
            pool.append(r)
    with bench_lock(), env4.engine() as (rime, _):
        sid = rime.session()
        for r in pool[:a.limit]:
            rime.clear(sid)
            rime.commit(sid)
            for ch in r['keys']:
                rime.key(sid, ch)
            r['initial'] = ((rime.context(sid) or {}).get('candidates') or [''])[0]
    dump(pool[:a.limit], a.out)


def place(initial, target):
    """Thirds of the target (by characters) that hold wrong text; case and spaces do not count."""
    x, y = re.sub(r'\s', '', initial).lower(), re.sub(r'\s', '', target).lower()
    thirds = set()
    for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if tag != 'equal':
            thirds.update(min(2, j * 3 // len(y)) for j in range(j1, max(j2, j1 + 1)))
    return thirds


def mistype(row, rng):
    """One mistyped letter inside a word of the target, never its first."""
    words, at = [], 0
    for tok in re.findall('[一-鿿]|[A-Za-z]+', row['target']):
        n = len(keys_for(tok))
        words.append((at, n))
        at += n
    words = [(a, n) for a, n in words if n >= 3]
    if at != len(row['keys']) or not words:
        return None
    a, n = rng.choice(words)
    k, keys = a + rng.randrange(1, n), row['keys']
    kind = rng.choice(('omit', 'double', 'swap', 'near'))
    if kind == 'omit':
        typed = keys[:k] + keys[k + 1:]
    elif kind == 'double':
        typed = keys[:k] + keys[k] + keys[k:]
    elif kind == 'near':
        typed = keys[:k] + NEAR[keys[k]] + keys[k + 1:]
    else:
        if k + 1 >= a + n or keys[k] == keys[k + 1]:
            return None
        typed = keys[:k] + keys[k + 1] + keys[k] + keys[k + 2:]
    third = ('head', 'middle', 'tail')[min(2, k * 3 // len(keys))]
    return {**row, 'id': row['id'] + '-typo', 'keys': typed, 'intended_keys': keys, 'set': 'typo', 'tags': ['typo', kind, third]}


def select(a):
    groups, rng = defaultdict(list), random.Random(a.seed)
    rows = rows_of(a.pool)
    for r in rows:
        if not r['initial']:
            groups['empty'].append(r)
            continue
        thirds = place(r['initial'], r['target'])
        name = 'right' if not thirds else 'several' if len(thirds) > 1 else ('head', 'middle', 'tail')[thirds.pop()]
        groups[name].append(r)
    print('pool', len(rows), dict(Counter({k: len(v) for k, v in groups.items()})))
    out = []
    for name in ('head', 'middle', 'tail', 'several', 'right'):
        both = defaultdict(list)
        for r in groups[name]:
            both[r['kind']].append(r)
        for kind, part in sorted(both.items()):
            part.sort(key=lambda r: order(r['origin'], a.seed))
            out += [{**r, 'source_set': r['set'], 'set': name, 'tags': [name, kind]} for r in part[:a.quota]]
    taken = {r['origin'] for r in out}
    typos = [t for t in (mistype(r, rng) for r in sorted(groups['right'], key=lambda r: order(r['origin'], a.seed))
                         if r['origin'] not in taken) if t]
    out += typos[:2 * a.quota]
    for r in out:
        r.pop('initial')
    print(Counter((r['set'], r['kind']) for r in out))
    dump(out, a.out)


def blind(a):
    from typo_build import clauses
    data = Path('.work/data')
    old = rows_of(data / 'usage.jsonl') + rows_of(data / 'public-cases.jsonl')
    old += [r for path in a.seen for r in rows_of(path)]
    used = {r['source'].removeprefix('tatoeba/').removeprefix('tatoeba-zh-') for r in old}
    seen = {r['keys'] for r in old}
    rows = []

    def take(text, source, origin, kind):
        keys = keys_for(text)
        if 12 <= len(keys) <= 64 and keys.isascii() and keys.isalpha() and keys not in seen:
            seen.add(keys)
            rows.append({'id': 'blind-' + hashlib.sha256(keys.encode()).hexdigest()[:12], 'origin': origin, 'source': source,
                         'set': 'blind', 'keys': keys, 'target': text, 'kind': kind})
            return True
    lines = sorted((data / 'tatoeba-cmn.tsv').read_text(encoding='utf-8').splitlines(), key=lambda x: order(x, a.seed))
    count = 0
    for line in lines:
        idx, _, sentence = line.split('\t', 2)
        if idx in used or count >= a.limit:
            continue
        for text in re.split(r'[，。！？、；：,.!?;:“”"（）()\s]+', sentence):
            if re.fullmatch('[一-鿿]{6,16}', text) and text.encode('gb2312', 'ignore').decode('gb2312') == text:
                count += bool(take(text, 'tatoeba/' + idx, 'tatoeba/' + idx, 'zh'))
                break
    for path in sorted(Path(a.pool).rglob('*.md')):
        name = path.relative_to(a.pool).as_posix()
        n = 0
        for text in sorted({normalize(t) for t in clauses(path)[1]}, key=lambda t: order(t, a.seed)):
            n += bool(n < 12 and take(text, f'{a.name}/{name}', f'{a.name}/{name}#{n}', 'mixed'))
    print(Counter(r['kind'] for r in rows), 'pages', len({r['source'] for r in rows if r['kind'] == 'mixed'}))
    dump(rows, a.out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('cmd', choices=('first', 'select', 'blind'))
    p.add_argument('pool')
    p.add_argument('out')
    p.add_argument('--seed', default='r4-edit-dev')
    p.add_argument('--limit', type=int, default=3000)
    p.add_argument('--quota', type=int, default=20, help='rows per group and kind')
    p.add_argument('--shortest', type=int, default=12)
    p.add_argument('--name', default='docs')
    p.add_argument('--seen', nargs='*', default=[], help='pools already used')
    a = p.parse_args()
    {'first': first, 'select': select, 'blind': blind}[a.cmd](a)


if __name__ == '__main__':
    main()
