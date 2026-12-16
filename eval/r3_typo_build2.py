"""R3-B: build a second, fresh held-out set after the first one was opened.

Same slips and sets as eval/r3_typo_build.py, from one more public source that no earlier set
used: Rust by Example zh-CN (github.com/rust-lang-cn/rust-by-example-cn, MIT or Apache-2.0).
Every group goes to split `held2`. A clause is dropped before any slip is made when its text
or its letters already occur in the first sets (`--exclude`, clean rows) or in the earlier
rounds' pages (`--old-docs`), so no clause of held2 was ever seen during tuning.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import r3_typo_build as b  # noqa: E402
from build_sets import keys_for, normalize  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--src', type=Path, required=True, help='folder with rust-by-example-cn')
    p.add_argument('--exclude', type=Path, action='append', default=[], help='earlier cases.jsonl files')
    args, rest = p.parse_known_args()
    texts, letters = set(), set()
    for path in args.exclude:
        for line in path.read_text(encoding='utf-8').splitlines():
            r = json.loads(line)
            if r.get('set') in ('clean', 'clean-zh', 'clean-mixed') or r.get('keys') == r.get('clean_keys'):
                letters.add(r['clean_keys'] if 'clean_keys' in r else r['keys'])
                texts.update(normalize(e) for e in r.get('expect', []))

    def fresh(found):
        return [c for c in found if keys_for(c) not in letters and normalize(c) not in texts]

    def sources(root):
        book = root / 'rust-by-example-cn/src'
        for path in sorted(book.rglob('*.md')):
            zh, mixed = b.doc_clauses(path)
            yield f'rbe/{path.relative_to(book).as_posix()}', (fresh(zh), fresh(mixed))

    b.SALT = 'r3-duet-b-held2'
    b.sources = sources
    b.split_of = lambda group, share: 'held2'
    sys.argv = [sys.argv[0], '--src', str(args.src), *rest]
    b.main()


if __name__ == '__main__':
    main()
