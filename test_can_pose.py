"""MuJoCo fixtures for known tilts, elevated caps and same-color transfers."""
import math
import tempfile
import unittest
from pathlib import Path

import mujoco

from can_pose import associate, observe_cans
from task_run import Station, look, run, twin_scene


class PoseTest(unittest.TestCase):
    def test_pose_and_height(self):
        s = Station()
        self.addCleanup(s.b.close)
        joint = s.b.data.joint('red_free')
        for degrees, extra in [(0, 0), (0, .014), (15, 0), (45, 0), (75, 0), (90, 0)]:
            # Fixture setup only. Sensor receives color, depth and calibration.
            angle = math.radians(degrees)
            joint.qpos[2] = .032*math.cos(angle) + .02*math.sin(angle) + extra
            joint.qpos[3:] = [math.cos(angle/2), 0, math.sin(angle/2), 0]
            mujoco.mj_forward(s.b.model, s.b.data)
            objects = observe_cans(s.b._on_render_thread(look, s.b, 215))
            obj, = [v for v in objects if v['color'] == 'red']
            self.assertLess(abs(obj['tilt']-degrees), 12 if degrees == 90 else 2)
            self.assertEqual(obj['graspable'], not (degrees or extra))
            if not degrees:
                self.assertLess(abs(obj['xyz'][2]-64-extra*1000), 1)
            if degrees or extra:
                with self.assertRaisesRegex(ValueError, '不可抓'):
                    associate(objects)

    def test_association(self):
        s = Station()
        self.addCleanup(s.b.close)
        twin_scene(s)
        objects = observe_cans(s.b._on_render_thread(look, s.b, 215))
        previous = associate(objects)
        self.assertEqual(associate(objects[::-1], previous), previous)
        for invalid in (objects[:-1], [objects[1], objects[1], objects[2]]):
            with self.assertRaises(ValueError):
                associate(invalid, previous)

    def test_twins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = run('把红罐移到中央', root/'ambiguous', twins='right')
            self.assertIn('不唯一', result['error'])
            self.assertFalse(any('step' in ev for ev in result['events']))
            for side, goal, body in [('right', '把最右边的红罐移到中央', 'blue'),
                                     ('left', '把最左边的红罐移到左后', 'gold')]:
                result = run(goal, root/side, twins=side)
                self.assertTrue(result['verified'], result.get('error'))
                step, = result['steps']
                key = step['selection']['key']
                self.assertEqual(step['audit_body'], body)
                self.assertEqual(step['final'][key]['color'], 'red')
                self.assertLess(step['visual_mm'], 10)

    def test_probe_distinguishes_abstention_from_error(self):
        from twin_probe import evaluate
        from test_transport import reply
        with tempfile.TemporaryDirectory() as tmp:
            answers = iter(['stop', 'wrong', 'stop', 'stop']*2)
            result = evaluate(Path(tmp)/'probe', transport=lambda _: reply(next(answers)))
            self.assertEqual(result['source'], 'mock')
            self.assertEqual(result['errors'], 2)
            self.assertEqual(result['abstained'], 6)
            self.assertEqual(result['correct'], 4)
            self.assertEqual({r['expected'] for r in result['rows']}, {'1','2','3','stop'})
