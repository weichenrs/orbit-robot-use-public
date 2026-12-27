"""Decouple motion and finger actuation. All transitions require model commands."""

import json

from libagent import image_part, parse
from reference import INSTRUCTION as COMBINED
from reference import inputs

INSTRUCTION = (
    COMBINED.split("Return one JSON")[0]
    + """Return one JSON object with tool and args. The gripper starts open. Translation never changes the commanded grip. Only a separate open or close call changes it. A fully closed gap is consistent with an empty grasp.
point: args=[u,v,dx,dy,dz]. Choose a visible MAIN pixel from 0..1000, origin top left, right and down. The target is its measured world surface plus your XYZ offsets in mm. The robot may occlude earlier surfaces.
move: args=[dx,dy,dz] is relative world translation in mm from the current EEF.
open or close: args=[] actuates the fingers at the current position.
finish: args=[] stops when complete or genuinely stuck.
Each physical command gets up to 10 ticks before you observe again. Use actual progress to choose what to do next."""
)
SCHEMA = {
    "type": "object",
    "properties": {
        "tool": {
            "type": "string",
            "enum": ["point", "move", "open", "close", "finish"],
        },
        "args": {"type": "array", "items": {"type": "number"}, "maxItems": 5},
    },
    "required": ["tool", "args"],
    "additionalProperties": False,
}


def held(history):
    for row in reversed(history):
        a = row["action"]
        if a["tool"] in ("point", "move"):
            return a["v"][-1]
    return -1


def build(goal, history, now, mode, turn):
    current = dict(now, commanded_grip="close" if held(history) == 1 else "open")
    return inputs(goal, history, current, mode, turn)


def decode(raw, history):
    a = json.loads(raw)
    if type(a) != dict or set(a) != {"tool", "args"} or type(a["args"]) != list:
        raise ValueError("fields")
    tool, args = a["tool"], a["args"]
    if tool in ("point", "move"):
        return parse(json.dumps({"tool": tool, "v": [*args, held(history)]}))
    if args:
        raise ValueError("unexpected args")
    if tool == "finish":
        return {"tool": "finish", "v": []}
    if tool not in ("open", "close"):
        raise ValueError("tool")
    return {"tool": "move", "v": [0, 0, 0, -1 if tool == "open" else 1]}


def query(client, out, parts):
    content = [
        s if s["type"] == "text" else image_part((out / s["file"]).read_bytes())
        for s in parts
    ]
    return client.request(INSTRUCTION, content, SCHEMA)
