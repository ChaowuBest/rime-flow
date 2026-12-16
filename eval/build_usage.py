"""Build a diagnostic set from the existing public downloads, without reusing public-cases keys.

Tatoeba Mandarin (CC BY 2.0 FR), Kubernetes and React zh docs (CC BY 4.0).
See fetch_public.py for URLs. One Tatoeba clause per sentence, up to three general mixed
clauses per page plus the targeted abbreviation contexts. Variants of a clause share an origin. This is not a holdout.
"""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from pypinyin import lazy_pinyin

from build_sets import keys_for, normalize
from typo_build import clauses


SHORT = {'requirements': 'reqs', 'requests': 'reqs', 'configuration': 'cfg',
         'namespace': 'ns', 'deployment': 'deploy', 'context': 'ctx', 'controller': 'ctrl'}


def order(value):
    return hashlib.sha256(value.encode('utf-8')).digest()


def build(raw, previous):
    old = [json.loads(line) for line in previous.read_text(encoding='utf-8').splitlines()]
    seen = {r['keys'] for r in old}
    seen.update(keys_for(text) for r in old for text in r['expect'])
    used = {r['source'] for r in old}
    counts = Counter()

    def take(text, source, group):
        keys = keys_for(text)
        if not (6 <= len(keys) <= 64 and keys.isascii() and keys.isalpha()) or keys in seen:
            return None
        seen.add(keys)
        origin = 'usage-' + hashlib.sha256(keys.encode('ascii')).hexdigest()[:16]
        return dict(id=origin, origin=origin, source=source, set=group, split='usage', keys=keys,
                    target=text, expect=[text], kind='mixed' if re.search('[a-zA-Z]', text) else 'zh')

    # Keep both readings of ba and both sides of the n/l confusion in the control set.
    groups = {'把': 'ba-object', '吧': 'ba-final', '你': 'ni', '里': 'li', '了': 'le'}
    for line in sorted((raw / 'tatoeba-cmn.tsv').read_text(encoding='utf-8').splitlines(), key=order):
        idx, _, sentence = line.split('\t', 2)
        if 'tatoeba-zh-' + idx in used:
            continue
        for text in re.split(r'[，。！？、；：,.!?;:“”"（）()\s]+', sentence):
            if not re.fullmatch('[一-鿿]{4,16}', text):
                continue
            try:
                text.encode('gb2312')
            except UnicodeEncodeError:
                continue
            group = next((name for ch, name in groups.items() if ch in text), None)
            if group and counts[group] < 400:
                row = take(text, 'tatoeba/' + idx, group)
                if row:
                    counts[group] += 1
                    yield row
                    break
        if sum(counts.values()) == 400 * len(groups):
            break

    for path in sorted((raw / 'docs').rglob('*.md')):
        source = path.relative_to(raw / 'docs').as_posix()
        if source.split('/')[0] not in ('kubernetes', 'react'):
            continue
        _, mixed = clauses(path)
        selected = 0
        for text in sorted({normalize(t) for t in mixed}, key=order):
            words = re.findall('[a-zA-Z]+', text)
            word = next((w for w in words if w.lower() in SHORT), None)
            if not word and selected >= 3:
                continue
            group = 'full' if word else 'acronym' if any(w.isupper() for w in words) else 'mixed'
            row = take(text, source, group)
            if not row:
                continue
            yield row
            if not word:
                selected += 1
                continue
            short = SHORT[word.lower()]
            literal = re.sub(r'\b' + word + r'\b', short, text, count=1)
            keys = keys_for(literal)
            if keys in seen:
                continue
            seen.add(keys)
            # Two distinct intentions for the same keystrokes, scored separately.
            for goal, target in [('literal', literal), ('expand', text)]:
                yield {**row, 'id': row['id'] + '-' + goal, 'set': goal, 'target': target,
                       'expect': [target], 'keys': keys, 'short': short, 'full': word}


def confused(rows):
    """Change only the initial of the first designated 你 or 里, keeping the original target."""
    for r in rows:
        if r['set'] not in ('li', 'ni'):
            continue
        parts = lazy_pinyin(r['target'])
        i = r['target'].index('你' if r['set'] == 'ni' else '里')
        if parts[i] != r['set'] or ''.join(parts) != r['keys']:
            raise ValueError(f"unexpected pronunciation in {r['id']}")
        parts[i] = 'ni' if parts[i] == 'li' else 'li'
        yield {**r, 'keys': ''.join(parts), 'split': 'confusion'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw', type=Path, default=Path('.work/data'))
    p.add_argument('--out', type=Path, default=Path('.work/data/usage.jsonl'))
    p.add_argument('--confuse-nl', action='store_true', help='emit only the paired n/l stress inputs')
    args = p.parse_args()
    for project in ('kubernetes', 'react'):
        if not any((args.raw / 'docs' / project).rglob('*.md')):
            p.error(f'missing {project} docs, run fetch_public.py')
    rows = list(build(args.raw, args.raw / 'public-cases.jsonl'))
    if args.confuse_nl:
        rows = list(confused(rows))
    if not rows or len({r['id'] for r in rows}) != len(rows):
        p.error('empty or duplicate case IDs')
    with args.out.open('x', encoding='utf-8', newline='\n') as out:
        for row in rows:
            out.write(json.dumps(row, ensure_ascii=False) + '\n')
    print(len(rows), 'rows', {k: len({r[k] for r in rows}) for k in ('keys', 'origin', 'source')})
    print(Counter(r['set'] for r in rows), Counter(r['short'] for r in rows if r['set'] == 'literal'))
    print('sha256', hashlib.sha256(args.out.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
