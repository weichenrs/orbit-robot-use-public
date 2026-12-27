"""A paired camera and reference test. No actuation or simulator annotations in ask."""

import argparse
import json
from pathlib import Path

from candidates import PROMPT, identifier, save, select
from libagent import Client, image_part, packet

# Keep the same prompt except for the view description and the requested output.
SINGLE = PROMPT.replace("the main view and then the wrist view", "the main view only")
RELATION = SINGLE.replace(
    'Return JSON {"uv":[u,v]}',
    'Identify the requested instance among similar objects by its visible spatial relation. Return JSON {"description":"brief visible distinguishing feature or relation","uv":[u,v]} with coordinates',
)
PROMPTS = {"dual": PROMPT, "main": SINGLE, "relation": RELATION}
CASES = [(t, j) for j in (8, 9) for t in range(10)]


CAMERAS = {
    "dual": PROMPT,
    "main": SINGLE,
    "reverse": PROMPT.replace(
        "the main view and then the wrist view", "the wrist view and then the main view"
    ),
    "tagged": PROMPT,
}


def order(i):
    names = list(PROMPTS)
    k = i % 3
    names = names[k:] + names[:k]
    return names if i < 10 else names[::-1]


def plan(protocol="initial"):
    if protocol == "cameras":
        names = list(CAMERAS)
        cases = [[t, j] for j in (11, 12) for t in range(10)]
        return {
            "cases": cases,
            "prompts": CAMERAS,
            "order": [names[i % 4 :] + names[: i % 4] for i in range(len(cases))],
        }
    if protocol != "initial":
        raise ValueError("Unknown protocol")
    return {
        "cases": [list(r) for r in CASES],
        "prompts": PROMPTS,
        "order": [order(i) for i in range(len(CASES))],
    }


def capture(root, protocol):
    from libworld import World

    design = plan(protocol)
    root.mkdir(parents=True)
    save(root / "plan.json", design)
    for task in range(10):
        w = World(task)
        try:
            for t, j in design["cases"]:
                if t != task:
                    continue
                f = root / identifier(t, j)
                f.mkdir()
                initial = w.start(j)
                robot = w.capture(f, 0)
                save(
                    f / "start.json",
                    {"goal": w.goal, "robot": robot, "initial": initial},
                )
                print(f.name, w.goal, flush=True)
        finally:
            w.close()


def pieces(start, name):
    raw = packet(start["goal"], [], start["robot"], "base", 0)
    if name == "main" or name == "relation":
        return [s for s in raw if s.get("file") != "00-1.png"]
    if name == "dual":
        return raw
    before, images = raw[:-2], raw[-2:]
    if [s.get("file") for s in images] != ["00-0.png", "00-1.png"]:
        raise ValueError("Unexpected camera order")
    if name == "reverse":
        return before + images[::-1]
    if name == "tagged":
        return before + [
            {"type": "text", "text": "MAIN view (report coordinates here)"},
            images[0],
            {"type": "text", "text": "WRIST view (context only)"},
            images[1],
        ]
    raise ValueError("Unknown camera condition")


def ask(root, profile, protocol):
    design = plan(protocol)
    if json.loads((root / "plan.json").read_bytes()) != design:
        raise ValueError("Changed plan")
    c = Client(profile)
    save(root / "client.json", {"model": c.model, "profile": profile})
    for i, (t, j) in enumerate(design["cases"]):
        f = root / identifier(t, j)
        start = json.loads((f / "start.json").read_bytes())
        for name in design["order"][i]:
            content = [
                s if s["type"] == "text" else image_part((f / s["file"]).read_bytes())
                for s in pieces(start, name)
            ]
            reply = c.request(design["prompts"][name], content)
            raw = reply["choices"][0]["message"]["content"]
            uv = select("free", raw, [])
            save(
                f / (name + ".json"),
                {
                    "uv": uv,
                    "raw": raw,
                    "usage": reply.get("usage"),
                    "model": reply.get("model"),
                },
            )
            print(f.name, name, uv, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["capture", "ask"])
    p.add_argument("root", type=Path)
    p.add_argument("--profile")
    p.add_argument("--protocol", choices=["initial", "cameras"], default="initial")
    a = p.parse_args()
    if a.stage == "capture":
        capture(a.root, a.protocol)
    elif a.profile:
        ask(a.root, a.profile, a.protocol)
    else:
        p.error("ask requires --profile")
