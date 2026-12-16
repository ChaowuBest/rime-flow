"""Check the old revision limits and their opt-in fixes with the real engine."""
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


def bench(variant, ids, compare='strict', enabled=False):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / 'out.jsonl'
        cmd = [sys.executable, '-B', 'revision_bench.py', variant, str(out), '--set', 'all',
               '--compare', compare, '--only', ids, '--lib', str(LIB), '--env', str(ENV)]
        if enabled:
            cmd[2] = 'r3_edit_bench.py'
        if os.environ.get('RIME_REVISION_SHARED'):
            cmd += ['--shared', os.environ['RIME_REVISION_SHARED']]
        subprocess.run(cmd, cwd=ROOT / 'eval', check=True, capture_output=True)
        return {r['id']: r for r in map(json.loads, out.read_text(encoding='utf-8').splitlines())}


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy; see eval/revision_env.py')
class KnownFailureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proto = bench('proto', CASES)

        cls.enabled = bench('proto', CASES, enabled=True)

    def test_default_preserves_fallback_and_clean_cancel(self):
        self.assertTrue(self.proto['tech-8']['fallback'])
        self.assertTrue(self.proto['tech-8']['ok'])
        for name in ('english-split-vscode', 'tech-114'):
            self.assertFalse(self.proto[name]['ok'])
            self.assertEqual(self.proto[name]['commits'], [])
            self.assertTrue(self.proto[name]['cancel_ok']['exact'])

    def test_opt_in_handles_english_split_partial_row_and_chinese_boundary(self):
        for name in CASES.split(','):
            r = self.enabled[name]
            self.assertTrue(r['ok'], name)
            self.assertFalse(r.get('fallback'), name)
            self.assertEqual(r['commits'], [r['target']])


if __name__ == '__main__':
    unittest.main()
