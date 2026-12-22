import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmark import batch, plan, save, summarize
from verify_benchmark import verify


class BenchmarkTest(unittest.TestCase):
    def test_repeatable_balanced_plan(self):
        cases = plan(42, 30)
        self.assertEqual(cases, plan(42, 30))
        self.assertEqual(cases[:3], plan(42, 3))
        self.assertNotEqual(cases, plan(43, 30))
        self.assertEqual([c['color'] for c in cases], ['red', 'blue', 'gold'] * 10)
        for c in cases:
            self.assertTrue(10 <= c['speed_mm_s'] <= 18)
            self.assertTrue(.76 <= c['force_n'] <= .94)
            self.assertEqual(len(c['layout_mm']), 3)
            ys = sorted(y for x, y in c['layout_mm'])
            self.assertGreater(min(ys[1] - ys[0], ys[2] - ys[1]), 40)
        with self.assertRaises(ValueError):
            plan(42, 0)

    def test_paired_outcomes(self):
        def row(i, retry, placed, misses):
            return dict(pair=i, retry=retry, phase='放置成功' if placed else '未完成',
                        mm=1.5 if placed else None, misses=misses)
        rows = [row(1, False, False, 1), row(1, True, True, 1),
                row(2, False, True, 0), row(2, True, False, 1),
                row(3, False, True, 0), row(3, True, True, 0),
                row(4, False, False, 1), row(4, True, False, 2),
                row(5, False, False, 1)]
        stats = summarize(rows)
        self.assertEqual(stats['paired'], dict(gained=1, lost=1, both_placed=1, neither_placed=1))
        self.assertEqual(stats['groups']['retry'], dict(runs=4, placed=2, missed_runs=3,
                                                       recovered=1, mean_error_mm=1.5))
        self.assertIsNone(summarize(rows[:1])['groups']['stop']['mean_error_mm'])

    def test_offline_verification_rejects_altered_logs(self):
        with TemporaryDirectory() as root:
            out = Path(root) / 'run'

            def simulate(case, retry, directory):
                directory.mkdir()
                result = dict(case=directory.name, phase='未完成', misses=1, attempts=1,
                              xy=[[320, 260, 64]], mm=None)
                events = [dict(note='第 1 次抓取', xy_mm=[320, 260]),
                          dict(note='抓空 · 双指未夹住')]
                save(directory / 'audit.json', dict(result=result, events=events, hold=[]))
                return result

            batch(out, 42, 1, simulate)
            self.assertEqual(verify(out)['paired']['neither_placed'], 1)
            log = out / '0001-stop' / 'audit.json'
            data = json.loads(log.read_text(encoding='utf8'))
            data['events'].pop()
            save(log, data)
            with self.assertRaisesRegex(ValueError, 'grasp history'):
                verify(out)

    def test_manifest_and_partial_checkpoint(self):
        with TemporaryDirectory() as root:
            out = Path(root) / 'run'
            def simulate(case, retry, directory):
                self.assertEqual(case, json.loads((out / 'plan.json').read_text())['cases'][0])
                if retry:
                    raise RuntimeError('interrupted')
                return dict(case=directory.name, phase='未完成', misses=1, mm=None)
            with self.assertRaises(RuntimeError):
                batch(out, 42, 1, simulate)
            data = json.loads((out / 'summary.json').read_text(encoding='utf8'))
            self.assertFalse(data['complete'])
            self.assertEqual(len(data['rows']), 1)
            self.assertEqual(sum(data['paired'].values()), 0)
            with self.assertRaises(FileExistsError):
                batch(out, 42, 1, simulate)


if __name__ == '__main__':
    unittest.main()
