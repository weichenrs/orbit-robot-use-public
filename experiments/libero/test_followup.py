"""No-network regression checks for the follow-up probes."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from grasp_depth import prepare
from grounded import decode, inputs
from libcheck import verify_act
from protocols import BASE, PROTOCOLS, episode, view_count
from screen_depth import points, refine


class ProbeTests(unittest.TestCase):
    def test_registered_counts_and_first_frame(self):
        for protocol in (BASE, *PROTOCOLS.values()):
            a, b = [
                protocol.build("test", [], {}, mode, 0) for mode in ("base", "orbit")
            ]
            self.assertEqual(a, b)
            self.assertEqual(
                sum(s["type"] == "img" for s in a), view_count(protocol, 0)
            )

    def test_goal_transfer_reuses_controller(self):
        original = PROTOCOLS["grounded"]
        goal = PROTOCOLS["goal"]
        self.assertEqual(goal.suite, "libero_goal")
        self.assertEqual(goal.tasks, (5, 8))
        for field in ("build", "query", "decode", "instruction", "views"):
            self.assertEqual(getattr(goal, field), getattr(original, field))
        self.assertEqual(episode(goal.suite, 5, 0, "orbit"), "g06-i00-orbit")
        self.assertEqual(episode(original.suite, 5, 0, "orbit"), "s06-i00-orbit")
        with self.assertRaises(KeyError):
            episode("unknown", 5, 0, "orbit")

    def test_look_is_non_actuating(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "depth.npz"
            np.savez(p, mat=np.eye(4), depth=np.ones((384, 384)))
            raw = '{"uv":[0,0]}'
            a = decode(raw, [])
            a.update(surface_mm=[0, 0, 1000])
            row = {
                "action": a,
                "steps": [],
                "robot": {"eef_mm": [0, 0, 0]},
                "after": {"eef_mm": [0, 0, 0]},
                "raw": raw,
            }
            verify_act(row, p, decode, [])
            row["steps"] = [{}]
            with self.assertRaises(AssertionError):
                verify_act(row, p, decode, [])
            row["steps"] = []
            a["surface_mm"][2] = 999
            with self.assertRaises(AssertionError):
                verify_act(row, p, decode, [])
            with self.assertRaises(ValueError):
                decode('{"uv":[]}', [])

    def test_relative_feedback_only(self):
        h = [{"action": {"tool": "look", "surface_mm": [5, 6, 7], "v": [10, 20]}}]
        a, b = [
            inputs("test", h, {"eef_mm": [1, 2, 3]}, m, 1) for m in ("base", "orbit")
        ]
        x, y = [json.loads(p.pop(1)["text"]) for p in (a, b)]
        self.assertEqual(y.pop("relative_to_current_eef_mm"), [4, 4, 4])
        self.assertEqual(x, y)
        self.assertEqual(a, b)
        self.assertEqual(
            decode('{"tool":"move","args":[1,2,3]}', h)["v"], [1, 2, 3, -1]
        )

    def test_projection_and_radius(self):
        d = np.ones((2, 3))
        xyz = points(d, np.diag([0.04, 0.1, 1, 1]))
        uv, mm = refine([0, 0], xyz, np.arange(6).reshape(2, 3))
        self.assertEqual(uv, [500, 0])
        self.assertEqual(mm, 40)
        self.assertEqual(refine([], xyz, d), ([], None))
        self.assertFalse(prepare(d).any())
        with self.assertRaises(ValueError):
            prepare(-d)
