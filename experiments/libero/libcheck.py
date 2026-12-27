"""Recompute the paired summary from actual actions, observations and verdicts."""

import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from protocols import BASE, PROTOCOLS, episode, view_count


def verify_act(r, file, decode=BASE.decode, history=None):
    a = r["action"]
    try:
        raw = decode(r["raw"], history)
    except (ValueError, TypeError) as exc:
        assert a == {"tool": "rejected", "reason": str(exc)} and not r["steps"]
        return
    assert all(a[k] == v for k, v in raw.items())
    if a["tool"] == "finish":
        assert not r["steps"]
        return
    v = a["v"]
    pos = r["robot"]["eef_mm"]
    origin = pos
    if a["tool"] in ("point", "look"):
        with np.load(file) as d:
            x, y = [round(f * 383 / 1000) for f in v[:2]]
            z = float(d["depth"][y, x])
            origin = (
                (np.dot(d["mat"], [x * z, y * z, z, 1.0])[:3] * 1000).round(1).tolist()
            )
            assert origin == a["surface_mm"]
        if a["tool"] == "look":
            assert not r["steps"] and r["robot"] == r["after"]
            return
    target = np.add(origin, v[-4:-1])
    assert a["target_mm"] == target.round(1).tolist()
    assert len(r["steps"]) == 10 or r["steps"][-1]["done"]
    for step in r["steps"]:
        expected = np.r_[np.clip((target - pos) / 50, -1, 1), [0, 0, 0, v[-1]]]
        np.testing.assert_allclose(step["action"], expected, atol=1e-9, rtol=0)
        pos = step["measured"]["eef_mm"]


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit(root):
    plan = read(root / "plan.json")
    source = (
        root / "source"
        if (root / "source").exists()
        else Path(__file__).resolve().parent
    )
    for src, h in plan["source"].items():
        assert sha(source / src) == h
    protocol = PROTOCOLS[plan["experiment"]] if "experiment" in plan else BASE
    assert protocol.suite == plan.get("suite", "libero_spatial")
    if protocol is not BASE:
        assert plan["cases"] == [[t, protocol.initial] for t in protocol.tasks]
        assert plan["system"] == protocol.instruction
        assert plan["order"] == [["base", "orbit"], ["orbit", "base"]]
        assert plan["decision_limit"] == 22
        assert all(mod + ".py" in plan["source"] for mod in protocol.modules)
        if plan["experiment"] in ("grounded", "goal"):
            from spatial import PROMPT

            assert plan["look_instruction"] == PROMPT
    data = []
    for tid, j in plan["cases"]:
        pair = []
        for mode in ("base", "orbit"):
            f = root / episode(protocol.suite, tid, j, mode)
            a = read(f / "start.json")
            e = read(f / "end.json")
            assert (
                a["idx"] == j
                and a["mode"] == mode
                and a["limit"] == plan["decision_limit"]
            )
            hist = []
            frame = []
            steps = []
            for i in range(e["decisions"] + 1):
                with np.load(f / f"{i:02}-depth.npz") as d:
                    assert d["depth"].shape == (384, 384)
                    depth = hashlib.sha256(
                        d["depth"].tobytes() + d["mat"].tobytes()
                    ).hexdigest()
                frame.append([sha(f / f"{i:02}-{j}.png") for j in (0, 1)] + [depth])
                if i == e["decisions"]:
                    break
                r = read(f / f"{i:02}-decision.json")
                verify_act(r, f / f"{i:02}-depth.npz", protocol.decode, hist)
                assert r["parts"] == protocol.build(
                    a["goal"], hist, r["robot"], mode, i
                )
                assert r["robot"] == (a["robot"] if not hist else hist[-1]["after"])
                assert len([s for s in r["parts"] if s["type"] == "img"]) == view_count(
                    protocol, i
                )
                assert len(r["steps"]) <= 10
                for step in r["steps"]:
                    assert (
                        len(step["action"]) == 7 and max(map(abs, step["action"])) <= 1
                    )
                    steps.append(step)
                if r["steps"]:
                    assert r["steps"][-1]["measured"] == r["after"]
                hist.append(r)
            assert bool(e["success"]) == any(s["done"] for s in steps)
            assert (
                len(steps) == e["steps"] <= 220 and len(hist) <= plan["decision_limit"]
            )
            assert not any(s["done"] for s in steps[:-1])
            assert a["initial"] == e["initial"]
            acts = [r["action"] for r in hist]
            sample = {
                "episode": f.name,
                "task": a["goal"],
                "init": j,
                "mode": mode,
                "success": int(e["success"]),
                "stop": e["stop"],
                "decisions": len(hist),
                "steps": len(steps),
                "close": sum(
                    r["tool"] in ["move", "point"] and r["v"][-1] > 0 for r in acts
                ),
                "point": sum(r["tool"] == "point" for r in acts),
                "invalid": sum(r["tool"] == "rejected" for r in acts),
                "seconds": e["seconds"],
                "tokens": sum(r["usage"]["total_tokens"] for r in hist)
                if all(isinstance(r["usage"].get("total_tokens"), int) for r in hist)
                else None,
                "min_gap": min(
                    [a["robot"]["finger_gap_mm"]]
                    + [r["after"]["finger_gap_mm"] for r in hist]
                ),
                "state_hash": a["initial"][0],
            }
            data.append(sample)
            pair.append((a, frame, hist, sample))
        (a, u, b, r), (c, v, d, s) = pair
        assert (
            a["initial"] == c["initial"]
            and a["goal"] == c["goal"]
            and u[0] == v[0]
            and a["robot"] == c["robot"]
        )
        assert b[0]["parts"] == d[0]["parts"]
        first = next(
            (k + 1 for k, (x, y) in enumerate(zip(b, d)) if x["action"] != y["action"]),
            None,
        )
        for rec in (r, s):
            rec["first_difference"] = first
        print(r["episode"], [r["success"], s["success"]], first, flush=True)
    return data


def summarize(root):
    data = audit(root)
    with (root / "pairs.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
    for mode in ("base", "orbit"):
        print(
            mode,
            {
                k: (
                    sum(s[k] for s in data if s["mode"] == mode)
                    if all(s[k] is not None for s in data)
                    else None
                )
                for k in [
                    "success",
                    "steps",
                    "decisions",
                    "close",
                    "point",
                    "invalid",
                    "seconds",
                    "tokens",
                ]
            },
        )


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
