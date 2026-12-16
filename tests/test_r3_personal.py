import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
import personal_data  # noqa: E402
from personal_common import patched  # noqa: E402
from personal_recovery import FRAMES as OLD_FRAMES, WORDS as OLD_WORDS  # noqa: E402
from r3_personal_data import FRAMES, NAMES, TEACH, rows, terms  # noqa: E402
from r3_personal_policies import POLICIES, patches  # noqa: E402
from r3_personal_report import gain  # noqa: E402
from tools.profile_terms import parse  # noqa: E402

PROJECT = Path(__file__).resolve().parents[1]


class DataTest(unittest.TestCase):
    def frames(self, half):
        return {f for g in FRAMES[half].values() for f in g} | set(TEACH[half])

    def test_test_half_was_never_seen(self):
        name = lambda half: {n.lower() for g in NAMES[half].values() for n in g}
        old = {t.lower() for half in personal_data.TERMS.values() for g in half.values() for t in g}
        old |= {w for g in OLD_WORDS.values() for w in g}
        self.assertFalse(name('test') & (name('dev') | old))
        frames = {f for g in personal_data.PATTERNS.values() for f in g} | set(OLD_FRAMES)
        self.assertFalse(self.frames('test') & (self.frames('dev') | frames))

    def test_enough_independent_names(self):
        for half in NAMES:
            n = [len(NAMES[half][k]) for k in ('inv', 'case', 'acro', 'word')]
            self.assertGreaterEqual(sum(n), 30)
            self.assertFalse({f for g in FRAMES[half].values() for f in g} & set(TEACH[half]))

    def test_rows_and_terms_are_usable(self):
        for half in NAMES:
            parse(terms(half))
            self.assertTrue(all(r['keys'].isascii() and r['keys'].isalpha() and 6 <= len(r['keys']) <= 64 for r in rows(half)))

    def test_one_name_counts_once(self):
        pairs = [('a', ['x'], ['w'], 'w')] * 8 + [('b', ['w'], ['x'], 'w')]
        self.assertEqual(gain(pairs), {'a': 1.0, 'b': -1.0})


class PolicyTest(unittest.TestCase):
    def test_common_is_the_shipped_lua(self):
        self.assertEqual(patched('common'), (PROJECT / 'lua/mixed_split.lua').read_text(encoding='utf-8'))

    def test_every_rule_applies(self):
        for name in POLICIES:
            patches(name)


if __name__ == '__main__':
    unittest.main()
