"""Turn the downloaded public corpora into keystroke test cases (JSON lines).

Each case has: id, set, split (dev or holdout), keys (lowercase letters typed in one go),
expect (accepted outputs) and kind ("mixed" expects English inside Chinese, "zh" expects
pure Chinese). Splits are fixed by source or by a stable hash, never by results.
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


def case(set_name, split, text, kind, idx):
    keys = keys_for(text)
    if not keys.isascii() or not keys.isalpha():
        return None
    return {'id': f'{set_name}-{idx}', 'set': set_name, 'split': split, 'keys': keys,
            'expect': [normalize(text)], 'kind': kind}


def stable_split(text):
    return 'holdout' if hashlib.sha256(text.encode()).digest()[0] & 1 else 'dev'


def ascend(raw, out_rows):
    for split, name in (('dev', 'validation'), ('holdout', 'test')):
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
            c = case('ascend-' + kind, split, text, kind, row['id'])
            if c and 4 <= len(c['keys']) <= 64:
                out_rows.append(c)


def tatoeba(raw, out_rows, limit):
    picked = {'dev': 0, 'holdout': 0}
    seen = set()
    for line in (raw / 'tatoeba-cmn.tsv').read_text(encoding='utf-8').splitlines():
        idx, _, sentence = line.split('\t', 2)
        for clause in re.split(r'[，。！？、；：,.!?;:“”"（）()\s]+', sentence):
            if not (2 <= len(clause) <= 16) or not all(HAN.match(ch) for ch in clause):
                continue
            try:
                clause.encode('gb2312')  # keeps simplified-script clauses only
            except UnicodeEncodeError:
                continue
            split = stable_split(clause)
            if clause in seen or picked[split] >= limit:
                continue
            seen.add(clause)
            c = case('tatoeba-zh', split, clause, 'zh', idx)
            if c and len(c['keys']) <= 64:
                picked[split] += 1
                out_rows.append(c)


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
    for split in ('dev', 'holdout'):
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
    derived(rows)
    args.out.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows),
                        encoding='utf-8', newline='\n')
    counts = {}
    for r in rows:
        counts[(r['set'], r['split'])] = counts.get((r['set'], r['split']), 0) + 1
    for k, v in sorted(counts.items()):
        print(*k, v)


if __name__ == '__main__':
    main()
