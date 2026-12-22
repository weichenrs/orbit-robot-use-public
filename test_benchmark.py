import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmark import batch, plan, save, summarize
from verify_benchmark import check_observation, check_terminal, verify


def observed(case, retry):
    taps = [[case['color'], 1, round(.348 + i * .004, 6), .004, .86]
            for i in range(320) if i % 80 < 23]
    return dict(layout_mm=case['layout_mm'], start_s=.048, physics_dt_s=.002,
                speed_mm_s=case['speed_mm_s'], retry=retry, disturb='once', taps=taps)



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

    def test_seed_42_and_measured_inputs(self):
        cases = plan(42, 3)
        self.assertEqual([c['legacy_force_n'] for c in cases], [.78, .82, .86])
        self.assertEqual([c['speed_mm_s'] for c in cases], [18, 18, 16])
        self.assertEqual(cases[0]['layout_mm'], [[323, 352], [374, 251], [322, 161]])
        events = [dict(t=.048, xy_mm=[323, 352])]
        for case in cases:
            for retry in (False, True):
                record = observed(case, retry)
                check_observation('sample', case, retry, record, events)
                for field, value in [('start_s', .05), ('retry', not retry),
                                     ('layout_mm', [[380, 260]] * 3), ('taps', [])]:
                    with self.subTest(field=field), self.assertRaises(ValueError):
                        check_observation('sample', case, retry,
                                          dict(record, **{field: value}), events)
                record['taps'][0][-1] = .78
                with self.assertRaisesRegex(ValueError, 'tap force'):
                    check_observation('sample', case, retry, record, events)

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
                attempts = 1 + int(retry)
                result = dict(case=directory.name, phase='未完成', err='抓空 · 已停止重试',
                              misses=attempts, attempts=attempts,
                              xy=[[320, 260, 64]] * attempts, mm=None)
                events = [dict(note='决策 · red', source='local'),
                          dict(note='第 1 次抓取', t=.048, xy_mm=[320, 260]),
                          dict(note='抓空 · 双指未夹住')]
                if retry:
                    events.extend([dict(note='决策 · retry', source='local'),
                                   dict(note='第 2 次抓取', t=7.28, xy_mm=[320, 260]),
                                   dict(note='抓空 · 双指未夹住')])
                events.append(dict(note=result['err']))
                save(directory / 'observed.json', observed(case, retry))
                save(directory / 'audit.json', dict(result=result, events=events, hold=[]))
                return result

            batch(out, 42, 1, simulate)
            self.assertEqual(verify(out)['paired']['neither_placed'], 1)
            log = out / '0001-stop' / 'audit.json'
            data = json.loads(log.read_text(encoding='utf8'))
            data['events'][-1]['note'] = 'unexpected error'
            save(log, data)
            with self.assertRaisesRegex(ValueError, 'terminal'):
                verify(out)
            data['events'][-1]['note'] = data['result']['err']
            data['events'][0]['note'] = '决策 · blue'
            save(log, data)
            with self.assertRaisesRegex(ValueError, 'decision'):
                verify(out)
            data['events'].pop(-2)
            save(log, data)
            with self.assertRaisesRegex(ValueError, 'grasp history'):
                verify(out)

    def test_terminal_history_and_errors(self):
        path = Path(__file__).parent / 'evidence/final/red-once-1/audit.json'
        audit = json.loads(path.read_text(encoding='utf8'))
        case = plan(42, 1)[0]
        result, events = audit['result'], audit['events']
        check_terminal('red-once-1', case, True, result, events)
        for changed in (dict(result, err='unexpected'), dict(result, phase='unknown'),
                        dict(result, stable=1), dict(result, mm=100)):
            with self.assertRaisesRegex(ValueError, 'terminal'):
                check_terminal('red-once-1', case, True, changed, events)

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
