"""Build the bird-name Rime dictionary pack from data/birds.txt.

Bird names carry a high weight so they appear early when their reading is typed.
Rare bird characters often have a simpler phonetic component; for those characters
the dictionary also lists the component's reading (and its heteronyms) so a user
can "read half the character" to find the bird name. Alias codes are generated for
every combination of per-character readings, capped to avoid combinatorial growth.
"""
import argparse
import itertools
from pathlib import Path

from pypinyin import Style, pinyin

NAME = 'mixed_birds'
BASE = Path(__file__).resolve().parents[1]

# Bird character -> phonetic component (or a different common reading of the same
# component). The component is read through pypinyin, so all its heteronyms are offered.
HALF = {
    '𫛭': '狂', '鸻': '行', '鹀': '巫', '鹨': '翏', '鹬': '矞', '鸫': '东', '鹎': '卑',
    '鹟': '翁', '鹪': '焦', '鹩': '尞', '鸊': '辟', '鷉': '弟', '鹡': '脊', '鸰': '令',
    '鹮': '睘', '鹳': '雚', '鹭': '路', '鹤': '隺', '鸥': '区', '鹃': '肙', '鹊': '昔',
    '鸦': '牙', '鹛': '眉', '鸮': '号', '鹞': '摇', '鹫': '就', '鹗': '咢', '鹈': '弟',
    '鹕': '胡', '鸬': '卢', '鸱': '氐', '鸷': '执', '鸸': '而', '鸹': '瓜', '鸺': '休',
    '鸲': '句', '鹁': '孛', '鹂': '丽', '鹄': '告', '鹇': '闲', '鹉': '武', '鹦': '婴',
    '鹧': '庶', '鸪': '古', '鸵': '它', '鸶': '丝', '鹙': '秋', '鹚': '兹', '鹜': '敄',
    '鹠': '留', '鹢': '益', '鹣': '兼', '鹥': '殹', '鹯': '亶', '鹱': '蒦', '鹲': '蒙',
    '鹴': '爽', '鸨': '匕', '鸧': '仓', '鸩': '冘', '鸭': '甲', '鸯': '央', '鸳': '夗',
    '鸴': '学', '鸽': '合', '鸾': '亦', '鸿': '江', '鹅': '我', '鹆': '谷', '鹋': '苗',
    '鹌': '奄', '鹍': '昆', '鹏': '朋', '鹐': '臽', '鹑': '享', '鹒': '庚', '鹔': '肃',
    '鹖': '曷', '鹘': '骨', '虎': '虎', '鹤': '隺', '鹀': '巫',
}


def readings(word):
    out = []
    for char, opts in zip(word, pinyin(word, style=Style.TONE, heteronym=True)):
        out.append([x for x in opts if x] or [''])
    return out


def variants(word, limit=12):
    """Standard reading plus component-reading combinations, in toned pinyin."""
    per = readings(word)
    default = [pinyin(ch, style=Style.TONE)[0][0] for ch in word]
    seen = {' '.join(default)}
    yield ' '.join(default)
    choices = []
    for ch, opts in zip(word, per):
        vals = []
        for x in opts:
            if x not in vals:
                vals.append(x)
        if ch in HALF:
            for x in pinyin(HALF[ch], style=Style.TONE, heteronym=True)[0]:
                if x and x not in vals:
                    vals.append(x)
        choices.append(vals)
    for combo in itertools.islice(itertools.product(*choices), 200):
        code = ' '.join(combo)
        if code not in seen:
            seen.add(code)
            yield code
            if len(seen) >= limit:
                return


def build(names):
    lines = []
    for name in names:
        weight = 20000 if len(name) == 1 else 30000
        for code in variants(name):
            lines.append(f'{name}\t{code}\t{weight}\n')
    header = (f'# Rime dictionary\n---\nname: {NAME}\nversion: "1"\nsort: by_weight\n'
              'use_preset_vocabulary: false\n...\n')
    return header + ''.join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('names', nargs='?', type=Path, default=BASE / 'data/birds.txt')
    p.add_argument('out', nargs='?', type=Path, default=BASE / 'data' / f'{NAME}.dict.yaml')
    args = p.parse_args()
    names = [x.strip() for x in args.names.read_text(encoding='utf-8').splitlines() if x.strip() and not x.startswith('#')]
    args.out.write_text(build(names), encoding='utf-8', newline='\n')
    print(f'{len(names)} bird names written to {args.out}')


if __name__ == '__main__':
    main()
