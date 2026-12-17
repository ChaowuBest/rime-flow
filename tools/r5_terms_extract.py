"""Collect English terms from explicitly named Markdown notes into a new review file.

Count each paragraph once across documents. By default, only suggest words missing
from the English table. Use --only casing to review changed spellings separately.
Reports include rejected words and may contain private information.
"""
import argparse
import collections
import hashlib
import re
import sys
from pathlib import Path

HAN = '一-鿿'
# A word in prose: letters only, not glued to digits, dots, slashes or underscores, which make
# it part of an identifier, a path or a version rather than a word a person would type.
WORD = re.compile(r'(?<![A-Za-z0-9_./\\@#$%-])[A-Za-z]+(?![A-Za-z0-9_/\\@#$%-]|\.[A-Za-z0-9])')


def strip(text):
    text = re.sub(r'\A---\n.*?\n---\n', '\n', text, flags=re.S)
    text = re.sub(r'<!--.*?-->|```.*?```|~~~.*?~~~|\{\{<.*?>\}\}|\{%.*?%\}', '\n', text, flags=re.S)
    text = re.sub(r'^\s*(import|export) .*$', '\n', text, flags=re.M)
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text)
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'https?://\S+', ' ', text)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = re.sub(r'^\s*\|.*\|\s*$', '\n', text, flags=re.M)
    return text


def paragraphs(text):
    return [p.strip() for p in re.split(r'\n\s*\n', strip(text)) if re.search(f'[{HAN}]', p)]


def load_english(path):
    """key -> (spelling the engine shows, {spelling: count}), with the engine's tie rule."""
    rows = collections.defaultdict(dict)
    with open(path, encoding='utf-8') as f:
        for line in f:
            w, _, n = line.rstrip('\n').partition('\t')
            if w.isascii() and w.isalpha():
                rows[w.lower()][w] = int(n or 0)
    shown = {}
    for k, v in rows.items():
        # Highest count wins; on a tie the lowercase spelling stays (segment.rs).
        shown[k] = (max(v.items(), key=lambda kv: (kv[1], kv[0] == k))[0], v)
    return shown


def load_syllables(path):
    out = set()
    with open(path, encoding='utf-8') as f:
        for line in f:
            for s in line.split('\t', 1)[0].split("'"):
                if s.isascii() and s.isalpha():
                    out.add(s.lower())
    return out


def reads_as_pinyin(word, syllables):
    word = word.lower()
    ok = [True] + [False] * len(word)
    for i in range(len(word)):
        if ok[i]:
            for j in range(i + 1, min(len(word), i + 6) + 1):
                if word[i:j] in syllables:
                    ok[j] = True
    return ok[-1]


INITIAL = re.compile(r'(?:\A|\n|[。！？!?；;:：]\s*|[.]\s+)\s*(?:#{1,6}\s*|[-*+>]\s+|\d+[.)、]\s*)*\W{0,2}\Z')


def initial(para, start):
    """True where a word opens a line, a heading, a list item or a sentence, where a capital is
    the writing convention and says nothing about how the word itself is spelt."""
    line_start = para.rfind('\n', 0, start) + 1
    if para[line_start:start].lstrip().startswith('#'):
        return True
    return bool(INITIAL.search(para[max(0, start - 12):start]))


def collect(docs):
    """key -> {'docs': set of doc ids, 'spell': Counter of spellings by document, 'mentions': n}.

    A title-case spelling at the start of a line, heading, list item or
    sentence casts no vote: there it is the writing convention, not the word's spelling."""
    seen, out = set(), collections.defaultdict(lambda: {'docs': set(), 'spell': collections.Counter(), 'mentions': 0})
    for doc_id, text in docs:
        words = collections.defaultdict(set)
        present = set()
        for para in paragraphs(text):
            h = hashlib.sha256(para.encode()).digest()
            if h in seen:
                continue  # a copied paragraph counts once, wherever it appears
            seen.add(h)
            for m in WORD.finditer(para):
                w = m.group(0)
                present.add(w.lower())
                out[w.lower()]['mentions'] += 1
                if w.istitle() and initial(para, m.start()):
                    continue
                words[w.lower()].add(w)
        for key in present:
            e = out[key]
            e['docs'].add(doc_id)
            # One vote per document: each distinct spelling the document used counts once.
            for s in words.get(key, ()):
                e['spell'][s] += 1
            if key not in words:
                e['spell'][key] += 0  # only seen where a capital says nothing: no vote
    return out


def choose(spell):
    """The spelling most documents use; on a tie the one with more capitals (names, acronyms)."""
    return max(spell.items(), key=lambda kv: (kv[1], sum(c.isupper() for c in kv[0]), kv[0]))[0]


def decide(key, e, english, syllables, a):
    word = choose(e['spell'])
    if not e['spell'][word]:
        return word, 'skip', 'no spelling votes outside sentence starts'
    n = len(e['docs'])
    if not 3 <= len(key) <= 24:
        return word, 'skip', 'length outside 3 to 24 letters'
    if len(key) == 3 and word.islower():
        return word, 'skip', 'three lowercase letters'
    need = a.min_docs
    if word.islower() and syllables and reads_as_pinyin(key, syllables):
        need = max(need, a.pinyin_docs)
    if n < need:
        return word, 'skip', f'{n} document(s), needs {need}'
    if key in english:
        shown, _ = english[key]
        if shown == word:
            return word, 'skip', 'the table already shows this spelling'
        if e['spell'][word] <= e['spell'].get(shown, 0):
            return word, 'skip', f'no majority over the table spelling {shown}'
        if word.istitle() and e['spell'][word] < 1.5 * e['spell'].get(shown, 0):
            return word, 'skip', f'a capital only {e["spell"][word]} to {e["spell"].get(shown, 0)} against {shown}'
        return word, 'casing', f'table shows {shown}'
    return word, 'new', 'not in the table'


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('notes', nargs='+', type=Path)
    p.add_argument('--english', type=Path, required=True)
    p.add_argument('--pinyin', type=Path, required=True)
    p.add_argument('--min-docs', type=int, default=2)
    p.add_argument('--pinyin-docs', type=int, default=4)
    p.add_argument('--only', choices=['new', 'casing', 'all'], default='new')
    p.add_argument('--max', type=int, default=2000)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--report', type=Path)
    a = p.parse_args(argv)
    if not 1 <= a.max <= 2000 or min(a.min_docs, a.pinyin_docs) < 1:
        p.error('expected 1..2000 rows and positive document counts')
    if a.report and a.report.resolve() == a.out.resolve():
        p.error('report and word list must be separate files')
    for path in (a.out, a.report):
        if path:
            if path.exists():
                p.error(f'refusing to overwrite {path}')
            path.parent.mkdir(parents=True, exist_ok=True)
    english = load_english(a.english)
    syllables = load_syllables(a.pinyin)
    stats = collect((path, path.read_text(encoding='utf-8-sig')) for path in sorted({p.resolve() for p in a.notes}))
    rows, report = [], []
    for key, e in stats.items():
        word, kind, why = decide(key, e, english, syllables, a)
        if kind != 'skip' and a.only != 'all' and kind != a.only:
            kind, why = 'skip', f'only {a.only} rows'
        report.append((key, word, kind, why, len(e['docs']), e['mentions'],
                       ' '.join(f'{s}:{n}' for s, n in sorted(e['spell'].items(), key=lambda item: (-item[1], item[0]))[:4])))
        if kind != 'skip':
            rows.append((len(e['docs']), word, key))
    rows.sort(key=lambda r: (-r[0], r[2]))
    kept = rows[:a.max]
    with a.out.open('x', encoding='utf-8', newline='\n') as f:
        for n, word, key in kept:
            f.write(f'{word}\t{key}\t{min(n, 1000000)}\n')
    if a.report:
        omitted = {key for _, _, key in rows[a.max:]}
        report.sort(key=lambda r: (r[2] == 'skip', -r[4], r[0]))
        with a.report.open('x', encoding='utf-8', newline='\n') as f:
            f.write('key\tword\tresult\twhy\tdocuments\tmentions\tspellings\n')
            for r in report:
                if r[0] in omitted:
                    r = (*r[:2], 'skip', 'row limit', *r[4:])
                f.write('\t'.join(map(str, r)) + '\n')
    print(f'{len(stats)} words, kept {len(kept)} of {len(rows)} candidates', file=sys.stderr)


if __name__ == '__main__':
    main()
