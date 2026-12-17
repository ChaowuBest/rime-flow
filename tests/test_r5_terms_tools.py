"""R5-A word-list tools: offline extraction from notes and the pre-import check.

Small invented tables and notes only; no private data, no Rime."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import r5_terms_check  # noqa: E402
import r5_terms_extract  # noqa: E402


ENGLISH = 'vite\t50\nVite\t10\ncheck\t900\nrequests\t80\nid\t700\nscript\t300\nType\t5\ntype\t400\n'
PINYIN = "shi\t1\nan\t1\nzhuang\t1\nhou\t1\nmian\t1\nni\t1\nhao\t1\n"
NOTES = {
    'build.md': '# 构建笔记\n\n我们用 Vite 起开发服务，HMR 很快。打包输出 ESM 格式，依赖写在 reqs 里。\n',
    'upgrade.md': '升级 Vite 之后 HMR 偶尔失效，需要检查 ESM 的导入路径。reqs 文件也要同步更新。\n',
    'ts.md': 'TypeScript 项目里的 Vite 配置要单独写一份。check 一下 nihao。\n',
    'copy.md': '我们用 Vite 起开发服务，HMR 很快。打包输出 ESM 格式，依赖写在 reqs 里。\n',
}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / 'english.tsv').write_text(ENGLISH, encoding='utf-8')
        (self.dir / 'pinyin.tsv').write_text(PINYIN, encoding='utf-8')
        for name, text in NOTES.items():
            (self.dir / name).write_text(text, encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def extract(self, *extra, notes=('build.md', 'upgrade.md', 'ts.md')):
        out = self.dir / f'out{len(list(self.dir.glob("out*.tsv")))}.tsv'
        with contextlib.redirect_stderr(io.StringIO()):
            r5_terms_extract.main([*(str(self.dir / n) for n in notes), '--english', str(self.dir / 'english.tsv'),
                                   '--pinyin', str(self.dir / 'pinyin.tsv'), '--out', str(out),
                                   '--report', str(out.with_suffix('.report')), *extra])
        rows = [line.split('\t') for line in out.read_text(encoding='utf-8').splitlines()]
        return {r[1]: (r[0], int(r[2])) for r in rows}

    def check(self, text):
        path = self.dir / 'terms.tsv'
        path.write_text(text, encoding='utf-8')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = r5_terms_check.main([str(path), '--english', str(self.dir / 'english.tsv'),
                                        '--pinyin', str(self.dir / 'pinyin.tsv'), '--json'])
        import json
        return code, json.loads(buf.getvalue())


class Extract(Base):
    def test_new_words_and_casing_rows(self):
        rows = self.extract('--only', 'all')
        self.assertEqual(rows['hmr'], ('HMR', 2))
        self.assertEqual(rows['esm'], ('ESM', 2))
        self.assertEqual(rows['reqs'], ('reqs', 2))
        self.assertEqual(rows['vite'], ('Vite', 3))   # table shows vite; three notes write Vite
        self.assertNotIn('check', rows)              # the table already shows check
        self.assertNotIn('typescript', rows)         # one document only

    def test_rows_load_as_written(self):
        for code, (word, weight) in self.extract().items():
            self.assertEqual(word.lower(), code)
            self.assertTrue(3 <= len(code) <= 24 and code.isalpha() and code.islower())
            self.assertGreaterEqual(weight, 2)

    def test_a_copied_paragraph_counts_once(self):
        with_copy = self.extract(notes=('build.md', 'copy.md'))
        self.assertNotIn('hmr', with_copy)            # same paragraph twice is one document

    def test_switches(self):
        self.assertNotIn('vite', self.extract())
        self.assertEqual(set(self.extract('--only', 'casing')), {'vite'})
        self.assertIn('typescript', self.extract('--min-docs', '1'))
        self.assertEqual(len(self.extract('--max', '2')), 2)

    def test_pinyin_words_need_more_documents(self):
        self.assertNotIn('nihao', self.extract('--min-docs', '1'))
        self.assertIn('nihao', self.extract('--min-docs', '1', '--pinyin-docs', '1'))

    def test_capital_at_line_start_does_not_vote(self):
        notes = {'a.md': 'Type 很重要。\n', 'b.md': 'Type 也要写。\n', 'c.md': '这里写 type。\n'}
        for name, text in notes.items():
            (self.dir / name).write_text(text, encoding='utf-8')
        self.assertNotIn('type', self.extract(notes=tuple(notes)))
        self.assertNotIn('type', self.extract('--only', 'all', notes=tuple(notes)))

    def test_limit_and_no_overwrite(self):
        self.extract('--max', '1')
        report = (self.dir / 'out0.report').read_text(encoding='utf-8')
        self.assertIn('row limit', report)
        note = self.dir / 'build.md'
        for args in (['--out', str(note)], ['--out', str(self.dir / 'new'), '--report', str(note)]):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                r5_terms_extract.main([str(note), '--english', str(self.dir / 'english.tsv'),
                                       '--pinyin', str(self.dir / 'pinyin.tsv'), *args])
            self.assertEqual(note.read_text(encoding='utf-8'), NOTES['build.md'])

    def test_syllables_in_compounds_and_no_vote(self):
        (self.dir / 'pinyin.tsv').write_text("ni'hao\t1\n", encoding='utf-8')
        (self.dir / 'more.md').write_text('Qivora 和 nihao 是例子。', encoding='utf-8')
        self.assertEqual(self.extract('--min-docs', '1', notes=('more.md',)), {})


class Check(Base):
    def test_installer_validation(self):
        self.assertEqual(self.check('\ufeff云翎\tyunling\t2\n')[0], 0)
        code, r = self.check('#comment\nID\tid\t3\nword\tword\t²\n')
        self.assertEqual(code, 1)
        self.assertEqual([n for n, _ in r['invalid']], [1, 2, 3])
        self.assertNotIn('comment', str(r))

    def test_clean_list(self):
        code, r = self.check('HMR\thmr\t3\nreqs\treqs\t2\n')
        self.assertEqual(code, 0)
        self.assertEqual(r['rows'], 2)
        self.assertEqual(r['invalid'] + r['pinyin'] + r['casing'], [])

    def test_flags(self):
        code, r = self.check('Anzhuang\tanzhuang\t2\nVite\tvite\t2\nREQS\treqs\t1\nreqs\treqs\t2\n')
        self.assertEqual(code, 0)
        self.assertIn('Anzhuang', r['pinyin'])
        self.assertIn(['Vite', 'vite'], r['casing'])
        self.assertEqual(r['duplicate'][0][1], 'reqs')

    def test_too_many_rows_ignored_whole(self):
        rows = ''.join(f'Term{chr(97 + i // 676)}{chr(97 + i // 26 % 26)}{chr(97 + i % 26)}\tterm{chr(97 + i // 676)}{chr(97 + i // 26 % 26)}{chr(97 + i % 26)}\t1\n'
                       for i in range(2001))
        code, r = self.check(rows)
        self.assertEqual(code, 1)
        self.assertTrue(r['whole'])
