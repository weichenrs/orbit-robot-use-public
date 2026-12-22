"""Offline tests with synthetic RGB observations, no simulator or network."""
import copy
import unittest

import numpy as np

from task_plan import REGIONS, decide, recheck, split_goal
from test_transport import reply


class TaskPlanTest(unittest.TestCase):
    def setUp(self):
        self.image = np.zeros((480, 640, 3), np.uint8)
        self.det = {}
        for i, key in enumerate(('gold', 'red', 'blue')):
            x = 100 + 100 * i
            self.image[150:200, x:x+32] = (20, 30, 230)
            self.det[key] = dict(uv=[x+16, 160], xyz=[380, 155+i*105, 64])
        self.text = '把画面最右边的罐子移到桌面中央'

    def test_local(self):
        steps = split_goal('先把红罐放到右后方，再将黄罐移到左后方', False)
        self.assertEqual(len(steps), 2)
        plan = decide(self.text, self.image, self.det)
        self.assertEqual((plan['key'], plan['region']), ('blue', '中央'))
        self.assertEqual(recheck(plan, self.det, self.image, self.det), (290, 260))
        for region in REGIONS:
            sel = decide('把红罐移到' + region, self.image, self.det)
            self.assertEqual((sel['key'], sel['region']), ('red', region))

    def test_reject_whole_task_before_first_move(self):
        for text in ('把蓝罐放进冰箱', '同时拿两个', '不要搬蓝罐', '把红罐移到中央再倒水',
                     '再'.join([self.text]*4), ''):
            for model in (False, True):
                with self.assertRaises(ValueError):
                    split_goal(text, model)
        with self.assertRaises(ValueError):
            split_goal('随便动一下红罐', False)

    def test_model_has_no_coordinate_channel_or_silent_fallback(self):
        for word in ('stop', '2E', '3C', '3E\n解释', '0.3,0.2', '4A'):
            with self.subTest(word=word), self.assertRaises(ValueError):
                decide(self.text, self.image, self.det, True, lambda _: reply(word))
        plan = decide('最右侧那罐请挪去中心', self.image, self.det, True, lambda _: reply('3E'))
        self.assertEqual((plan['key'], plan['region']), ('blue', '中央'))

    def test_scene_changed_or_occupied(self):
        plan = decide(self.text, self.image, self.det)
        for attr, delta in [('xyz', 9), ('uv', 13)]:
            current = copy.deepcopy(self.det)
            current['red'][attr][0] += delta
            with self.assertRaisesRegex(ValueError, '变化'):
                recheck(plan, self.det, self.image, current)
        self.det['red']['xyz'] = [290, 260, 64]
        with self.assertRaisesRegex(ValueError, '占用'):
            recheck(plan, self.det, self.image, self.det)
        del self.det['red']
        with self.assertRaises(ValueError):
            decide(self.text, self.image, self.det)
