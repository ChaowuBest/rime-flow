"""Build pinyin.tsv (toneless syllable key, summed count) from Wanxiang dictionaries (CC BY 4.0).

Keys join syllables with an apostrophe, e.g. "wo'men". Only 1 to 4 syllable keys are kept;
multi-syllable keys need at least --min-count so the table stays small.
"""
import argparse
import unicodedata
from collections import Counter
from pathlib import Path


def toneless(syllable):
    # NFD splits both ü and toned forms such as ǚ into u + U+0308 (+ tone mark).
    s = unicodedata.normalize('NFD', syllable.lower()).replace('u' + chr(0x308), 'v')
    return ''.join(ch for ch in s if not unicodedata.combining(ch))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dicts', nargs='+', type=Path, help='e.g. dicts/zi.dict.yaml dicts/jichu.dict.yaml')
    p.add_argument('--out', type=Path, default=Path('private/pinyin.tsv'))
    p.add_argument('--min-count', type=int, default=30)
    args = p.parse_args()
    counts = Counter()
    for path in args.dicts:
        body = path.read_text(encoding='utf-8').split('\n...\n', 1)[1]
        for line in body.splitlines():
            parts = line.split('\t')
            if len(parts) < 3 or line.startswith('#') or not parts[2].isdigit():
                continue
            syllables = [toneless(s) for s in parts[1].split()]
            if 1 <= len(syllables) <= 4 and len(syllables) == len(parts[0]) \
                    and all(s.isascii() and s.isalpha() for s in syllables):
                counts["'".join(syllables)] += int(parts[2])
    rows = [(k, n) for k, n in counts.items() if "'" not in k or n >= args.min_count]
    if args.out.exists():
        raise SystemExit(f'{args.out} exists')
    args.out.write_text(''.join(f'{k}\t{n}\n' for k, n in sorted(rows)), encoding='utf-8', newline='\n')
    print(len(rows), 'keys of', len(counts))


if __name__ == '__main__':
    main()
