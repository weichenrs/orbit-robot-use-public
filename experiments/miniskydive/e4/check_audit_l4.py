"""Regression checks for audit_l4. All records below are synthetic."""

import json
import unittest

from audit_l4 import audit


def example(correct=6, flash_ok=True, slipped=False):
    rules = {"red": "A", "green": "B", "blue": "C"}
    colors = ("red", "green", "blue", "blue", "red", "green")
    parts = [{"color": c, "shape": "box"} for c in colors]
    cfg = {"level": 4, "limit": 180, "rules": rules, "seed": 42}
    log, sim = [], []

    def outer(ms, kind, **data):
        log.append({"ms": ms, "type": kind, "data": data})

    def event(t, kind, **fields):
        row = dict(t=t, type=kind, **fields)
        sim.append(row)
        log.append({"ms": round(1000 * t) + 1000, "type": "robot-ev", "data": row})

    def voice(t, clip, **fields):
        event(t, "voice", clip=clip, **fields)
        outer(
            round(1000 * t) + 1000, "voice", clip=clip, state="running", durationMs=1600
        )

    outer(800, "robot-init", items=parts, n=6, **cfg)
    event(0, "plan", items=parts, reroute=[3], flash=2, **cfg)
    priority = 3 if flash_ok else 2
    order = [0, 1, 3, 2, 4, 5]
    for k, (j, t) in enumerate(zip(order, (7, 17, 27, 33, 40, 50))):
        if j != 2:
            ids = [2, 3] if j == 3 else [j]
            event(
                t,
                "spawn",
                items=ids,
                colors=[colors[i] for i in ids],
                shapes=["box"] * len(ids),
            )
        if j == 3:
            voice(27.8, "robot_flash", item=priority)
            event(29, "flash", item=priority, on=True)
            event(30.5, "flash", item=priority, on=False)
        if k >= correct:
            event(t + 8, "settle", item=j, where="missed")
            continue
        event(t + 3.6, "grip", closed=True)
        event(t + 3.7, "grasp", item=j)
        event(t + 4, "lift", item=j, order=k + 1)
        if j == 3:
            event(31, "reroute", item=j, bin="B", hold=31, say=32.95)
            voice(31, "robot_hold", item=j)
            voice(32.95, "robot_b", item=j, bin="B")
        if slipped and j == 0:
            event(t + 7.6, "release", item=j)
            event(t + 7.8, "grip", closed=False)
        else:
            event(t + 7.6, "grip", closed=False)
            event(t + 7.8, "release", item=j)
        event(t + 8.5, "settle", item=j, where="B" if j == 3 else rules[colors[j]])
        if j == 3:
            voice(35.8, "robot_resume")
    score = 125 * correct + (250 if flash_ok else 188)
    passed = correct >= 5
    event(60, "end", score=score, passed=passed, reason="done")
    log.sort(key=lambda r: r["ms"])
    sim.sort(key=lambda e: e["t"])
    checks = [
        {"kind": "hold", "item": 3, "ok": True},
        {"kind": "reroute", "item": 3, "bin": "B", "ok": True},
        {"kind": "resume", "item": 2, "ok": True},
        {"kind": "flash", "item": priority, "first": 3, "ok": flash_ok},
    ]
    items = []
    for i, p in enumerate(parts):
        want = "B" if i == 3 else rules[p["color"]]
        ok = i in order[:correct]
        items.append(
            dict(
                item=i,
                expected=want,
                where=want if ok else "missed",
                result="correct" if ok else "missed",
                **p,
            )
        )
    report = dict(
        score=score,
        pass_=passed,
        n=6,
        seconds=60,
        reason="done",
        correct=correct,
        wrong=0,
        missed=6 - correct,
        dropped=0,
        pending=0,
        timing=round(correct / 6, 3),
        items=items,
        cue=1 if flash_ok else 0.75,
        checks=checks,
        lifts=order[:correct],
        **cfg,
    )
    outer(61001, "robot-report", report=report, events=sim)
    return dict(
        id="robot",
        lang="en",
        role="agent",
        mode="single",
        seed="live-01",
        level=4,
        key='["robot","en",4,"single","live-01",0]-mujoco-wasm',
        version="0.5",
        edition="mujoco-wasm",
        voided=False,
        score=score,
        ms=61002,
        events=log,
        **{"pass": passed},
    )


class TestAuditL4(unittest.TestCase):
    def setUp(self):
        self.d = example()
        self.rows = self.d["events"]
        self.sim = self.rows[-1]["data"]["events"]
        self.report = self.rows[-1]["data"]["report"]

    def fails(self, d):
        result = audit(d)
        self.assertFalse(result["closed_loop"], result)
        self.assertTrue(result["errors"], result)
        json.dumps(result, allow_nan=False)

    def test_valid(self):
        a = audit(json.loads(json.dumps(self.d)))
        self.assertTrue(
            a["valid"] and a["pass"] and a["closed_loop"] and a["clean_six"], a
        )
        self.assertEqual(a["score"], 1000)
        self.assertEqual(a["pair_lift_order"], [3, 2])
        self.assertEqual(a["original_bin"], "C")
        self.assertEqual(a["temporary_bin"], "B")

    def test_closed_loop_without_pass(self):
        a = audit(example(correct=4))
        self.assertTrue(a["closed_loop"], a)
        self.assertFalse(a["pass"])
        self.assertEqual(a["score"], 750)

    def test_pass_without_flash(self):
        a = audit(example(flash_ok=False))
        self.assertTrue(a["valid"] and a["pass"], a)
        self.assertFalse(a["closed_loop"])
        self.assertEqual(a["score"], 938)

    def test_slip(self):
        a = audit(example(slipped=True))
        self.assertTrue(a["closed_loop"], a)
        self.assertFalse(a["clean_six"])
        self.assertEqual(a["releases_while_closed"][0]["item"], 0)

    def test_envelope(self):
        for d in [
            None,
            {},
            [],
            dict(self.d, events=[]),
            dict(self.d, level=3),
            dict(self.d, role="human"),
            dict(self.d, voided=True),
            dict(self.d, mode="ladder"),
            dict(self.d, lang="zh"),
            dict(self.d, seed="other"),
        ]:
            self.fails(d)

    def test_inconsistent_simulation(self):
        self.sim.pop()
        self.fails(self.d)

    def test_nonmonotonic_time(self):
        self.rows[3]["ms"] = 1
        self.fails(self.d)

    def test_pair_spawn(self):
        next(e for e in self.sim if e.get("items") == [2, 3])["items"] = [2]
        self.fails(self.d)

    def test_false_flash_claim(self):
        for e in self.sim:
            if e["type"] == "flash" or e.get("clip") == "robot_flash":
                e["item"] = 2
        self.report["checks"][-1]["item"] = 2
        self.fails(self.d)

    def test_lift_before_flash(self):
        for e in self.sim:
            if e["type"] == "flash":
                e["t"] += 3
        for row in self.rows:
            if row["data"].get("type") == "flash":
                row["ms"] += 3000
        self.sim.sort(key=lambda e: e["t"])
        self.rows.sort(key=lambda row: row["ms"])
        self.fails(self.d)

    def test_missing_audio(self):
        self.rows[:] = [r for r in self.rows if r["type"] != "voice"]
        self.fails(self.d)

    def test_late_resume(self):
        row = next(
            r
            for r in self.rows
            if r["type"] == "voice" and r["data"]["clip"] == "robot_resume"
        )
        row["ms"] = 38100
        self.rows.sort(key=lambda r: r["ms"])
        a = audit(self.d)
        self.assertTrue(a["official_four"])
        self.assertLess(a["resume_to_next_lift_ms"], 0)
        self.fails(self.d)

    def test_resume_wrong_item(self):
        self.report["checks"][2]["item"] = 4
        self.fails(self.d)

    def test_premature_open(self):
        e = next(e for e in self.sim if e["type"] == "grip" and e["t"] == 34.6)
        e["t"] = 34.1
        self.fails(self.d)

    def test_wrong_landing(self):
        for j in range(6):
            e = next(e for e in self.sim if e["type"] == "settle" and e["item"] == j)
            old = e["where"]
            e["where"] = "missed"
            self.fails(self.d)
            e["where"] = old

    def test_forged_scores(self):
        self.report["score"] = self.d["score"] = self.sim[-1]["score"] = 999
        self.fails(self.d)

    def test_five_of_six_binary_rounding(self):
        d = example(correct=5, flash_ok=False)
        payload = d["events"][-1]["data"]
        d["score"] = payload["report"]["score"] = payload["events"][-1]["score"] = 813
        a = audit(d)
        self.assertTrue(a["valid"] and a["pass"], a)
        self.assertFalse(a["closed_loop"])

    def test_half_rounding(self):
        d = example(flash_ok=False)
        payload = d["events"][-1]["data"]
        d["score"] = payload["report"]["score"] = payload["events"][-1]["score"] = 937
        self.assertFalse(audit(d)["valid"])


if __name__ == "__main__":
    unittest.main()
