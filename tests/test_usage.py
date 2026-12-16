"""Usage diagnostics must keep the original intent and all counterfactuals separate."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
from build_usage import build, confused  # noqa: E402
from schema_usage import score  # noqa: E402


class UsageTest(unittest.TestCase):
    def test_two_goals_share_one_query_and_one_origin(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            docs = raw / 'docs/react'
            docs.mkdir(parents=True)
            (docs / 'sample.md').write_text('检查 requests 列表。检查 requests 列表。', encoding='utf-8')
            (raw / 'tatoeba-cmn.tsv').write_text('1\tcmn\t我喜欢你。\n', encoding='utf-8')
            old = raw / 'old.jsonl'
            old.write_text(json.dumps(dict(source='tatoeba-zh-1', keys='other', expect=['旧句'])), encoding='utf-8')
            rows = list(build(raw, old))
        self.assertEqual([r['set'] for r in rows], ['full', 'literal', 'expand'])
        self.assertEqual(len({r['origin'] for r in rows}), 1)
        seen = []

        def query(keys):
            seen.append(keys)
            return ['检查 reqs 列表', '检查 requests 列表']

        results = list(score(rows, query))
        self.assertEqual(seen, ['jiancharequestsliebiao', 'jianchareqsliebiao'])
        self.assertTrue(results[1]['hit'])
        self.assertFalse(results[2]['hit'])
        self.assertTrue(results[2]['page'])

    def test_one_initial_changes_without_changing_the_answer(self):
        row = dict(id='sample', target='你在里面', keys='nizailimian', set='li')
        changed, = confused([row])
        self.assertEqual(changed['keys'], 'nizainimian')
        self.assertEqual(changed['target'], row['target'])
        self.assertEqual(row['keys'], 'nizailimian')


if __name__ == '__main__':
    unittest.main()
