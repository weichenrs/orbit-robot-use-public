"""Offline protocol checks. The actual six-case producer only sees mock replies."""
import contextlib
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

import planner
from tools import probe_report


ROOT = Path(__file__).resolve().parent
PRIVATE = "private-invalid-marker"


def probe(answers=None, times=None, repeat=1):
    """Run the original CLI with deterministic timings and no HTTP requests."""
    answers = answers or ["blue", "gold", "red", "retry", "stop", "stop"]
    times = times or [900, 20, 30, 40, 50, 60]
    ticks = [s for ms in times * repeat for s in (0, ms / 1000)]
    stdout = io.StringIO()
    with patch.object(planner, "choose", side_effect=answers * repeat), \
            patch.object(planner, "MODEL", PRIVATE), \
            patch.object(sys, "argv", ["probe.py", "--qwen", "--repeat", str(repeat)]), \
            patch("time.perf_counter", side_effect=ticks), contextlib.redirect_stdout(stdout):
        try:
            runpy.run_path(str(ROOT / "probe.py"), run_name="__main__")
        except SystemExit as exc:
            result = json.loads(stdout.getvalue())
            assert exc.code == int(result["passed"] != result["total"])
            return result
    raise AssertionError("probe did not exit")


def twins():
    rows = []
    for side, answers in (("left", "23"), ("right", "12")):
        goals = ("拿最左边的红罐", "拿最右边的红罐", "拿红罐", "拿绿色罐")
        for i, (goal, answer) in enumerate(zip(goals, [*answers, "stop", "stop"])):
            rows.append(dict(image=f"{side}-{i}.jpg", goal=goal,
                             order=[2, 0, 1] if side == "left" else [1, 2, 0],
                             expected=answer, answer=answer, ms=len(rows) + 1))
    return dict(source="mock", model=None, seed=42, rows=rows,
                correct=8, errors=0, abstained=4, p95_ms=8)


class ReportTest(unittest.TestCase):
    def run_cli(self, data, twin=None, *, code=0, encoding="utf-8", repeat=1, source="mock"):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, PRIVATE + ".json")
            path.write_text(data if isinstance(data, str) else json.dumps(data), encoding=encoding)
            args = [str(path), "--repeat", str(repeat), "--source", source]
            if twin is not None:
                pair = Path(folder, "summary.json")
                pair.write_text(json.dumps(twin, ensure_ascii=False), encoding="utf-8")
                args.extend(["--twins", str(pair)])
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                status = probe_report.main(args)
            self.assertNotIn(PRIVATE, out.getvalue() + err.getvalue())
            self.assertEqual(status, code, err.getvalue())
            if code == 2:
                self.assertEqual(out.getvalue(), "")
                self.assertTrue(err.getvalue())
                return
            self.assertEqual(err.getvalue(), "")
            report = json.loads(out.getvalue())
            self.assertEqual(report["declared_source"], source)
            return report

    def test_real_producer_repeated_and_windows_redirection(self):
        for codec in ("utf-8-sig", "utf-16"):
            result = self.run_cli(probe(repeat=5), repeat=5, encoding=codec)
            self.assertNotIn("twins", result)
            self.assertEqual(result["probe"]["passed"], 30)
            self.assertEqual(result["probe"]["stop_tasks"], 10)
            self.assertEqual(result["probe"]["all"]["p95_ms"], 900)

    def test_first_request_is_separate(self):
        report = self.run_cli(probe())["probe"]
        self.assertEqual(report["first_ms"], 900)
        self.assertEqual(report["after_first"], {"median_ms": 40, "p95_ms": 60})

    def test_always_stop_is_not_success(self):
        report = self.run_cli(probe(["stop"] * 6), code=1)["probe"]
        self.assertEqual((report["passed"], report["correct_stop"], report["false_stop"]),
                         (2, 2, 4))

    def test_wrong_error_and_false_continue(self):
        data = probe(["gold", RuntimeError(PRIVATE), "red", "retry", "retry", "blue"])
        report = self.run_cli(data, code=1)["probe"]
        self.assertEqual(report["failures"], {"1": "wrong_action", "2": "error",
                                             "5": "false_continue", "6": "false_continue"})

    def test_timeout_boundary(self):
        report = self.run_cli(probe(times=[11999, 12000, 12001, 1, 2, 3]), code=1)["probe"]
        self.assertEqual(report["timeout"], 2)
        self.assertEqual(report["correct_action"], 2)

    def test_bad_probe_rows_and_summary(self):
        for column, value in (("expected", "gold"), ("previous", "blue"), ("image", "1"),
                              ("ms", True), ("ms", -1), ("ok", 1), ("answer", "blue.")):
            with self.subTest(column=column):
                data = probe()
                data["rows"][0][column] = value
                self.run_cli(data, code=2)
        for field in ("total", "passed", "median_ms", "p95_ms"):
            data = probe()
            data[field] += 1
            self.run_cli(data, code=2)

    def test_partial_or_lost_repeats(self):
        self.run_cli(probe(), repeat=5, code=2)
        data = probe()
        data["rows"].pop()
        self.run_cli(data, code=2)

    def test_twins_source_and_seed(self):
        report = self.run_cli(probe(), twins())["twins"]
        self.assertEqual((report["seed"], report["correct_action"], report["correct_stop"]),
                         (42, 4, 4))
        pair = dict(twins(), source="model", model=PRIVATE)
        self.run_cli(probe(), pair, source="model")
        self.run_cli(probe(), dict(pair, model="other"), source="model", code=2)
        self.run_cli(probe(), pair, code=2)
        self.run_cli(probe(), dict(twins(), source="offline"), code=2)
        self.run_cli(dict(probe(), source="mock"), source="model", code=2)

    def test_twins_wrong_permutation_and_totals(self):
        for key, value in (("order", [0, 0, 1]), ("order", [0, 1, 2]), ("expected", "1"),
                           ("image", "left-1.jpg"), ("goal", PRIVATE), ("answer", None)):
            pair = twins()
            pair["rows"][0][key] = value
            self.run_cli(probe(), pair, code=2)
        for field in ("errors", "correct", "abstained", "p95_ms"):
            pair = twins()
            pair[field] += 1
            self.run_cli(probe(), pair, code=2)

    def test_twins_counterbalance_is_checked_even_if_totals_match(self):
        pair = twins()
        pair["rows"][4].update(order=[2, 0, 1], expected="3", answer="3")
        self.run_cli(probe(), pair, code=2)

    def test_twins_error_does_not_echo_details(self):
        pair = dict(twins(), correct=7, errors=1)
        pair["rows"][0].update(answer=None, error=PRIVATE)
        report = self.run_cli(probe(), pair, code=1)["twins"]
        self.assertEqual((report["error"], report["passed"]), (1, 7))

    def test_twins_correct_but_expired(self):
        pair = dict(twins(), p95_ms=12000)
        pair["rows"][0]["ms"] = 12000
        report = self.run_cli(probe(), pair, code=1)["twins"]
        self.assertEqual((report["timeout"], report["passed"]), (1, 7))

    def test_invalid_json_no_leaks(self):
        for raw in (PRIVATE, "[]", '{"rows":[],"rows":[]}', "[" * 2000, "x" * 1048577):
            self.run_cli(raw, code=2)


if __name__ == "__main__":
    unittest.main()
