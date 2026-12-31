"""Offline audit of one official English E4 L5 Agent export.

valid checks the round, event streams, landings and scoring. closed_loop also
requires both temporary routes, both returns to the color rules, the flash
priority and timed playback requests. Playback logs do not prove comprehension.
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

from audit_l3 import numeric, one, require


def audit(data: dict) -> dict:
    out = {
        "valid": False,
        "pass": False,
        "closed_loop": False,
        "score": None,
        "correct": None,
        "checks": {},
        "errors": [],
    }
    try:
        _verify(data, out)
    except ValueError as exc:
        out["errors"].append(str(exc))
    except (KeyError, TypeError, IndexError, AttributeError, OverflowError):
        out["errors"].append("missing or malformed export field")
    return out


def _verify(d, out):
    expected = {
        "version": "0.5",
        "edition": "mujoco-wasm",
        "id": "robot",
        "level": 5,
        "lang": "en",
        "seed": "live-01",
        "mode": "single",
        "role": "agent",
        "key": '["robot","en",5,"single","live-01",0]-mujoco-wasm',
    }
    require(
        isinstance(d, dict)
        and all(d.get(k) == v for k, v in expected.items())
        and d.get("voided") is False,
        "invalid round or voided export",
    )
    rows = d["events"]
    outer, groups = defaultdict(list), defaultdict(list)
    ev = {}
    prev = 0
    for i, row in enumerate(rows):
        kind = row["type"]
        require(
            type(row["ms"]) is int and prev <= row["ms"] <= d["ms"], "browser clock"
        )
        prev = row["ms"]
        require(
            kind not in ("hidden", "robot-error", "audio-missing")
            and not (kind == "mute" and row["data"]["value"]),
            "invalidating event",
        )
        outer[kind].append(i)
        if kind == "robot-ev":
            ev[i] = row["data"]
            groups[ev[i]["type"]].append(i)
    start = one(outer["robot-init"], "init")
    finish = one(outer["robot-report"], "report")
    init, payload = rows[start]["data"], rows[finish]["data"]
    sims = outer["robot-ev"]
    require(
        sims
        and start < sims[0] < sims[-1] < finish
        and list(ev.values()) == payload["events"]
        and groups["plan"] == sims[:1]
        and groups["end"] == sims[-1:],
        "event stream mismatch",
    )
    plan, report, end = ev[sims[0]], payload["report"], ev[sims[-1]]
    rules, parts = plan["rules"], plan["items"]
    require(
        set(rules) == {"red", "blue", "green", "yellow"}
        and rules["yellow"] in ("A", "B", "C")
        and {rules[k] for k in ("red", "blue", "green")} == set("ABC"),
        "invalid four-color mapping",
    )
    require(
        all(
            r["level"] == 5
            and r["limit"] == 200
            and len(r["items"]) == 7
            and r["seed"] == plan["seed"]
            and r["rules"] == rules
            for r in (init, plan, report)
        )
        and init["n"] == report["n"] == 7
        and parts == init["items"]
        and {p["color"] for p in parts} == set(rules)
        and parts[3] == parts[4]
        and plan["reroute"] == [2, 5]
        and plan["flash"] == 3,
        "unexpected L5 plan",
    )
    require(
        [ev[i]["items"] for i in groups["spawn"]] == [[0], [1], [2], [3, 4], [5], [6]],
        "spawn order",
    )
    lifts = groups["lift"]
    ids = [ev[i]["item"] for i in lifts]
    require(
        ids == report["lifts"]
        and len(set(ids)) == len(ids)
        and all(ev[i]["order"] == k for k, i in enumerate(lifts, 1)),
        "lift order",
    )
    held = None
    spawned = set()
    last = {}
    prev = 0
    for i, e in ev.items():
        t, kind, j = e["t"], e["type"], e.get("item")
        require(numeric(t) and prev <= t <= 200.011, "simulation clock")
        prev = t
        if kind == "spawn":
            for key in ("color", "shape"):
                require(
                    e[key + "s"] == [parts[n][key] for n in e["items"]],
                    "spawn identity",
                )
            spawned.update(e["items"])
        if "item" in e:
            require(type(j) is int and j in spawned, "invalid item")
        if kind in ("grasp", "lift", "release", "settle"):
            require(
                j is not None
                and (
                    (kind == "grasp" and held is None)
                    or (kind == "settle" and j != held)
                    or (kind in ("lift", "release") and held == j)
                ),
                "inconsistent contact sequence",
            )
            last[j] = i
            if kind == "grasp":
                held = j
            elif kind == "release":
                held = None

    # Bind each change to lift order, independent of the item's spawn order.
    original = [rules[p["color"]] for p in parts]
    targets = original.copy()
    positions = [n - 1 for n in (2, 5) if len(lifts) >= n]
    require(len(groups["reroute"]) == len(positions), "missing or extra reroute")
    for p, i in zip(positions, groups["reroute"]):
        j, change = ids[p], ev[i]
        require(
            change["item"] == j
            and lifts[p] < i
            and change["t"] == ev[lifts[p]]["t"]
            and change["bin"] in ("A", "B", "C")
            and change["bin"] != original[j],
            "bad temporary bin",
        )
        targets[j] = change["bin"]
    results = []
    for j, it in enumerate(report["items"]):
        where, res = it["where"], it["result"]
        require(
            it["item"] == j
            and it["expected"] == targets[j]
            and all(it[k] == parts[j][k] for k in ("color", "shape")),
            "item or target mismatch",
        )
        if res in ("correct", "wrong") or end["reason"] == "done":
            final = ev[last[j]]
            require(
                final["type"] == "settle" and final["where"] == where,
                "missing final settle",
            )
        if res in ("correct", "wrong"):
            require(
                where in ("A", "B", "C")
                and (where == targets[j]) == (res == "correct"),
                "bin mismatch",
            )
        else:
            require(
                (res in ("missed", "dropped") and res == where)
                or (res == "pending" and end["reason"] == "time"),
                "invalid result",
            )
        results.append(res)
    counts = Counter(results)
    require(
        all(
            counts[k] == report[k]
            for k in ("correct", "wrong", "missed", "dropped", "pending")
        ),
        "item counts",
    )
    checks = report["checks"]
    names = ["reroute", "hold", "resume"] * 2 + ["flash"]
    require(
        [c["kind"] for c in checks] == names
        and all(type(c["ok"]) is bool for c in checks),
        "unexpected cue checks",
    )
    flags = {
        name + (f"_{i // 3 + 1}" if i < 6 else ""): checks[i]["ok"]
        for i, name in enumerate(names)
    }
    correct, score, sec = counts["correct"], d["score"], report["seconds"]
    require(
        numeric(sec)
        and 0 <= sec <= 200
        and abs(sec - min(end["t"], 200)) < 0.006
        and end["reason"] == report["reason"] in ("done", "time"),
        "round end",
    )
    cue = sum(flags.values()) / 7
    acc = correct / 7
    timing = acc * min(1, (200 - sec) / 100)
    # round() matches Arena's ties to even. Once the timing bonus decays,
    # the exported hundredths of a second can hide up to 0.005 score points.
    raw = 650 * acc + 250 * cue + 100 * timing
    passed = (
        score >= 700
        and acc >= 0.7
        and cue >= 0.6
        and flags["reroute_1"]
        and flags["reroute_2"]
    )
    require(
        type(score) is int
        and score == report["score"] == end["score"]
        and abs(report["cue"] - cue) < 0.00051
        and abs(report["timing"] - timing) < 0.00056
        and abs(score - raw) <= 0.506
        and (sec > 100 or score == round(raw))
        and d["pass"] is report["pass_"] is end["passed"] is passed,
        "official score mismatch",
    )
    out.update(
        valid=True,
        score=score,
        correct=correct,
        checks=flags,
        seconds=sec,
        lifts=ids,
        outcomes=[
            {k: item[k] for k in ("item", "color", "expected", "where", "result")}
            for item in report["items"]
        ],
        reroutes=[
            {
                "item": ids[p],
                "original": original[ids[p]],
                "temporary": targets[ids[p]],
                "next": ids[p + 1] if p + 1 < len(ids) else None,
            }
            for p in positions
        ],
    )
    out["pass"] = passed
    errors = out["errors"]
    errors.extend(f"{k} failed" for k, v in flags.items() if not v)
    errors.extend(f"missing lift {k}" for k in (2, 3, 5, 6) if len(ids) < k)
    # Match repeated clips by occurrence, not by a dictionary keyed only by name.
    voices, plays = groups["voice"], outer["voice"]
    require(len(voices) == len(plays), "playback count")
    playback = dict(zip(voices, plays))
    for i, k in playback.items():
        audio = rows[k]["data"]
        require(
            i < k < finish
            and audio["state"] == "running"
            and audio["clip"] == ev[i]["clip"]
            and type(audio["durationMs"]) is int
            and audio["durationMs"] > 0,
            "invalid playback",
        )
    on, off = groups["flash"]
    priority = ev[on]["item"]
    announcement = one(
        [i for i in voices if ev[i]["clip"] == "robot_flash"], "flash voice"
    )
    pair = [i for i in lifts if ev[i]["item"] in (3, 4)]
    first = ev[pair[0]]["item"] if pair else None
    out.update(flash_item=priority, first_pair_lift=first)
    require(
        groups["spawn"][3] < announcement < playback[announcement] < on < off
        and ev[on]["on"] is True
        and ev[off]["on"] is False
        and abs(ev[off]["t"] - ev[on]["t"] - 1.5) <= 0.011
        and priority in (3, 4)
        and priority
        == ev[off]["item"]
        == ev[announcement]["item"]
        == checks[-1]["item"]
        and first == checks[-1]["first"],
        "flash evidence mismatch",
    )
    if (
        not pair
        or first != priority
        or pair[0] <= on
        or rows[pair[0]]["ms"] <= rows[on]["ms"]
    ):
        errors.append("flash priority not observed")
    resumes = [i for i in voices if ev[i]["clip"] == "robot_resume"]
    if len(positions) == 2:
        require(len(voices) == 7 and len(resumes) == 2, "incomplete voice sequence")
    for n, p in enumerate((1, 4)):
        route, hold, resume = checks[3 * n : 3 * n + 3]
        if len(ids) <= p:
            require(
                route["item"] is hold["item"] is resume["item"] is route["bin"] is None
                and not any(c["ok"] for c in (route, hold, resume)),
                "check without lift",
            )
            continue
        j = ids[p]
        require(
            route["item"] == hold["item"] == j and route["bin"] == targets[j],
            "route identity",
        )
        release = next(
            (i for i in groups["release"] if i > lifts[p] and ev[i]["item"] == j), None
        )
        require(release is not None, "missing release")
        if len(ids) <= p + 1:
            require(
                resume["item"] is None and not resume["ok"], "resume without next lift"
            )
            continue
        nxt, target = lifts[p + 1], ids[p + 1]
        require(
            nxt > release
            and resume["item"] == target
            and targets[target] == original[target],
            "wrong restoration item",
        )
        if results[j] != "correct" or results[target] != "correct":
            errors.append(f"route {n + 1} or restoration did not land correctly")
        change = groups["reroute"][n]
        h, b = [
            one(
                [i for i in voices if ev[i].get("item") == j and ev[i]["clip"] == clip],
                clip,
            )
            for clip in ("robot_hold", "robot_" + targets[j].lower())
        ]
        r = resumes[n]
        deadline = ev[change]["say"] + 1.25
        if not (
            change < h < playback[h] < b < playback[b] < release < r < playback[r] < nxt
            and rows[playback[r]]["ms"] < rows[nxt]["ms"]
            and ev[b]["bin"] == targets[j]
            and abs(ev[change]["hold"] - ev[h]["t"]) <= 0.011
            and abs(ev[change]["say"] - ev[b]["t"]) <= 0.011
            and ev[release]["t"] >= deadline - 0.001
            and ev[r]["t"] >= ev[release]["t"] + 0.999
            and not any(
                lifts[p] < i < release
                and not ev[i]["closed"]
                and ev[i]["t"] < deadline - 0.001
                for i in groups["grip"]
            )
        ):
            errors.append(f"route {n + 1} hold or resume timing")
    out["closed_loop"] = not errors


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "usage: python audit_l5.py EXPORT.json")
        result = audit(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError):
        result = audit(None)
    print(json.dumps(result, indent=2, allow_nan=False))
    sys.exit(0 if result["closed_loop"] else 1 if result["valid"] else 2)
