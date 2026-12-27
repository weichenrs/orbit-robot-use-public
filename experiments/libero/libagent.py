"""Stateless, image-capable Chat Completions client. No simulator dependency."""

import base64
import io
import json
import math
import os
import secrets
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def image_part(data):
    return {
        "type": "image_url",
        "image_url": {
            "url": "data:image/png;base64," + base64.b64encode(data).decode()
        },
    }


class Client:
    def __init__(self, profile):
        if profile not in ("generic", "deepseek", "qwen", "vllm", "llama"):
            raise ValueError("Unknown profile")
        self.profile = profile
        self.model = os.environ.get("ORBIT_MODEL", "").strip()
        base = os.environ.get("ORBIT_BASE_URL", "").strip().rstrip("/")
        u = urlsplit(base)
        if (
            not self.model
            or not u.hostname
            or u.username is not None
            or u.password is not None
            or u.query
            or u.fragment
            or (
                u.scheme != "https"
                and not (
                    u.scheme == "http"
                    and u.hostname in {"127.0.0.1", "::1", "localhost"}
                )
            )
        ):
            raise ValueError(
                "Specify ORBIT_MODEL and HTTPS ORBIT_BASE_URL (HTTP for loopback only). No credentials or query in URL."
            )
        self.url = base + "/chat/completions"
        self.key = os.environ.get("ORBIT_API_KEY", "")
        self.http = build_opener(NoRedirect())

    def request(self, instruction, content, schema=None):
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": instruction},
                {"role": "user", "content": content},
            ],
            "temperature": 0,
            "max_tokens": 96,
            "response_format": {"type": "json_object"},
        }
        if self.profile == "deepseek":
            payload["thinking"] = {"type": "disabled"}
        if self.profile == "qwen":
            payload["enable_thinking"] = False
        if self.profile == "vllm":
            payload["chat_template_kwargs"] = {"enable_thinking": False}
        if self.profile == "llama":
            payload.update(cache_prompt=False, seed=42)
            if schema:
                payload["response_format"]["schema"] = schema
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        req = Request(
            self.url,
            data=json.dumps(payload, allow_nan=False).encode(),
            headers=headers,
        )
        try:
            with self.http.open(req, timeout=120) as res:
                reply = json.load(res)
        except HTTPError as exc:
            raise RuntimeError(
                f"Chat endpoint HTTP {exc.code}; check route, access, image and JSON support"
            ) from None
        except URLError:
            raise RuntimeError("Chat endpoint connection failed") from None
        choice = reply["choices"][0]
        if (
            not isinstance(choice["message"].get("content"), str)
            or choice.get("finish_reason") == "length"
        ):
            raise RuntimeError(
                "Empty or truncated output. Check thinking settings and token budget."
            )
        return reply

    def probe(self):
        """Synthetic four-image order check. No dataset or local images needed."""
        from PIL import Image

        colors = ["red", "green", "blue", "yellow"]
        secrets.SystemRandom().shuffle(colors)
        parts = [
            {
                "type": "text",
                "text": 'Read these four images in order. Return only JSON {"colors":[...]} using lowercase English color names.',
            }
        ]
        for c in colors:
            out = io.BytesIO()
            Image.new("RGB", (256, 256), c).save(out, format="PNG")
            parts.append(image_part(out.getvalue()))
        r = self.request("Identify solid colors and return JSON.", parts)
        if json.loads(r["choices"][0]["message"]["content"]).get("colors") != colors:
            raise RuntimeError(
                "Four-image order check failed. Do not interpret this endpoint as validated."
            )
        print("Four-image check passed", r.get("model", self.model))


system = """You operate a real-time simulated Panda via one command per decision. Images are main then wrist. Use visual evidence and measured motion to judge progress. The end effector (EEF) is the gripper center. World +Z is up. Positions in mm. Finger gap near 0 means fully closed. Do not assume a grasp or task success without evidence. Change ineffective actions.
Reply ONLY JSON {"tool":"point","v":[u,v,dx,dy,dz,g]} or {"tool":"move","v":[dx,dy,dz,g]} or {"tool":"finish","v":[]}.
point: choose a pixel on the CURRENT MAIN RGB scaled 0..1000 from top-left (u right, v down). The robot aims at its measured visible depth surface in world coordinates PLUS your world XYZ offsets in mm. Pixels behind occluders are unavailable. move: relative world translation in mm. g must be -1 for opening or +1 for closing throughout motion. Keep commanding the desired grip. Each call executes up to 10 control ticks toward one position, then reobserve, so distant points may not be reached. You decide every motion. Finish only if complete or genuinely stuck."""


def packet(goal, history, now, mode, turn):
    parts = []

    def msg(x):
        parts.append(
            {
                "type": "text",
                "text": x
                if isinstance(x, str)
                else json.dumps(x, separators=(",", ":")),
            }
        )

    def view(i):
        for j in (0, 1):
            parts.append({"type": "img", "file": f"{i:02}-{j}.png"})

    msg({"task": goal, "decision": turn + 1, "limit": 22})
    if history:
        prev = history[-1]
        msg({"older_actions": [r["action"] for r in history[-5:-1]]})
        if mode == "base":
            msg(
                {
                    "last_command": prev["action"],
                    "previous_robot": prev["robot"],
                    "current_robot": now,
                }
            )
            msg("Previous views")
            view(turn - 1)
            msg("Current views")
            view(turn)
        else:
            msg({"before": prev["robot"]})
            view(turn - 1)
            msg({"executed": prev["action"]})
            msg({"after": now})
            view(turn)
            msg(
                "Review the measured gap and the before/after visual change against the executed command. Is the grasp supported?"
            )
    else:
        msg({"current_robot": now})
        view(turn)
    return parts


def infer(client, out, parts):
    content = [
        s if s["type"] == "text" else image_part((out / s["file"]).read_bytes())
        for s in parts
    ]
    schema = {
        "type": "object",
        "properties": {
            "tool": {"type": "string", "enum": ["move", "point", "finish"]},
            "v": {"type": "array", "items": {"type": "number"}, "maxItems": 6},
        },
        "required": ["tool", "v"],
        "additionalProperties": False,
    }
    return client.request(system, content, schema)


def parse(raw):
    a = json.loads(raw)
    if type(a) != dict or a.get("tool") not in ("move", "point", "finish"):
        raise ValueError("unknown tool")
    tool = a["tool"]
    v = a.get("v")
    if (
        not isinstance(v, list)
        or len(v) != {"point": 6, "move": 4, "finish": 0}[tool]
        or not all(type(n) in (int, float) and math.isfinite(n) for n in v)
    ):
        raise ValueError("invalid vector")
    if v and (v[-1] not in [-1, 1] or max(map(abs, v[-4:-1])) > 1000):
        raise ValueError("range")
    if tool == "point" and not all(0 <= x <= 1000 for x in v[:2]):
        raise ValueError("pixel")
    return {"tool": tool, "v": v}
