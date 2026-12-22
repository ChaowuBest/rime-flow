"""Runs tests/test_revision_lua.lua with a plain Lua 5.4 interpreter when one is installed."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LUA = next((shutil.which(n) for n in ('lua5.4', 'lua54', 'lua') if shutil.which(n)), None)


@unittest.skipUnless(LUA, 'no Lua 5.4 interpreter')
class RevisionLuaTest(unittest.TestCase):
    def test_recent_choice_storage(self):
        subprocess.run([LUA, 'tests/test_r4_recent.lua'], cwd=ROOT, check=True)

    def test_pure_helpers(self):
        res = subprocess.run([LUA, 'tests/test_revision_lua.lua', 'lua/mixed_split.lua'],
                             cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(res.returncode, 0, res.stderr)


if __name__ == '__main__':
    unittest.main()
