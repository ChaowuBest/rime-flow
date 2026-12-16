"""R3-B: build the grouped development and held-out sets for Chinese typo correction.

Sources are public pages fetched from GitHub at fixed commits (see docs/r3-typo.md): Vue
docs zh-cn (CC BY 4.0), the Rust book zh-cn (MIT or Apache-2.0) and the Chinese files of
chatterbot-corpus (BSD-3-Clause). None of them was used in earlier rounds. Kubernetes,
React and MDN clauses (earlier rounds) are excluded by their letters.

Grouping: one page or one corpus file is one group. Every clause and every variant made from
it stays in its group's split, chosen by a salted hash of the group name, never by results.
Clauses are de-duplicated by text and by letters before any slip is made.

Per clean clause (`origin`):
- clean: as written (protection);
- miss: one key left out inside the Chinese letters, never in the last syllable;
- legal: one slip that leaves the touched syllables readable as whole pinyin
  (`cls` 2: no pinyin word with those letters, 3: the letters are a pinyin word themselves);
- other: one neighbouring-key, swapped, doubled or extra key, mostly unreadable (`cls` 1);
- abbrev (Chinese only): one or two syllables typed as initials (protection);
- prefix (Chinese only): the clause cut inside its last syllable (protection, no truth);
- entypo (mixed only): one slip inside an English word of 5+ letters.
Long inputs join clauses of one group into 21-40, 41-64 and 65-90 letters, clean and missing.
"""
import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_sets import HAN, keys_for, normalize  # noqa: E402
from typo_build import SYLLABLES, clauses, neighbours, whole  # noqa: E402
from pypinyin import Style, lazy_pinyin  # noqa: E402

SALT = 'r3-duet-b-v1'


def syllable_spans(text):
    """(start, end) key range of every Han syllable, in keys_for order, plus English ranges."""
    out, pos = [], 0
    for tok in re.findall(r'[一-鿿]+|[A-Za-z]+', text):
        if HAN.match(tok):
            for s in lazy_pinyin(tok, style=Style.NORMAL, errors='ignore'):
                out.append((pos, pos + len(s), True))
                pos += len(s)
        else:
            out.append((pos, pos + len(tok), False))
            pos += len(tok)
    return out


def slip_at(keys, i, kind, rng):
    if kind == 'near':
        n = neighbours(keys[i])
        return keys[:i] + rng.choice(n) + keys[i + 1:] if n else None
    if kind == 'swap':
        if i + 1 >= len(keys) or keys[i] == keys[i + 1]:
            return None
        return keys[:i] + keys[i + 1] + keys[i] + keys[i + 2:]
    if kind == 'double':
        return keys[:i] + keys[i] + keys[i:]
    if kind == 'extra':
        n = neighbours(keys[i])
        return keys[:i + 1] + rng.choice(n) + keys[i + 1:] if n else None
    return keys[:i] + keys[i + 1:]


def touched(spans, i, kind):
    """Indices of the syllables a slip at key `i` changes."""
    hit = [k for k, (a, b, _) in enumerate(spans) if a <= i < b]
    if kind == 'swap' and i + 1 < spans[-1][1]:
        hit += [k for k, (a, b, _) in enumerate(spans) if a <= i + 1 < b]
    return sorted(set(hit))


def classify(typed, keys, spans, syl, words):
    """1: the touched syllables no longer read as whole pinyin; 2: they read but are not a
    pinyin word; 3: they spell a pinyin word themselves (alone or with a neighbour)."""
    a, b = spans[syl[0]][0], spans[syl[-1]][1] + len(typed) - len(keys)
    win = typed[a:b]
    if not win or not whole(win):
        return 1, win
    if win in words:
        return 3, win
    for lo in range(max(0, syl[0] - 1), syl[0] + 1):
        for hi in range(syl[-1], min(len(spans) - 1, syl[-1] + 1) + 1):
            if not all(spans[k][2] for k in range(lo, hi + 1)):
                continue
            w = typed[spans[lo][0]:spans[hi][1] + len(typed) - len(keys)]
            if (lo, hi) != (syl[0], syl[-1]) and w in words and whole(w):
                return 3, w
    return 2, win


def english_distance(spans, i):
    en = [(a, b) for a, b, han in spans if not han]
    if not en:
        return None
    return min(min(abs(i - a), abs(i - b)) for a, b in en)


def doc_clauses(path):
    return clauses(path)


def yml_clauses(path):
    zh, mixed = [], []
    for line in path.read_text(encoding='utf-8').splitlines():
        m = re.match(r'^\s*-\s+(?:-\s+)?(.+)$', line)
        if not m or line.startswith('categories') or m.group(1).strip() in ('conversations',):
            continue
        for clause in re.findall(r'[一-鿿A-Za-z ]+', m.group(1)):
            clause = clause.strip()
            words = re.findall('[A-Za-z]+', clause)
            han = ''.join(re.findall('[一-鿿]', clause))
            try:
                han.encode('gb2312')
            except UnicodeEncodeError:
                continue
            if not words and 4 <= len(clause) <= 24 and clause == han:
                zh.append(clause)
            elif 1 <= len(words) <= 3 and len(han) >= 3:
                mixed.append(clause)
    return zh, mixed


def sources(root):
    vue = root / 'docs-zh-cn/src'
    for p in sorted(vue.rglob('*.md')):
        yield f'vue/{p.relative_to(vue).as_posix()}', doc_clauses(p)
    book = root / 'book-cn/src'
    for p in sorted(book.glob('*.md')):
        yield f'rustbook/{p.name}', doc_clauses(p)
    bot = root / 'chatterbot-corpus/chatterbot_corpus/data/chinese'
    for p in sorted(bot.glob('*.yml')):
        yield f'chatterbot/{p.name}', yml_clauses(p)


def split_of(group, dev_share):
    return 'dev' if hashlib.sha256(f'{SALT}:{group}'.encode()).digest()[0] < 256 * dev_share else 'held'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--src', type=Path, required=True, help='folder with docs-zh-cn, book-cn, chatterbot-corpus')
    p.add_argument('--old-docs', type=Path, help='earlier rounds\' docs folder (kubernetes, react, mdn) to exclude')
    p.add_argument('--pinyin', type=Path, default=Path('private/pinyin.tsv'))
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--per-group', type=int, default=4, help='clauses of each kind per group')
    p.add_argument('--dev-share', type=float, default=0.3)
    args = p.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists')
    words = set()
    for line in args.pinyin.read_text(encoding='utf-8').splitlines():
        k, n = line.split('\t')
        if int(n) >= 1000:
            words.add(k.replace("'", ''))
    old = set()
    if args.old_docs:
        for project in ('kubernetes', 'react', 'mdn'):
            for path in sorted((args.old_docs / project).rglob('*.md')):
                for found in clauses(path):
                    old.update(keys_for(c) for c in found)
    seen_text, seen_keys = set(), set(old)
    pool = []
    for group, (zh, mixed) in sources(args.src):
        rng = random.Random(f'{SALT}:{group}')
        for kind, found in (('zh', zh), ('mixed', mixed)):
            found = [c for c in dict.fromkeys(found)]
            rng.shuffle(found)
            took = 0
            for c in found:
                keys = keys_for(c)
                if took >= args.per_group or c in seen_text or keys in seen_keys:
                    continue
                if not (keys.isascii() and keys.isalpha() and 6 <= len(keys) <= 64):
                    continue
                seen_text.add(c)
                seen_keys.add(keys)
                took += 1
                pool.append({'group': group, 'kind': kind, 'text': c, 'n': took})
    rows = []

    def add(set_name, src, keys, **meta):
        rows.append({'id': f'{set_name}:{src["origin"]}', 'source': src['group'], 'origin': src['origin'],
                     'set': set_name, 'split': split_of(src['group'], args.dev_share), 'keys': keys,
                     'clean_keys': keys_for(src['text']), 'expect': [normalize(src['text'])],
                     'kind': src['kind'], 'letters': len(keys), **meta})

    for src in pool:
        src['origin'] = f'{src["group"]}#{src["kind"]}{src["n"]}'
        rng = random.Random(f'{SALT}:{src["origin"]}')
        text, keys = src['text'], keys_for(src['text'])
        spans = syllable_spans(text)
        han = [k for k, s in enumerate(spans) if s[2]]
        add('clean', src, keys)
        # Missing key, not in the last syllable (that is the host's own completion).
        inner = [k for k in han if spans[k][1] < len(keys)]
        for _ in range(30):
            if not inner:
                break
            k = rng.choice(inner)
            a, b, _ = spans[k]
            i = rng.randrange(a, b)
            typed = slip_at(keys, i, 'missing', rng)
            if typed == keys:
                continue
            cls, win = classify(typed, keys, spans, [k], words)
            part = 'initial' if i == a and keys[a] not in 'aeo' else 'final'
            add('miss', src, typed, slip='missing', at=i, syl=k, part=part, cls=cls, window=win,
                dist=english_distance(spans, i))
            break
        # Legal-syllable slip: the touched syllables still read as whole pinyin.
        tries = [(k, kind) for k in han for kind in ('near', 'swap', 'double', 'extra', 'missing')]
        rng.shuffle(tries)
        for k, kind in tries:
            a, b, _ = spans[k]
            i = rng.randrange(a, b)
            if kind == 'missing' and b >= len(keys):
                continue
            typed = slip_at(keys, i, kind, rng)
            if not typed or typed == keys:
                continue
            syl = touched(spans, i, kind)
            if not all(spans[s][2] for s in syl):
                continue
            cls, win = classify(typed, keys, spans, syl, words)
            if cls == 1:
                continue
            add('legal', src, typed, slip=kind, at=i, syl=syl[0], cls=cls, window=win,
                dist=english_distance(spans, i))
            break
        for _ in range(30):
            k = rng.choice(han)
            a, b, _ = spans[k]
            i = rng.randrange(a, b)
            kind = rng.choice(('near', 'swap', 'double', 'extra'))
            typed = slip_at(keys, i, kind, rng)
            if not typed or typed == keys:
                continue
            syl = touched(spans, i, kind)
            if not all(spans[s][2] for s in syl):
                continue
            cls, win = classify(typed, keys, spans, syl, words)
            add('other', src, typed, slip=kind, at=i, syl=syl[0], cls=cls, window=win,
                dist=english_distance(spans, i))
            break
        if src['kind'] == 'zh':
            syl = lazy_pinyin(text, style=Style.NORMAL)
            if len(syl) >= 3:
                pick = set(rng.sample(range(1, len(syl)), min(len(syl) - 1, rng.choice((1, 2)))))
                add('abbrev', src, ''.join(x[0] if i in pick else x for i, x in enumerate(syl)))
            last = spans[-1]
            if last[1] - last[0] >= 2:
                cut = rng.randrange(last[0] + 1, last[1])
                add('prefix', src, keys[:cut])
        else:
            en = [(a, b) for a, b, h in spans if not h and b - a >= 5]
            if en:
                a, b, = rng.choice(en)
                typed = slip_at(keys, rng.randrange(a, b), rng.choice(('near', 'swap', 'double', 'missing')), rng)
                if typed and typed != keys:
                    add('entypo', src, typed, slip='en')
    # Long inputs: consecutive clauses of one group.
    by_group = {}
    for src in pool:
        by_group.setdefault(src['group'], []).append(src)
    made = Counter()
    for group, items in sorted(by_group.items()):
        for start in range(0, len(items), 3):
            text = ''
            for src in items[start:start + 3]:
                text += src['text']
                n = len(keys_for(text))
                band = 'long21' if 21 <= n <= 40 else 'long41' if 41 <= n <= 64 else 'long65' if 65 <= n <= 90 else None
                if band and start + 1 < len(items) and src is not items[start] and made[band, group] < 2:
                    made[band, group] += 1
                    lsrc = {'group': group, 'origin': f'{group}#{band}-{made[band, group]}', 'text': text,
                            'kind': 'mixed' if re.search('[A-Za-z]', text) else 'zh'}
                    keys = keys_for(text)
                    rng = random.Random(f'{SALT}:{lsrc["origin"]}')
                    add(band, lsrc, keys)
                    spans = syllable_spans(text)
                    inner = [k for k, s in enumerate(spans) if s[2] and s[1] < len(keys)]
                    if inner:
                        k = rng.choice(inner)
                        i = rng.randrange(spans[k][0], spans[k][1])
                        typed = slip_at(keys, i, 'missing', rng)
                        cls, win = classify(typed, keys, spans, [k], words)
                        add(band + '-miss', lsrc, typed, slip='missing', at=i, cls=cls, window=win)
                    break
    ids = [r['id'] for r in rows]
    assert len(set(ids)) == len(ids)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8', newline='\n')
    for split in ('dev', 'held'):
        rs = [r for r in rows if r['split'] == split]
        print(split, 'groups', len({r['source'] for r in rs}), 'origins', len({r['origin'] for r in rs}),
              'clean zh', sum(r['set'] == 'clean' and r['kind'] == 'zh' for r in rs),
              'clean mixed', sum(r['set'] == 'clean' and r['kind'] == 'mixed' for r in rs))
        print('  ', dict(sorted(Counter((r['set'], r.get('cls')) for r in rs).items(), key=str)))


if __name__ == '__main__':
    main()
