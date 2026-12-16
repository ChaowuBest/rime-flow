"""Offline checks for the Duet B typo evaluation scripts (no Rime engine needed)."""
import random
import sys
import unittest
from pathlib import Path

EVAL = Path(__file__).resolve().parents[1] / 'eval'
sys.path.insert(0, str(EVAL))
try:
    import typo_build  # needs pypinyin
except ImportError:  # pragma: no cover
    typo_build = None
import typo_errors  # noqa: E402
import typo_recover  # noqa: E402


@unittest.skipIf(typo_build is None, 'pypinyin not installed')
class BuildTest(unittest.TestCase):
    def test_slips_are_one_edit_of_the_requested_kind(self):
        rng = random.Random(7)
        keys = 'xiegejiaobenceyixia'
        for kind in typo_build.SLIPS:
            new, at = typo_build.apply_slip(keys, 0, len(keys), kind, rng)
            self.assertNotEqual(new, keys)
            self.assertLessEqual(abs(len(new) - len(keys)), 1, kind)
            if kind == 'missing':
                self.assertEqual(len(new), len(keys) - 1)
            if kind in ('double', 'extra'):
                self.assertEqual(len(new), len(keys) + 1)
        self.assertIn('i', typo_build.neighbours('o'))
        self.assertNotIn('p', typo_build.neighbours('a'))

    def test_syllable_check_and_split_are_stable(self):
        self.assertTrue(typo_build.whole('jiaoben'))
        self.assertFalse(typo_build.whole('joaoben'))
        # The split depends only on the salted page group, never on results.
        self.assertEqual(typo_build.split_of('react/learn/index.md', 0.4),
                         typo_build.split_of('react/learn/index.md', 0.4))


class ReportTest(unittest.TestCase):
    def row(self, top, expect, left=''):
        return {'top': top, 'expect': [expect], 'left': left}

    def test_error_classes(self):
        k = typo_errors.kind
        self.assertEqual(k(self.row(['写个脚本'], '写个脚本')), 'hit')
        self.assertEqual(k(self.row(['写个脚本册', '写个脚本测'], '写个脚本测')), 'in-top6')
        self.assertEqual(k(self.row(['用 python 写个教本'], '用 Python 写个脚本')), 'han-only')
        self.assertEqual(k(self.row(['写个 Joan 本'], '写个脚本')), 'ascii')
        self.assertEqual(k(self.row(['写个'], '写个脚本', left='jiaoben')), 'residue')
        self.assertEqual(k(self.row([], '写个脚本')), 'empty')

    def test_twin_sets(self):
        self.assertEqual(typo_recover.twin_set('typo-zh-near'), ('clean-zh', 'typo-zh near'))
        self.assertEqual(typo_recover.twin_set('typo-mix-swap'), ('clean-mixed', 'typo-mix swap'))
        self.assertEqual(typo_recover.twin_set('long-56-64-typo'), ('long-56-64', 'long-56-64-typo'))
        self.assertEqual(typo_recover.twin_set('clean-zh'), (None, None))


if __name__ == '__main__':
    unittest.main()
