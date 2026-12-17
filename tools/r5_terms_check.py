"""Check a reviewed terms.tsv against the installer and flag English spelling risks.

Exit 1 for invalid files or rows. Warnings are advisory. A JSON report may contain
private terms. Invalid rows are reported by line number and reason only.
"""
import argparse
import json
import sys
from pathlib import Path

if __package__:
    from .install import check_terms
    from .r5_terms_extract import load_english, load_syllables, reads_as_pinyin
else:
    from install import check_terms
    from r5_terms_extract import load_english, load_syllables, reads_as_pinyin


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('terms', type=Path)
    p.add_argument('--english', type=Path, required=True)
    p.add_argument('--pinyin', type=Path, required=True)
    p.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    rows, problems = check_terms(a.terms)
    report = {'rows': len(rows), 'whole': [reason for n, reason in problems if not n],
              'invalid': [(n, reason) for n, reason in problems if n],
              'pinyin': [], 'common': [], 'casing': [], 'duplicate': []}
    if not problems:
        table = load_english(a.english)
        common = set(sorted(table, key=lambda k: sum(table[k][1].values()), reverse=True)[:2000])
        syl = load_syllables(a.pinyin)
        seen = {}
        for n, row in enumerate(rows, 1):
            word, code, _ = row.split('\t')
            if not word.isascii():
                continue  # Chinese terms belong to the separate dictionary pack.
            if code in seen:
                report['duplicate'].append([n, word, seen[code]])
            seen[code] = n
            if reads_as_pinyin(code, syl):
                report['pinyin'].append(word)
            if code in common:
                report['common'].append(word)
            if code in table and word != table[code][0]:
                report['casing'].append([word, table[code][0]])
    if a.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print(f'{len(rows)} rows')
        for key, items in report.items():
            if key != 'rows' and items:
                print(f'{key}: {len(items)}  e.g. {items[:8]}')
    return int(bool(problems))


if __name__ == '__main__':
    sys.exit(main())
