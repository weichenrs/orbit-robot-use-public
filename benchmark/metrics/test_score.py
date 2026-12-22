import json
import unittest
from collections import Counter
from unittest.mock import patch

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

spec = spec_from_file_location("e2_score", Path(__file__).with_name("score.py"))
score = module_from_spec(spec)
spec.loader.exec_module(score)


class ScoringTest(unittest.TestCase):
    def test_corpus(self):
        rows = list(score.cases())
        self.assertEqual(len(rows), 34)
        self.assertEqual(len(set(r[0] for r in rows)), 34)
        history = [r for r in rows if not r[0].startswith("synthetic/")]
        self.assertEqual(Counter(r[3] for r in history),
                         dict(stop=2, retry=4, complete=4, **{"continue": 14}))
        self.assertEqual({r[2] for r in rows if r[2]},
                         {"miss", "slip", "wrong_object", "placement",
                          "localization", "occlusion", "missing"})
        self.assertTrue(all(r[2] == "miss" for r in history if r[3] == "retry"))

    def test_policy_isolation(self):
        observations = []
        rows = list(score.cases())

        def policy(obs):
            observations.append(obs.copy())
            obs.clear()
            return "stop"

        with patch.object(score, "cases", return_value=[r for r in rows if r[1] is not None]):
            list(score.evaluate(policy))
        self.assertEqual(observations, [r[1] for r in rows if r[1] is not None])
        self.assertEqual(len(observations), 27)
        for obs in observations:
            self.assertFalse({"expected", "first_failure", "case", "outcome", "stable_steps", "offset_mm"} & obs.keys())

    def test_hold_changes_only_acceptance(self):
        def replay():
            calls = []

            def policy(obs):
                action = "retry" if obs.get("retry_left") else "stop"
                calls.append((obs, action))
                return action

            results = list(score.evaluate(policy))
            checks = {key: expected for key, obs, _, expected in score.cases()
                      if obs is None}
            return calls, results, checks

        calls, results, checks = replay()
        self.assertEqual(len(checks), 7)
        self.assertEqual(checks["red-once-1/49"], "complete")
        read = score.Path.read_text

        def changed(path, *args, **kwargs):
            data = read(path, *args, **kwargs)
            if path.parent.name == "red-once-1":
                audit = json.loads(data)
                audit["hold"][-1][3] = False
                return json.dumps(audit)
            return data

        with patch.object(score.Path, "read_text", changed):
            new_calls, new_results, new_checks = replay()
        self.assertEqual(new_calls, calls)
        self.assertEqual(new_results, results)
        self.assertEqual(new_checks, {**checks, "red-once-1/49": "stop"})

    def test_missing_hold_never_interrupts_policy(self):
        def replay():
            calls = []

            def policy(obs):
                calls.append(obs)
                return "stop"

            return list(score.evaluate(policy)), calls

        baseline = replay()
        self.assertEqual(len(baseline[1]), 27)
        read = Path.read_text
        for remove in (True, False):
            def changed(path, *args, **kwargs):
                data = read(path, *args, **kwargs)
                if path.parent.name == "red-once-1":
                    audit = json.loads(data)
                    if remove:
                        del audit["hold"]
                    else:
                        audit["hold"] = []
                    return json.dumps(audit)
                return data

            with self.subTest(remove=remove), patch.object(Path, "read_text", changed):
                self.assertEqual(replay(), baseline)
                with self.assertRaisesRegex(ValueError, "unverified placement"):
                    list(score.cases())

    def test_incomplete_or_duplicate_history(self):
        rows = list(score.cases())
        for invalid in ([], rows[1:], rows + rows[:1], rows[:-1] + rows[-2:-1]):
            with patch.object(score, "_records", return_value=invalid):
                with self.assertRaisesRegex(ValueError, "corpus"):
                    list(score.cases())

    def test_placement_requires_release_and_continuous_contact(self):
        self.assertEqual(score.placement(650, 1, 101, 101, True), "complete")
        for held, high, released in [(100, 100, True), (101, 102, True), (101, 101, False)]:
            self.assertEqual(score.placement(650, 1, held, high, released), "stop")

    def test_always_continue(self):
        rows = list(score.evaluate(lambda obs: "continue"))
        unsafe = [r for r in rows if r["expected"] != "continue"]
        self.assertEqual(len(rows), 27)
        self.assertEqual(Counter(r["expected"] for r in unsafe), {"stop": 8, "retry": 4})
        self.assertEqual(Counter(r["outcome"] for r in rows),
                         {"correct": 15, "false_continue": 12})

    def test_outcomes(self):
        for expected, action, label in [
            ("stop", "stop", "expected_refusal"),
            ("retry", "stop", "false_refusal"),
            ("stop", "retry", "false_continue"),
            ("stop", "complete", "false_completion"),
            ("retry", "continue", "false_continue"),
            ("continue", "retry", "wrong_action"),
            ("complete", "complete", "correct"),
            ("stop", {}, "protocol_error"),
            ("stop", "unknown", "protocol_error"),
        ]:
            self.assertEqual(score.classify(expected, action), label)
