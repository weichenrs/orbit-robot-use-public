"""Checks for frame selection, isolation of feedback, and progress measures."""

import unittest

from feedback import feedback_packet, receipt
from libagent import packet
from spatial import CASES, PROMPTS, order, pieces, plan


class SpatialTests(unittest.TestCase):
    def setUp(self):
        self.now = {"eef_mm": [1, 2, 3], "finger_gap_mm": 80}
        self.action = {"tool": "move", "v": [0, 0, 0, -1], "target_mm": [1, 2, 3]}
        self.record = {
            "action": self.action,
            "robot": self.now,
            "done": True,
            "score": "secret",
            "mask": 123,
        }

    def test_complete_suite(self):
        self.assertEqual(set(CASES), {(t, j) for t in range(10) for j in (8, 9)})
        self.assertEqual(len(CASES), 20)
        for i in range(len(CASES)):
            self.assertCountEqual(order(i), PROMPTS.keys())

    def test_view_ablation(self):
        start = {
            "goal": "test",
            "robot": self.now,
            "mask": "secret",
            "initial": "secret",
        }
        dual = pieces(start, "dual")
        main = pieces(start, "main")
        self.assertEqual(main, pieces(start, "relation"))
        self.assertEqual(dual, main + [{"type": "img", "file": "00-1.png"}])
        self.assertIn({"type": "img", "file": "00-0.png"}, main)
        self.assertNotIn("secret", str(dual))

    def test_camera_order_and_tags(self):
        start = {"goal": "test", "robot": self.now}
        dual = pieces(start, "dual")
        reverse = pieces(start, "reverse")
        self.assertEqual(reverse, dual[:-2] + dual[-2:][::-1])
        tagged = pieces(start, "tagged")
        self.assertEqual([s for s in tagged if s["type"] == "img"], dual[-2:])
        self.assertIn("MAIN", tagged[-4]["text"])
        self.assertIn("WRIST", tagged[-2]["text"])
        study = plan("cameras")
        self.assertFalse(set(CASES).intersection(map(tuple, study["cases"])))
        self.assertEqual(len(study["cases"]), 20)
        for name in study["prompts"]:
            for i in range(4):
                self.assertEqual(sum(o[i] == name for o in study["order"]), 5)
        with self.assertRaises(ValueError):
            pieces(start, "missing")
        with self.assertRaises(ValueError):
            plan("missing")

    def test_only_observed_change(self):
        r = receipt([self.record] * 7, self.now)
        self.assertEqual(r["same_command_in_a_row_last5"], 5)
        self.assertTrue(r["little_change"])
        self.assertTrue(r["within_5mm_of_command"])
        self.assertNotIn("grasp", str(r))
        r = receipt([self.record], {"eef_mm": [4, 6, 3], "finger_gap_mm": 2})
        self.assertEqual(r["remaining_mm"], 5)
        self.assertEqual(r["gap_change_mm"], -78)
        self.assertFalse(r["little_change"])
        self.assertFalse(
            receipt([self.record], dict(self.now, finger_gap_mm=78))["little_change"]
        )
        self.assertFalse(
            receipt([self.record], dict(self.now, eef_mm=[1, 2, 5]))["little_change"]
        )

    def test_equal_inputs(self):
        for h in ([], [self.record]):
            base = feedback_packet("a", h, self.now, "base", len(h))
            orbit = feedback_packet("a", h, self.now, "orbit", len(h))
            self.assertEqual(base, packet("a", h, self.now, "base", len(h)))
            self.assertEqual(base, orbit[: len(base)])
            self.assertEqual(len(orbit) - len(base), 2 if h else 0)
            for private in ("done", "secret", "mask"):
                self.assertNotIn(private, str(orbit))

    def test_invalid(self):
        self.assertFalse(
            receipt([{"action": {"tool": "rejected", "reason": "range"}}], self.now)[
                "executed"
            ]
        )
