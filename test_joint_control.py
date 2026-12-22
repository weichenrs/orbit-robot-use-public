"""MuJoCo integration tests. Run in the simulation virtual environment."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from joint_control import joint_state, start_joint_move, start_transfer
from recover import Recovery


class JointControlTest(unittest.TestCase):
    def setUp(self):
        self.s = Recovery()
        self.addCleanup(lambda: self.s.b.close())
        self.s.submit(dict(op='reset', track=False, cans=True))

    def finish(self):
        for _ in range(12000):
            self.s.tick()
            if not self.s.active:
                return
        self.fail('Motion did not complete')

    def test_direct_move(self):
        s = self.s
        state = joint_state(s)
        json.dumps(state, allow_nan=False)
        target = state['q_rad'].copy()
        for invalid in (target[:5], [float('nan')]*6, [float('inf')]*6,
                        [1, 2, 3, 4, 5, 99], [0] * 7):
            with self.assertRaises(ValueError):
                start_joint_move(s, invalid)
            self.assertFalse(s.active)
        s.submit(dict(op='pause'))
        with self.assertRaises(ValueError):
            start_joint_move(s, target)
        s.submit(dict(op='pause'))
        target[0] += .08
        command = start_joint_move(s, target)
        self.assertEqual(command['joints'], state['joints'])
        with self.assertRaises(ValueError):
            start_joint_move(s, target)
        self.finish()
        np.testing.assert_allclose(joint_state(s)['q_rad'], target, atol=.01)

    def test_bad_plan_never_starts(self):
        s = self.s
        with self.assertRaises(ValueError):
            start_transfer(s, 'blue', (290, 260))
        s.camera()
        for xy in ((260, 260), (380, 260), (0, 0), (float('nan'), 260)):
            with self.assertRaises(ValueError):
                start_transfer(s, 'blue', xy)
        with patch.object(s.c, 'solve_ik', return_value={'ok': False}):
            with self.assertRaisesRegex(ValueError, '逆解'):
                start_transfer(s, 'blue', (290, 260))
        self.assertFalse(s.active)
        self.assertFalse(s.queue)
        s.sight -= 1
        with self.assertRaises(ValueError):
            start_transfer(s, 'blue', (290, 260))

    def test_transfer(self):
        s = self.s
        s.camera()
        plan = start_transfer(s, 'blue', (290, 260))
        json.dumps(plan, allow_nan=False)
        self.assertEqual(len(plan['legs']), 6)
        for leg in plan['legs']:
            self.assertEqual(np.asarray(leg['q_rad']).shape[1], 6)
        self.finish()
        self.assertEqual(s.phase, '放置成功')
        self.assertLess(s.goal, 10)
        self.assertEqual(s.contact_steps, s.lift_steps)
        self.assertGreater(s.lift_steps, 100)
        self.assertGreaterEqual(s.stable, 250)


if __name__ == '__main__':
    unittest.main()
