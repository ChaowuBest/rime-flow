import unittest

from tools.build_pack import build


class PackTest(unittest.TestCase):
    def test_long_chinese_terms_are_kept(self):
        text, kept, skipped = build(['上下文窗口\tshangxiawenchuangkou\t1\n'])
        self.assertEqual((kept, skipped), (1, 0))
        self.assertIn('上下文窗口\tshàng xià wén chuāng kǒu\t1000', text)

    def test_readings_follow_the_reviewed_code(self):
        text, kept, skipped = build(['云翎\tyunling\t2\n', 'herdr\therdr\t2\n', '重舟\tzhongzhou\t1\n',
                                     '重庆\tchongqing\t9\n', '旅途\tlvtu\t1\n', '词条\tabc\t1\n'])
        rows = text.split('...\n')[1].splitlines()
        self.assertEqual(rows, ['云翎\tyún líng\t2000', '重舟\tzhòng zhōu\t1000',
                                '重庆\tchóng qìng\t4000', '旅途\tlǚ tú\t1000'])
        self.assertEqual((kept, skipped), (4, 1))
