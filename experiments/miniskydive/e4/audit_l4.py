"""Offline E4 L4 single-round audit. Usage: python audit_l4.py EXPORT.json.

The official pass and four cue results are distinct from closed_loop. The latter
also requires placement evidence and ordered browser playback requests. Exports
cannot prove that the agent heard or used audio. No browser or network access.
"""

import json
import sys
from collections import Counter
from pathlib import Path

from audit_l3 import numeric, one, require


def audit(data: dict) -> dict:
    result = {
        "valid": False,
        "pass": False,
        "closed_loop": False,
        "score": None,
        "correct": None,
        "checks": {},
        "errors": [],
    }
    try:
        _audit(data, result)
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OverflowError,
    ) as exc:
        result["errors"].append(f"{type(exc).__name__}: {exc}")
    return result


def _audit(d, out):
    require(isinstance(d, dict) and d, "missing round")
    for k, value in {
        "version": "0.5",
        "id": "robot",
        "edition": "mujoco-wasm",
        "level": 4,
        "role": "agent",
        "mode": "single",
        "lang": "en",
        "seed": "live-01",
        "key": '["robot","en",4,"single","live-01",0]-mujoco-wasm',
    }.items():
        require(d.get(k) == value, f"expected {k}={value}")
    require(d.get("voided") is False, "missing voided flag or invalid round")
    rows = d["events"]
    require(isinstance(rows, list) and rows and type(d["ms"]) is int, "missing events")
    prev = 0
    for row in rows:
        require(
            type(row["ms"]) is int and prev <= row["ms"] <= d["ms"], "browser clock"
        )
        prev = row["ms"]
        require(
            row["type"] not in ("hidden", "audio-missing", "robot-error")
            and not (row["type"] == "mute" and row["data"]["value"]),
            "invalidating browser event",
        )

    def indices(kind):
        return [i for i, row in enumerate(rows) if row["type"] == kind]

    start = one(indices("robot-init"), "init")
    finish = one(indices("robot-report"), "report")
    init, payload = rows[start]["data"], rows[finish]["data"]
    report = payload["report"]
    sim = indices("robot-ev")
    ev = {i: rows[i]["data"] for i in sim}
    require(
        sim
        and start < sim[0] < sim[-1] < finish
        and list(ev.values()) == payload["events"],
        "inconsistent event streams",
    )

    def find(kind, **fields):
        return [
            i
            for i, e in ev.items()
            if e["type"] == kind and all(e.get(k) == v for k, v in fields.items())
        ]

    plan = ev[one(find("plan"), "plan")]
    end = ev[one(find("end"), "end")]
    require(plan is ev[sim[0]] and end is ev[sim[-1]], "plan/end order")
    rules = report["rules"]
    require(
        set(rules) == {"red", "blue", "green"} and set(rules.values()) == set("ABC"),
        "invalid bin mapping",
    )
    for src in (init, plan, report):
        require(
            src["seed"] == init["seed"]
            and src["level"] == 4
            and src["limit"] == 180
            and src["rules"] == rules
            and len(src["items"]) == 6,
            "inconsistent L4 configuration",
        )
    parts = plan["items"]
    require(
        init["items"] == parts
        and init["n"] == report["n"] == 6
        and plan["reroute"] == [3]
        and plan["flash"] == 2
        and parts[2] == parts[3],
        "unexpected L4 plan or pair",
    )
    spawned, lifts, slips, motion = [], [], [], []
    held = None
    closed = False
    prev = 0
    for i, e in ev.items():
        require(numeric(e["t"]) and prev <= e["t"] <= 180.011, "simulation clock")
        prev = e["t"]
        kind, item = e["type"], e.get("item")
        if "item" in e:
            require(type(item) is int and item in spawned, "invalid or unspawned item")
        if kind == "spawn":
            ids = e["items"]
            group = [2, 3] if len(spawned) == 2 else [len(spawned)]
            require(
                ids == group
                and max(ids) < 6
                and e["colors"] == [parts[j]["color"] for j in ids]
                and e["shapes"] == [parts[j]["shape"] for j in ids],
                "bad spawn group",
            )
            spawned.extend(ids)
        elif kind == "grip":
            require(e["closed"] is (not closed), "invalid grip toggle")
            closed = e["closed"]
            motion.append((kind, closed))
        elif kind in ("grasp", "lift", "release", "settle"):
            require(item is not None, "missing item")
            motion.append((kind, item))
            if kind == "grasp":
                require(held is None, "overlapping grasps")
                held = item
            elif kind == "lift":
                require(
                    item == held and item not in lifts and e["order"] == len(lifts) + 1,
                    "invalid lift order or missing grasp",
                )
                lifts.append(item)
            elif kind == "release":
                require(held == item, "release without matching grasp")
                if closed:
                    slips.append({"item": item, "simulation_s": e["t"]})
                held = None
            else:
                require(held != item, "settled while held")
    require(
        len(spawned) == 6 and lifts == report["lifts"], "incomplete spawn or lift log"
    )
    pair = one(find("spawn", items=[2, 3]), "paired spawn")
    checks = report["checks"]
    by_kind = {c["kind"]: c for c in checks}
    require(
        len(checks) == 4
        and set(by_kind) == {"hold", "reroute", "resume", "flash"}
        and all(type(c["ok"]) is bool for c in checks),
        "invalid cue checks",
    )
    flags = {k: c["ok"] for k, c in by_kind.items()}
    src = lifts[2] if len(lifts) >= 3 else None
    dest = None
    if src is not None:
        change = one(find("reroute"), "reroute")
        cue = ev[change]
        dest = cue["bin"]
        third = find("lift")[2]
        require(
            cue["item"] == src
            and dest in ("A", "B", "C")
            and dest != rules[parts[src]["color"]]
            and third < change
            and cue["t"] == ev[third]["t"],
            "reroute must change third lift's bin",
        )
    else:
        require(not find("reroute"), "reroute before third lift")
    require(
        by_kind["hold"]["item"] == by_kind["reroute"]["item"] == src,
        "hold/reroute item mismatch",
    )

    outcomes, landed = [], {}
    for j, it in enumerate(report["items"]):
        expected = dest if j == src else rules[parts[j]["color"]]
        where, result = it["where"], it["result"]
        require(
            it["item"] == j
            and it["color"] == parts[j]["color"]
            and it["shape"] == parts[j]["shape"]
            and it["expected"] == expected,
            f"item {j} identity or target mismatch",
        )
        require(
            where in ("A", "B", "C", "belt", "air", "held", "missed", "dropped"),
            "invalid final location",
        )
        if result in ("correct", "wrong"):
            contacts = [
                i
                for i, e in ev.items()
                if e.get("item") == j
                and e["type"] in ("grasp", "lift", "release", "settle")
            ]
            require(
                contacts
                and ev[contacts[-1]]["type"] == "settle"
                and ev[contacts[-1]]["where"] == where
                and where in ("A", "B", "C")
                and (result == "correct") == (where == expected),
                f"item {j} final settle",
            )
            landed[j] = contacts[-1]
        elif result in ("missed", "dropped"):
            require(result == where, f"item {j} final location")
        else:
            require(
                result == "pending" and end["reason"] == "time",
                "unexpected pending result",
            )
        outcomes.append(
            {k: it[k] for k in ("item", "color", "expected", "where", "result")}
        )
    counts = Counter(it["result"] for it in outcomes)
    for k in ("correct", "wrong", "missed", "dropped", "pending"):
        require(report[k] == counts[k], f"{k} count mismatch")
    correct = counts["correct"]
    seconds, score = report["seconds"], d["score"]
    require(
        numeric(seconds)
        and 0 <= seconds <= 180
        and abs(seconds - min(end["t"], 180)) <= 0.006
        and end["reason"] == report["reason"] in ("done", "time"),
        "invalid end",
    )
    fraction = sum(flags.values()) / 4
    timing = correct / 6 * min(1, (180 - seconds) / 90)
    # Keep upstream operation order. For 5/6 with three cues IEEE-754 yields
    # 812.5000000000001, which rounds up, unlike an exact .5 tie.
    raw = 650 * (correct / 6) + 250 * fraction + 100 * timing
    rounded = int(raw) + int(raw % 1 > 0.5)
    # Elapsed time is exported to 0.01 s. The engine rounds exact half ties down.
    require(
        report["cue"] == fraction
        and abs(report["timing"] - timing) < 0.00056
        and type(score) is int
        and 0 <= score <= 1000
        and score == report["score"] == end["score"]
        and abs(score - raw) <= 0.507
        and (seconds > 90 or score == rounded),
        "inconsistent score, timing or cue fraction",
    )
    passed = score >= 700 and correct >= 5 and fraction >= 0.6 and flags["reroute"]
    require(d["pass"] is report["pass_"] is end["passed"] is passed, "pass mismatch")
    out.update(
        valid=True,
        score=score,
        correct=correct,
        checks=flags,
        role=d["role"],
        level=4,
        seconds=seconds,
        outcomes=outcomes,
        releases_while_closed=slips,
        official_four=all(flags.values()),
        clean_six=False,
    )
    out["pass"] = passed
    errors = out["errors"]
    errors.extend(f"official {k} failed" for k, v in flags.items() if not v)

    # The two identically colored parts must be distinguished by item id.
    on = one(find("flash", on=True), "flash onset")
    off = one(find("flash", on=False), "flash end")
    priority = ev[on]["item"]
    pair_lifts = [i for i in find("lift") if ev[i]["item"] in (2, 3)]
    first = pair_lifts[0] if pair_lifts else None
    first_id = ev[first]["item"] if first is not None else None
    flash = by_kind["flash"]
    require(
        pair < on < off
        and ev[off]["item"] == priority == flash["item"]
        and priority in (2, 3)
        and first_id == flash["first"]
        and abs(ev[off]["t"] - ev[on]["t"] - 1.5) <= 0.011,
        "flash identity or timing mismatch",
    )
    out.update(
        flash_item=priority,
        first_pair_lift=first_id,
        pair_lift_order=[ev[i]["item"] for i in pair_lifts],
    )
    if (
        first_id != priority
        or first is None
        or first <= on
        or rows[first]["ms"] <= rows[on]["ms"]
    ):
        errors.append("flashed item not lifted first after visible cue")
    announce = one(find("voice", clip="robot_flash"), "flash voice")
    require(
        pair < announce < on and ev[announce]["item"] == priority,
        "flash voice mismatch",
    )
    voices, plays = find("voice"), indices("voice")
    require(len(voices) == len(plays), "voice event/playback count mismatch")
    playback = {}
    for i, j in zip(voices, plays):
        audio, clip = rows[j]["data"], ev[i]["clip"]
        require(
            clip not in playback
            and audio["clip"] == clip
            and i < j < finish
            and audio["state"] == "running"
            and type(audio["durationMs"]) is int
            and audio["durationMs"] > 0,
            "invalid browser playback",
        )
        playback[clip] = j
    require(playback["robot_flash"] < on, "flash announcement after onset")
    if src is None:
        errors.append("no third lift")
        return
    bin_clip = "robot_" + dest.lower()
    require(
        set(playback) == {"robot_flash", "robot_hold", bin_clip, "robot_resume"},
        "incomplete or unexpected voice set",
    )
    h, b, r = [
        one(find("voice", clip=c), c) for c in ("robot_hold", bin_clip, "robot_resume")
    ]
    hp, bp, rp = [playback[c] for c in ("robot_hold", bin_clip, "robot_resume")]
    releases = [i for i in find("release", item=src) if i > third]
    require(releases, "no release after third lift")
    release = releases[0]
    following = [i for i in find("lift") if i > release and ev[i]["item"] != src]
    require(following, "no distinct lift after release")
    nxt = following[0]
    target = ev[nxt]["item"]
    out.update(
        rerouted_item=src,
        temporary_bin=dest,
        next_item=target,
        original_bin=rules[parts[target]["color"]],
    )
    require(
        ev[h]["item"] == ev[b]["item"] == src
        and ev[b]["bin"] == dest
        and by_kind["reroute"]["bin"] == dest
        and by_kind["resume"]["item"] == target,
        "reroute or resume check identity mismatch",
    )
    require(
        change < h < hp < b < bp < release < r < rp
        and abs(cue["hold"] - ev[h]["t"]) <= 0.011
        and abs(cue["say"] - ev[b]["t"]) <= 0.011
        and ev[r]["t"] >= ev[release]["t"] + 0.999,
        "inconsistent hold/bin/release/resume sequence",
    )
    deadline = cue["say"] + 1.25
    require(
        ev[release]["t"] >= deadline - 0.001
        and not any(
            third < i < release and ev[i]["t"] < deadline - 0.001
            for i in find("grip", closed=False)
        ),
        "gripper opened or lost item before bin word",
    )
    next_grasp = max(i for i in find("grasp", item=target) if release < i < nxt)
    delta = rows[nxt]["ms"] - rows[rp]["ms"]
    out.update(resume_before_next_grasp=rp < next_grasp, resume_to_next_lift_ms=delta)
    if not (rp < nxt and delta > 0):
        errors.append("resume playback did not precede next lift")
    marks = {
        "pair_spawn": pair,
        "flash_voice": playback["robot_flash"],
        "flash_on": on,
        "flash_off": off,
        "first_pair_lift": first,
        "reroute_lift": third,
        "hold_voice": hp,
        "bin_voice": bp,
        "release": release,
        "resume_voice": rp,
        "next_grasp": next_grasp,
        "next_lift": nxt,
    }
    for j, i, key in ((src, third, "reroute"), (target, nxt, "next")):
        drops = [k for k in find("release", item=j) if i < k < landed.get(j, -1)]
        if not drops or outcomes[j]["result"] != "correct":
            errors.append(f"item {j} has no verified correct landing")
        else:
            marks[key + "_settle"] = landed[j]
    out["browser_ms"] = {k: rows[i]["ms"] for k, i in marks.items() if i is not None}
    out["closed_loop"] = not errors
    ideal = []
    for j in lifts:
        ideal.extend(
            [
                ("grip", True),
                ("grasp", j),
                ("lift", j),
                ("grip", False),
                ("release", j),
                ("settle", j),
            ]
        )
    out["clean_six"] = (
        out["closed_loop"]
        and correct == len(lifts) == 6
        and rp < next_grasp
        and motion == ideal
    )


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "usage: python audit_l4.py EXPORT.json")
        result = audit(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8-sig")))
    except (OSError, ValueError) as exc:
        result = audit(None)
        result["errors"] = [str(exc)]
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    sys.exit(0 if result["closed_loop"] else 1 if result["valid"] else 2)
