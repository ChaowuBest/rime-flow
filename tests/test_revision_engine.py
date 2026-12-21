"""Local revision in a real librime: replays tests/revision_scenarios.json and checks traces.

Runs only where an engine and a deployed isolated Wanxiang copy exist. On Linux that is the
librime built under .work/deps; on Windows set RIME_REVISION_LIB to Weasel's rime.dll and
RIME_REVISION_ENV to a directory made by eval/revision_env.py (or eval/env.py). Each variant
runs in its own process because librime initialises once per process.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'eval'))
from revision_rime import default_library  # noqa: E402
from revision_session import NATIVE  # noqa: E402

LIB = Path(os.environ.get('RIME_REVISION_LIB') or default_library())
ENV = Path(os.environ.get('RIME_REVISION_ENV') or ROOT / '.work/env/stock')
SCENARIOS = ROOT / 'tests/revision_scenarios.json'
READY = LIB.is_file() and (ENV / 'build/wanxiang.schema.yaml').is_file() and NATIVE.is_file() \
    and (ROOT / 'private/english.tsv').is_file()
FIELDS = ('input', 'caret', 'preedit', 'sel', 'page_no', 'highlighted', 'candidates', 'comments')


def replay(variant, cases, settings='', params=None):
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / 'cases.json', Path(tmp) / 'out.jsonl'
        src.write_text(json.dumps(cases, ensure_ascii=False), encoding='utf-8')
        cmd = [sys.executable, '-B', 'revision_replay.py', variant, str(src), str(out),
               '--lib', str(LIB), '--env', str(ENV)]
        if os.environ.get('RIME_REVISION_SHARED'):
            cmd += ['--shared', os.environ['RIME_REVISION_SHARED']]
        if settings:
            cmd += ['--settings', settings]
        if params:
            cmd += ['--params', str(params)]
        subprocess.run(cmd, cwd=ROOT / 'eval', check=True, capture_output=True)
        return {r['id']: r for r in map(json.loads, out.read_text(encoding='utf-8').splitlines())}


def view(ev):
    return {k: ev.get(k) for k in FIELDS}


def before(trace, token):
    """State just before the first event with `token`."""
    for i, ev in enumerate(trace):
        if ev['token'] == token:
            return trace[i - 1]
    raise AssertionError(f'{token} not in trace')


def after(trace, token, nth=1, since=None):
    """The nth event with `token`, counting only events after the first `since` token."""
    seen = 0
    if since:
        trace = trace[trace.index(next(ev for ev in trace if ev['token'] == since)):]
    for ev in trace:
        if ev['token'] == token:
            seen += 1
            if seen == nth:
                return ev
    raise AssertionError(f'{token} #{nth} not in trace')


def swap(text, a, b):
    """`text` with the single occurrence of a or b replaced by the other."""
    count = text.count(a) + text.count(b)
    assert count == 1, f'expected one of {a}/{b} in {text!r}'
    return text.replace(a, b) if a in text else text.replace(b, a)


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy; see eval/revision_env.py')
class RevisionEngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = [c for c in json.loads(SCENARIOS.read_text(encoding='utf-8')) if not c.get('only')]
        native = [c for c in cases if c['id'].startswith('native')]
        # Native-key traces run in fresh user directories: stock Wanxiang learns from every
        # commit, so earlier scenarios would change later menus in both variants alike.
        cls.proto = replay('proto', [c for c in cases if c not in native])
        cls.proto.update(replay('proto', native))
        cls.b1 = replay('b1', native)

    def case(self, name):
        r = self.proto[name]
        self.assertEqual(r['errors'], [], name)
        return r

    def initial(self, r):
        return before(r['trace'], 'Control+r')['candidates'][0]

    def test_swap_ba_keeps_everything_else_and_commits_once(self):
        r = self.case('swap_ba')
        self.assertEqual(r['commits'], [swap(self.initial(r), '吧', '把')])

    def test_retype_letters_keeps_the_rest_verbatim(self):
        r = self.case('retype_jiang')
        start = self.initial(r)
        self.assertEqual(r['commits'], [start.replace('吧', '将').replace('把', '将')])
        self.assertIn('这个 API 测一下', r['commits'][0])

    def test_paging_returns_to_the_same_focus_and_highlight(self):
        r = self.case('page_and_back')
        self.assertEqual(view(after(r['trace'], 'b', since='Control+r')), view(after(r['trace'], 'Page_Up')))
        self.assertGreater(after(r['trace'], 'Page_Down')['page_no'], 0)
        self.assertEqual(r['commits'], [swap(self.initial(r), '吧', '把')])

    def test_escape_restores_menu_and_highlight(self):
        for name in ('cancel_restores', 'prefix_then_cancel'):
            with self.subTest(name):
                r = self.case(name)
                was = before(r['trace'], 'Control+r')
                self.assertEqual(view(after(r['trace'], 'Escape')), view(was))
                self.assertEqual(r['commits'], [was['preedit'][:was['sel'][0]] + was['candidates'][was['highlighted']]])

    def test_repeating_an_initial_cycles_matching_words(self):
        r = self.case('repeat_initial_cycles')
        self.assertIn('〔吧〕', after(r['trace'], 'b', nth=2, since='Control+r')['preedit'])

    def test_letter_search_reaches_a_syllable_inside_a_piece(self):
        r = self.case('search_inside_piece')
        # The input itself contains "bazhege"; inspect the search after entering revision.
        self.assertIn('〔这个〕', after(r['trace'], 'z', since='Control+r')['preedit'])

    def test_revise_after_a_picked_prefix(self):
        r = self.case('prefix_then_revise')
        was = before(r['trace'], 'Control+r')
        shown = was['preedit'][:was['sel'][0]] + was['candidates'][was['highlighted']]
        self.assertEqual(r['commits'], [swap(shown, '吧', '把')])

    def test_english_word_case_and_letters(self):
        r = self.case('english_case')
        self.assertEqual(r['commits'], [self.initial(r).replace('python', 'Python')])
        r = self.case('english_letters')
        self.assertEqual(r['commits'], [self.initial(r).replace('API', 'apk')])

    def test_backspace_in_sentence_view_undoes(self):
        r = self.case('undo')
        self.assertEqual(r['commits'], [self.initial(r)])

    def test_clear_drops_the_revision(self):
        self.assertEqual(self.case('clear_mid_edit')['commits'], ['你好'])

    def test_host_commit_of_the_sentence_view_commits_the_whole_sentence(self):
        r = self.case('host_commit_in_sentence')
        self.assertEqual(r['commits'], [swap(self.initial(r), '吧', '把')])

    def test_host_commit_while_a_word_is_focused(self):
        r = self.case('host_commit_in_focus')
        self.assertEqual(r['commits'], [self.initial(r)])

    def test_return_keeps_wanxiang_meaning(self):
        r = self.case('return_in_edit')
        self.assertEqual(r['commits'], [before(r['trace'], 'Control+r')['input']])

    def test_two_sessions_do_not_share_a_revision(self):
        r = self.case('two_sessions')
        first = before(r['trace'], 'Control+r')['candidates'][0]
        second = after(r['trace'], 'Control+r', 2)['candidates'][0]
        self.assertEqual(r['commits'], [swap(first, '吧', '把'), swap(second, '以下', '一下')])

    def test_switching_off_cancels_instead_of_leaving_a_word_menu(self):
        for name in ('switch_off_mid_edit', 'ascii_mid_edit'):
            with self.subTest(name):
                r = self.case(name)
                self.assertEqual(len(r['commits']), 1)
                self.assertGreater(len(r['commits'][0]), 4)

    def test_entry_key_passes_through_when_not_composing(self):
        self.assertFalse(after(self.case('entry_not_composing')['trace'], 'Control+r')['accepted'])

    def test_entry_key_is_swallowed_when_refused(self):
        r = self.case('entry_refused_caret')
        ev = after(r['trace'], 'Control+r')
        self.assertTrue(ev['accepted'])
        self.assertEqual(view(ev), view(before(r['trace'], 'Control+r')))

    def test_repeated_word_changes_only_the_second(self):
        r = self.case('repeat_word')
        start = self.initial(r)
        first = start.find('这个') if start.find('这个') >= 0 else start.find('整个')
        head, tail = start[:first + 2], start[first + 2:]
        self.assertEqual(r['commits'], [head + swap(tail, '这个', '整个')])

    def test_native_keys_are_unchanged(self):
        for name in ('native_keys', 'native_digits'):
            with self.subTest(name):
                strip = lambda t: [{k: v for k, v in ev.items() if k != 'ms'} for ev in t]  # noqa: E731
                self.assertEqual(strip(self.proto[name]['trace']), strip(self.b1[name]['trace']))


@unittest.skipUnless(READY, 'no librime and deployed Wanxiang copy')
class RevisionLearningTest(unittest.TestCase):
    def test_corrected_pinyin_keeps_english_editable_without_teaching_revisions(self):
        keys = 'yongpythonxiegejoaobenceyixzhegeapi'
        cases = [{'id': 'case', 'keys': keys, 'script': 'Control+r p #pick:Python space'},
                 {'id': 'host', 'keys': keys, 'script': 'Control+r p #commit'},
                 {'id': 'normal', 'keys': 'zheshimyproject', 'script': 'space'}]
        for params, extra in [('typo_main.params', ''),
                              ('r3_typo_params/cand.params', '  revise_cut: both\n  revise_partial: true\n')]:
            with self.subTest(params=params):
                res = replay('proto', cases, settings='\nmixed_input:\n  remember: true\n' + extra,
                             params=ROOT / 'eval' / params)
                for row in res.values():
                    self.assertEqual(row['errors'], [])
                    self.assertFalse(row['trace'][-1]['input'])
                self.assertEqual(res['case']['commits'], ['用 Python 写个脚本测一下这个 API'])
                self.assertEqual(res['host']['commits'], ['用 python 写个脚本测一下这个 API'])
                self.assertIsNone(res['host']['learned'])
                self.assertEqual(res['normal']['commits'], ['这是 my project'])
                self.assertEqual(res['normal']['learned'], 'project\t1\n')

    def test_revisions_teach_nothing_and_a_normal_pick_still_does(self):
        names = ('swap_ba', 'host_commit_in_sentence', 'host_commit_in_focus', 'retype_jiang', 'learn_control')
        cases = {c['id']: c for c in json.loads(SCENARIOS.read_text(encoding='utf-8'))}
        res = replay('proto', [cases[n] for n in names], settings='\nmixed_input:\n  remember: true\n')
        for n in names[:-1]:
            self.assertEqual(res[n]['learned'], None, n)
        self.assertEqual(res['learn_control']['learned'], 'gpu\t1\n')


if __name__ == '__main__':
    unittest.main()
