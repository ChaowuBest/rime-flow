"""Plain Chinese with parts of the plugin missing or out of step, in a real librime.

Runs only where tests/test_revision_engine.py runs (see there for Windows settings).
"""
import json
import os
import subprocess
import sys
import unittest

from tests.test_revision_engine import ENV, LIB, READY, ROOT

PLAIN = {'nihao': '你好', 'womenyiqiquchifan': '我们一起去吃饭'}


def degrade(mode):
    cmd = [sys.executable, '-B', 'revision_degrade.py', mode, '--lib', str(LIB), '--env', str(ENV)]
    if os.environ.get('RIME_REVISION_SHARED'):
        cmd += ['--shared', os.environ['RIME_REVISION_SHARED']]
    res = subprocess.run(cmd, cwd=ROOT / 'eval', check=True, capture_output=True, text=True, encoding='utf-8')
    return json.loads(res.stdout.strip().splitlines()[-1])


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy')
class DegradeTest(unittest.TestCase):
    def check(self, mode):
        words = degrade(mode)['words']
        for code, text in PLAIN.items():
            self.assertEqual(words[code]['first'], text, (mode, code))
            # The revision key on a plain sentence changes nothing and space still commits it.
            self.assertEqual(words[code]['after_entry'], text, (mode, code))
            self.assertEqual(words[code]['commit'], text, (mode, code))
        return words

    def test_parts_missing_or_out_of_step(self):
        for mode in ('full', 'no-native', 'no-lists', 'old-lua', 'old-schema'):
            with self.subTest(mode):
                self.check(mode)

    def test_lua_file_missing_under_the_marked_block(self):
        # mixed_hooks must still pass through the host's candidates if mixed_split is gone.
        self.check('no-lua')


if __name__ == '__main__':
    unittest.main()
