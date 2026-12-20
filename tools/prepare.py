"""Build a reviewable personal lexicon from explicitly selected local files."""
import argparse
import csv
import re
import unicodedata
from collections import Counter
from pathlib import Path

HAN = re.compile(r'[\u4e00-\u9fff]{2,4}')
HAN_LONG = re.compile(r'[\u4e00-\u9fff]{2,8}')
EN = re.compile(r'(?:[A-Za-z]{4,24}|(?=[a-z]*[A-Z])[A-Za-z]{3})')


def normalize(word, reading='', han=None):
    if EN.fullmatch(word):
        if reading and reading.lower() != word.lower():
            return None
        return word, word.lower()
    if not (han or HAN).fullmatch(word):
        return None
    if not reading:
        from pypinyin import lazy_pinyin
        reading = ' '.join(lazy_pinyin(word))
    syllables = []
    for unit in reading.lower().split():
        raw = unicodedata.normalize('NFD', unit).replace('u\u0308', 'v')
        syllables.append(''.join(c for c in raw if not unicodedata.combining(c)))
    code = ''.join(syllables)
    if len(syllables) != len(word) or not re.fullmatch('[a-z]{3,24}', code):
        return None
    return word, code


def read_ih(rows):
    # IH is a set of slots. Use the latest observation, not the sum of all slots.
    reader = csv.DictReader(rows)
    if not {'word', 'timestamp_raw', 'input_count'} <= set(reader.fieldnames or []):
        raise ValueError('expected a Microsoft Pinyin IH CSV export')
    latest = {}
    for row in reader:
        stamp, level = int(row['timestamp_raw']), int(row['input_count'])
        if stamp < 0 or not 1 <= level <= 4:
            raise ValueError(f'invalid IH record at line {reader.line_num}')
        word = row['word']
        if HAN.fullmatch(word):
            latest[word] = max((stamp, level), latest.get(word, (0, 0)))
    for word, (_, level) in latest.items():
        yield word, '', level


def records(kind, stream):
    if kind == 'ih':
        yield from read_ih(stream)
        return
    if kind == 'notes':
        # Only repeated, standalone inline code names, never free-form prose.
        freq = Counter()
        for line in stream:
            freq.update(re.findall(r'(?<!`)`([A-Za-z]{3,24})`(?!`)', line))
        for term, count in freq.items():
            if count >= 2:
                yield term, '', count
        return
    if kind == 'dict':
        if not any(line.strip() == '...' for line in stream):
            raise ValueError('expected Rime dict.yaml header ending in ...')
    for n, line in enumerate(stream, 1):
        line = line.rstrip('\r\n')
        if not line or line.startswith('#'):
            continue
        parts = line.split('\t')
        if kind == 'userdb':
            if len(parts) != 3 or not re.match(r'^c=-?\d+(?:\s|$)', parts[2]):
                raise ValueError(f'invalid Rime text snapshot at record {n}')
            code, word, metadata = parts
            yield word, code.strip(), int(metadata.split()[0][2:])
        else:
            if not 1 <= len(parts) <= 3:
                raise ValueError(f'invalid word list at record {n}')
            word, code, count = (parts + ['', ''])[:3]
            yield word, code, int(count or '1')


def build(sources):
    terms = {}
    removed = set()
    skipped = 0
    for kind, path in sources:
        with path.open(encoding='utf-8-sig') as source:
            for word, code, count in records(kind, source):
                if kind == 'userdb' and count <= 0:
                    removed.add(word.lower())
                    continue
                term = normalize(word, code)
                if not term or count <= 0:
                    skipped += 1
                    continue
                terms[term] = max(terms.get(term, 0), min(count, 1_000_000))
    # A name has one display spelling per code. Preserve distinct Chinese homophones.
    chosen = {}
    for (word, code), n in sorted(terms.items(), key=lambda item: (-item[1], item[0])):
        if word.lower() not in removed:
            chosen.setdefault((word.lower(), code), (word, code, n))
    rows = sorted(chosen.values())
    if not 1 <= len(rows) <= 2000:
        raise ValueError(f'{len(rows)} terms after filtering, select 1 to 2000 reviewed entries')
    return rows, skipped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    kinds = ['ih', 'dict', 'userdb', 'terms', 'notes']
    for kind in kinds:
        parser.add_argument('--' + kind, action='append', type=Path, default=[])
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    rows, skipped = build((k, p) for k in kinds for p in getattr(args, k))
    with args.out.open('x', encoding='utf-8', newline='\n') as out:
        for word, code, count in rows:
            out.write(f'{word}\t{code}\t{count}\n')
    print(f'{len(rows)} terms to review, {skipped} unsupported records skipped')


if __name__ == '__main__':
    main()
