"""Are wrong Han characters more common next to an English word?

For misses where only the choice of characters differs (typo_errors.py's han-only class) in
mixed cases, each expected Han character is binned by its distance in tokens to the nearest
English word (adjacent, 2-3, far), and the share of those characters that came out wrong is
printed per bin. A higher share next to English hints that splitting the Chinese into small
chunks around English words loses context.
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from typo_errors import kind  # noqa: E402


def tokens(s):
    return [('a', t) if t[0].isascii() else ('h', t)
            for t in re.findall(r'[A-Za-z][A-Za-z0-9+#.\-]*|[㐀-鿿]', s)]


def main():
    for path in sys.argv[1:]:
        with open(path, encoding='utf-8') as f:
            rows = [json.loads(line) for line in f if line.strip()][1:]
        wrong, total = Counter(), Counter()
        for r in rows:
            if r['kind'] == 'zh' or kind(r) != 'han-only':
                continue
            e, g = tokens(r['expect'][0]), tokens(r['top'][0])
            if len(e) != len(g):
                continue
            english = [i for i, t in enumerate(e) if t[0] == 'a']
            for i, (a, b) in enumerate(zip(e, g)):
                if a[0] != 'h' or not english:
                    continue
                d = min(abs(i - j) for j in english)
                b_ = 'adjacent' if d == 1 else ('2-3' if d <= 3 else 'far')
                total[b_] += 1
                wrong[b_] += a[1] != b[1]
        cells = ', '.join(f'{k} {wrong[k]}/{total[k]} = {wrong[k] / max(1, total[k]):.3f}'
                          for k in ('adjacent', '2-3', 'far'))
        print(f'{Path(path).name}: {cells}')


if __name__ == '__main__':
    main()
