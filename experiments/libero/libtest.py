"""Run a registered pair or a camera-only development probe."""

import argparse
import hashlib
import json
import time
from pathlib import Path

from libagent import Client, infer, packet, parse, system

HERE = Path(__file__).resolve().parent


def write(f, v):
    f.write_text(
        json.dumps(v, indent=1, ensure_ascii=False, allow_nan=False), encoding="utf8"
    )


def run(client, w, folder, mode, j, limit, build=packet, query=infer, decode=parse):
    from libworld import np, project

    folder.mkdir()
    init = w.start(j)
    history = []
    robot = w.capture(folder, 0)
    header = {
        "initial": init,
        "robot": robot,
        "goal": w.goal,
        "mode": mode,
        "idx": j,
        "limit": limit,
    }
    write(folder / "start.json", header)
    t0 = time.monotonic()
    stop = "budget"
    for turn in range(limit):
        pieces = build(w.goal, history, robot, mode, turn)
        t = time.monotonic()
        reply = query(client, folder, pieces)
        elapsed = round(time.monotonic() - t, 3)
        raw = reply["choices"][0]["message"]["content"]
        row = {
            "robot": robot,
            "parts": pieces,
            "raw": raw,
            "model": reply.get("model"),
            "usage": reply.get("usage") or {},
            "duration": elapsed,
            "fingerprint": reply.get("system_fingerprint"),
            "steps": [],
        }
        try:
            act = decode(raw)
        except (ValueError, TypeError) as e:
            act = {"tool": "rejected", "reason": str(e)}
        row["action"] = act
        tool = act["tool"]
        if tool in ("point", "move"):
            v = act["v"]
            origin = robot["eef_mm"]
            if tool == "point":
                origin = project(folder / f"{turn:02}-depth.npz", v[:2])
                act["surface_mm"] = origin
            target = np.array(origin) + np.array(v[-4:-1])
            act["target_mm"] = target.round(1).tolist()
            for tick in range(10):
                delta = (target - w.robot()["eef_mm"]) / 50
                action = np.clip(delta, -1, 1).tolist() + [0.0, 0.0, 0.0, v[-1]]
                w.step(action)
                row["steps"].append(
                    {"action": action, "measured": w.robot(), "done": w.success}
                )
                if w.success:
                    break
        elif tool == "finish":
            stop = "finish"
        robot = w.capture(folder, turn + 1)
        row["after"] = robot
        write(folder / f"{turn:02}-decision.json", row)
        history.append(row)
        print(folder.name, turn + 1, tool, robot, elapsed, flush=True)
        if w.success:
            stop = "success"
            break
        if stop == "finish":
            break
    summary = {
        "decisions": len(history),
        "steps": w.t,
        "success": w.success,
        "stop": stop,
        "seconds": round(time.monotonic() - t0, 2),
        "initial": init,
    }
    write(folder / "end.json", summary)
    print(folder.name, summary, flush=True)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode", choices=["probe", "ground", "pilot", "pairs", "receipts", "reference"]
    )
    parser.add_argument(
        "--profile",
        required=True,
        choices=["generic", "qwen", "deepseek", "vllm", "llama"],
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    client = Client(args.profile)
    if args.mode == "probe":
        client.probe()
        return
    if not args.out:
        parser.error("--out required for simulation")
    out = args.out
    out.parent.mkdir(exist_ok=True, parents=True)
    if args.mode == "ground":
        from ground import sample

        sample(client, out)
        return
    from libworld import COMMIT, World

    out.mkdir()
    pilot = args.mode == "pilot"
    cases = [(2, 49)] if pilot else [(2, 0), (5, 0), (2, 1), (5, 1)]
    plan = {
        "commit": COMMIT,
        "profile": args.profile,
        "model": client.model,
        "system": system,
        "cases": cases,
        "decision_limit": 3 if pilot else 22,
        "source": {
            p: hashlib.sha256((HERE / p).read_bytes()).hexdigest()
            for p in ["libworld.py", "libagent.py", "libtest.py"]
        },
        "order": [
            ["base", "orbit"],
            ["orbit", "base"],
            ["orbit", "base"],
            ["base", "orbit"],
        ],
    }
    build, query, decode = packet, infer, parse
    if args.mode == "receipts":
        from feedback import feedback_packet

        build = feedback_packet
        cases = [(2, 10), (5, 10)]
        plan.update(experiment="receipts", cases=cases, order=plan["order"][:2])
        plan["source"]["feedback.py"] = hashlib.sha256(
            (HERE / "feedback.py").read_bytes()
        ).hexdigest()
    if args.mode == "reference":
        import reference

        build, query, decode = reference.inputs, reference.query, reference.decode
        cases = [(2, 13), (5, 13)]
        plan.update(
            experiment="reference",
            cases=cases,
            order=plan["order"][:2],
            system=reference.INSTRUCTION,
        )
        plan["source"]["reference.py"] = hashlib.sha256(
            (HERE / "reference.py").read_bytes()
        ).hexdigest()
    write(out / "plan.json", plan)
    for idx, (task, j) in enumerate(cases):
        initial = None
        for mode in plan["order"][idx]:
            w = World(task)
            try:
                sub = out / f"s{task + 1:02}-i{j:02}-{mode}"
                row = run(
                    client,
                    w,
                    sub,
                    mode,
                    j,
                    plan["decision_limit"],
                    build,
                    query,
                    decode,
                )
                key = row["initial"] + [
                    hashlib.sha256((sub / f"00-{k}.png").read_bytes()).hexdigest()
                    for k in (0, 1)
                ]
                if initial is not None:
                    assert key == initial, "invalid pair"
                initial = key
            finally:
                w.close()
    from libcheck import summarize

    summarize(out)


if __name__ == "__main__":
    main()
