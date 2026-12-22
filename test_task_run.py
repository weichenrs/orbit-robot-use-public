"""Real MuJoCo motion with scripted decisions. Never connects to a model."""
import json
import os
import tempfile
import time
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest.mock import patch

from task_run import Task, Station, run, planner, now
from test_transport import reply
from trial import Recovery, benchmark_tick, sense


class TaskRunTest(unittest.TestCase):
    def test_gateway_decision_to_placement(self):
        def scripted(payload):
            self.assertNotIn('structured_outputs', payload)
            self.assertEqual(payload['max_tokens'], 8)
            user = payload['messages'][1]['content']
            self.assertEqual(user[0]['text'], goal)
            self.assertTrue(user[1]['image_url']['url'].startswith('data:image/jpeg;base64,'))
            return reply('3E')

        goal = '最右侧那罐请挪去中心'
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'transfer'
            report = run(goal, out, model=True, transport=scripted)
            self.assertTrue(report['verified'], report.get('error'))
            self.assertTrue(json.loads((out/'result.json').read_text(encoding='utf8'))['verified'])
            step, = report['steps']
            self.assertEqual(step['selection']['key'], 'blue')
            self.assertEqual(len(step['trajectory']['legs']), 6)
            self.assertEqual(step['held'], step['high'])
            self.assertGreater(step['high'], 100)
            self.assertGreaterEqual(step['stable_steps'], 250)
            self.assertLess(max(step['visual_mm'], step['error_mm']), 10)

    def test_stop_ignores_late_result(self):
        s = Station()
        self.addCleanup(s.b.close)
        task = Task(s, '把蓝罐移到中央', model=True)
        future = Future()
        future.set_running_or_notify_cancel()
        with patch.object(planner.POOL, 'submit', return_value=future):
            task.tick(s)
        task.cancel()
        s.submit({'op': 'stop'})
        future.set_result({'key': 'blue', 'region': '中央'})
        with self.assertRaisesRegex(ValueError, '取消'):
            task.tick(s)
        self.assertFalse(s.active)
        self.assertFalse(s.queue)

    @patch.dict(os.environ, ORBIT_INSTANCE='0')
    def test_offline_decision_does_not_advance_disturbance_clock(self):
        s = Recovery(True)
        self.addCleanup(s.b.close)
        def delayed(*args):
            time.sleep(.16)
            return 'blue'
        f, det, _ = s.b._on_render_thread(sense, s.b, s.angle, True, False)
        s.snapshot = f, det, now()
        s.submit(dict(op='auto', color='blue'))
        before = s.b.data.time
        with patch.object(planner, 'choose', delayed):
            benchmark_tick(s)
        self.assertEqual(s.stage, 'take')
        self.assertEqual(s.began, before)
        self.assertAlmostEqual(s.b.data.time, before + .004)
