import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from receipts import normalize_legacy, replay


def event(kind, n, **kw):
    return dict(kind=kind, event_id=f"e{n}", episode="test", generation=0,
                wall_ms=n * 10, tick=n, **kw)


def observation(n=1, **kw):
    values = dict(observation_id=f"o{n}", target="can-1", active=True,
                  valid_until_ms=1000, budget={"remaining_actions": 5})
    values.update(kw)
    return event("observation", n, **values)


def action(kind, n, aid="a1", obs="o1", **kw):
    values = dict(action_id=aid, observation_id=obs, target="can-1")
    values.update(kw)
    return event(kind, n, **values)


def evidence(expiry=1000):
    return [dict(kind="bilateral_contact", source="measured", tick=4, wall_ms=40,
                 valid_until_ms=expiry, value=True)]


def initial():
    return [
        observation(),
        action("proposal", 2, skill="grasp", parent_action_id=None),
        action("dispatch", 3),
        action("receipt", 4, execution="completed", effect="unknown", evidence=evidence()),
    ]


def verdict(**kw):
    values = dict(effect="satisfied", evidence=evidence(), allowed_next=["place"])
    values.update(kw)
    return action("verdict", 5, **values)


def follow(n=6, **kw):
    values = dict(skill="place", parent_action_id="a1")
    values.update(kw)
    return action("proposal", n, aid="a2", **values)


class ReplayTest(unittest.TestCase):
    def test_verified_successor_and_determinism(self):
        events = initial() + [verdict(), follow(), action("dispatch", 7, aid="a2")]
        a = replay(events)
        self.assertEqual(a, replay(events))
        self.assertTrue(all(d["accepted"] for d in a["decisions"]))
        self.assertEqual(a["state"]["last_action"], "a2")
        self.assertEqual(a["actions_emitted"], 0)

    def test_completed_receipt_is_not_verified(self):
        out = replay(initial() + [follow()])
        self.assertEqual(out["decisions"][-1]["reason"], "parent_not_verified")
        self.assertNotIn("a2", out["state"]["actions"])

    def test_cancel_late_receipt_and_generation_reset(self):
        events = initial()[:3]
        cancel = observation(4, active=False)
        cancel["generation"] = 1
        late = action("receipt", 5, execution="completed")
        out = replay(events + [cancel, late, follow()])
        self.assertFalse(out["state"]["active"])
        self.assertEqual(out["decisions"][-2]["reason"], "old_generation")
        self.assertEqual(out["actions_emitted"], 0)
        self.assertEqual(out["state"]["actions"], {})
        fresh = observation(7, target="can-2")
        fresh["generation"] = 2
        self.assertTrue(replay(events + [cancel, fresh])["state"]["active"])

    def test_action_id_is_unique_across_generations(self):
        fresh = observation(5)
        fresh["generation"] = 1
        proposed = action("proposal", 6, obs="o5", skill="grasp")
        proposed["generation"] = 1
        out = replay(initial()+[fresh, proposed])
        self.assertEqual(out["decisions"][-1]["reason"], "duplicate_action")

    def test_new_observation_blocks_old_proposal_at_dispatch(self):
        events = initial()[:2] + [observation(3), action("dispatch", 4)]
        self.assertEqual(replay(events)["decisions"][-1]["reason"], "stale_observation_or_target")

    def test_old_target_must_not_continue(self):
        e = observation(6, target="can-2")
        out = replay(initial()+[verdict(), e, follow(7)])
        self.assertFalse(out["state"]["active"])
        self.assertEqual(out["decisions"][-1]["reason"], "inactive")

    def test_duplicate_receipt_and_dispatch(self):
        r = action("receipt", 4, execution="completed", effect="unknown")
        events = initial()[:3] + [r, dict(r, event_id="duplicate-receipt", wall_ms=50, tick=5)]
        out = replay(events+[follow(6)])
        self.assertEqual(out["decisions"][-2]["reason"], "duplicate_or_conflicting_receipt")
        self.assertEqual(out["decisions"][-1]["reason"], "parent_not_verified")
        d = action("dispatch", 4)
        self.assertEqual(replay(initial()[:3]+[d])["decisions"][-1]["reason"], "duplicate_or_mismatched_dispatch")

    def test_duplicate_event_id(self):
        events = initial()+[copy.deepcopy(initial()[-1])]
        self.assertEqual(replay(events)["decisions"][-1]["reason"], "duplicate_event")

    def test_conflicting_receipt_revokes_verdict(self):
        events = initial()+[verdict(), action("receipt", 6, execution="aborted"), follow(7)]
        self.assertEqual(replay(events)["decisions"][-1]["reason"], "parent_not_verified")

    def test_expired_evidence_at_proposal_and_dispatch(self):
        events = initial()+[verdict(evidence=evidence(60)),follow()]
        self.assertEqual(replay(events)["decisions"][-1]["reason"], "expired_or_unknown_evidence")
        events = initial()+[verdict(evidence=evidence(70)),follow(),action("dispatch",7,aid="a2")]
        out = replay(events)
        self.assertTrue(out["decisions"][-2]["accepted"])
        self.assertEqual(out["decisions"][-1]["reason"], "expired_or_unknown_evidence")

    def test_inferred_only_unknown_and_future(self):
        for ev in [[], [dict(evidence()[0], source="inferred")],
                   [dict(evidence()[0], wall_ms=60)], [dict(evidence()[0], tick=8)],
                   [dict(evidence()[0], value=None)]]:
            with self.subTest(ev=ev):
                out = replay(initial()+[verdict(evidence=ev)])
                self.assertEqual(out["decisions"][-1]["reason"], "unverified_effect")

    def test_grade_removal_cannot_change_decision(self):
        events = initial()+[verdict(),follow()]
        grades = [dict(kind="grade",event_id="e6",episode="another",generation=99,
                       wall_ms=1000000,tick=1000000,score=True)]
        a = replay(events[:4]+grades+events[4:])
        b = replay(events)
        a.pop("grades")
        b.pop("grades")
        self.assertEqual(a,b)

    def test_unexpected_parent_and_skill(self):
        self.assertEqual(replay(initial()+[verdict(),follow(parent_action_id="wrong")])
                         ["decisions"][-1]["reason"], "parent_mismatch")
        self.assertEqual(replay(initial()+[verdict(),follow(skill="other")])
                         ["decisions"][-1]["reason"], "skill_not_allowed")

    def test_unknown_field_and_malformed_event_rejected(self):
        events = initial()+[dict(follow(), arbitrary_score=True), None, {"kind":[]}]
        self.assertEqual([d["reason"] for d in replay(events)["decisions"][-3:]],
                         ["unsupported_event_or_field", "invalid_event", "unsupported_event_or_field"])

    def test_expired_observation_budget_and_clock(self):
        for obs, reason in [(observation(valid_until_ms=20), "expired_observation"),
                            (observation(budget={"remaining_actions":0}), "budget_exhausted")]:
            self.assertEqual(replay([obs,initial()[1]])["decisions"][-1]["reason"],reason)
        self.assertEqual(replay(initial()+[dict(follow(),wall_ms=1)])["decisions"][-1]["reason"],"nonmonotonic_clock")

    def test_legacy_only_retains_known_fields(self):
        old = {"result":{"phase":"success","mm":1}, "events":[{"id":10,"t":0.5,"wall":8.2,"note":"动作完成"}],
               "hold":[[1,2,3,True]]}
        out = normalize_legacy(old,"trial")
        r = out["legacy_records"][0]
        self.assertEqual(r["legacy_event_id"],10)
        self.assertEqual(r["execution"],"unknown")
        self.assertIsNone(r["action_id"])
        self.assertFalse(r["actionable"])
        self.assertNotIn("result",r)
        self.assertEqual(out["grades"]["result"], old["result"])
        self.assertEqual(out["actions_emitted"],0)

    def test_cli_readonly_and_repeatable(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"log.json"
            path.write_text(json.dumps({"schema_version":1,"events":initial()+[verdict(),follow()]}))
            command = [sys.executable, str(Path(__file__).with_name("replay05.py")),str(path)]
            original = path.read_bytes()
            a = subprocess.check_output(command)
            b = subprocess.check_output(command)
            self.assertEqual(a,b)
            self.assertEqual(path.read_bytes(),original)
            self.assertEqual(json.loads(a)["actions_emitted"],0)


if __name__ == "__main__":
    unittest.main()
