"""Offline L1/L2 single-round check. Keep separate from L3 voice checks."""

import itertools
import json
import sys
from pathlib import Path

from audit_l3 import numeric, one, require


def audit_basic(d):
    level = d["level"]
    require(type(level) is int and level in (1, 2), "expected L1 or L2")
    n, limit = level + 2, {1: 110, 2: 130}[level]
    require(
        d["version"] == "0.5"
        and d["edition"] == "mujoco-wasm"
        and d["id"] == "robot"
        and d["role"] == "agent"
        and d["lang"] == "en"
        and d["mode"] == "single"
        and d["seed"] == "live-01"
        and d["key"] == f'["robot","en",{level},"single","live-01",0]-mujoco-wasm'
        and d["voided"] is False,
        "unexpected round or voided export",
    )
    rows = d["events"]

    def records(kind):
        return [r["data"] for r in rows if r["type"] == kind]

    payload = one(records("robot-report"), "report")
    init = one(records("robot-init"), "init")
    events = records("robot-ev")
    require(
        events
        and events == payload["events"]
        and events[0]["type"] == "plan"
        and events[-1]["type"] == "end"
        and all(numeric(e["t"]) for e in events)
        and all(a["t"] <= b["t"] for a, b in itertools.pairwise(events)),
        "inconsistent event streams",
    )
    plan, end, report = events[0], events[-1], payload["report"]
    rules = report["rules"]
    require(
        set(rules) == set(("red", "blue", "green")[: level + 1])
        and len(set(rules.values())) == len(rules)
        and set(rules.values()) <= set("ABC"),
        "bad color rule",
    )
    for data in (init, plan, report):
        require(
            data["level"] == level
            and data["limit"] == limit
            and data["rules"] == rules
            and data["seed"] == init["seed"]
            and len(data["items"]) == n,
            "plan or report mismatch",
        )
    require(
        init["items"] == plan["items"]
        and init["n"] == report["n"] == n
        and plan["reroute"] == []
        and report["checks"] == []
        and report["cue"] is None,
        "unexpected plan",
    )
    correct = 0
    outcomes = []
    for i, item in enumerate(report["items"]):
        src = plan["items"][i]
        expected = rules[src["color"]]
        require(
            item["item"] == i
            and item["color"] == src["color"]
            and item["shape"] == src["shape"]
            and item["expected"] == expected,
            "item or target mismatch",
        )
        require(
            item["result"]
            in ("correct", "wrong", "missed", "dropped", "pending", "unspawned")
            and (
                item["result"] not in ("correct", "wrong")
                or (
                    item["where"] in ("A", "B", "C")
                    and (item["where"] == expected) == (item["result"] == "correct")
                )
            ),
            "inconsistent item result",
        )
        if item["result"] == "correct":
            actions = [
                e
                for e in events
                if e.get("item") == i
                and e["type"] in ("grasp", "lift", "release", "settle")
            ]
            require(
                [e["type"] for e in actions[-4:]]
                == ["grasp", "lift", "release", "settle"]
                and actions[-1]["where"] == item["where"] == expected,
                "unverified placement",
            )
            correct += 1
        outcomes.append(
            {k: item[k] for k in ("item", "color", "expected", "where", "result")}
        )
    seconds = report["seconds"]
    require(
        numeric(seconds)
        and 0 <= seconds <= limit
        and abs(seconds - min(end["t"], limit)) < 0.006,
        "invalid elapsed time",
    )
    raw = correct / n * (850 + 150 * min(1, 2 * (limit - seconds) / limit))
    score = d["score"]
    passed = correct / n >= 0.7 and score >= 700
    require(
        type(score) is int
        and score == report["score"] == end["score"]
        and 0 <= score <= 1000
        and abs(score - raw) <= 0.52
        and correct == report["correct"]
        and d["pass"] is report["pass_"] is end["passed"] is passed,
        "inconsistent outcome",
    )
    return {
        "level": level,
        "score": score,
        "pass": passed,
        "correct": correct,
        "n": n,
        "seconds": seconds,
        "outcomes": outcomes,
    }


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "usage: python audit_basic.py EXPORT.json")
        summary = audit_basic(
            json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OverflowError,
    ) as e:
        print(f"Cannot verify export: {e}", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(summary, indent=2, allow_nan=False))
    sys.exit(0 if summary["pass"] else 1)
