"""The prototype's remaining failures, reproduced in a real engine so a fix shows up here.

Each test states what should happen and is marked expectedFailure while it does not. When one
starts to pass, unittest reports an unexpected success: drop the marker and update docs/verification.md.
Same engine requirements as test_revision_engine.py; the bench runs in its own process.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_revision_engine import ENV, LIB, READY, ROOT  # noqa: E402

CASES = 'english-split-vscode,tech-8,tech-114'


def bench(variant, ids, compare='strict'):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'out.jsonl'
        cmd = [sys.executable, '-B', 'revision_bench.py', variant, str(out), '--set', 'all',
               '--compare', compare, '--only', ids, '--lib', str(LIB), '--env', str(ENV)]
        if os.environ.get('RIME_REVISION_SHARED'):
            cmd += ['--shared', os.environ['RIME_REVISION_SHARED']]
        subprocess.run(cmd, cwd=ROOT / 'eval', check=True, capture_output=True)
        return {r['id']: r for r in map(json.loads, out.read_text(encoding='utf-8').splitlines())}


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy; see eval/revision_env.py')
class KnownFailureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proto = bench('proto', CASES)

    @unittest.expectedFailure
    def test_split_one_english_word_into_two(self):
        # 'vscode' was typed as one word; the menu of that span never offers 'VS Code', and the
        # English lists have no two-word entry for it.
        self.assertTrue(self.proto['english-split-vscode']['ok'])

    def test_split_one_english_word_fails_without_committing(self):
        r = self.proto['english-split-vscode']
        self.assertEqual(r['commits'], [])
        self.assertTrue(r['cancel_ok']['exact'])

    @unittest.expectedFailure
    def test_revision_offered_when_the_first_row_drops_letters(self):
        # The first row of 'bangwobaocunyixiafile' leaves 'file' out of the sentence, so there
        # is no whole sentence to revise; Control+r is refused and the user picks word by word.
        self.assertFalse(self.proto['tech-8'].get('fallback'))

    def test_refused_revision_still_lets_the_user_pick(self):
        self.assertTrue(self.proto['tech-8']['ok'])

    @unittest.expectedFailure
    def test_chinese_span_re_segmented_across_pieces(self):
        # '理智型' was read from 'lizhixing'; '里执行' needs the span split as li|zhixing and
        # neither the merged nor the split menus offer it within 8 pages.
        self.assertTrue(self.proto['tech-114']['ok'])


if __name__ == '__main__':
    unittest.main()
