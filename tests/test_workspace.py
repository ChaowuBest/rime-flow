import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EVAL = Path(__file__).resolve().parents[1] / 'eval'
sys.path.insert(0, str(EVAL))
from workspace import MARKER, SCHEMA, install, private_copy  # noqa: E402

CHILD = '''
import sys, pathlib
sys.path.insert(0, sys.argv[1])
from workspace import install, private_copy
with private_copy(sys.argv[2], sys.argv[3]) as root:
    install(root, 'lua_translator@*mixed_split', {'mixed-input/who': sys.argv[4]})
    print(root, flush=True)
    sys.stdin.readline()
    assert (root / 'mixed-input/who').read_text() == pathlib.Path(sys.argv[4]).read_text()
'''


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.user = self.tmp / 'user'
        for name, text in {SCHEMA: 'engine:\n' + MARKER + '    - punct_translator\n',
                           'wanxiang.userdb/000001.log': 'sentinel', 'mixed-input/terms.tsv': 'sentinel',
                           'sync/me/wanxiang.userdb.txt': 'sentinel', 'user.yaml': 'sentinel',
                           'lua/a.lua': 'return 1'}.items():
            (self.user / name).parent.mkdir(parents=True, exist_ok=True)
            (self.user / name).write_text(text, encoding='utf-8', newline='\n')

    def test_source_is_never_changed_and_records_stay_behind(self):
        before = snapshot(self.user)
        with private_copy(self.user, self.tmp / 'runs') as root:
            install(root, 'lua_translator@*mixed_split', {'mixed-input/x': EVAL / 'run.py'})
            (root / 'wanxiang.userdb').mkdir()
            self.assertEqual(set(snapshot(root)), {SCHEMA, 'lua/a.lua', 'mixed-input/x'})
            (root / 'lua/a.lua').write_text('changed')
        self.assertFalse(root.exists())
        self.assertEqual(snapshot(self.user), before)

    def test_refuses_wrong_paths_and_nested_copies(self):
        other = self.tmp / 'other'
        (other / 'keep.userdb').mkdir(parents=True)
        (other / 'keep.userdb/x').write_text('sentinel')
        for source, parent in ((other, self.tmp / 'runs'), (self.tmp / 'missing', self.tmp / 'runs'),
                               (self.user, self.user), (self.user, self.user / 'runs')):
            before = snapshot(self.tmp)
            with self.assertRaises(SystemExit):
                with private_copy(source, parent):
                    pass
            self.assertEqual(snapshot(self.tmp), before)

    @unittest.skipUnless(sys.platform == 'win32', 'directory junctions are a Windows feature')
    def test_linked_directories_are_copied_not_shared(self):
        real = self.tmp / 'real'
        (real / 'deep').mkdir(parents=True)
        (real / 'deep/keep').write_text('sentinel')
        subprocess.run(['cmd', '/c', 'mklink', '/J', str(self.user / 'dicts'), str(real)],
                       check=True, capture_output=True)
        with private_copy(self.user, self.tmp / 'runs') as root:
            (root / 'dicts/deep/keep').write_text('changed')
        self.assertEqual((real / 'deep/keep').read_text(), 'sentinel')

    def test_two_processes_do_not_share_a_copy(self):
        before = snapshot(self.user)
        children = []
        for n in ('one', 'two'):
            tag = self.tmp / n
            tag.write_text(n)
            children.append(subprocess.Popen(
                [sys.executable, '-B', '-c', CHILD, str(EVAL), str(self.user), str(self.tmp / 'runs'), str(tag)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True))
        roots = [c.stdout.readline().strip() for c in children]
        self.assertNotEqual(*roots)
        children[0].communicate('\n', timeout=30)
        self.assertTrue((Path(roots[1]) / 'mixed-input/who').exists())
        children[1].communicate('\n', timeout=30)
        self.assertEqual([c.returncode for c in children], [0, 0])
        self.assertEqual(snapshot(self.user), before)


if __name__ == '__main__':
    unittest.main()
