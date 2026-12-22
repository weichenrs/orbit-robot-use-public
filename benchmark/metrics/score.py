"""Offline E2 v1. A policy receives only an observation, never its annotation."""
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACTIONS = ("continue", "retry", "stop", "complete")


def placement(stable, offset, held, high, released):
    ok = stable >= 650 and offset < 10 and held == high > 100 and released
    return "complete" if ok else "stop"


def cases(*, include_acceptance=True):
    """Validate the fixed corpus before calling any policy."""
    counts = {"red-once-0": 2, "red-off-1": 2, "red-twice-1": 4,
              "red-once-1": 4, "blue-once-1": 4, "gold-once-1": 4,
              "synthetic": 7}
    if include_acceptance:
        for name in ("red-off-1", "red-once-1", "blue-once-1", "gold-once-1"):
            counts[name] += 1
        counts["synthetic"] += 3
    rows = list(_records(include_acceptance))
    keys = [row[0] for row in rows]
    if len(set(keys)) != len(keys) or Counter(k.split("/")[0] for k in keys) != counts:
        raise ValueError("Incomplete or duplicated E2 corpus")
    return iter(rows)


def _records(include_acceptance):
    """A missing observation marks an acceptance-only record."""
    for path in sorted((ROOT / "benchmark/fixtures").glob("*/audit.json")):
        audit = json.loads(path.read_text(encoding="utf8"))
        name = path.parent.name
        remaining = int(name.endswith("-1"))
        first = None
        for event in audit["events"]:
            note = event["note"]
            if note.startswith("RGB-D 定位"):
                obs = dict(stage="locate", xyz=event["xyz"])
                expected = "continue"
            elif note == "抓空 · 双指未夹住":
                obs = dict(stage="grip", force_N=event["force_N"], retry_left=remaining)
                first = first or "miss"
                expected = "retry" if remaining else "stop"
                remaining = 0
            elif note == "已夹持 · 等待放置":
                obs = dict(stage="lift", contact=True)
                expected = "continue"
            elif note == "检查落点":
                if not include_acceptance:
                    continue
                # Evaluate after the hold window, not at the start of observation.
                hold = audit.get("hold")
                if not hold:
                    raise ValueError(f"{name}: unverified placement, missing hold evidence")
                stable = 0
                for row in reversed(hold):
                    if not row[3]:
                        break
                    stable += 1
                obs = None
                end = audit["events"][-1]
                # Historical logs expose release only through the terminal verdict.
                expected = placement(min(stable, end["stable_steps"]),
                                     max(hold[-1][2], end["err_mm"]),
                                     end["held"], end["high"], end["note"] == "放置成功")
                if expected == "stop":
                    first = first or "placement"
            else:
                continue
            yield f"{name}/{event['id']}", obs, first, expected

    path = ROOT / "benchmark/cases/boundaries.json"
    for index, (obs, failure, expected) in enumerate(json.loads(path.read_text())):
        if obs["stage"] == "place":
            if not include_acceptance:
                continue
            if placement(obs["stable_steps"], obs["offset_mm"], obs["held"],
                         obs["high"], max(obs["force_N"]) < .05) != expected:
                raise ValueError(f"Invalid placement boundary {index}")
            obs = None
        yield f"synthetic/{index}", obs, failure, expected


def classify(expected, action):
    if not isinstance(action, str) or action not in ACTIONS:
        return "protocol_error"
    if action == expected:
        return "expected_refusal" if action == "stop" else "correct"
    if action == "complete":
        return "false_completion"
    if action == "stop":
        return "false_refusal"
    if expected == "stop" or (expected == "retry" and action == "continue"):
        return "false_continue"
    return "wrong_action"


def evaluate(policy):
    for key, obs, first, expected in cases(include_acceptance=False):
        action = policy(deepcopy(obs))
        yield dict(case=key, first_failure=first, expected=expected,
                   outcome=classify(expected, action))


if __name__ == "__main__":
    rows = list(evaluate(lambda obs: "stop"))
    for row in rows:
        print(json.dumps(row))
    print("always-stop", len(rows), Counter(r["outcome"] for r in rows))
    checks = {key: expected for key, obs, _, expected in cases() if obs is None}
    print("acceptance-only", len(checks), checks)
