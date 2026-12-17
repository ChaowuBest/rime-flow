"""The recent-choice layer (lua/mixed_recent.lua) in a real engine. Invented or public words only."""
import contextlib
import io
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'eval'))
from r4_learn_common import boot, box  # noqa: E402
from r4_learn_variants import VARIANTS  # noqa: E402
from workspace import PROJECT  # noqa: E402

from tools import recent_choices  # noqa: E402


class FileTest(unittest.TestCase):
    def test_reads_like_the_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / recent_choices.FILE
            path.parent.mkdir()
            rec = lambda i, code, text, op='+': f'{i}-0-0\t{i}\t{code}\t{text}\t{op}\t.\n'
            path.write_text(recent_choices.HEADER + '\n' + rec(1, 'ta', '她') + rec(1, 'ta', '她') + rec(2, 'ta', '她')
                            + rec(3, 'ta', '她')[:9] + '\n' + rec(4, 'ta', '她') + rec(5, 'l', '了') + rec(6, 'l', '了', '-'),
                            encoding='utf-8')
            recent = recent_choices.read(path)
            self.assertEqual(recent, {'ta': ['她', '她', '她'], 'l': []})
            self.assertEqual(recent_choices.leader(recent['ta']), '她')
            path.write_text('# mixed_recent v2\n', encoding='utf-8')
            with self.assertRaises(SystemExit):
                recent_choices.read(path)


    def test_compact_is_atomic_and_keeps_the_same_leader(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / recent_choices.FILE
            path.parent.mkdir()
            path.write_text(recent_choices.HEADER + '\n' + ''.join(
                f'{i}-0-0\t{i}\tta\t她\t+\t.\n' for i in range(5120)), encoding='utf-8')
            before = path.read_bytes()
            for operation in ('fsync', 'replace'):
                with mock.patch.object(recent_choices.os, operation, side_effect=OSError('disk full')):
                    with self.assertRaises(OSError):
                        recent_choices.compact(path, 3)
                self.assertEqual(path.read_bytes(), before)
                self.assertEqual(recent_choices.read(path), {'ta': ['她'] * 5})
            recent_choices.compact(path, 3)
            after = path.read_bytes()
            self.assertLess(len(after), len(before))
            self.assertEqual(recent_choices.read(path), {'ta': ['她'] * 5})
            recent_choices.compact(path, 3)
            self.assertEqual(path.read_bytes(), after)


READY = ((PROJECT / '.work/env/stock/build/wanxiang.schema.yaml').is_file()
         and (PROJECT / 'target/release/rime_mixed_input.dll').is_file()
         and Path(r'C:\Program Files\Rime\weasel-0.17.4\rime.dll').is_file())
FILE = 'mixed-input/recent.tsv'


def menu(keys):
    return {'op': 'menu', 'keys': keys}


def script(*events, keys=''):
    return {'op': 'script', 'keys': keys, 'events': list(events)}


@unittest.skipUnless(READY, 'no Weasel, plugin build and deployed Wanxiang copy')
class RecentTest(unittest.TestCase):
    """Host learning is off, so only the layer can change the order of `ta` (他, 她, 它)."""

    def setUp(self):
        ctx = box(**VARIANTS['count3-file'], host=False)
        self.root = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        boot(self.root, [], deploy=True)

    def records(self):
        path = self.root / FILE
        return [x for x in path.read_text(encoding='utf-8').splitlines() if x.endswith('\t.')] if path.exists() else []

    def first(self, keys):
        return boot(self.root, [menu(keys)])[0]['rows'][0]

    def test_guard_drops_immediate_backspace_but_keeps_real_choices(self):
        with box(nl=False, recent='  mixed_input/recent_guard: true\n', host=False) as root:
            slip = script('2', 'BackSpace', keys='ta')
            keep = script('2', keys='ta')
            rows = boot(root, [slip, keep, keep, slip, menu('ta'), keep, menu('ta')], deploy=True)
            self.assertEqual([r['commits'] for r in rows if r['op'] == 'script'], [['她']] * 5)
            self.assertEqual([r['rows'][0] for r in rows if r['op'] == 'menu'], ['他', '她'])
            self.assertEqual(boot(root, [menu('ta')])[0]['rows'][0], '她')
            self.assertEqual(recent_choices.read(root / FILE)['ta'], ['她'] * 3)

    def test_guard_discards_pending_even_if_reenabled_before_next_key(self):
        with box(nl=False, recent='  mixed_input/recent_guard: true\n', host=False) as root:
            toggle = script('2', '#option:mixed_recent_off=1', '#option:mixed_recent_off=0', keys='ta')
            rows = boot(root, [toggle, menu('ta')], deploy=True)
            self.assertEqual(rows[1]['commits'], ['她'])
            self.assertFalse((root / FILE).exists())

    def test_three_explicit_choices_lead_and_stay_after_restart(self):
        before = {k: boot(self.root, [menu(k)])[0]['rows'][:3] for k in ('ta', 'tade', 'tamen')}
        rows = boot(self.root, [{'op': 'train', 'keys': 'ta', 'text': '她', 'n': 2}, menu('ta'),
                                {'op': 'train', 'keys': 'ta', 'text': '她', 'n': 1}, menu('ta')])
        self.assertEqual(rows[1]['rows'][0], '他')
        self.assertEqual(rows[3]['rows'][:2], ['她', '他'])
        self.assertEqual(self.first('ta'), '她')
        # Other inputs with the same syllable keep their order.
        for keys in ('tade', 'tamen'):
            self.assertEqual(boot(self.root, [menu(keys)])[0]['rows'][:3], before[keys])
        rows = boot(self.root, [{'op': 'until', 'keys': 'ta', 'text': '他', 'cap': 5}])
        self.assertEqual(rows[0]['n'], 3)

    def test_only_a_selection_below_the_first_row_counts(self):
        boot(self.root, [script('space', keys='ta'), script('1', keys='ta'), script('Down', 'Escape', keys='ta'),
                         script('Page_Down', 'Escape', keys='ta'), script('Down', '#commit', keys='ta'),
                         script('Down', '#clear', keys='ta'), script('Return', keys='ta')])
        self.assertEqual(self.records(), [])
        boot(self.root, [script('Down', 'space', keys='ta'), script('2', keys='ta')])
        self.assertEqual([r.split('\t')[2:4] for r in self.records()], [['ta', '她'], ['ta', '她']])

    def test_default_counts_space_only_on_a_contested_input(self):
        ctx = box(recent='', host=False)
        root = ctx.__enter__()
        self.addCleanup(ctx.__exit__, None, None, None)
        boot(root, [script('space', keys='de'), script('2', keys='ta'), script('space', keys='ta')], deploy=True)
        rows = (root / FILE).read_text(encoding='utf-8').splitlines()
        self.assertEqual([r.split('\t')[2:4] for r in rows if r.endswith('\t.')], [['ta', '她'], ['ta', '他']])

    def test_forgetting_one_input_with_the_tool(self):
        boot(self.root, [{'op': 'train', 'keys': 'ta', 'text': '她', 'n': 3}])
        self.assertEqual(self.first('ta'), '她')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            recent_choices.main(['list', str(self.root)])
        self.assertEqual(out.getvalue(), 'ta\t她 她 她\t她\n')
        with contextlib.redirect_stdout(io.StringIO()):
            recent_choices.main(['forget', str(self.root), 'ta', '她'])
        self.assertEqual(self.first('ta'), '他')

    def test_runtime_switch_stops_the_layer(self):
        boot(self.root, [{'op': 'train', 'keys': 'ta', 'text': '她', 'n': 3}])
        saved = (self.root / FILE).read_bytes()
        rows = boot(self.root, [script('#option:mixed_recent_off=1', '#type:ta', '2'),
                                script('#option:mixed_recent_off=1', '#type:ta')])
        self.assertEqual(rows[1]['rows'][0], '他')
        self.assertEqual((self.root / FILE).read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()


@unittest.skipUnless(READY, 'no Weasel, plugin build and deployed Wanxiang copy')
class ConfirmedEditTest(unittest.TestCase):
    def test_only_final_confirmation_teaches_each_edit_once(self):
        keys = 'yongpythonxiegjiaobenbazhgeapiceyixia'
        text = '用 python 写个脚本把这个 API 测一下'
        cases = [
            ('space', [text], ['把']),
            ('comma', [text + '，'], ['把']),
            ('#type:nihao space', [text + '你好'], ['把']),
            ('#type:nihao Left Left #pick:以下 space', [text.replace('一下', '以下') + '你好'], ['把', '以下']),
            ('#type:nihao #commit #commit', [text + '你好'], []),
            ('#commit #commit', [text], []),
            ('#type:nihao #clear', [], []),
            ('Left Escape Escape', [], []),
            ('BackSpace space', [text.replace('把', '吧')], []),
        ]
        with box(nl=False, host=False, recent='', extra='  mixed_input/revise_arrows: word\n') as root:
            plan = [script(*('Left ' * 5 + '#pick:把 ' + tail).split(), keys=keys) for tail, _, _ in cases]
            results = boot(root, plan, deploy=True)[1:]
            for (tail, expected, _), got in zip(cases, results, strict=True):
                self.assertEqual(got['commits'], expected, tail)
            lines = (root / FILE).read_text(encoding='utf-8').splitlines()
            self.assertEqual([x.split('\t')[3] for x in lines if x.endswith('\t.')],
                             [word for _, _, words in cases for word in words])
