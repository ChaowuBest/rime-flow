"""Plain-arrow word editing (mixed_input/revise_arrows) in a real librime.

Every scenario uses the processor order of a daily install (a harmless `slash_direct` before
mixed_hooks*P). Same engine requirements as test_revision_engine.py.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_revision_engine import READY, ROOT, SCENARIOS, after, before, view  # noqa: E402
from test_r3_edit import search_lua, strip_ms  # noqa: E402

BA = 'yongpythonxiegjiaobenbazhgeapiceyixia'
OLD = '用 python 写个脚本吧这个 API 测一下'
NEW = OLD.replace('吧', '把')
VS = 'wozaivscodelidakaile'
LI = 'zaishelllizhixing'
FILE = 'bangwobaocunyixiafile'
KELOG = 'kelogkubernetescangku'
TWICE = 'baconfiggaiwanzhihouzaibaconfigtijiao'
BASE = '0f2cac0fecffff5d573ea05436b21e07ec03290c'


def replay(cases, *flags):
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / 'cases.json', Path(tmp) / 'out.jsonl'
        src.write_text(json.dumps([{'id': i, 'keys': k, 'script': s} for i, (k, s) in cases.items()], ensure_ascii=False),
                       encoding='utf-8')
        done = subprocess.run([sys.executable, '-B', 'r4_edit_replay.py', str(src), str(out), *flags], cwd=ROOT / 'eval',
                              capture_output=True, text=True, encoding='utf-8')
        if done.returncode:
            raise AssertionError(done.stderr[-2000:])
        return {r['id']: r for r in map(json.loads, out.read_text(encoding='utf-8').splitlines())}


TO_BA = 'Left ' * 5
CASES = {
    'swap': (BA, TO_BA + '#pick:把 space'),
    'from_start': (BA, 'Right Right Right Right Right #pick:把 space'),
    'home': (BA, 'Home'),
    'round_trip': (BA, 'Left Left Page_Down Page_Up Down Up End'),
    'round_trip_right': (BA, 'Left Right'),
    'escape': (BA, 'Left Left Down Escape'),
    'untouched_space': (BA, 'Left Left space'),
    'untouched_comma': (BA, 'Left comma'),
    'plain_comma': (BA, 'comma'),
    'down_space': (BA, TO_BA + 'Down space space'),
    'two_words': (BA, TO_BA + '#pick:把 Left #pick:校本 Right Right #pick:整个 space'),
    'undo': (BA, TO_BA + '#pick:把 BackSpace space'),
    'escape_second_focus': (BA, TO_BA + '#pick:把 Left Escape space'),
    'escape_all': (BA, TO_BA + '#pick:把 Left Escape Escape'),
    'comma_after': (BA, TO_BA + '#pick:把 comma'),
    'go_on': (BA, TO_BA + '#pick:把 #type:nihao space'),
    'go_on_erase': (BA, TO_BA + '#pick:把 #type:ni BackSpace BackSpace space'),
    'go_on_undo': (BA, TO_BA + '#pick:把 #type:n BackSpace BackSpace space'),
    'go_on_back': (BA, TO_BA + '#pick:把 #type:nihao Left Left #pick:以下 space'),
    'go_on_back_escape': (BA, TO_BA + '#pick:把 #type:nihao Left Left #pick:以下 Escape'),
    'go_on_clear_tail': (BA, TO_BA + '#pick:把 #type:nihao Escape Left Escape space'),
    'go_on_clear_home': (BA, TO_BA + '#pick:把 #type:ni Shift+Left Home Escape space'),
    'go_on_host_commit': (BA, TO_BA + '#pick:把 #type:nihao #commit #commit'),
    'letters': (KELOG, 'Right Right BackSpace #type:ng End space'),
    'letters_no_end': (KELOG, 'Right Right BackSpace #type:ng space space'),
    'letters_then_word': (KELOG, 'Right Right BackSpace #type:ng End Right #pick:科隆 space'),
    'letters_one_left': (KELOG, 'Right Right Right BackSpace Left'),
    'letters_after_change': (BA, TO_BA + '#pick:把 Left #type:n Left Left Left #type:x Escape Escape Escape'),
    'retype_empty': (BA, TO_BA + '#pick:把 Left ' + 'BackSpace ' * 8 + 'space Escape Escape Escape'),
    'letters_after_prefix': ('wozaiyongvscodr', '5 Left BackSpace e End space'),
    'picked_prefix': ('wozaiyongvscode', '5 Left #pick:VSCODE space'),
    'picked_prefix_escape': ('wozaiyongvscode', '5 Left Left Escape'),
    'prefix_not_offered_again': ('yongpythonxiegjiaobenbazhgeapiceyixiaranhoubazhexiejieguofageinin', '#pick:用盘 Escape a Right space'),
    'prefix_not_offered_escape': ('yongpythonxiegjiaobenbazhgeapiceyixiaranhoubazhexiejieguofageinin', '#pick:用盘 Escape a Right Escape space'),
    'second_twin': (TWICE, 'Left Left #pick:Config space'),
    'host_commit_focus': (BA, TO_BA + '#commit #commit'),
    'host_commit_picked': (BA, TO_BA + '#pick:把 #commit #commit'),
    'clear': (BA, TO_BA + '#pick:把 #clear #type:nihao space'),
    'ascii': (BA, TO_BA + '#option:ascii_mode=1 #option:ascii_mode=0'),
    'mixed_off': (BA, '#option:mixed_input_off=1 Left #option:mixed_input_off=0'),
    'single': ('nihao', 'Left'),
    'idle': ('', 'Left Right Home End BackSpace space Escape / 1 Return Page_Down'),
    'two_sessions': (BA, TO_BA + '#session:2 #type:' + LI + ' Left Left #session:1 #pick:把 #session:2 Escape space #session:1 space'),
    'return_raw': (BA, TO_BA + '#pick:把 Return'),
    'last_page': (BA, TO_BA + 'Page_Down ' * 9 + 'Page_Up ' * 9 + '#pick:把 space'),
    'ctrl_r_after': (BA, TO_BA + 'Control+r b #pick:把 space'),
}


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy; see eval/revision_env.py')
class ArrowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = replay(CASES, '--mode', 'word')
        cls.r3 = replay({'neighbour': (LI, 'Left Left Page_Down #pick:里执行 space'),
                         'cut': (VS, 'Left Left Left Left apostrophe apostrophe #pick:VS_Code space'),
                         'partial': (FILE, 'Left Left #pick:file space'),
                         'partial_whole': (FILE, 'Left #pick:file space')}, '--mode', 'word', '--r3')

    def ok(self, name, store=None):
        r = (store or self.r)[name]
        self.assertEqual(r['errors'], [], name)
        return r

    def commits(self, name, want, store=None):
        r = self.ok(name, store)
        self.assertEqual(r['commits'], want)
        self.assertEqual(r['trace'][-1]['input'], '')

    def typed(self, name):
        """The state after the last letter of the case's own typing."""
        return self.r[name]['trace'][len(CASES[name][0]) - 1]

    def test_the_hook_runs_before_wanxiang_and_after_a_personal_processor(self):
        order = self.r['swap']['order']
        self.assertEqual(order[:2], ['lua_processor@*slash_direct', 'lua_processor@*mixed_hooks*P'])
        self.assertIn('super_processor', order[2])

    def test_arrows_reach_a_word_from_both_ends_and_one_space_commits(self):
        self.commits('swap', [NEW])
        self.commits('from_start', [NEW])
        self.assertIn('〔用〕', self.ok('home')['trace'][-1]['preedit'])

    def test_leaving_without_a_change_gives_back_the_same_menu(self):
        for name in ('round_trip', 'round_trip_right', 'escape'):
            with self.subTest(name):
                r = self.ok(name)
                self.assertEqual(view(r['trace'][-1]), view(self.typed(name)))
                self.assertEqual(r['commits'], [])

    def test_space_or_punctuation_on_an_unchanged_word_ends_the_sentence(self):
        self.commits('untouched_space', [OLD])
        self.commits('untouched_comma', self.ok('plain_comma')['commits'])

    def test_space_on_another_row_changes_the_word_first(self):
        r = self.ok('down_space')
        self.assertEqual(len(r['commits']), 1)
        self.assertEqual(r['commits'], [NEW])

    def test_several_words_can_be_changed_in_one_go(self):
        self.commits('two_words', [NEW.replace('脚本', '校本').replace('这个', '整个')])

    def test_undo_and_escape_take_back_one_thing_at_a_time(self):
        self.commits('undo', [OLD])
        self.commits('escape_second_focus', [NEW])
        self.assertEqual(view(self.ok('escape_all')['trace'][-1]), view(self.typed('escape_all')))

    def test_punctuation_after_a_change_commits_the_changed_sentence(self):
        self.commits('comma_after', [NEW + '，'])

    def test_typing_goes_on_after_a_change(self):
        self.commits('go_on', [NEW + '你好'])
        self.commits('go_on_erase', [NEW])
        self.commits('go_on_undo', [OLD])

    def test_an_earlier_word_can_be_changed_after_typing_on(self):
        self.commits('go_on_back', [NEW.replace('一下', '以下') + '你好'])
        r = self.ok('go_on_back_escape')
        self.assertEqual(view(r['trace'][-1]), view(after(r['trace'], 'o', nth=3 + BA.count('o') - 2)))

    def test_clearing_the_tail_never_loses_the_change(self):
        self.commits('go_on_clear_tail', [NEW])
        self.commits('go_on_clear_home', [NEW + '你'])

    def test_a_forced_commit_gives_the_whole_sentence_once(self):
        self.commits('go_on_host_commit', [NEW + '你好'])
        self.commits('host_commit_focus', [OLD])
        self.commits('host_commit_picked', [NEW])

    def test_letters_at_a_word_are_read_again_with_the_sentence(self):
        for name in ('letters', 'letters_no_end'):
            self.commits(name, ['克隆 Kubernetes 仓库'])
        self.commits('letters_then_word', ['科隆 Kubernetes 仓库'])
        left = self.ok('letters_one_left')['trace'][-2:]  # inside the letters the arrows are the host's again
        self.assertLess(left[1]['caret'], left[0]['caret'])
        self.assertNotIn('〔', left[1]['preedit'])

    def test_letters_after_a_change_keep_it(self):
        r = self.ok('letters_after_change')
        self.assertIn('〔jiaobx‸enn〕', before(r['trace'], 'Escape')['preedit'])
        self.assertIn('把', before(r['trace'], 'Escape')['preedit'])
        self.assertEqual(view(r['trace'][-1]), view(self.typed('letters_after_change')))
        self.assertEqual(view(self.ok('retype_empty')['trace'][-1]), view(self.typed('retype_empty')))

    def test_a_prefix_picked_before_stays(self):
        self.commits('picked_prefix', ['我在用 VSCODE'])
        self.commits('letters_after_prefix', ['我在用 vscode'])
        self.assertEqual(before(self.r['letters_after_prefix']['trace'], 'space')['input'], 'wozaiyongvscode')
        r = self.ok('picked_prefix_escape')
        self.assertEqual(view(r['trace'][-1]), view(after(r['trace'], '5')))

    def test_what_is_shown_is_committed_even_if_the_host_no_longer_offers_it(self):
        self.commits('prefix_not_offered_again', ['用盘啊'])
        self.commits('prefix_not_offered_escape', ['用盘啊'])

    def test_only_the_second_of_two_equal_words_changes(self):
        r = self.ok('second_twin')
        self.assertEqual(r['commits'][0].count('Config'), 1)
        self.assertGreater(r['commits'][0].index('Config'), r['commits'][0].index('config'))

    def test_host_events_leave_nothing_behind(self):
        self.commits('clear', ['你好'])
        for name in ('ascii', 'mixed_off'):
            self.assertNotIn('〔', self.ok(name)['trace'][-1]['preedit'] or '', name)

    def test_a_single_word_and_an_idle_box_keep_the_hosts_keys(self):
        self.assertNotIn('〔', self.ok('single')['trace'][-1]['preedit'])
        seen = {ev['token']: ev for ev in self.ok('idle')['trace']}
        for key in ('Left', 'Right', 'Home', 'End', 'BackSpace', 'space', 'Escape', '1', 'Return', 'Page_Down'):
            self.assertFalse(seen[key]['accepted'], key)
        self.assertEqual(self.ok('idle')['commits'], ['/'])

    def test_two_sessions_do_not_mix(self):
        self.assertEqual(self.ok('two_sessions')['commits'], ['在 shell 理智型', NEW])

    def test_return_still_commits_the_letters(self):
        self.commits('return_raw', [BA])

    def test_paging_past_the_last_page_and_back_keeps_the_word(self):
        self.commits('last_page', [NEW])

    def test_the_revision_key_still_works_from_a_word(self):
        self.commits('ctrl_r_after', [NEW])

    def test_with_the_r3_options(self):
        self.commits('neighbour', ['在 shell 里执行'], self.r3)
        self.commits('cut', ['我在 VS Code 里打开了'], self.r3)
        self.commits('partial', ['帮我保存一下 file'], self.r3)
        self.commits('partial_whole', ['帮我保存一下 file'], self.r3)

    def test_other_page_sizes(self):
        for size in ('5', '9'):
            with self.subTest(size):
                r = replay({k: CASES[k] for k in ('swap', 'last_page', 'go_on', 'escape')}, '--mode', 'word', '--page-size', size)
                self.assertEqual([r[k]['commits'] for k in ('swap', 'last_page', 'go_on')], [[NEW], [NEW], [NEW + '你好']])
                self.assertEqual(view(r['escape']['trace'][-1]), view(r['escape']['trace'][len(BA) - 1]))


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy')
class SwitchedOffTest(unittest.TestCase):
    def test_without_arrows_matches_base_with_valid_prefixes(self):
        cases = {c['id']: (c['keys'], c['script']) for c in json.loads(SCENARIOS.read_text(encoding='utf-8'))
                 if not c.get('only') and 'params' not in c and c.get('keys')}
        cases.update(CASES)
        # rows are named by what the arrows would offer; off, press the digit instead
        cases = {i: (k, ' '.join('2' if t.startswith('#pick') else t for t in s.split())) for i, (k, s) in cases.items()}
        for flags in ((), ('--r3',)):
            with self.subTest(flags), tempfile.TemporaryDirectory() as tmp:
                lua = Path(tmp) / 'base.lua'
                lua.write_bytes(subprocess.run(['git', 'show', f'{BASE}:lua/mixed_split.lua'], cwd=ROOT, capture_output=True,
                                               check=True).stdout)
                new, old = replay(cases, *flags), replay(cases, *flags, '--lua', str(lua))
                # The two search scenarios were added after BASE. Check their entire
                # traces against the revision that introduced the new search behaviour.
                searches = {i: cases[i] for i in ('search_inside_piece', 'repeat_initial_cycles')}
                search = replay(searches, *flags, '--lua', search_lua(tmp))
                # The old filter incorrectly reused a longer prefix after shortening
                # the segment. Compare those menus with the actual shorter inputs.
                controls = {k: (k, '') for k in ('y', 'yo', 'yon', 'k')}
                controls['twin'] = (TWICE, 'Left Left #option:mixed_input_off=1 #pick:把丛飞 space')
                native = replay(controls, *flags, '--lua', str(lua))
                for i in cases:
                    expected = strip_ms((search if i in searches else old)[i]['trace'])
                    for event in expected:
                        if event['token'] != 'Right' or not event['caret']:
                            continue
                        prefix = event['input'][:event['caret']]
                        if prefix in controls and event['sel'][1] > event['caret']:
                            host = native[prefix]['trace'][-1]
                            event.update(sel=host['sel'], candidates=host['candidates'])
                    if i == 'second_twin':
                        # The previous segment's 把 must not be inserted again after
                        # selecting 把丛飞. Pick the same text without the cached head.
                        self.assertFalse(native['twin']['errors'])
                        self.assertEqual(expected[-3]['candidates'][1], '把丛飞')
                        pick, space = strip_ms(native['twin']['trace'][-2:])
                        expected[-2:] = [dict(pick, token='2'), space]
                    self.assertEqual(strip_ms(new[i]['trace']), expected, i)


if __name__ == '__main__':
    unittest.main()
