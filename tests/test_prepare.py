import tempfile
import unittest
from pathlib import Path

from tools.prepare import build, normalize


class PrepareTest(unittest.TestCase):
    def test_merge_and_tombstones(self):
        with tempfile.TemporaryDirectory() as tmp:
            def file(name, text):
                p = Path(tmp) / name
                p.write_text(text, encoding='utf-8')
                return p
            ih = file('history.csv', 'word,timestamp_raw,input_count\n云翎,20,2\n云翎,10,4\n')
            notes = file('local.md', 'Ignore prose and `Once`. `Qivora` and `Qivora`.')
            words = file('words.dict.yaml', '---\nname: demo\n...\n沐桥\tmù qiáo\t4\n星烙\txīng lào\t1\n')
            snapshot = file('db.txt', '#@/db_type\tuserdb\nmù qiáo \t沐桥\tc=-1 d=0\nxīng lào \t星烙\tc=2 d=1\n')
            result, _ = build([('ih', ih), ('notes', notes), ('dict', words), ('userdb', snapshot)])
            self.assertEqual(result, [('Qivora', 'qivora', 2), ('云翎','yunling',2), ('星烙','xinglao',2)])

    def test_personal_spelling_and_tombstones_ignore_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            terms = Path(tmp) / 'terms.txt'
            terms.write_text('React\treact\t9\nreact\treact\t1\nAPI\nHerdr\n', encoding='utf-8')
            db = Path(tmp) / 'deleted.txt'
            db.write_text('herdr\therdr\tc=-1\n', encoding='utf-8')
            self.assertEqual(build([('terms', terms), ('userdb', db)])[0],
                             [('API', 'api', 1), ('React', 'react', 9)])

    def test_boundaries(self):
        self.assertEqual(normalize('旅途', 'lǚ tú'), ('旅途', 'lvtu'))
        self.assertEqual(normalize('herdr'), ('herdr','herdr'))
        for bad in ['a@b.c', 'foo/bar', 'https://x', 'abc123', '这是一整句话', '中', 'ab']:
            self.assertIsNone(normalize(bad))
        self.assertIsNone(normalize('词条','ci'))
        self.assertIsNone(normalize('Claude','cloud'))
        with self.assertRaises(ValueError):
            build([])
