"""R3 local re-cutting in a real librime: new operations, their cancel paths and the switches.

Covers the three additions in lua/mixed_split.lua:
  neighbour  a focused piece offers rows that move its boundary with a neighbour by one
             syllable (or read the merged span as the host does)
  cut key    apostrophe in a focused span steps through cut points; the menu then lists
             two-part readings of the span
  partial    when the first row covers only a prefix of the input, revision edits the covered
             part and keeps the rest as typed, as the host's own commit would
and checks that the switches turn each off, that cancel paths restore exactly what was shown,
and that host events and a second session leave nothing behind.
Same engine requirements as test_revision_engine.py.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_revision_engine import ENV, LIB, READY, ROOT, SCENARIOS, after, before, view  # noqa: E402

VS = 'wozaivscodelidakaile'
LI = 'zaishelllizhixing'
FILE = 'bangwobaocunyixiafile'
VIM = 'wozaivimligailepeizhi'


def settings(cut='both', partial=True, early=None):
    out = f"\nmixed_input:\n  revise_cut: {cut}\n  revise_partial: {'true' if partial else 'false'}\n"
    if early is not None:
        out += f"  revise_cut_early: {'true' if early else 'false'}\n"
    return out


# a93330e added searches inside merged words; eda0c7c also cycles repeated initials.
# These three traces exercise those defaults, introduced after both studies.
SEARCH_BASE = 'eda0c7c7cdf33d428a2fe4c00ce037f0b74cef5f'
SEARCH_CASES = {'search_inside_piece', 'repeat_initial_cycles', 'ascii_mid_edit'}


def search_lua(directory):
    source = Path(directory) / 'search.lua'
    source.write_bytes(subprocess.run(['git', 'show', f'{SEARCH_BASE}:lua/mixed_split.lua'],
                                      cwd=ROOT, capture_output=True, check=True).stdout)
    return str(source)


def replay(variant, cases, extra=''):
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / 'cases.json', Path(tmp) / 'out.jsonl'
        src.write_text(json.dumps(cases, ensure_ascii=False), encoding='utf-8')
        source = 'proto' if variant == 'search' else variant
        cmd = [sys.executable, '-B', 'r3_edit_replay.py', source, str(src), str(out),
               '--lib', str(LIB), '--env', str(ENV)]
        if variant == 'search':
            cmd += ['--lua', search_lua(tmp)]
        if os.environ.get('RIME_REVISION_SHARED'):
            cmd += ['--shared', os.environ['RIME_REVISION_SHARED']]
        if extra:
            cmd += ['--settings', extra]
        subprocess.run(cmd, cwd=ROOT / 'eval', check=True, capture_output=True)
        return {r['id']: r for r in map(json.loads, out.read_text(encoding='utf-8').splitlines())}


def strip_ms(trace):
    return [{k: v for k, v in ev.items() if k != 'ms'} for ev in trace]


CASES = [
    {'id': 'neighbour', 'keys': LI, 'script': 'Control+r l Page_Down #pick:里执行 space'},
    {'id': 'neighbour_page1', 'keys': LI, 'script': 'Control+r l'},
    {'id': 'neighbour_escape', 'keys': LI, 'script': 'Control+r l Escape'},
    {'id': 'cut_vs_code', 'keys': VS, 'script': 'Control+r v apostrophe apostrophe #pick:VS_Code space'},
    # z reaches 在 in 我在. Use an initial absent from the entire sentence.
    {'id': 'cut_miss', 'keys': VS, 'script': 'Control+r v apostrophe apostrophe q Escape'},
    {'id': 'cut_escape', 'keys': VS, 'script': 'Control+r v apostrophe apostrophe Escape Escape'},
    {'id': 'cut_paging', 'keys': VS, 'script': 'Control+r v apostrophe apostrophe Page_Down Page_Up space space'},
    {'id': 'cut_pages', 'keys': VS,
     'script': 'Control+r v apostrophe apostrophe Down Page_Down Page_Down Page_Up #pick:VS_Code space'},
    {'id': 'neighbour_pages', 'keys': LI, 'script': 'Control+r l Down Page_Down Page_Up Up Page_Down #pick:里执行 space'},
    {'id': 'partial_pages', 'keys': FILE, 'script': 'Control+r f Page_Down Page_Down Page_Up Escape'},
    {'id': 'cut_wraps', 'keys': VS, 'script': 'Control+r v ' + 'apostrophe ' * 6 + 'space space'},
    {'id': 'cut_then_letter', 'keys': VS, 'script': 'Control+r v apostrophe l space space'},
    {'id': 'cut_host_commit', 'keys': VS, 'script': 'Control+r v apostrophe apostrophe #commit'},
    {'id': 'cut_clear', 'keys': VS, 'script': 'Control+r v apostrophe #clear #type:nihao space'},
    {'id': 'cut_ascii', 'keys': VS, 'script': 'Control+r v apostrophe #option:ascii_mode=1 #option:ascii_mode=0 space'},
    {'id': 'cut_mixed_off', 'keys': VS, 'script': 'Control+r v apostrophe #option:mixed_input_off=1 space #option:mixed_input_off=0'},
    {'id': 'focus_mixed_off', 'keys': VS, 'script': 'Control+r v #option:mixed_input_off=1 space #option:mixed_input_off=0'},
    {'id': 'cut_undo', 'keys': VS, 'script': 'Control+r v apostrophe apostrophe #pick:VS_Code BackSpace space'},
    {'id': 'cut_two_sessions', 'keys': VS,
     'script': 'Control+r v apostrophe apostrophe #session:2 #type:' + LI +
               ' Control+r l Page_Down #pick:里执行 #session:1 #pick:VS_Code space #session:2 space'},
    {'id': 'partial_edit', 'keys': FILE, 'script': 'Control+r f #pick:file space'},
    {'id': 'partial_commit', 'keys': FILE, 'script': 'Control+r #commit'},
    {'id': 'partial_host_alone', 'keys': FILE, 'script': '#commit'},
    {'id': 'partial_refused', 'keys': FILE, 'script': 'Control+r'},
    {'id': 'tail_read', 'keys': VIM, 'script': 'Control+r space'},
    {'id': 'words_title', 'keys': 'dakaidevelopertoolschakanwangluoqingqiu',
     'script': 'Control+r Tab Tab Shift+Right #pick:Developer_Tools Tab Tab space space'},
    {'id': 'tail_read_escape', 'keys': VIM, 'script': 'Control+r v Escape'},
    {'id': 'tail_read_edit', 'keys': VIM, 'script': 'Control+r v #pick:Vim space space'},
    {'id': 'tail_read_refused', 'keys': VIM, 'script': 'Control+r'},
    {'id': 'partial_escape', 'keys': FILE, 'script': 'Control+r f Escape'},
]


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy; see eval/revision_env.py')
class R3EditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = CASES
        cls.r = replay('proto', cases, settings())
        page1 = [c for c in CASES if c['id'] == 'neighbour_page1']
        cls.base = replay('base_lua', page1)
        cls.early = replay('proto', page1, settings(early=True))
        cls.off = replay('proto', [c for c in CASES if c['id'].startswith(('cut_wraps', 'partial_', 'tail_read_refused'))],
                         settings('off', False))

    def ok(self, name, store=None):
        r = (store or self.r)[name]
        self.assertEqual(r['errors'], [], name)
        return r

    def test_neighbour_row_moves_the_boundary_and_keeps_the_rest(self):
        self.assertEqual(self.ok('neighbour')['commits'], ['在 shell 里执行'])

    def test_neighbour_escape_restores_the_sentence_menu(self):
        r = self.ok('neighbour_escape')
        self.assertEqual(view(r['trace'][-1]), view(before(r['trace'], 'Control+r')))
        self.assertEqual(r['commits'], [])

    def test_cut_key_splits_one_english_word_into_two(self):
        self.assertEqual(self.ok('cut_vs_code')['commits'], ['我在 VS Code 里打开了'])

    def test_two_english_words_take_title_case_together_and_stay_two_pieces(self):
        r = self.ok('words_title')
        self.assertEqual(r['commits'], ['打开 Developer Tools 查看网络请求'])
        # the second Tab lands on Developer alone: the pick kept the two words as two pieces
        self.assertIn('〔Developer〕 Tools', before(r['trace'], 'space')['preedit'])

    def test_escape_clears_the_cut_before_leaving_the_focus(self):
        r = self.ok('cut_escape')
        t = r['trace']
        self.assertEqual(view(after(t, 'Escape', 1)), view(after(t, 'v', since='Control+r')))
        self.assertEqual(view(after(t, 'Escape', 2)), view(before(t, 'Control+r')))
        self.assertEqual(r['commits'], [])

    def test_unmatched_letter_does_not_silently_leave_the_cut_menu(self):
        t = self.ok('cut_miss')['trace']
        self.assertEqual(view(t[-2]), view(after(t, 'apostrophe', 2)))
        self.assertEqual(view(t[-1]), view(after(t, 'v', since='Control+r')))

    def test_paging_in_cut_mode_returns_to_the_same_page(self):
        r = self.ok('cut_paging')
        t = r['trace']
        self.assertEqual(view(after(t, 'Page_Up')), view(after(t, 'apostrophe', 2)))
        self.assertEqual(r['commits'], ['我在 vscode 里打开了'])

    def test_last_page_of_a_cut_menu_is_partial_and_paging_comes_back(self):
        r = self.ok('cut_pages')
        t = r['trace']
        first, second = after(t, 'Page_Down', 1), after(t, 'Page_Down', 2)
        self.assertEqual(first['page_no'], 1)
        self.assertTrue(first['last_page'])
        self.assertLess(len(first['candidates']), 6)
        self.assertEqual(view(second), view(first))
        self.assertEqual(after(t, 'Page_Up')['page_no'], 0)
        self.assertEqual(r['commits'], ['我在 VS Code 里打开了'])

    def test_new_rows_leave_the_hosts_first_page_as_it_was_by_default(self):
        # revise_cut_early off (the default): page 1 is the base Lua's page 1, the new rows follow
        new, old = self.ok('neighbour_page1')['trace'][-1], self.ok('neighbour_page1', self.base)['trace'][-1]
        self.assertEqual(new['comments'], old['comments'])
        self.assertEqual(len(new['comments']), 6)
        self.assertFalse(new['last_page'])

    def test_early_rows_put_the_neighbour_row_on_page_one(self):
        comments = self.ok('neighbour_page1', self.early)['trace'][-1]['comments']
        self.assertEqual(comments[2], '〔里执行〕')

    def test_down_and_paging_in_a_neighbour_menu(self):
        self.assertEqual(self.ok('neighbour_pages')['commits'], ['在 shell 里执行'])

    def test_paging_a_partial_row_menu_then_cancel(self):
        r = self.ok('partial_pages')
        self.assertEqual(view(r['trace'][-1]), view(before(r['trace'], 'Control+r')))
        self.assertEqual(r['commits'], [])

    def test_cut_points_wrap_back_to_the_uncut_menu(self):
        r = self.ok('cut_wraps')
        t = r['trace']
        # vscode has 5 inner cut points; the sixth press returns to the plain menu
        self.assertEqual(view(after(t, 'apostrophe', 6)), view(after(t, 'v', since='Control+r')))
        self.assertEqual(r['commits'], ['我在 vscode 里打开了'])

    def test_a_focus_letter_leaves_cut_mode(self):
        r = self.ok('cut_then_letter')
        self.assertEqual(r['commits'], ['我在 vscode 里打开了'])

    def test_host_events_in_cut_mode_commit_once_or_drop(self):
        self.assertEqual(self.ok('cut_host_commit')['commits'], ['我在 vscode 里打开了'])
        self.assertEqual(self.ok('cut_clear')['commits'], ['你好'])
        r = self.ok('cut_ascii')
        self.assertEqual(len(r['commits']), 1)
        self.assertFalse(r['trace'][-1]['input'])
        # switching mixed input off drops the revision; what follows is the host's own
        # behaviour, the same with or without a cut
        cut, plain = self.ok('cut_mixed_off')['trace'], self.ok('focus_mixed_off')['trace']
        self.assertEqual(view(after(cut, '#option:mixed_input_off=1')), view(after(plain, '#option:mixed_input_off=1')))
        self.assertEqual(self.r['cut_mixed_off']['commits'], self.r['focus_mixed_off']['commits'])

    def test_backspace_undoes_a_two_part_pick(self):
        self.assertEqual(self.ok('cut_undo')['commits'], ['我在 vscode 里打开了'])

    def test_two_sessions_keep_their_own_cut_and_neighbour_edits(self):
        self.assertEqual(self.ok('cut_two_sessions')['commits'], ['我在 VS Code 里打开了', '在 shell 里执行'])

    def test_partial_first_row_is_editable_and_keeps_the_tail(self):
        self.assertEqual(self.ok('partial_edit')['commits'], ['帮我保存一下 file'])

    def test_partial_host_commit_matches_the_host_without_revision(self):
        self.assertEqual(self.ok('partial_commit')['commits'], self.ok('partial_host_alone')['commits'])

    def test_partial_escape_restores_the_first_row(self):
        r = self.ok('partial_escape')
        self.assertEqual(view(r['trace'][-1]), view(before(r['trace'], 'Control+r')))

    def test_a_long_tail_is_read_by_the_splitter(self):
        self.assertEqual(self.ok('tail_read')['commits'], ['我在 vim 里改了配置'])
        r = self.ok('tail_read_escape')
        self.assertEqual(view(r['trace'][-1]), view(before(r['trace'], 'Control+r')))
        self.assertEqual(r['commits'], [])
        self.assertEqual(self.ok('tail_read_edit')['commits'], ['我在 Vim 里改了配置'])

    def test_switches_off_refuse_a_partial_row_and_ignore_the_cut_key(self):
        r = self.ok('partial_refused', self.off)
        ev = after(r['trace'], 'Control+r')
        self.assertTrue(ev['accepted'])
        self.assertEqual(view(ev), view(before(r['trace'], 'Control+r')))
        r = self.ok('tail_read_refused', self.off)
        self.assertEqual(view(after(r['trace'], 'Control+r')), view(before(r['trace'], 'Control+r')))
        r = self.ok('cut_wraps', self.off)
        self.assertEqual(view(after(r['trace'], 'apostrophe', 6)), view(after(r['trace'], 'v', since='Control+r')))


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy')
class R3SwitchedOffTest(unittest.TestCase):
    def test_default_scenario_traces_equal_the_base_lua(self):
        cases = [c for c in json.loads(SCENARIOS.read_text(encoding='utf-8'))
                 if not c.get('only') and not c['id'].startswith('native')]
        new = replay('proto', cases)
        old = replay('base_lua', cases)
        search = replay('search', cases)
        for c in cases:
            with self.subTest(c['id']):
                expected = search if c['id'] in SEARCH_CASES else old
                self.assertEqual(strip_ms(new[c['id']]['trace']), strip_ms(expected[c['id']]['trace']))


if __name__ == '__main__':
    unittest.main()
