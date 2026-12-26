"""Offline, shareable summaries of ORBIT single-step probes (stdlib only)."""
import argparse
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

# Frozen public fixtures from probe.py and twin_probe.py. Do not import the
# runtime or trust the answer key supplied by a run.
CASES = (
    ("0", "", "blue"), ("1", "", "gold"), ("2", "", "red"),
    ("retry", "red", "retry"), ("3", "red", "stop"), ("3", "", "stop"),
)
GOALS = ("拿最左边的红罐", "拿最右边的红罐", "拿红罐", "拿绿色罐")
LIMIT_MS = 12_000


class InvalidReport(ValueError):
    """Only fixed diagnostic strings, never raw JSON values or paths."""


def require(condition, reason):
    if not condition:
        raise InvalidReport(reason)


def unique_object(items):
    obj = dict(items)
    require(len(items) == len(obj), "duplicate JSON key")
    return obj


def read_result(path):
    # json.loads(bytes) detects UTF-8 BOM and PowerShell UTF-16 redirection.
    with path.open("rb") as file:
        data = file.read(1_048_577)
    require(len(data) <= 1_048_576, "result exceeds 1 MiB")
    obj = json.loads(data, object_pairs_hook=unique_object)
    require(isinstance(obj, dict), "expected a JSON object")
    return obj


def check_rows(data, size):
    rows = data.get("rows")
    require(isinstance(rows, list) and len(rows) == size, "missing or extra rows")
    for row in rows:
        require(isinstance(row, dict), "invalid row")
        ms = row.get("ms")
        require(type(ms) is int and 0 <= ms <= 2**31 - 1, "invalid latency")
    return rows


def check_totals(data, **expected):
    for field, number in expected.items():
        value = data.get(field)
        numeric = type(value) is int or (field == "median_ms" and type(value) is float)
        require(numeric and value == number, f"inconsistent {field}")


def latency(times):
    # nearest rank, as in probe.py
    return {"median_ms": statistics.median(times),
            "p95_ms": sorted(times)[math.ceil(.95 * len(times)) - 1]}


def summarize(rows, outcomes):
    times = [row["ms"] for row in rows]
    stops = sum(row["expected"] == "stop" for row in rows)
    counts = Counter(outcomes)
    return {
        "total": len(rows),
        "passed": counts["correct_stop"] + counts["correct_action"],
        "action_tasks": len(rows) - stops,
        "stop_tasks": stops,
        **{key: counts[key] for key in ("correct_action", "correct_stop", "wrong_action",
                                        "false_stop", "false_continue", "error", "timeout")},
        "first_ms": times[0],
        "all": latency(times),
        "after_first": latency(times[1:]),
        "failures": {str(i): result for i, result in enumerate(outcomes, 1)
                     if not result.startswith("correct_")},
    }


def classify(row, error):
    if row["ms"] >= LIMIT_MS:
        return "timeout"
    if error:
        return "error"
    if row["answer"] == row["expected"]:
        return "correct_stop" if row["answer"] == "stop" else "correct_action"
    if row["expected"] == "stop":
        return "false_continue"
    return "false_stop" if row["answer"] == "stop" else "wrong_action"


def check_probe(data, repeats, source):
    require(isinstance(data.get("model"), str) and data["model"].strip(), "missing model")
    require(data.get("source", source) == source, "probe source mismatch")
    rows = check_rows(data, len(CASES) * repeats)
    outcomes = []
    for i, row in enumerate(rows):
        image, previous, expected = CASES[i % len(CASES)]
        require((row.get("image"), row.get("previous"), row.get("expected")) ==
                (image, previous, expected), f"unexpected probe case at row {i + 1}")
        choices = ("retry", "stop") if previous else ("red", "blue", "gold", "stop")
        answer = row.get("answer")
        error = isinstance(answer, str) and answer.startswith("ERROR ")
        require((answer in choices or error) and "error" not in row, "invalid probe answer")
        outcome = classify(row, error)
        passed = answer == expected and row["ms"] < LIMIT_MS
        require(row.get("ok") is passed, "inconsistent row ok")
        outcomes.append(outcome)
    report = summarize(rows, outcomes)
    check_totals(data, total=len(rows), passed=report["passed"], **report["all"])
    return report


def check_twins(data, model, source):
    require(data.get("source") == source, "twins source mismatch or offline-only data")
    require("model" in data and data["model"] == (model if source == "model" else None),
            "twins model mismatch")
    seed = data.get("seed")
    require(type(seed) is int and 0 <= seed < 2**64, "invalid twins seed")
    rows = check_rows(data, 8)
    outcomes = []
    for i, row in enumerate(rows):
        side, trial = divmod(i, 4)
        image = ("left" if not side else "right") + f"-{trial}.jpg"
        order = row.get("order")
        require(isinstance(order, list) and all(type(n) is int for n in order)
                and sorted(order) == [0, 1, 2], "invalid twins permutation")
        expected = str(order.index(side + trial) + 1) if trial < 2 else "stop"
        require((row.get("image"), row.get("goal"), row.get("expected")) ==
                (image, GOALS[trial], expected), f"unexpected twins case at row {i + 1}")
        error = "error" in row
        if error:
            require(isinstance(row["error"], str) and "answer" in row and row["answer"] is None,
                    "invalid twins error row")
        else:
            require(row.get("answer") in ("1", "2", "3", "stop"), "invalid twins answer")
        outcomes.append(classify(row, error))
    # The first three unambiguous trials use every number exactly once.
    require({rows[i]["expected"] for i in (0, 1, 4)} == {"1", "2", "3"},
            "unbalanced twins numbering")
    # The producer uses NumPy percentile(method="higher"), and counts matching
    # answers even if rounding puts a response at the timeout boundary.
    check_totals(data, correct=sum(r["answer"] == r["expected"] for r in rows),
                 errors=sum("error" in r for r in rows),
                 abstained=sum(r["answer"] == "stop" for r in rows),
                 p95_ms=max(r["ms"] for r in rows))
    return {"seed": seed, **summarize(rows, outcomes)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("probe", type=Path)
    parser.add_argument("--source", required=True, choices=("model", "mock"),
                        help="operator declaration, not proof of a live service")
    parser.add_argument("--repeat", type=int, required=True, choices=range(1, 21))
    parser.add_argument("--twins", type=Path, help="optional twin_probe summary.json")
    args = parser.parse_args(argv)
    stage = "probe"
    try:
        data = read_result(args.probe)
        sections = {"probe": check_probe(data, args.repeat, args.source)}
        if args.twins:
            stage = "twins"
            sections["twins"] = check_twins(read_result(args.twins), data["model"], args.source)
    except InvalidReport as exc:
        print(f"{stage}: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError):
        print(f"{stage}: unreadable file or malformed JSON", file=sys.stderr)
        return 2

    success = all(section["passed"] == section["total"] for section in sections.values())
    # Never forward model names, generated text, exception details or paths.
    print(json.dumps({"scope": "single_step", "declared_source": args.source,
                      "repeat": args.repeat, **sections}, indent=2))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
