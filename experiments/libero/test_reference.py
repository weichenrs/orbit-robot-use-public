"""Reference frame protocol and action decoding tests."""

import json
import unittest

import separate
from reference import decode, inputs


class ReferenceTests(unittest.TestCase):
    def test_separate_motion_always_preserves_grip(self):
        h = []
        for tool, args, expected in [
            ("point", [123, 456, 0, 0, 0], -1),
            ("close", [], 1),
            ("move", [0, 0, 100], 1),
            ("open", [], -1),
            ("move", [1, 0, 0], -1),
        ]:
            a = separate.decode(json.dumps({"tool": tool, "args": args}), h)
            self.assertEqual(a["v"][-1], expected)
            h.extend([{"action": a}, {"action": {"tool": "rejected"}}])
            self.assertEqual(separate.held(h), expected)
        for raw in (
            '{"tool":"close","args":[0]}',
            '{"tool":"move","args":[0,0,0,1]}',
            '{"tool":"point","args":[1,2]}',
        ):
            with self.assertRaises(ValueError):
                separate.decode(raw, h)
        self.assertEqual(
            separate.decode('{"tool":"finish","args":[]}', h),
            {"tool": "finish", "v": []},
        )

    def test_translate_tools(self):
        raw = {
            "tool": "point",
            "uv": [100, 500],
            "offset_mm": [2, 0, -30],
            "grip": "open",
        }
        self.assertEqual(
            decode(json.dumps(raw)), {"tool": "point", "v": [100, 500, 2, 0, -30, -1]}
        )
        raw.update(tool="move", uv=[], grip="close")
        self.assertEqual(decode(json.dumps(raw)), {"tool": "move", "v": [2, 0, -30, 1]})
        raw.update(tool="finish", offset_mm=[], grip="unchanged")
        self.assertEqual(decode(json.dumps(raw)), {"tool": "finish", "v": []})

    def test_reject_malformed(self):
        raw = {
            "tool": "point",
            "uv": [100, 500],
            "offset_mm": [2, 0, -30],
            "grip": "open",
        }
        for changes in [
            {"tool": "finish"},
            {"tool": "move"},
            {"grip": "unchanged"},
            {"uv": [1, 1001]},
            {"uv": [1, True]},
            {"offset_mm": [0, "x", 0]},
            {"extra": 0},
        ]:
            with self.assertRaises(ValueError):
                decode(json.dumps(dict(raw, **changes)))

    def test_first_anchor_is_stale_and_not_reselected(self):
        now = {"eef_mm": [2, 3, 4], "finger_gap_mm": 78}

        def row(surface):
            return {
                "after": now,
                "action": {
                    "tool": "point",
                    "surface_mm": surface,
                    "target_mm": [0, 0, 1],
                    "v": [1, 2, 0, 0, 1, -1],
                },
                "done": "secret",
            }

        h = [row([12, 3, 2])] + [row([111, 222, 333])] * 6
        for mode in ("base", "orbit"):
            self.assertEqual(
                inputs("a", [], now, mode, 0), inputs("a", [], now, "base", 0)
            )
        a, b = [inputs("a", h, now, mode, len(h)) for mode in ("base", "orbit")]
        self.assertNotIn("secret", str(b))
        self.assertNotIn("historical_reference", str(a))
        i = next(
            i for i, t in enumerate(b) if "historical_reference" in t.get("text", "")
        )
        data = json.loads(b.pop(i)["text"])
        self.assertEqual(data["relative_to_current_eef_mm"], [10, 0, -2])
        self.assertEqual(data["decision"], 1)
        self.assertEqual(a, b)
        self.assertEqual(
            [x["file"] for x in a if x["type"] == "img"], ["07-1.png", "07-0.png"]
        )

    def test_no_point_no_memory(self):
        h = [{"action": {"tool": "rejected", "reason": "fields"}}]
        self.assertEqual(inputs("a", h, {}, "base", 1), inputs("a", h, {}, "orbit", 1))
