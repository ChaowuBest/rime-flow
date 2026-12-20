"""Turn the Chinese rows of a reviewed terms.tsv into a separate Rime dictionary pack.

The pack is an ordinary file next to the schema. Enabling it takes one line
(`translator/packs: [mixed_terms]`) and a redeploy; deleting both undoes it. The user's own
dictionary and learning records are never read or written.
"""
import argparse
import itertools
from pathlib import Path

from pypinyin import Style, pinyin

if __package__:
    from .prepare import HAN_LONG, normalize
else:
    from prepare import HAN_LONG, normalize

NAME = 'mixed_terms'
# Rime weights of common words are in the thousands and up. A reviewed name outranks rare
# homophones but not those.
BASE_WEIGHT = 1000


def toned(word, code):
    """The reading of `word` whose letters are `code`, most common reading first."""
    options = pinyin(word, style=Style.TONE, heteronym=True)
    default = [x[0] for x in pinyin(word, style=Style.TONE)]
    readings = itertools.chain([default], itertools.islice(itertools.product(*options), 4096))
    return next(
        (' '.join(r) for r in readings if normalize(word, ' '.join(r), HAN_LONG) == (word, code)),
        None,
    )


def build(rows):
    lines, skipped = [], []
    for row in rows:
        word, code, weight = row.rstrip('\r\n').split('\t')
        if not HAN_LONG.fullmatch(word):
            continue
        reading = toned(word, code)
        if reading:
            lines.append(f'{word}\t{reading}\t{BASE_WEIGHT * min(int(weight), 4)}\n')
        else:
            skipped.append(word)
    header = (f'# Rime dictionary\n---\nname: {NAME}\nversion: "1"\nsort: by_weight\n'
              'use_preset_vocabulary: false\n...\n')
    return header + ''.join(lines), len(lines), len(skipped)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('terms', type=Path)
    p.add_argument('out', type=Path, help=f'directory that receives {NAME}.dict.yaml')
    args = p.parse_args()
    with args.terms.open(encoding='utf-8') as f:
        text, kept, skipped = build(f)
    with (args.out / f'{NAME}.dict.yaml').open('x', encoding='utf-8', newline='\n') as out:
        out.write(text)
    print(f'{kept} Chinese terms written, {skipped} skipped because their reading is unknown')


if __name__ == '__main__':
    main()
