import unittest
from types import SimpleNamespace

from instance_monitor import monitor, sample
from control import new_layout


class MonitorTests(unittest.TestCase):
    def test_seed(self):
        self.assertEqual(new_layout(9), new_layout(9))
        self.assertNotEqual(new_layout(9), new_layout(10))

    def test_loss_prediction_and_reacquisition(self):
        a = dict(color='red', xyz=[310, 135, 64], tilt=0, graspable=True)
        b = dict(a, xyz=[370, 260, 64])
        anchors = {'can-1': a, 'can-2': b}
        self.assertEqual(sample([b, a], anchors), anchors)
        self.assertEqual(sample([b], anchors), {'can-2': b})
        self.assertFalse(sample([a, dict(a)], anchors))
        s = SimpleNamespace(anchors=anchors, phase='移至放置区', force=[1, 1])
        task = SimpleNamespace(move=('can-1', [201, 360]), phase='moving')
        reading = monitor(s, [b], task, [230, 270])
        self.assertEqual(reading['inferred'], {'can-1': [230, 270]})
        self.assertNotIn('can-1', reading['visible'])
        s.force = [0, 1]
        self.assertFalse(monitor(s, [b], task, [230, 270])['inferred'])
        task.phase = 'returning'
        placed = dict(a, xyz=[201, 360, 64])
        self.assertEqual(monitor(s, [b, placed], task, [0, 0])['visible']['can-1'], placed['xyz'])
