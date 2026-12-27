"""Model-issued world references for a paired control experiment. No object labels."""

import json

from libagent import image_part, parse

INSTRUCTION = """Control a simulated Panda. Each request contains the current MAIN camera view, plus a WRIST view when available. Any pixel command is always on the MAIN view. World millimetres: +Z up, +Y right on MAIN, +X towards the camera along the table. EEF is the gripper center. Gap near 80 mm is open, near 0 is fully closed. Contact or success cannot be assumed. Compare the observed position and gap with your intent. Choose each action yourself.
Return one JSON object with fields tool, uv, offset_mm, grip.
tool point: uv=[u,v] on the current MAIN view, 0..1000, origin top left, right and down. Target = measured 3D surface there plus offset_mm. The robot can occlude earlier targets.
tool move: uv=[], offset_mm is a world translation relative to the current EEF. [0,0,0] means no translation.
Both accept offset_mm=[dx,dy,dz] in mm and grip open or close throughout motion. Up to 10 control ticks per action. A distant goal may need more than one action. Check the result before repeating.
tool finish: uv=[], offset_mm=[], grip unchanged. Stop when complete or genuinely stuck."""
SCHEMA = {
    "type": "object",
    "properties": {
        "tool": {"type": "string", "enum": ["point", "move", "finish"]},
        "uv": {"type": "array", "items": {"type": "number"}, "maxItems": 2},
        "offset_mm": {"type": "array", "items": {"type": "number"}, "maxItems": 3},
        "grip": {"type": "string", "enum": ["open", "close", "unchanged"]},
    },
    "required": ["tool", "uv", "offset_mm", "grip"],
    "additionalProperties": False,
}


def decode(raw, history=None):
    a = json.loads(raw)
    if type(a) != dict or set(a) != set(SCHEMA["required"]):
        raise ValueError("fields")
    tool, uv, delta, grip = (a[k] for k in SCHEMA["required"])
    if tool == "finish":
        if (uv, delta, grip) != ([], [], "unchanged"):
            raise ValueError("finish arguments")
        return {"tool": "finish", "v": []}
    if (
        tool not in ("point", "move")
        or type(uv) != list
        or len(uv) != (2 if tool == "point" else 0)
    ):
        raise ValueError("tool or pixel")
    if type(delta) != list or len(delta) != 3 or grip not in ("open", "close"):
        raise ValueError("offset or grip")
    return parse(
        json.dumps({"tool": tool, "v": uv + delta + [-1 if grip == "open" else 1]})
    )


def difference(target, now):
    return [round(a - b, 1) for a, b in zip(target, now, strict=True)]


def inputs(goal, history, now, mode, turn):
    """Both groups see the same recent command targets. Orbit also retains the first self-selected surface."""
    parts = []

    def text(x):
        parts.append(
            {
                "type": "text",
                "text": x
                if isinstance(x, str)
                else json.dumps(x, separators=(",", ":")),
            }
        )

    text({"task": goal, "decision": turn + 1, "limit": 22})
    if history:
        recent = []
        for row in history[-5:]:
            cmd = row["action"]
            if cmd["tool"] == "rejected":
                recent.append({"rejected": cmd["reason"]})
                continue
            recent.append(
                {
                    "requested_mm": cmd["target_mm"],
                    "grip": "close" if cmd["v"][-1] > 0 else "open",
                    "observed_mm": row["after"]["eef_mm"],
                    "gap_mm": row["after"]["finger_gap_mm"],
                }
            )
        text({"recent_oldest_first": recent})
    text({"current_robot": now})
    if mode == "orbit":
        for i, row in enumerate(history):
            a = row["action"]
            if a["tool"] == "point":
                surface = a["surface_mm"]
                text(
                    {
                        "historical_reference": "First surface you selected. May be wrong, stale or occluded. It is not tracked.",
                        "decision": i + 1,
                        "original_mm": surface,
                        "relative_to_current_eef_mm": difference(
                            surface, now["eef_mm"]
                        ),
                    }
                )
                break
    if history:
        text("WRIST view (context only)")
        parts.append({"type": "img", "file": f"{turn:02}-1.png"})
    text("MAIN view (report coordinates here)")
    parts.append({"type": "img", "file": f"{turn:02}-0.png"})
    return parts


def query(client, out, parts):
    content = [
        s if s["type"] == "text" else image_part((out / s["file"]).read_bytes())
        for s in parts
    ]
    return client.request(INSTRUCTION, content, SCHEMA)
