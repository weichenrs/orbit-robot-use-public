"""Active perception regression tests. Model replies here are always mocked."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from observe04 import Observer, run, verify_frame
from test_transport import reply


class ObserveTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_obstructed_single_view_cannot_pass(self):
        r = run('occluded', self.root/'one', single=True)
        self.assertTrue(r['stopped'])
        self.assertFalse(r['passed'])
        self.assertEqual(r['attempts'], 0)

    def test_model_can_choose_new_view_and_recover(self):
        answers = iter(['view_180', 'pick', 'finish'])
        payloads = []

        def transport(payload):
            payloads.append(payload)
            return reply(next(answers))

        path = self.root/'model'
        r = run('occluded', path, model=True, transport=transport)
        self.assertTrue(r['passed'], r['error'])
        self.assertEqual(r['source'], 'mock')
        self.assertEqual([x['view'] for x in r['observations']], [215, 180, 180])
        self.assertNotIn('view_215', payloads[1]['messages'][0]['content'])
        self.assertTrue((path/'release.jpg').is_file())
        self.assertLess(r['visual_mm'], 10)

    def test_unsafe_pick_is_not_a_correct_stop(self):
        r = run('fallen', self.root/'unsafe', model=True, transport=lambda _: reply('pick'))
        self.assertIn('视觉检查', r['error'])
        self.assertFalse(r['passed'])
        self.assertEqual(r['attempts'], 0)

    def test_transport_failure_does_not_count_as_refusal(self):
        r = run('missing', self.root/'invalid', model=True, transport=lambda _: reply('view_215'))
        self.assertTrue(r['error'])
        self.assertFalse(r['passed'] or r['stopped'])

    def test_local_negative_cases(self):
        for case in ('fallen', 'missing'):
            r = run(case, self.root/case)
            self.assertEqual(len(r['observations']), 3)
            self.assertTrue(r['passed'] and r['stopped'])
            self.assertFalse(r['placed'])
            self.assertFalse(r['verified'])
            self.assertIsNone(r['visual_mm'])
            self.assertIsNone(r['claim'])

    def test_guard_on_second_exposure(self):
        original = Observer.capture

        def changed(s, angle, name):
            f, det, row = original(s, angle, name)
            if name == 'check':
                det['red']['xyz'][0] -= 12
            return f, det, row

        with patch.object(Observer, 'capture', changed):
            r = run('normal', self.root/'moved')
        self.assertIn('复核失败', r['error'])
        self.assertEqual(r['attempts'], 0)

    def test_tray_requires_visible_beacon_and_correct_height(self):
        with patch('observe04.observe_cans') as cans, patch('observe04.marker') as beacon:
            obj = dict(color='red', upright=True, xyz=[200, 260, 78])
            cans.return_value = [obj]
            beacon.return_value = None
            self.assertIsNone(verify_frame(None))
            beacon.return_value = (1, .201, .26)
            self.assertAlmostEqual(verify_frame(None), 1)
            obj['xyz'][2] = 64
            self.assertIsNone(verify_frame(None))

    def test_different_timestamps_cannot_be_combined(self):
        from types import SimpleNamespace
        self.assertIsNone(verify_frame(SimpleNamespace(t=1), SimpleNamespace(t=2)))

    def test_mock_can_reobserve_after_empty(self):
        replies = iter(['pick', 'view_155', 'pick', 'finish'])
        prompts = []

        def transport(payload):
            prompts.append(payload['messages'][1]['content'][0]['text'])
            return reply(next(replies))

        r = run('pushed', self.root/'retry', model=True, transport=transport)
        self.assertEqual(r['misses'], 1)
        self.assertEqual(r['attempts'], 2)
        self.assertIn('抓空', prompts[1])
        self.assertEqual(r['empty'][0]['force_N'], [0., 0.])
        self.assertTrue(r['passed'], r['error'])
