"""Synthetic offline cases. No captured rounds or media."""

import json
import unittest

from audit_l5 import audit


def fixture(n=7, flash=True):
    rules = {"red": "A", "blue": "B", "green": "C", "yellow": "A"}
    parts = [
        {"color": c, "shape": "box"}
        for c in ("red", "yellow", "blue", "green", "green", "yellow", "red")
    ]
    cfg = {"level": 5, "rules": rules, "seed": 12, "limit": 200}
    rows = []

    def outer(stamp, kind, **data):
        rows.append({"ms": round(stamp * 1000) + 1000, "type": kind, "data": data})

    def event(t, kind, **kw):
        outer(t, "robot-ev", t=t, type=kind, **kw)

    def voice(t, clip, **kw):
        event(t, "voice", clip=clip, **kw)
        outer(t, "voice", clip=clip, state="running", durationMs=1600)

    outer(-0.1, "robot-init", items=parts, n=7, **cfg)
    event(0, "plan", items=parts, reroute=[2, 5], flash=3, **cfg)
    order = [0, 1, 2, 4, 3, 5, 6]
    target = [rules[p["color"]] for p in parts]
    for i, group in enumerate(([0], [1], [2], [3, 4], [5], [6])):
        event(
            6 + 9 * i,
            "spawn",
            items=group,
            colors=[parts[j]["color"] for j in group],
            shapes=["box"] * len(group),
        )
    priority = 4 if flash else 3
    voice(33.8, "robot_flash", item=priority)
    event(35, "flash", item=priority, on=True)
    event(36.5, "flash", item=priority, on=False)
    for k, j in enumerate(order):
        t = 10 + 9 * k
        if k >= n:
            event(t + 6, "settle", item=j, where="missed")
            continue
        event(t - 0.2, "grip", closed=True)
        event(t - 0.1, "grasp", item=j)
        event(t, "lift", item=j, order=k + 1)
        if k in (1, 4):
            target[j] = "B"
            event(t, "reroute", item=j, bin="B", hold=t, say=t + 1.95)
            voice(t, "robot_hold", item=j)
            voice(t + 1.95, "robot_b", item=j, bin="B")
            voice(t + 5, "robot_resume")
        event(t + 3.8, "grip", closed=False)
        event(t + 4, "release", item=j)
        event(t + 4.6, "settle", item=j, where=target[j])
    checks = []
    for p in (1, 4):
        j = order[p] if n > p else None
        checks.extend(
            [
                {
                    "kind": "reroute",
                    "item": j,
                    "bin": "B" if n > p else None,
                    "ok": n > p,
                },
                {"kind": "hold", "item": j, "ok": n > p},
                {
                    "kind": "resume",
                    "item": order[p + 1] if n > p + 1 else None,
                    "ok": n > p + 1,
                },
            ]
        )
    checks.append(
        {
            "kind": "flash",
            "item": priority,
            "first": 4 if n >= 4 else None,
            "ok": flash and n >= 4,
        }
    )
    cue = sum(c["ok"] for c in checks) / 7
    score = round(650 * (n / 7) + 250 * cue + 100 * (n / 7))
    passed = score >= 700 and n >= 5 and cue >= 0.6
    event(74, "end", score=score, passed=passed, reason="done")
    rows.sort(key=lambda r: r["ms"])
    items = []
    for j, p in enumerate(parts):
        ok = j in order[:n]
        items.append(
            dict(
                item=j,
                expected=target[j],
                where=target[j] if ok else "missed",
                result="correct" if ok else "missed",
                **p,
            )
        )
    report = dict(
        items=items,
        lifts=order[:n],
        n=7,
        seconds=74,
        reason="done",
        correct=n,
        missed=7 - n,
        dropped=0,
        pending=0,
        wrong=0,
        pass_=passed,
        score=score,
        timing=round(n / 7, 3),
        checks=checks,
        cue=round(cue, 3),
        **cfg,
    )
    outer(
        74.1,
        "robot-report",
        report=report,
        events=[r["data"] for r in rows if r["type"] == "robot-ev"],
    )
    return {
        "version": "0.5",
        "edition": "mujoco-wasm",
        "id": "robot",
        "level": 5,
        "lang": "en",
        "seed": "live-01",
        "mode": "single",
        "role": "agent",
        "voided": False,
        "key": '["robot","en",5,"single","live-01",0]-mujoco-wasm',
        "score": score,
        "pass": passed,
        "events": rows,
        "ms": 75101,
    }


class TestL5(unittest.TestCase):
    def setUp(self):
        self.d = fixture()
        self.rows = self.d["events"]
        payload = self.rows[-1]["data"]
        self.ev = payload["events"]
        self.report = payload["report"]

    def reject(self, d):
        out = audit(d)
        self.assertFalse(out["closed_loop"], out)
        self.assertTrue(out["errors"])
        json.dumps(out, allow_nan=False)

    def test_two_changes_same_bin(self):
        out = audit(json.loads(json.dumps(self.d)))
        self.assertTrue(out["valid"] and out["closed_loop"] and out["pass"], out)
        self.assertEqual(out["score"], 1000)
        self.assertEqual(len(out["checks"]), 7)

    def test_incomplete_lifts(self):
        for n in range(7):
            with self.subTest(lifts=n):
                out = audit(fixture(n))
                self.assertTrue(out["valid"], out)
                self.assertEqual(out["correct"], n)
                self.assertEqual(out["pass"], n >= 5)
                self.assertEqual(out["closed_loop"], n == 6)
                if n in (4, 5):
                    self.assertIn(f"missing lift {n + 1}", out["errors"])

    def test_wrong_priority(self):
        out = audit(fixture(flash=False))
        self.assertTrue(out["valid"] and out["pass"])
        self.assertFalse(out["closed_loop"])

    def test_wrong_round(self):
        for d in (
            None,
            {},
            dict(self.d, events=[]),
            dict(self.d, voided=True),
            dict(self.d, role="human"),
            dict(self.d, level=4),
            dict(self.d, seed="other"),
        ):
            self.reject(d)

    def test_four_colors(self):
        self.report["rules"]["yellow"] = "X"
        self.reject(self.d)

    def test_bin_evidence(self):
        for j in range(7):
            e = next(x for x in self.ev if x.get("item") == j and x["type"] == "settle")
            old = e["where"]
            e["where"] = "dropped"
            self.reject(self.d)
            e["where"] = old

    def test_wrong_resume_item(self):
        self.report["checks"][5]["item"] = 2
        self.reject(self.d)

    def test_second_hold_early_open(self):
        next(x for x in self.ev if x["type"] == "grip" and x["t"] == 49.8)["t"] = 49
        self.reject(self.d)

    def test_second_resume_played_late(self):
        last = [
            r
            for r in self.rows
            if r["type"] == "voice" and r["data"]["clip"] == "robot_resume"
        ][-1]
        last["ms"] = 56100
        self.rows.sort(key=lambda r: r["ms"])
        self.reject(self.d)

    def test_separate_audio_events(self):
        self.rows.remove(next(r for r in self.rows if r["type"] == "voice"))
        self.reject(self.d)

    def test_spoofed_score(self):
        self.report["score"] = self.ev[-1]["score"] = self.d["score"] = 999
        self.assertFalse(audit(self.d)["valid"])

    def test_late_score(self):
        self.report["seconds"] = self.ev[-1]["t"] = 146
        self.rows[-2]["ms"] = 147000
        self.rows[-1]["ms"] = self.d["ms"] = 147001
        self.report["timing"] = 0.54
        self.report["score"] = self.ev[-1]["score"] = self.d["score"] = 954
        self.assertTrue(audit(self.d)["closed_loop"])
        self.report["score"] = self.ev[-1]["score"] = self.d["score"] = 955
        self.assertFalse(audit(self.d)["valid"])

    def test_corrupt_event_copy(self):
        self.ev.pop()
        self.reject(self.d)


if __name__ == "__main__":
    unittest.main()
