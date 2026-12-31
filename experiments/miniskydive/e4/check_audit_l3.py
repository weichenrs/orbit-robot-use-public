"""Synthetic regression fixtures only. No captured games, assets, or browsers."""

import unittest

from audit_l3 import audit


def example(all_correct=False):
    rules = {"red": "A", "blue": "B", "green": "C"}
    parts = [
        {"color": c, "shape": "box"} for c in ("green", "red", "red", "blue", "blue")
    ]
    basics = {"level": 3, "seed": 123, "limit": 160, "rules": rules}
    log = []
    sim = []

    def outer(ms, kind, **data):
        log.append({"ms": ms, "type": kind, "data": data})

    def event(t, kind, **data):
        ev = dict(t=t, type=kind, **data)
        sim.append(ev)
        outer(int(1000 * t) + 1000, "robot-ev", **ev)

    def voice(t, clip, **data):
        event(t, "voice", clip=clip, **data)
        outer(
            int(1000 * t) + 1000, "voice", clip=clip, state="running", durationMs=1600
        )

    outer(800, "robot-init", items=parts, n=5, **basics)
    event(0, "plan", items=parts, reroute=[2], **basics)
    for i, start in enumerate((8, 19, 30, 41, 52)):
        event(start, "spawn", items=[i])
        if i in (0, 1, 2) or all_correct:
            event(start + 2.9, "grip", closed=True)
            event(start + 3, "grasp", item=i)
            event(start + 4, "lift", order=i + 1, item=i)
            if i == 1:
                event(23, "reroute", item=i, bin="C", hold=23, say=24.95)
                voice(23, "robot_hold", item=i)
                voice(24.95, "robot_c", item=i, bin="C")
            event(start + 7.8, "grip", closed=False)
            event(start + 8, "release", item=i)
            event(start + 8.75, "settle", item=i, where=where[i])
            if i == 1:
                voice(28, "robot_resume")
        else:
            event(start + 9, "settle", item=i, where="missed")
    passed = all_correct
    score = 1000 if passed else 700
    event(62, "end", reason="done", passed=passed, score=score)
    checks = [
        {"kind": "reroute", "item": 1, "bin": "C", "ok": True},
        {"kind": "hold", "item": 1, "ok": True},
        {"kind": "resume", "item": 2, "ok": True},
    ]
    items = [
        dict(
            item=i,
            expected=where[i],
            where=where[i] if passed or i < 3 else "missed",
            result="correct" if passed or i < 3 else "missed",
            **p,
        )
        for i, p in enumerate(parts)
    ]
    report = dict(
        score=score,
        pass_=passed,
        n=5,
        seconds=62,
        reason="done",
        correct=5 if passed else 3,
        items=items,
        cue=1,
        checks=checks,
        lifts=list(range(5 if passed else 3)),
        **basics,
    )
    outer(63001, "robot-report", report=report, events=sim)
    return dict(
        id="robot",
        lang="en",
        role="agent",
        mode="single",
        seed="live-01",
        level=3,
        key='["robot","en",3,"single","live-01",0]-mujoco-wasm',
        version="0.5",
        edition="mujoco-wasm",
        voided=False,
        score=score,
        ms=63002,
        events=log,
        **{"pass": passed},
    )


where = ["C", "C", "A", "B", "B"]


class TestAudit(unittest.TestCase):
    def setUp(self):
        self.d = example()
        self.rows = self.d["events"]
        self.report = self.rows[-1]["data"]["report"]
        self.sim = self.rows[-1]["data"]["events"]

    def fails(self, data):
        result = audit(data)
        self.assertFalse(result["closed_loop"], result)
        self.assertTrue(result["errors"])

    def test_loop_is_not_round_pass(self):
        a = audit(self.d)
        self.assertTrue(a["closed_loop"], a)
        self.assertFalse(a["pass"])
        self.assertEqual(a["score"], 700)
        self.assertEqual(a["resume_to_next_lift_ms"], 6000)
        self.assertEqual(a["original_bin"], "A")
        self.assertTrue(a["resume_before_next_grasp"])

    def test_pass_and_loop(self):
        a = audit(example(True))
        self.assertTrue(a["closed_loop"] and a["pass"], a)
        self.assertTrue(a["clean_five"])
        self.assertFalse(audit(self.d)["clean_five"])

    def test_slip_into_correct_bin_is_not_clean(self):
        d = example(True)
        for events in (
            d["events"][-1]["data"]["events"],
            [r["data"] for r in d["events"] if r["type"] == "robot-ev"],
        ):
            next(e for e in events if e.get("closed") is False)["type"] = "other"
        a = audit(d)
        self.assertTrue(a["closed_loop"] and a["pass"])
        self.assertFalse(a["clean_five"])
        self.assertEqual(a["releases_while_closed"], [{"item": 0, "simulation_s": 16}])

    def test_clean_five_requires_all_five_settlements(self):
        d = example(True)
        for events in (
            d["events"][-1]["data"]["events"],
            [r["data"] for r in d["events"] if r["type"] == "robot-ev"],
        ):
            next(e for e in events if e["type"] == "settle" and e["item"] == 4)[
                "where"
            ] = "C"
        a = audit(d)
        self.assertTrue(a["closed_loop"])
        self.assertFalse(a["clean_five"])

    def test_shape_and_invalidations(self):
        for x in (
            None,
            {},
            [],
            dict(self.d, lang="zh"),
            dict(self.d, level=1),
            dict(self.d, mode="ladder"),
            dict(self.d, seed="random"),
            dict(self.d, events=[]),
            dict(self.d, voided=True),
            dict(self.d, score=999),
            dict(self.d, **{"pass": True}),
        ):
            self.fails(x)

    def test_missing_playback(self):
        self.rows[:] = [r for r in self.rows if r["type"] != "voice"]
        self.fails(self.d)

    def test_hidden(self):
        self.rows.insert(1, {"type": "hidden", "ms": 900})
        self.fails(self.d)

    def test_clocks(self):
        self.rows[1]["ms"] = 500
        self.fails(self.d)
        self.rows[1]["ms"] = 1000
        self.sim[2]["t"] = -1
        self.fails(self.d)

    def test_mismatched_event_copies(self):
        self.sim.pop()
        self.fails(self.d)

    def test_late_resume_audio(self):
        audio = next(
            r
            for r in self.rows
            if r["type"] == "voice" and r["data"]["clip"] == "robot_resume"
        )
        self.rows.remove(audio)
        audio["ms"] = 35100
        self.rows.insert(
            next(i for i, r in enumerate(self.rows) if r["ms"] > 35100), audio
        )
        a = audit(self.d)
        self.assertTrue(a["official_three"])
        self.assertFalse(a["resume_before_next_lift"])
        self.fails(self.d)

    def test_early_release_despite_flags(self):
        row = next(
            r
            for r in self.rows
            if r["type"] == "robot-ev"
            and r["data"]["type"] == "release"
            and r["data"]["item"] == 1
        )
        row["data"]["t"] = 25
        row["ms"] = 26000
        self.fails(self.d)

    def test_official_hold_failure(self):
        self.report["checks"][1]["ok"] = False
        self.report["cue"] = 0.667
        self.report["score"] = self.sim[-1]["score"] = self.d["score"] = 617
        self.fails(self.d)

    def test_skipped_item(self):
        self.report["checks"][2]["item"] = 4
        self.fails(self.d)

    def test_wrong_final_settlement(self):
        for i in (1, 2):
            with self.subTest(item=i):
                settle = next(
                    e for e in self.sim if e["type"] == "settle" and e["item"] == i
                )
                settle["where"] = "B"
                self.fails(self.d)
                settle["where"] = where[i]
                self.report["items"][i]["where"] = "B"
                self.fails(self.d)
                self.report["items"][i]["where"] = where[i]

    def test_wrong_bin_announcement(self):
        next(e for e in self.sim if e.get("clip") == "robot_c")["bin"] = "B"
        self.fails(self.d)

    def test_invalid_audio_state(self):
        next(r for r in self.rows if r["type"] == "voice")["data"]["state"] = (
            "suspended"
        )
        self.fails(self.d)

    def test_resume_during_grasp_before_lift(self):
        voice = next(
            r
            for r in self.rows
            if r["type"] == "voice" and r["data"]["clip"] == "robot_resume"
        )
        self.rows.remove(voice)
        voice["ms"] = 34500
        self.rows.insert(
            next(i for i, r in enumerate(self.rows) if r["ms"] > 34500), voice
        )
        a = audit(self.d)
        self.assertTrue(a["closed_loop"], a)
        self.assertFalse(a["resume_before_next_grasp"])
        self.assertTrue(a["resume_before_next_lift"])
        self.assertLess(a["estimated_resume_end_to_next_lift_ms"], 0)

    def test_failed_landing_keeps_resume_diagnostics(self):
        self.report["items"][2]["where"] = "C"
        a = audit(self.d)
        self.assertFalse(a["closed_loop"])
        self.assertTrue(a["resume_before_next_lift"])
        self.assertIn("settle", a["browser_ms"])
        self.assertNotIn("next_settle", a["browser_ms"])

    def test_missing_grasp(self):
        next(e for e in self.sim if e["type"] == "grasp" and e["item"] == 2)["type"] = (
            "other"
        )
        self.fails(self.d)


if __name__ == "__main__":
    unittest.main()
