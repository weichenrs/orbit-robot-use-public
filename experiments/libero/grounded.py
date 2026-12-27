"""One counted, non-actuating localization call, then model-directed control."""

import json

from candidates import select
from libagent import image_part
from reference import difference
from separate import INSTRUCTION, SCHEMA, held
from separate import decode as motion
from spatial import PROMPT, pieces


def inputs(goal, history, now, mode, turn):
    if not history:
        return pieces({"goal": goal, "robot": now}, "tagged")
    from reference import inputs as recent

    current = dict(now, commanded_grip="close" if held(history) == 1 else "open")
    parts = recent(goal, history[1:], current, "base", turn)
    anchor = history[0]["action"]
    if anchor["tool"] == "look":
        ref = anchor["surface_mm"]
        data = {
            "first_visual_estimate_mm": ref,
            "warning": "Your first selection may be wrong, occluded or stale.",
        }
        if mode == "orbit":
            data["relative_to_current_eef_mm"] = difference(ref, now["eef_mm"])
        parts.insert(
            1, {"type": "text", "text": json.dumps(data, separators=(",", ":"))}
        )
    return parts


def query(client, out, parts):
    content = [
        s if s["type"] == "text" else image_part((out / s["file"]).read_bytes())
        for s in parts
    ]
    if json.loads(parts[0]["text"])["decision"] == 1:
        return client.request(PROMPT, content)
    return client.request(INSTRUCTION, content, SCHEMA)


def decode(raw, history):
    if history:
        return motion(raw, history)
    uv = select("free", raw, [])
    if not uv:
        raise ValueError("no reference")
    return {"tool": "look", "v": uv}
