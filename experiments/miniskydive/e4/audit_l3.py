"""Offline audit of one completed Skydive-Arena 0.5 E4 English L3 WASM export.

Usage: python audit_l3.py EXPORT.json
Exit 0 = closed loop, 1 = unmet requirements, 2 = invalid input.
No browser, simulation, policy or external libraries. A voice record is only a
Web Audio start request, not proof that a listener heard or understood speech.
"""

import json
import math
import sys
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def one(rows, label):
    require(len(rows) == 1, f"expected one {label}, found {len(rows)}")
    return rows[0]


def numeric(x):
    return type(x) in (int, float) and math.isfinite(x)


def audit(data: dict) -> dict:
    out = {
        "valid": False,
        "closed_loop": False,
        "clean_five": False,
        "pass": False,
        "score": None,
        "errors": [],
    }
    try:
        _audit(data, out)
    except (
        ValueError,
        KeyError,
        AttributeError,
        TypeError,
        IndexError,
        OverflowError,
    ) as exc:
        out["errors"].append(f"{type(exc).__name__}: {exc}")
    return out


def _audit(d, out):
    require(isinstance(d, dict) and d, "missing round object")
    for key, value in {
        "id": "robot",
        "lang": "en",
        "mode": "single",
        "level": 3,
        "edition": "mujoco-wasm",
        "version": "0.5",
        "seed": "live-01",
    }.items():
        require(d.get(key) == value, f"expected {key}={value}")
    require(d.get("voided") is False, "voided or missing voided flag")
    require(
        d.get("key") == '["robot","en",3,"single","live-01",0]-mujoco-wasm',
        "unexpected round key",
    )
    require(d.get("role") in ("agent", "human"), "invalid role")
    require(
        type(d["pass"]) is bool and type(d["score"]) is int and 0 <= d["score"] <= 1000,
        "invalid pass/score",
    )
    rows = d["events"]
    require(
        isinstance(rows, list) and rows and type(d["ms"]) is int, "missing event log"
    )
    ms = -1
    for row in rows:
        require(
            type(row["ms"]) is int and 0 <= row["ms"] <= d["ms"] and row["ms"] >= ms,
            "nonmonotonic or invalid browser clock",
        )
        ms = row["ms"]
        require(
            row["type"] not in ("hidden", "audio-missing", "robot-error")
            and not (row["type"] == "mute" and row["data"]["value"]),
            "invalidating event",
        )

    def indices(kind):
        return [i for i, row in enumerate(rows) if row["type"] == kind]

    init_idx = one(indices("robot-init"), "robot-init")
    report_idx = one(indices("robot-report"), "robot-report")
    init = rows[init_idx]["data"]
    payload = rows[report_idx]["data"]
    report = payload["report"]
    sim = indices("robot-ev")
    require(sim and init_idx < sim[0] <= sim[-1] < report_idx, "invalid report order")
    ev = {i: rows[i]["data"] for i in sim}
    require(
        list(ev.values()) == payload["events"],
        "browser and report event streams differ",
    )
    prev = 0
    for e in ev.values():
        require(numeric(e["t"]) and e["t"] >= prev, "invalid simulation clock")
        prev = e["t"]
        if "item" in e:
            require(type(e["item"]) is int and 0 <= e["item"] < 5, "invalid item id")

    def find(kind, **fields):
        return [
            i
            for i, e in ev.items()
            if e["type"] == kind and all(e.get(k) == v for k, v in fields.items())
        ]

    plan = ev[one(find("plan"), "plan")]
    end = ev[one(find("end"), "end")]
    require(plan is ev[sim[0]] and end is ev[sim[-1]], "plan/end must bound simulation")
    require(
        plan["reroute"] == [2]
        and report["n"] == init["n"] == 5
        and report["limit"] == plan["limit"] == init["limit"] == 160,
        "unexpected L3 plan",
    )
    for k in ("rules", "seed", "level"):
        require(report[k] == plan[k] == init[k], f"{k} mismatch")
    rules = report["rules"]
    require(
        report["level"] == 3
        and set(rules) == {"red", "blue", "green"}
        and set(rules.values()) == {"A", "B", "C"},
        "bad level or color mapping",
    )
    require(
        init["items"] == plan["items"] and len(plan["items"]) == 5, "plan item mismatch"
    )
    require(
        end["reason"] == report["reason"] in ("time", "done")
        and report["pass_"] is d["pass"] is end["passed"]
        and d["score"] == end["score"] == report["score"],
        "inconsistent outcome",
    )
    items = report["items"]
    require(
        len(items) == 5 and [it["item"] for it in items] == list(range(5)),
        "missing or duplicate item",
    )
    for it, src in zip(items, plan["items"]):
        require(
            it["color"] == src["color"]
            and it["color"] in rules
            and it["shape"] == src["shape"],
            "item identity mismatch",
        )
    correct = sum(it["result"] == "correct" for it in items)
    require(report["correct"] == correct, "correct count mismatch")
    lifts = find("lift")
    ids = [ev[i]["item"] for i in lifts]
    require(
        [ev[i]["order"] for i in lifts] == list(range(1, len(lifts) + 1))
        and len(set(ids)) == len(ids)
        and report["lifts"] == ids,
        "lift order mismatch",
    )
    checks = report["checks"]
    by_kind = {c["kind"]: c for c in checks}
    require(
        len(checks) == 3
        and set(by_kind) == {"hold", "reroute", "resume"}
        and all(type(c["ok"]) is bool for c in checks),
        "invalid official checks",
    )
    flags = {k: c["ok"] for k, c in by_kind.items()}
    count = sum(flags.values())
    require(abs(report["cue"] - count / 3) < 0.00051, "cue fraction mismatch")
    passed = d["score"] >= 700 and correct >= 4 and count >= 2 and flags["reroute"]
    require(d["pass"] is passed, "pass inconsistent with L3 scoring")
    require(
        numeric(report["seconds"])
        and 0 <= report["seconds"] <= 160
        and abs(min(160, end["t"]) - report["seconds"]) <= 0.006,
        "end time mismatch",
    )
    acc = correct / 5
    timing = acc * min(1, (160 - report["seconds"]) / 80)
    # seconds is rounded to 0.01 in the export. Allow for that and final rounding.
    require(
        abs(d["score"] - (650 * acc + 250 * count / 3 + 100 * timing)) <= 0.507,
        "score inconsistent with L3 scoring",
    )
    out.update(
        valid=True,
        score=d["score"],
        role=d["role"],
        correct=correct,
        checks=flags,
        official_three=all(flags.values()),
    )
    out["pass"] = d["pass"]
    # A cylinder may slip out of a closed gripper yet land in the right bin.
    # Inspect the command and contact stream separately from the official score.
    motion = []
    closed = None
    slips = []
    for e in ev.values():
        kind = e["type"]
        if kind == "grip":
            closed = e["closed"]
            motion.append(("grip", closed))
        elif kind in ("grasp", "lift", "release", "settle"):
            motion.append((kind, e["item"]))
            if kind == "release" and closed is True:
                slips.append({"item": e["item"], "simulation_s": e["t"]})
    out["releases_while_closed"] = slips
    out["outcomes"] = [
        {k: it[k] for k in ("item", "color", "where", "result")} for it in items
    ]
    errors = out["errors"]
    errors.extend(f"official {k} failed" for k, v in flags.items() if not v)
    lift = one(find("lift", order=2), "second lift")
    src = ev[lift]["item"]
    change = one(find("reroute"), "reroute")
    cue = ev[change]
    dest = cue["bin"]
    require(
        cue["item"] == src
        and dest in ("A", "B", "C")
        and dest != rules[items[src]["color"]],
        "invalid temporary bin or item",
    )
    require(
        by_kind["hold"]["item"] == src == by_kind["reroute"]["item"]
        and by_kind["reroute"]["bin"] == dest,
        "reroute/hold check identity mismatch",
    )
    releases = [i for i in find("release", item=src) if i > lift]
    require(releases, "rerouted item never released")
    release = releases[0]
    candidates = [i for i in lifts if i > release and ev[i]["item"] != src]
    require(candidates, "no different item lifted after release")
    nxt = candidates[0]
    target = ev[nxt]["item"]
    require(
        by_kind["resume"]["item"] == target, "resume check skipped first distinct lift"
    )
    original = rules[items[target]["color"]]
    out.update(
        rerouted_item=src, temporary_bin=dest, next_item=target, original_bin=original
    )

    def grasp(item, before, after):
        contacts = [
            i
            for i in sim
            if after < i < before
            and ev[i].get("item") == item
            and ev[i]["type"] in ("grasp", "release")
        ]
        require(
            contacts and ev[contacts[-1]]["type"] == "grasp",
            f"missing grasp for item {item}",
        )
        return contacts[-1]

    first_grasp = grasp(src, lift, init_idx)
    next_grasp = grasp(target, nxt, release)

    def landing(item, after, expected):
        it = items[item]
        contacts = [
            i
            for i in sim
            if i > after
            and ev[i].get("item") == item
            and ev[i]["type"] in ("release", "grasp", "settle")
        ]
        require(
            contacts and ev[contacts[-1]]["type"] == "settle",
            f"item {item} has no final settle",
        )
        stop = contacts[-1]
        actions = [i for i in contacts if ev[i]["type"] != "settle"]
        require(
            actions and ev[actions[-1]]["type"] == "release",
            f"item {item} lacks release",
        )
        require(
            ev[stop]["where"] == it["where"] == it["expected"] == expected
            and it["result"] == "correct",
            f"item {item} did not finish in {expected}",
        )
        return actions[-1], stop

    clips = ["robot_hold", "robot_" + dest.lower(), "robot_resume"]
    voices = find("voice")
    plays = indices("voice")
    require(
        [ev[i]["clip"] for i in voices] == clips
        and [rows[i]["data"]["clip"] for i in plays] == clips,
        "missing, duplicate or out-of-order voice cues",
    )
    h, b, r = voices
    hp, bp, rp = plays
    for i, j in zip(voices, plays):
        audio = rows[j]["data"]
        require(
            i < j < report_idx
            and audio["state"] == "running"
            and type(audio["durationMs"]) is int
            and audio["durationMs"] > 0,
            f"{audio['clip']} lacks running Web Audio start",
        )
    require(
        ev[h]["item"] == ev[b]["item"] == src and ev[b]["bin"] == dest,
        "voice cue identity mismatch",
    )
    require(
        lift < change < h < hp < b < bp < release < r < rp
        and abs(cue["hold"] - ev[h]["t"]) <= 0.011
        and abs(cue["say"] - ev[b]["t"]) <= 0.011
        and ev[release]["t"] >= cue["say"] + 1.25 - 0.001
        and ev[r]["t"] >= ev[release]["t"] + 0.999,
        "inconsistent hold/bin/release/resume sequence",
    )
    marks = {
        "grasp": first_grasp,
        "lift": lift,
        "reroute": change,
        "hold_voice": hp,
        "bin_voice": bp,
        "release": release,
        "resume_voice": rp,
        "next_grasp": next_grasp,
        "next_lift": nxt,
    }
    out["browser_ms"] = {k: rows[i]["ms"] for k, i in marks.items()}
    out["simulation_s"] = {k: ev[i]["t"] for k, i in marks.items() if i in ev}
    out["simulation_s"].update(
        hold_voice=ev[h]["t"], bin_voice=ev[b]["t"], resume_voice=ev[r]["t"]
    )
    lag = rows[nxt]["ms"] - rows[rp]["ms"]
    out.update(
        resume_before_next_grasp=rp < next_grasp,
        resume_before_next_lift=rp < nxt,
        resume_to_next_grasp_ms=rows[next_grasp]["ms"] - rows[rp]["ms"],
        resume_to_next_lift_ms=lag,
        estimated_resume_end_to_next_lift_ms=lag - rows[rp]["data"]["durationMs"],
    )
    if not (rp < nxt and lag > 0):
        errors.append("resume voice must precede the next lift by positive time")
    for item, start, expected, release_name, settle_name in (
        (src, lift, dest, "last_release", "settle"),
        (target, nxt, original, "next_release", "next_settle"),
    ):
        try:
            dropped, settled = landing(item, start, expected)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        for k, i in ((release_name, dropped), (settle_name, settled)):
            out["browser_ms"][k] = rows[i]["ms"]
            out["simulation_s"][k] = ev[i]["t"]
    out["closed_loop"] = not errors
    if out["closed_loop"] and correct == 5 and out["resume_before_next_grasp"]:
        ideal = []
        for i in ids:
            ideal.extend(
                [
                    ("grip", True),
                    ("grasp", i),
                    ("lift", i),
                    ("grip", False),
                    ("release", i),
                    ("settle", i),
                ]
            )
        if len(ids) == 5 and motion == ideal:
            for i in ids:
                expected = dest if i == src else rules[items[i]["color"]]
                try:
                    landing(i, one(find("lift", item=i), "lift"), expected)
                except ValueError:
                    return
            out["clean_five"] = True


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "usage: python audit_l3.py EXPORT.json")
        result = audit(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError) as exc:
        result = audit(None)
        result["errors"] = [str(exc)]
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    sys.exit(0 if result["closed_loop"] else 1 if result["valid"] else 2)
