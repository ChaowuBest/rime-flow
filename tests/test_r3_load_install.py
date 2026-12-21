"""The installer reads a personal list the way the plugin does and changes nothing on a bad one."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import install as tool

GOOD = b'herdr\therdr\t2\n'


class CheckTermsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.user, project = self.root / 'user', self.root / 'project'
        for p, text in {self.user / 'wanxiang.schema.yaml': 'x', project / 'lua/mixed_split.lua': 'lua',
                        project / 'lua/mixed_hooks.lua': 'hooks', project / 'lua/mixed_recent.lua': 'recent',
                        project / 'lua/mixed_revise_menu.lua': 'menu',
                        project / 'lua/mixed_emoji.lua': 'emoji',
                        project / 'lua/mixed_voice.lua': 'voice',
                        project / 'lua/mixed_rank.lua': 'rank', project / 'private/sentence.model': 'model',
                        project / 'data/segment.params': 'params',
                        project / 'target/release' / tool.NATIVE: 'dll', project / 'private/english.tsv': 'e',
                        project / 'private/pinyin.tsv': 'p',
                        project / 'data/mixed_birds.dict.yaml': 'birds'}.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding='utf-8', newline='\n')
        patcher = mock.patch.object(tool, 'PROJECT', project)
        patcher.start()
        self.addCleanup(patcher.stop)

    def terms(self, data):
        path = self.root / 'terms.tsv'
        path.write_bytes(data)
        return path

    def files(self):
        return {p.relative_to(self.user).as_posix(): p.read_bytes() for p in self.user.rglob('*') if p.is_file()}

    def run_quiet(self, f, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = f(*args)
        return code, out.getvalue() + err.getvalue()

    def test_problems_name_the_line_without_its_text(self):
        data = (b'\xef\xbb\xbf' + GOOD + b'\n  \nsecret\n' + b'Herdr\tHerdr\t2\r\n' + b'herdr\therdr\t0\n'
                + b'qivora\tqivora\t3\rnext\tnext\t3\n' + f'ab{chr(0x2028)}cd\tabcd\t2\n'.encode()
                + '云翎\tyunling\t2\r\n'.encode())
        rows, problems = tool.check_terms(self.terms(data))
        self.assertEqual([n for n, _ in problems], [4, 5, 6, 7, 8])
        self.assertEqual(len(rows), 7)
        self.assertNotIn('secret', repr(problems))

    def test_whole_list_problems(self):
        for name, data in {'utf-8': GOOD + b'\xff\n', 'rows': GOOD * 2001,
                           'MiB': GOOD + b'\n' * (1024 * 1024)}.items():
            with self.subTest(name):
                self.assertEqual(tool.check_terms(self.terms(data)), ([], [(0, mock.ANY)]))
        rows, problems = tool.check_terms(self.terms(GOOD * 2000))
        self.assertEqual((len(rows), problems), (2000, []))
        directory = self.root / 'folder'
        directory.mkdir()
        self.assertEqual(tool.check_terms(directory)[1][0][0], 0)

    def test_extended_display_rows_are_accepted(self):
        data = ('C++\tcpp\t2\nClaude Code\tclaudecode\t2\n'
                '上下文窗口\tshangxiawenchuangkou\t2\n').encode()
        rows, problems = tool.check_terms(self.terms(data))
        self.assertEqual(len(rows), 3)
        self.assertEqual(problems, [])

    def test_install_refuses_before_any_change(self):
        # A lone \r was taken as a row break before; the plugin reads one five-field row.
        for data in (GOOD + b'bad\n', GOOD[:-1] + b'\r', b'herdr\therdr\t2\rqivora\tqivora\t3\r', GOOD + b'\xff\n', GOOD * 2001):
            with self.subTest(data=data[:40]):
                before = self.files()
                with self.assertRaises(SystemExit) as e:
                    self.run_quiet(tool.install, self.user, self.terms(data))
                self.assertIn('no files changed', str(e.exception))
                self.assertEqual(self.files(), before)

    def test_check_reports_installed_list(self):
        self.assertEqual(self.run_quiet(tool.check, self.user)[0], 0)
        self.run_quiet(tool.install, self.user, self.terms(GOOD))
        self.assertEqual(self.run_quiet(tool.check, self.user), (0, mock.ANY))
        installed = self.user / 'mixed-input/terms.tsv'
        installed.write_bytes(GOOD + b'bad\n')
        before = self.files()
        code, text = self.run_quiet(tool.check, self.user)
        self.assertEqual(code, 1)
        self.assertIn('line 2', text)
        self.assertNotIn('bad', text.replace('terms.tsv', ''))
        self.assertEqual(self.files(), before)


if __name__ == '__main__':
    unittest.main()
