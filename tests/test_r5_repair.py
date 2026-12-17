"""Word repair in a real, isolated Wanxiang session. See test_revision_engine.py."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_revision_engine import READY, view  # noqa: E402
from test_r4_edit import BA, CASES, NEW, replay  # noqa: E402

VITE = 'rugunishivitedexinyonghu'          # 如果你是 Vite 的新用户: read 信用｜户
ID = 'huoquxinyonghuid'                     # 获取新用户 ID: read 获取信用回答


def menu(r, n=-1):
    return [c.split('〔')[-1].rstrip('〕') for c in r['trace'][n]['comments']] if r['trace'][n].get('comments') else []


SCRIPTS = {
    'shortened': ('bangwofanyichengenglish', 'equal Left 1 Escape'),
    'vite': (VITE, 'Left Left'),
    'vite_pick': (VITE, 'Left Left #pick:新用户 space'),
    'id': (ID, 'Left Left'),
    'id_pick': (ID, 'Left Left #pick:新用户_ID space'),
    'vite_undo': (VITE, 'Left Left #pick:新用户 BackSpace space'),
    'vite_escape': (VITE, 'Left Left #pick:新用户 Escape Escape'),
    'vite_go_on': (VITE, 'Left Left #pick:新用户 #type:nihao space'),
    'vite_again': (VITE, 'Left Left #pick:新用户 Left Left #pick:Vite space'),
    'mid': (ID + 'de', 'Left Left Left 5 space'),
    'id_preview': (ID, 'Left Left Down Down Down Down'),
    'ba': (BA, 'Left ' * 5),
    'ba_swap': (BA, 'Left ' * 5 + '#pick:把 space'),
}


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy')
class RepairEngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.off = replay(SCRIPTS, '--mode', 'word')
        cls.off2 = replay(SCRIPTS, '--mode', 'word', '--set', 'revise_repair=off')
        cls.on = replay(SCRIPTS, '--mode', 'word', '--set', 'revise_repair=true')

    def test_off_and_unset_are_the_same(self):
        for name in SCRIPTS:
            with self.subTest(name):
                self.assertEqual([view(t) for t in self.off[name]['trace']],
                                 [view(t) for t in self.off2[name]['trace']])

    def test_shorter_segment_cannot_select_a_longer_cached_prefix(self):
        # Before the fix, reading the final context raised in librime on Windows
        # and aborted the Linux process. replay() isolates each engine in a child.
        for runs in (self.off, self.on):
            r = runs['shortened']
            self.assertEqual(r['errors'], [])
            self.assertEqual(r['commits'], [])
            left = r['trace'][-3]
            self.assertEqual(left['caret'], 7)
            self.assertNotIn('帮我翻译成', left['candidates'])
            self.assertEqual(r['trace'][-1]['input'], 'bangwof')

    def test_merged_neighbour_is_offered_and_commits_once(self):
        self.assertNotIn('新用户', menu(self.off['vite']))
        self.assertIn('新用户', menu(self.on['vite']))
        self.assertEqual(self.on['vite_pick']['commits'], ['入股你是 vite 的新用户'])

    def test_trailing_acronym_is_offered(self):
        self.assertNotIn('新用户 ID', menu(self.off['id']))
        self.assertIn('新用户 ID', menu(self.on['id']))
        self.assertEqual(self.on['id_pick']['commits'], ['获取新用户 ID'])

    def test_repair_after_r3_cut_rows(self):
        # With automatic cuts on, the acronym moves to the second six-row page.
        cases = {'paged': (ID, 'Left Left Page_Down 3 space')}
        r = replay(cases, '--mode', 'word', '--r3', '--page-size', '6',
                   '--set', 'revise_repair=true')['paged']
        self.assertIn('新用户 ID', menu(r, -3))
        self.assertEqual(r['commits'], ['获取新用户 ID'])
        self.assertFalse(r['trace'][-1]['input'])

    def test_repair_keeps_the_following_word(self):
        r = self.on['mid']
        self.assertEqual(r['commits'], ['获取新用户 ID 的'])
        self.assertFalse(r['trace'][-1]['input'])

    def test_a_repair_is_undone_left_or_typed_past_like_any_change(self):
        first = self.on['vite']['trace'][len(VITE) - 1]['candidates'][0]
        self.assertEqual(self.on['vite_undo']['commits'], [first])
        self.assertEqual(self.on['vite_escape']['commits'], [])
        self.assertEqual(self.on['vite_go_on']['commits'], ['入股你是 vite 的新用户你好'])
        self.assertEqual(self.on['vite_again']['commits'], ['入股你是 Vite 的新用户'])

    def test_the_highlighted_repair_row_is_previewed_over_its_span(self):
        last = self.on['id_preview']['trace'][-1]
        self.assertIn('〔新用户 ID〕', last['preedit'])
        self.assertTrue(last['preedit'].startswith('获取'))

    def test_menu_sizes_one_five_and_nine(self):
        # the repair row is reached by paging at every size, and only after the host's first page
        paging = {'vite_pages': (VITE, 'Left Left' + ' Page_Down' * 8)}
        for size in (1, 5, 9):
            with self.subTest(size):
                on = replay(paging, '--mode', 'word', '--page-size', str(size), '--set', 'revise_repair=true')
                off = replay(paging, '--mode', 'word', '--page-size', str(size))
                seen = [c for t in on['vite_pages']['trace'] for c in t.get('comments') or []]
                self.assertIn('〔新用户〕', seen)
                first_on = on['vite_pages']['trace'][len(VITE) + 1].get('comments')
                first_off = off['vite_pages']['trace'][len(VITE) + 1].get('comments')
                # every row the host showed keeps its place; new rows only follow them
                self.assertEqual(first_on[:len(first_off)], first_off)

    def test_first_page_of_a_long_menu_is_unchanged(self):
        # repair rows go after the host's first page, so the 吧/把 swap keeps its keys
        self.assertEqual(menu(self.on['ba'])[:6], menu(self.off['ba'])[:6])
        self.assertEqual(self.on['ba_swap']['commits'], [NEW])
        self.assertEqual(self.off['ba_swap']['commits'], [NEW])


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy')
class R4ScenariosWithRepairTest(unittest.TestCase):
    """Every R4 arrow scenario commits the same with the repair rows on (they only add rows)."""

    def test_r4_scenarios_commit_the_same(self):
        off = replay(CASES, '--mode', 'word')
        on = replay(CASES, '--mode', 'word', '--set', 'revise_repair=true')
        for name in CASES:
            with self.subTest(name):
                self.assertEqual(on[name]['errors'], off[name]['errors'])
                self.assertEqual(on[name]['commits'], off[name]['commits'])
