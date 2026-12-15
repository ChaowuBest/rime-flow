"""Turn the downloaded public corpora into keystroke test cases (JSON lines).

Each case has: id (unique), source (the original sentence, shared by its clauses and by
derived variants), set, split (dev or holdout), keys (lowercase letters typed in one go),
expect (accepted outputs) and kind ("mixed" expects English inside Chinese, "zh" expects
pure Chinese). Splits are fixed by source or by a stable hash, never by results.

dev and holdout are the first round; holdout has been looked at, so it only serves as a
second development set. Later rounds tune on dev2 and report on fresh, which share no
speaker or conversation partner (ASCEND), source sentence (Tatoeba) or documentation project.
"""
import argparse
import hashlib
import json
import random
import re
from pathlib import Path

from pypinyin import Style, lazy_pinyin

HAN = re.compile(r'[一-鿿]')
TOKEN = re.compile(r'[一-鿿]+|[A-Za-z]+')
FILLERS = {'呃', '嗯', '啊', '哦', '诶', '欸', '哈', '呀', '嘛', '咧', '啦', '喔', '噢'}


# ASCEND training speakers who talk to each other (they alternate at least ten times).
CONVERSATIONS = ((1, 2, 21, 24), (5, 6), (9, 10, 26), (13, 14), (15, 16))


def keys_for(text):
    out = []
    for tok in TOKEN.findall(text):
        if HAN.match(tok):
            out += lazy_pinyin(tok, style=Style.NORMAL, errors='ignore')
        else:
            out.append(tok.lower())
    return ''.join(out)


def normalize(text):
    """Single spaces only between ASCII words and at Chinese/ASCII boundaries."""
    parts = TOKEN.findall(text)
    out = ''
    for tok in parts:
        if out and (tok.isascii() or out[-1].isascii()):
            out += ' '
        out += tok
    return out


def case(set_name, split, text, kind, idx, source=None):
    keys = keys_for(text)
    if not keys.isascii() or not keys.isalpha():
        return None
    return {'id': f'{set_name}-{idx}', 'source': f'{set_name}-{source or idx}', 'set': set_name, 'split': split, 'keys': keys,
            'expect': [normalize(text)], 'kind': kind}


def stable_split(text):
    return 'holdout' if hashlib.sha256(text.encode()).digest()[0] & 1 else 'dev'


def group_split(group):
    return 'fresh' if hashlib.sha256(f'round2:{group}'.encode()).digest()[0] & 1 else 'dev2'


def ascend(raw, all_rows):
    out_rows = []
    for split, name in (('dev', 'validation'), ('holdout', 'test'), ('', 'train')):
        seen = set()
        for line in (raw / f'ascend-{name}.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            text = row['transcription']
            if row['language'] not in ('mixed', 'zh') or '[' in text or re.search(r"[0-9'@&.]", text):
                continue
            text = ''.join(ch for ch in text if ch not in FILLERS)
            if not HAN.search(text) or text in seen:
                continue
            if row['language'] == 'mixed' and not re.search('[A-Za-z]', text):
                continue
            seen.add(text)
            kind = 'mixed' if row['language'] == 'mixed' else 'zh'
            speaker = row['original_speaker_id']
            group = 'speakers' + '+'.join(map(str, next((g for g in CONVERSATIONS if speaker in g), (speaker,))))
            c = case('ascend-' + kind, split or group_split(group), text, kind, f"{name}{row['id']}", group)
            if c and 4 <= len(c['keys']) <= 64:
                out_rows.append(c)
    # The large second development set is thinned; everything else is kept whole.
    for name in ('ascend-mixed', 'ascend-zh'):
        big = [c for c in out_rows if c['set'] == name and c['split'] == 'dev2']
        big.sort(key=lambda c: hashlib.sha256(c['id'].encode()).digest())
        drop = {c['id'] for c in big[600:]}
        out_rows = [c for c in out_rows if c['id'] not in drop]
    all_rows += out_rows


def tatoeba(raw, out_rows, limit):
    """The first round split by clause, so its two halves share some sentences."""
    used, seen = set(), set()
    for first, names in ((True, ('dev', 'holdout')), (False, ('dev2', 'fresh'))):
        picked = dict.fromkeys(names, 0)
        for line in (raw / 'tatoeba-cmn.tsv').read_text(encoding='utf-8').splitlines():
            idx, _, sentence = line.split('\t', 2)
            if not first and idx in used:
                continue
            for k, clause in enumerate(re.split(r'[，。！？、；：,.!?;:“”"（）()\s]+', sentence)):
                if not (2 <= len(clause) <= 16) or not all(HAN.match(ch) for ch in clause):
                    continue
                try:
                    clause.encode('gb2312')  # keeps simplified-script clauses only
                except UnicodeEncodeError:
                    continue
                split = stable_split(clause) if first else group_split(idx)
                if clause in seen or picked[split] >= limit:
                    continue
                seen.add(clause)
                c = case('tatoeba-zh', split, clause, 'zh', f'{idx}.{k}', idx)
                if c and len(c['keys']) <= 64:
                    picked[split] += 1
                    used.add(idx)
                    out_rows.append(c)


def docs(folder, split, out_rows, limit, per_file=3):
    """Mixed clauses from Chinese technical documentation, a few per page."""
    found = []
    for path in sorted(folder.rglob('*.md')):
        text = path.read_text(encoding='utf-8')
        text = re.sub(r'\A---\n.*?\n---\n|<!--.*?-->|```.*?```|~~~.*?~~~|\{\{<\s*(?:highlight|mermaid).*?\{\{<\s*/.*?>\}\}',
                      '\n', text, flags=re.S)
        text = re.sub(r'\{\{<[^>]*?text="([^"]*)"[^>]*>\}\}', r'\1', text)
        text = re.sub(r'!?\[([^\]]*)\]\([^)]*\)', r'\1', text)
        text = re.sub(r'(?<=[一-鿿])\n(?=[A-Za-z一-鿿])|(?<=[A-Za-z])\n(?=[一-鿿])', ' ', text)
        text = re.sub(r'[`*_]', '', text)
        picked = []
        for clause in re.findall(r'[一-鿿A-Za-z ]+', re.sub(r'\S*[/<>{}=#$\\.|~@-]\S*', '，', text)):
            clause = clause.strip()
            words = re.findall('[A-Za-z]+', clause)
            if (re.search('[一-鿿]', clause) and 1 <= len(words) <= 3 and len(''.join(re.findall('[一-鿿]', clause))) >= 3
                    and all(re.fullmatch('[A-Z]?[a-z]+|[A-Z]{2,5}', w) for w in words)):
                picked.append(clause)
        rng = random.Random(path.name)
        page = path.relative_to(folder).as_posix()
        for k, clause in enumerate(rng.sample(picked, min(per_file, len(picked)))):
            c = case('docs-mixed', split, clause, 'mixed', f'{folder.name}/{page}#{k}', f'{folder.name}/{page}')
            if c and 8 <= len(c['keys']) <= 48:
                found.append(c)
    unique = list({c['keys']: c for c in found}.values())
    unique.sort(key=lambda c: hashlib.sha256(c['id'].encode()).digest())
    out_rows += unique[:limit]


def handwritten(path, out_rows):
    for n, line in enumerate(path.read_text(encoding='utf-8').splitlines()):
        if not line or line.startswith('#'):
            continue
        text, keys, kind = line.split('	')
        name = 'tech-' + ('typo' if keys and kind == 'mixed' else kind)
        c = case(name, stable_split(text), text, kind, n)
        if keys:
            c['keys'] = keys
        out_rows.append(c)


def derived(out_rows, limit=300):
    """Negative cases made from the Tatoeba clauses: one slipped key, or pinyin abbreviations.

    They share sentences with tatoeba-zh, so they are not extra independent samples. Only
    intrusion is meaningful: no engine is expected to recover the sentence.
    """
    for split in ('dev', 'holdout', 'dev2', 'fresh'):
        source = [r for r in out_rows if r['set'] == 'tatoeba-zh' and r['split'] == split][:limit]
        for r in source:
            rng = random.Random(r['keys'])
            text, keys = r['expect'][0], r['keys']
            i = rng.randrange(len(keys) - 1)
            slips = {
                'swap': keys[:i] + keys[i + 1] + keys[i] + keys[i + 2:],
                'drop': keys[:i] + keys[i + 1:],
                'double': keys[:i] + keys[i] + keys[i:],
            }
            syllables = lazy_pinyin(text, style=Style.NORMAL)
            short = ''.join(x[0] if rng.random() < 0.3 else x for x in syllables)
            variants = {'slip-zh': slips[rng.choice(sorted(slips))], 'abbrev-zh': short}
            if len(syllables) <= 5:
                variants['initials-zh'] = ''.join(x[0] for x in syllables)
            for name, typed in variants.items():
                if typed != keys:
                    out_rows.append({**r, 'id': f'{name}-{r["id"]}', 'set': name, 'keys': typed})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw', type=Path, default=Path('.work/data'))
    p.add_argument('--out', type=Path, default=Path('.work/data/public-cases.jsonl'))
    p.add_argument('--tatoeba-limit', type=int, default=600)
    args = p.parse_args()
    rows = []
    ascend(args.raw, rows)
    tatoeba(args.raw, rows, args.tatoeba_limit)
    handwritten(Path(__file__).with_name('cases') / 'tech.tsv', rows)
    docs(args.raw / 'docs/kubernetes', 'dev2', rows, 300)
    docs(args.raw / 'docs/react', 'fresh', rows, 300)
    derived(rows)
    ids = {r['id'] for r in rows}
    assert len(ids) == len(rows), 'case ids must be unique'
    args.out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows),
                        encoding='utf-8', newline='\n')
    counts = {}
    for r in rows:
        counts[(r['set'], r['split'])] = counts.get((r['set'], r['split']), 0) + 1
    for k, v in sorted(counts.items()):
        print(*k, v)


if __name__ == '__main__':
    main()
