"""Compare R8-B revision menus and commits with the pre-change Lua, one librime process per arm."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_revision_engine import ENV, LIB, NATIVE, READY, ROOT  # noqa: E402
from test_r3_edit import strip_ms  # noqa: E402
from test_r4_edit import BA, NEW  # noqa: E402
from r4_edit_env import no_learning, settings, slash_first  # noqa: E402
from revision_replay import Player, run_case  # noqa: E402
from revision_rime import Rime  # noqa: E402
from workspace import SCHEMA, install, private_copy  # noqa: E402

sys.path.insert(0, str(ROOT))
from tools import install as installer  # noqa: E402

BASE = '0f955cdd3ab668eb68166797e8063eca3510e0f5'
MENU = 'lua/mixed_revise_menu.lua'
# Also exercise the installed Linux Lua 5.5 build without requiring the research Lua 5.4 library.
SYSTEM_READY = (sys.platform == 'linux' and os.environ.get('RIME_REVISION_LIB') and LIB.is_file()
                and (ENV / SCHEMA).is_file() and all(p.is_file() for p in installer.plan(None).values()))
CASES = [
    {'id': 'arrows_swap', 'keys': BA, 'script': 'Left Left Left Left Left #pick:把 space'},
    {'id': 'ctrl_r_b', 'keys': BA, 'script': 'Control+r b #pick-other:吧/把 space'},
    {'id': 'page_back', 'keys': BA, 'script': 'Control+r b Page_Down Page_Up #pick-other:吧/把 space'},
    {'id': 'retype', 'keys': BA, 'script': 'Control+r Left Left Left BackSpace i space space'},
    {'id': 'undo', 'keys': BA, 'script': 'Left Left Down space BackSpace Escape space'},
    {'id': 'focus_loss_commit', 'keys': BA, 'script': 'Left Left Down #commit'},
    {'id': 'focus_loss_clear', 'keys': BA, 'script': 'Left Left Down #clear #type:nihao space'},
    {'id': 'cross', 'keys': BA, 'script': 'Left Left Shift+Left Down space space'},
    {'id': 'cut', 'keys': 'zaishelllizhixing', 'script': 'Control+r Left Left apostrophe apostrophe Down space space'},
    {'id': 'two_sessions', 'keys': BA, 'script': 'Left #session:2 #type:nihao Left #session:1 Left Down space space #session:2 space'},
]

# Record a successful rebuild, not just identical output from two runs of the slow path.
PROBE = """local menu = require('real_revise_menu')
local rebuild = menu.rebuild
function menu.rebuild(ctx, st)
    local ok = %s
    if ok then ctx:set_property('test.rebuilt', 'yes') end
    return ok
end
return menu
"""


def replay(arm):
    with private_copy(ENV) as root:
        files = installer.plan(None)
        if READY and sys.platform == 'linux':
            files['mixed-input/rime_mixed_input.dll'] = NATIVE
            if not SYSTEM_READY:
                del files[f'mixed-input/{installer.NATIVE}']
        install(root, 'lua_translator@*mixed_split', files)
        no_learning(root)
        slash_first(root)
        path = root / SCHEMA
        text = re.sub(r'^  spacing_timeout: .*$', '  spacing_timeout: 100000', path.read_text(encoding='utf-8'), flags=re.M)
        options = {'revise_repair': 'true'}
        if arm not in ('base', 'default'):
            options['revise_fast_menu'] = 'false' if arm == 'off' else 'true'
        path.write_text(text + settings('word', True, **options), encoding='utf-8')
        if arm == 'base':
            (root / 'lua/mixed_split.lua').write_bytes(subprocess.check_output(
                ['git', 'show', f'{BASE}:lua/mixed_split.lua'], cwd=ROOT))
        if arm in ('base', 'missing'):
            (root / MENU).unlink()
        else:
            (root / MENU).rename(root / 'lua/real_revise_menu.lua')
            # Negative control: keep the first focus's menu instead of rebuilding it on moves.
            action = 'st.fast_mark ~= nil' if arm == 'stale' else 'rebuild(ctx, st)'
            (root / MENU).write_text(PROBE % action, encoding='utf-8')
        rime = Rime(LIB, root, os.environ.get('RIME_REVISION_SHARED'))
        try:
            player = Player(rime)
            cases = CASES if arm in ('base', 'default', 'on') else CASES[:1]
            results = {}
            for case in cases:
                result = run_case(player, case)
                result['trace'] = strip_ms(result['trace'])
                results[case['id']] = result
            return results, rime.property(player.sessions[1], 'test.rebuilt')
        finally:
            rime.finalize()


def run(arm):
    done = subprocess.run([sys.executable, '-B', __file__, '--replay', arm], cwd=ROOT, capture_output=True)
    if done.returncode:
        raise AssertionError(done.stderr.decode('utf-8', 'replace')[-3000:])
    return json.loads(done.stdout)


@unittest.skipUnless(READY or SYSTEM_READY, 'needs isolated Wanxiang, librime and the matching native splitter')
class FastMenuEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, _ = run('base')
        cls.candidate, cls.rebuilt = run('on')

    def test_off_is_base(self):
        for arm in ('default', 'off', 'missing'):
            with self.subTest(arm=arm):
                results, rebuilt = run(arm)
                self.assertEqual(rebuilt, '')
                for name, result in results.items():
                    self.assertEqual(result, self.base[name], name)

    def test_candidate_is_base_key_by_key(self):
        self.assertEqual(self.rebuilt, 'yes')
        for name, result in self.base.items():
            with self.subTest(case=name):
                self.assertEqual(result['errors'], [])
                self.assertEqual(self.candidate[name], result)

    def test_stale_control_is_caught(self):
        stale, _ = run('stale')
        self.assertNotEqual(stale['arrows_swap']['trace'], self.base['arrows_swap']['trace'])

    def test_focus_loss_commits_whole_sentence(self):
        result = self.candidate['focus_loss_commit']
        page = result['trace'][-2]
        self.assertEqual(page['highlighted'], 1)
        self.assertEqual(result['commits'], [page['candidates'][1]])
        self.assertTrue(result['commits'][0].startswith('用 python 写个脚本') and result['commits'][0].endswith('一下'))

    def test_swap_commits_target(self):
        self.assertEqual(self.candidate['arrows_swap']['commits'], [NEW])


if __name__ == '__main__':
    if sys.argv[1:2] == ['--replay']:
        print(json.dumps(replay(sys.argv[2])))
    else:
        unittest.main()
