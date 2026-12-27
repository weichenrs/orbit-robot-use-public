"""Offline checks for the published trajectory audit. No simulator or HDF5 required."""
import csv
import io
from pathlib import Path
import unittest

from public_audit import audit, read, sequence, summaries, validate_links

ROOT = Path(__file__).parent / "data"


class PredicatesTest(unittest.TestCase):
    def test_ever_is_not_simultaneous(self):
        stats, (_, loss, absent, _) = audit([0, 1, 2, 2], 3)
        self.assertTrue(stats["ever"])
        self.assertFalse(stats["simultaneous"])
        self.assertEqual((loss, absent), (2, 2))

    def test_reentry_before_a_new_goal(self):
        stats, _ = audit([1, 0, 1]+[3]*10, 3)
        self.assertEqual((stats["loss"], stats["reentry"], stats["prior_gap"]), (1, 1, 1))
        self.assertEqual((stats["absent"], stats["missing_end"], stats["hit10"]), (0, 0, 1))

    def test_report_new_goal_then_drop(self):
        stats, _ = audit([1, 3]+[2]*10, 3)
        self.assertEqual((stats["follow_gap"], stats["loss10"]), (1, 1))
        self.assertTrue(stats["simultaneous"])
        self.assertFalse(stats["final"] or stats["hit_short"])

    def test_right_censoring(self):
        for n in (1, 5, 9, 10):
            stats, _ = audit([1]+[3]*n, 3)
            self.assertEqual(stats["hit10"], n >= 10)
            self.assertEqual(stats["hit_short"], n < 10)
            self.assertEqual(stats["follow_short"], n < 10)
            self.assertFalse(stats["follow_gap"])
        self.assertEqual(audit([0]*20, 1)[0]["hit_short"], 0)

    def test_invalid_changes(self):
        for changes in ("1:1", "0:0|0:1", "0:0|2:0", "0:2", "0:0|3:1"):
            with self.assertRaises(ValueError):
                sequence(dict(source="can", n=3, changes=changes))


class ArchivesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = read(ROOT/"events.csv")

    def test_reproduce_reports(self):
        for name, fields, rows in summaries(self.groups):
            out = io.StringIO()
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(fields)
            writer.writerows(rows)
            self.assertEqual(out.getvalue(), (ROOT/name).read_text(encoding="utf8"))

    def test_holdout_and_motion_overlap(self):
        pairs = validate_links(self.groups)
        self.assertEqual(len(pairs), 100)
        for x, y in pairs.values():
            self.assertEqual(x["split"], y["split"])
            self.assertNotEqual(sequence(x)[-1], sequence(y)[-1])
        partial = self.groups["partial"]
        self.assertEqual(len({x["link"] for x in self.groups["mixed"]}), len(partial))
        for r in self.groups["complete"]:
            self.assertEqual(sequence(r), sequence(partial[int(r["link"])]))

    def test_cannot_replace_source(self):
        groups = dict(self.groups)
        groups["mixed"] = list(groups["mixed"])
        groups["mixed"][0] = dict(groups["mixed"][0], link=groups["mixed"][1]["link"])
        with self.assertRaises(ValueError):
            validate_links(groups)

    def test_observed_counterexample(self):
        bits = sequence(self.groups["partial"][601])
        self.assertEqual(bits[43:69], [2]*26)
        self.assertEqual(bits[175], 4)
        self.assertEqual(bits[-1], 12)
        self.assertEqual(audit(bits, 15)[1], (None, 69, 175, 164))

    def test_can_positive_followup_is_too_short(self):
        outcomes = [audit(sequence(r), 1)[0] for r in self.groups["can"]]
        self.assertEqual(sum(s["final"] for s in outcomes), 100)
        self.assertEqual(sum(s["hit_short"] for s in outcomes), 100)
        self.assertFalse(any(s["loss"] for s in outcomes))
