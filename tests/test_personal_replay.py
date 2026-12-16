import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
from personal_common import FUNCTION_WORDS, POLICIES, patched  # noqa: E402
from personal_data import PATTERNS, TAUGHT, TERMS, probes, stream, vocabulary  # noqa: E402
from personal_gap import classify  # noqa: E402
from tools.profile_terms import parse  # noqa: E402


class ReplayTest(unittest.TestCase):
    def test_halves_share_no_term_and_no_pattern(self):
        terms = [{t.lower() for group in half.values() for t in group} for half in TERMS.values()]
        self.assertFalse(terms[0] & terms[1])
        self.assertFalse(set(PATTERNS['dev']) & set(PATTERNS['test']))

    def test_probes_were_never_taught(self):
        plain = [{'keys': 'nihao', 'want': '你好'}] * 99
        for half in TERMS:
            taught = {r['keys'] for r in stream(half, 0, plain)}
            self.assertFalse(taught & {r['keys'] for r in probes(half)})
            self.assertTrue(all(r['pattern'] >= TAUGHT for r in probes(half)))
            self.assertTrue(all(r['keys'].isalpha() and r['keys'].isascii() for r in probes(half)))
            unseen = {t.lower() for t in TERMS[half]['unseen']}
            self.assertFalse(unseen & {row[1] for row in parse(vocabulary(half))})
            self.assertFalse(any(r.get('term', '').lower() in unseen for r in stream(half, 0, plain)))

    def test_every_policy_applies_to_the_current_lua(self):
        texts = {name: patched(name) for name in POLICIES}
        self.assertEqual(len(set(texts.values())), len(texts))
        self.assertNotIn('gpu', FUNCTION_WORDS.split())

    def test_gap_labels(self):
        want = '写 React 代码'
        for got, label in ((want, 'exact'), ('写 react 代码', 'case'), ('写React代码', 'space'), ('写react 代码', 'case and space'),
                           ('写热爱代码', 'wrong: no English offered first'), ('写 re act 代吗', 'wrong: Chinese homophone'),
                           ('写 read 代码', 'wrong: English letters or boundary')):
            self.assertEqual(classify(want, got), label)


if __name__ == '__main__':
    unittest.main()
