"""Build the Duet B typo test cases from public Chinese documentation (JSON lines).

Sources (all fetched from GitHub; ASCEND and Tatoeba could not be reached from the cloud
machine): Kubernetes zh-cn docs and React zh-hans docs (CC BY 4.0), MDN zh-cn (CC BY-SA 2.5).
Each page is one group: every clause and every variant made from it stays in one split,
chosen by a salted hash of the group, never by results.

Sets (each case has `origin`, the clause it comes from):
- clean-zh, clean-mixed: clauses as written.
- typo-zh-<slip>, typo-mix-<slip>: one slipped key inside the Chinese letters of a clause,
  slip in near|swap|double|extra|missing, assigned round-robin so a clause yields one.
  `nonword` says whether the slipped syllables can no longer be read as whole pinyin.
- abbrev-zh: 1 or 2 syllables typed as initials only (legal abbreviations, a negative set).
- entypo-mixed: one slipped key inside an English word of 5+ letters.
- long-*: clauses joined to 56-64 letters or to 65-90 letters, clean and with one slip.
The synthetic slips follow this script's distribution only; they are not real typing data.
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
from build_sets import HAN, TOKEN, keys_for, normalize  # noqa: E402
from pypinyin import Style, lazy_pinyin  # noqa: E402

SALT = 'duetb-typo-v1'
SLIPS = ('near', 'swap', 'double', 'extra', 'missing')
ROWS = ('qwertyuiop', 'asdfghjkl', 'zxcvbnm')
SYLLABLES = set(re.findall(r'[a-z]+', Path(__file__).resolve().parents[1].joinpath('src/segment.rs')
                           .read_text(encoding='utf-8').split('const SYLLABLES: &str = "', 1)[1].split('";', 1)[0]))


def neighbours(ch):
    for r, row in enumerate(ROWS):
        if ch in row:
            c = row.index(ch)
            out = [row[c - 1]] if c > 0 else []
            out += [row[c + 1]] if c + 1 < len(row) else []
            if r > 0:
                out += [ROWS[r - 1][k] for k in (c, c + 1) if k < len(ROWS[r - 1])]
            if r < 2:
                out += [ROWS[r + 1][k] for k in (c - 1, c) if 0 <= k < len(ROWS[r + 1])]
            return out
    return []


def whole(s):
    ok = [False] * (len(s) + 1)
    ok[0] = True
    for j in range(1, len(s) + 1):
        ok[j] = any(ok[i] and s[i:j] in SYLLABLES for i in range(max(0, j - 6), j))
    return ok[-1]


def spans(text):
    """(start, end, is_han) key ranges of the tokens of `text` in keys_for(text)."""
    out, pos = [], 0
    for tok in TOKEN.findall(text):
        k = keys_for(tok)
        out.append((pos, pos + len(k), bool(HAN.match(tok)), tok))
        pos += len(k)
    return out


def apply_slip(keys, lo, hi, kind, rng):
    """One slip of `kind` at a random place in keys[lo:hi]; None if impossible."""
    for _ in range(20):
        i = rng.randrange(lo, hi)
        if kind == 'near':
            n = neighbours(keys[i])
            new = keys[:i] + rng.choice(n) + keys[i + 1:] if n else None
        elif kind == 'swap':
            if i + 1 >= hi or keys[i] == keys[i + 1]:
                continue
            new = keys[:i] + keys[i + 1] + keys[i] + keys[i + 2:]
        elif kind == 'double':
            new = keys[:i] + keys[i] + keys[i:]
        elif kind == 'extra':
            n = neighbours(keys[i])
            new = keys[:i + 1] + rng.choice(n) + keys[i + 1:] if n else None
        else:
            if hi - lo < 2:
                return None
            new = keys[:i] + keys[i + 1:]
        if new and new != keys:
            return new, i
    return None


def clauses(path):
    text = path.read_text(encoding='utf-8')
    text = re.sub(r'\A---\n.*?\n---\n|<!--.*?-->|```.*?```|~~~.*?~~~|\{\{<\s*(?:highlight|mermaid).*?\{\{<\s*/.*?>\}\}',
                  '\n', text, flags=re.S)
    text = re.sub(r'\{\{<[^>]*?text="([^"]*)"[^>]*>\}\}', r'\1', text)
    text = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'\{\{[^}]*\}\}|<[^>]+>', ' ', text)
    text = re.sub(r'(?<=[一-鿿])\n(?=[A-Za-z一-鿿])|(?<=[A-Za-z])\n(?=[一-鿿])', ' ', text)
    text = re.sub(r'[`*_]', '', text)
    zh, mixed = [], []
    for clause in re.findall(r'[一-鿿A-Za-z ]+', re.sub(r'\S*[/<>{}=#$\\.|~@-]\S*', '，', text)):
        clause = clause.strip()
        words = re.findall('[A-Za-z]+', clause)
        han = ''.join(re.findall('[一-鿿]', clause))
        try:
            han.encode('gb2312')
        except UnicodeEncodeError:
            continue
        if not words and 4 <= len(clause) <= 20 and clause == han:
            zh.append(clause)
        elif 1 <= len(words) <= 3 and len(han) >= 3 and all(re.fullmatch('[A-Z]?[a-z]+|[A-Z]{2,5}', w) for w in words):
            mixed.append(clause)
    return zh, mixed


def split_of(group, dev_share):
    return 'dev' if hashlib.sha256(f'{SALT}:{group}'.encode()).digest()[0] < 256 * dev_share else 'test'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--docs', type=Path, default=Path('.work/data/docs'))
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--per-page', type=int, default=2)
    p.add_argument('--zh', type=int, default=200, help='clean Chinese clauses per split')
    p.add_argument('--mixed', type=int, default=200, help='clean mixed clauses per split')
    p.add_argument('--dev-share', type=float, default=0.4)
    args = p.parse_args()
    if args.out.exists():
        raise SystemExit(f'{args.out} exists')
    pool = {('zh', s): [] for s in ('dev', 'test')} | {('mixed', s): [] for s in ('dev', 'test')}
    for project in ('kubernetes', 'react', 'mdn'):
        for path in sorted((args.docs / project).rglob('*.md')):
            group = f'{project}/{path.relative_to(args.docs / project).as_posix()}'
            split = split_of(group, args.dev_share)
            rng = random.Random(group)
            zh, mixed = clauses(path)
            for kind, found in (('zh', zh), ('mixed', mixed)):
                found = list(dict.fromkeys(found))
                for k, c in enumerate(rng.sample(found, min(args.per_page, len(found)))):
                    keys = keys_for(c)
                    if keys.isascii() and keys.isalpha() and 6 <= len(keys) <= 64:
                        pool[kind, split].append({'group': group, 'origin': f'{group}#{kind}{k}', 'text': c})
    rows, seen = [], set()

    def add(set_name, split, src, keys, kind, **meta):
        if keys in seen and set_name.startswith('clean'):
            return
        seen.add(keys)
        rows.append({'id': f'{set_name}:{src["origin"]}', 'source': src['group'], 'origin': src['origin'],
                     'set': set_name, 'split': split, 'keys': keys, 'expect': [normalize(src['text'])],
                     'kind': 'mixed' if re.search('[A-Za-z]', src['text']) else 'zh', **meta})

    for split in ('dev', 'test'):
        for kind, cap in (('zh', args.zh), ('mixed', args.mixed)):
            items = pool[kind, split]
            items.sort(key=lambda r: hashlib.sha256(r['origin'].encode()).digest())
            items = list({keys_for(r['text']): r for r in items}.values())[:cap]
            for n, src in enumerate(items):
                rng = random.Random(src['origin'])
                keys = keys_for(src['text'])
                add(f'clean-{kind}', split, src, keys, kind)
                han = [(a, b) for a, b, is_han, _ in spans(src['text']) if is_han]
                lo, hi = rng.choice(han)
                slip = SLIPS[n % len(SLIPS)]
                got = apply_slip(keys, lo, hi, slip, rng)
                if got:
                    typed, at = got
                    # Letters of the slipped Han token after the slip.
                    seg = typed[lo:hi + (len(typed) - len(keys))]
                    add(f'typo-{"zh" if kind == "zh" else "mix"}-{slip}', split, src, typed, kind,
                        slip=slip, at=at, nonword=not whole(seg))
                if kind == 'zh':
                    syl = lazy_pinyin(src['text'], style=Style.NORMAL)
                    if len(syl) >= 3:
                        pick = set(rng.sample(range(1, len(syl)), min(len(syl) - 1, rng.choice((1, 2)))))
                        add('abbrev-zh', split, src, ''.join(x[0] if i in pick else x for i, x in enumerate(syl)), kind)
                else:
                    words = [(a, b) for a, b, is_han, tok in spans(src['text']) if not is_han and b - a >= 5]
                    if words:
                        a, b = rng.choice(words)
                        got = apply_slip(keys, a, b, rng.choice(('near', 'swap', 'double', 'missing')), rng)
                        if got:
                            add('entypo-mixed', split, src, got[0], kind, slip='en')
        # Long inputs around the 64-letter limit of the native segmenter.
        items = sorted(pool['zh', split] + pool['mixed', split], key=lambda r: hashlib.sha256(r['origin'].encode()).digest())
        by_group = {}
        for r in items:
            by_group.setdefault(r['group'], []).append(r)
        made = Counter()
        for group, rs in by_group.items():
            text = ''
            for r in rs:
                text += r['text']
                n = len(keys_for(text))
                band = 'long-56-64' if 56 <= n <= 64 else 'long-65-90' if 65 <= n <= 90 else None
                if band and made[band] < 40:
                    made[band] += 1
                    src = {'group': group, 'origin': f'{group}#long{made[band]}', 'text': text}
                    keys = keys_for(text)
                    rng = random.Random(src['origin'])
                    add(band, split, src, keys, 'zh')
                    han = [(a, b) for a, b, is_han, _ in spans(text) if is_han]
                    lo, hi = rng.choice(han)
                    got = apply_slip(keys, lo, hi, SLIPS[made[band] % 5], rng)
                    if got:
                        add(band + '-typo', split, src, got[0], 'zh', slip=SLIPS[made[band] % 5])
                    break
                if n > 90:
                    break
    ids = [r['id'] for r in rows]
    assert len(set(ids)) == len(ids)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8', newline='\n')
    counts = Counter((r['split'], r['set']) for r in rows)
    for k, v in sorted(counts.items()):
        print(*k, v)
    for split in ('dev', 'test'):
        print(split, 'groups', len({r['source'] for r in rows if r['split'] == split}),
              'origins', len({r['origin'] for r in rows if r['split'] == split}))


if __name__ == '__main__':
    main()
