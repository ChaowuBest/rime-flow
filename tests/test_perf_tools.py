import sys
import threading
import unittest
from pathlib import Path

EVAL = Path(__file__).resolve().parents[1] / 'eval'
sys.path.insert(0, str(EVAL))
from perf_bench import behaviour_diff, bucket, merge_rounds, pct  # noqa: E402
from perf_lock import bench_lock  # noqa: E402
from perf_replay import KEYS, parse_script  # noqa: E402


class Script(unittest.TestCase):
    def test_letters_and_named_keys(self):
        self.assertEqual(parse_script('ab{BS}{2}{NEW}c'),
                         [('a', 97), ('b', 98), ('BS', KEYS['BS']), ('2', 50), ('NEW', None), ('c', 99)])

    def test_rejects_unknown_and_stray_braces(self):
        for bad in ('a{FOO}', 'a{b', 'a中'):
            with self.assertRaises(ValueError):
                parse_script(bad)


class Stats(unittest.TestCase):
    def test_nearest_rank(self):
        xs = list(range(1, 101))
        self.assertEqual((pct(xs, .5), pct(xs, .95), pct(xs, .99)), (51, 96, 100))
        self.assertEqual(pct([3], .99), 3)

    def test_buckets(self):
        self.assertEqual([bucket(n) for n in (1, 10, 11, 21, 64, 65)],
                         ['1-10', '1-10', '11-20', '21-64', '21-64', '65+'])

    def test_median_per_step_then_mismatch(self):
        row = lambda k, r: {'case': 'c', 'step': 0, 'key': 'a', 'key_ms': k, 'read_ms': r}
        m = merge_rounds([[row(1, 1)], [row(5, 0)], [row(3, 1)]])[0]
        self.assertEqual((m['key_ms'], m['read_ms'], m['total_ms'], m['spread_ms']), (3, 1, 4, 3))
        with self.assertRaises(SystemExit):
            merge_rounds([[row(1, 1)], [{**row(1, 1), 'step': 1}]])

    def test_behaviour_compares_first_six_only(self):
        a = {'case': 'c', 'step': 0, 'key': 'a', 'top': list('abcdefg'), 'page': 0, 'hl': 0, 'preedit': 'a',
             'commit': None}
        self.assertEqual(behaviour_diff([a], [{**a, 'top': list('abcdefX')}]), [])
        d = behaviour_diff([a], [{**a, 'top': list('Xbcdefg'), 'hl': 1}])
        self.assertEqual([x['field'] for x in d], ['top', 'hl'])
        for rows in ([], [{**a, 'step': 1}]):
            with self.assertRaises(SystemExit):
                behaviour_diff([a], rows)


@unittest.skipUnless(sys.platform == 'win32', 'the benchmark mutex uses Win32')
class Lock(unittest.TestCase):
    def test_second_holder_waits(self):
        name = 'Local\\RimeMixedInputBenchTest'
        with bench_lock(name=name):
            got = []

            def other():
                try:
                    with bench_lock(timeout_s=0.2, name=name):
                        got.append('taken')
                except TimeoutError:
                    got.append('timeout')
            t = threading.Thread(target=other)
            t.start()
            t.join()
        self.assertEqual(got, ['timeout'])
        with bench_lock(timeout_s=1, name=name):
            pass


if __name__ == '__main__':
    unittest.main()
