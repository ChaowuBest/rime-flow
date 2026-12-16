"""Learning as the shipped Lua does it today, in the real engine. Invented or public words only."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
from r3_personal_common import ESCAPE, RETURN, SPACE, STOCK, WEASEL, User, counts, lab  # noqa: E402
from r3_personal_events import chinese_only, has  # noqa: E402

READY = (STOCK / 'build/wanxiang.schema.yaml').is_file() and (WEASEL / 'rime.dll').is_file()
TWO = 'zhegeapidejiekouxuyaoreview'


@unittest.skipUnless(READY, 'no Weasel and deployed Wanxiang copy')
class LearningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.context = lab(remember=True)
        cls.user, cls.root = cls.context.__enter__()
        cls.addClassCleanup(cls.context.__exit__, None, None, None)

    def setUp(self):
        self.user.teach()

    def first(self, keys):
        return self.user.look(keys)[0]

    def test_quick_input_equals_typing(self):
        for keys in (TWO, 'gpuyouwenti', 'zgzmy', 'womenquchifan', 'taxianglikejieh'):
            self.assertEqual(self.user.quick(keys), self.user.look(keys))

    def test_one_choice_carries_over(self):
        self.assertEqual(self.first('gpuzhanyongtaigao'), '光谱占用太高')
        self.user.choose('gpuyouwenti', lambda t, i: has(t, 'gpu'))
        self.assertEqual(self.user.learned(), {'gpu': 1})
        self.assertEqual(self.first('gpuzhanyongtaigao'), 'GPU 占用太高')

    def test_one_refusal_lowers_the_word_in_other_sentences(self):
        self.assertEqual(self.first('apiyouwenti'), 'API 有问题')
        self.assertTrue(self.user.choose('sqlyouwenti', chinese_only))
        self.assertEqual(self.user.learned(), {'sql': -1})
        self.assertFalse(has(self.first('xianbasqlguandiao'), 'sql'))
        self.assertEqual(self.first('apiyouwenti'), 'API 有问题')

    def test_count_is_inertia_not_strength(self):
        for sign in (1, -1):
            pages = []
            for n in (1, 2, 3):
                self.user.teach(gpu=sign * n, sql=sign * n)
                pages.append([self.user.quick(k) for k in ('gpuyouwenti', 'sqlyouwenti')])
            self.assertEqual(pages[0], pages[1])
            self.assertEqual(pages[0], pages[2])

    def test_two_words_in_one_sentence(self):
        # Another Chinese homophone confirms both English words; the second reading only one.
        self.assertEqual(self.user.choose(TWO, lambda t, i: t.startswith('这歌 API')), '这歌 API 的接口需要 review')
        self.assertEqual(self.user.learned(), {'api': 1, 'review': 1})
        self.user.teach()
        self.user.choose(TWO, lambda t, i: not has(t, 'api') and has(t, 'review'))
        self.assertEqual(self.user.learned(), {'review': 1})
        self.user.teach()
        self.user.choose('womenyongdockerbushuredis', chinese_only)
        self.assertEqual(self.user.learned(), {'docker': -1, 'redis': -1})

    def test_function_word_gains_nothing(self):
        self.user.press('zheshimyproject', SPACE)
        self.assertEqual(self.user.learned(), {'project': 1})
        self.assertEqual(self.first('zgzmy'), '这个怎么用')

    def test_escape_return_and_revision_teach_nothing(self):
        self.user.press('sqlyouwenti', ESCAPE)
        self.user.press('sqlyouwenti', RETURN)
        self.user.type(TWO)
        self.user.rime.api.RimeProcessKey(self.user.sid, ord('r'), 4)
        self.user.rime.key(self.user.sid, SPACE)
        self.assertEqual(self.user.rime.commit(self.user.sid), '这个 API 的接口需要 review')
        self.user.reset()
        self.assertEqual(self.user.learned(), {})


@unittest.skipUnless(READY, 'no Weasel and deployed Wanxiang copy')
class ProcessTest(unittest.TestCase):
    """Each lab is a new engine on a new private directory."""

    def test_file_memory_and_lab_state_agree(self):
        keys = ('gpuyouwenti', 'sqlyouwenti', TWO, 'nihao')
        with lab() as (user, _):
            user.teach(gpu=1, sql=-1)
            want = [user.look(k) for k in keys]
        with lab(hook=False, remember=True, learned='gpu\t1\nsql\t-1\n') as (user, _):
            self.assertEqual([user.look(k) for k in keys], want)
        # Without the switch the same file is not read, and nothing is written.
        with lab(hook=False, learned='gpu\t1\nsql\t-1\n') as (user, root):
            self.assertEqual(user.look('gpuyouwenti')[0], '光谱有问题')
            user.choose('gpuyouwenti', lambda t, i: has(t, 'gpu'))
            self.assertEqual(User(user.rime).look('gpuyouwenti')[0], 'GPU 有问题')
            self.assertEqual(counts(root), {'gpu': 1, 'sql': -1})
        with lab(hook=False) as (user, _):
            self.assertEqual(user.look('gpuyouwenti')[0], '光谱有问题')

    def test_host_keeps_a_wrong_choice_until_it_is_deleted(self):
        keys = 'jintianxuexisql'
        with lab(host_learning=True) as (user, _):
            self.assertEqual(user.look(keys)[0], '今天学习 SQL')
            wrong = user.choose(keys, chinese_only)
            for _ in range(5):
                user.choose(keys, lambda t, i: has(t, 'sql'))
            # The plugin now favours the word as much as it can; the host's phrase still leads.
            self.assertEqual(user.learned(), {'sql': 3})
            self.assertEqual(user.look(keys)[0], wrong)
            user.type(keys)
            user.page()
            user.rime.api.RimeProcessKey(user.sid, 0xffff, 4)  # Control+Delete
            user.reset()
            self.assertEqual(user.look(keys)[0], '今天学习 SQL')


if __name__ == '__main__':
    unittest.main()
