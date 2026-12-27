"""Unlabelled perception experiment on new LIBERO development states, without motion.
The segmentations used for evaluation live in a separate, offline process.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from libagent import Client, image_part, packet
from PIL import Image

REVISION = "f2bee7444f4c29003df7e9ef07c4c1c6632eca6f"
SHA256 = "11843b02455cc24009aed24d4c40db721b1093be5ccd6bbe7b9c441abb1d0558"
CASES = [(t, i) for i in range(4, 8) for t in (2, 5)]
THRESHOLD = 0.25
LIMIT = 12
PROMPT = 'You see the main view and then the wrist view. Locate the object to manipulate in the main view based on the task. Return JSON {"uv":[u,v]} normalized 0..1000, origin top-left, u right, v down. Use an empty list if unsure.'
OPTIONS = 'You see the main view and then the wrist view. Locate the object to manipulate in the main view based on the task. The detector lists possible objects in the main view. Boxes are [left,top,right,bottom] normalized 0..1000, origin top-left, u right, v down. Choose one ID using the images and task. Return JSON {"id":integer}. Use 0 for none or unsure.'


def save(path, data):
    with path.open("x", encoding="utf8") as f:
        json.dump(data, f, ensure_ascii=False, allow_nan=False, indent=1)


def identifier(task, idx):
    return f"s{task + 1:02}-i{idx:02}"


def capture(folder):
    from libworld import World

    folder.mkdir(parents=True)
    save(
        folder / "plan.json",
        {
            "cases": CASES,
            "detector": REVISION,
            "threshold": THRESHOLD,
            "limit": LIMIT,
            "prompt": PROMPT,
            "options": OPTIONS,
        },
    )
    for task, idx in CASES:
        case = folder / identifier(task, idx)
        case.mkdir()
        w = World(task)
        try:
            initial = w.start(idx)
            robot = w.capture(case, 0)
            save(
                case / "start.json",
                {"goal": w.goal, "robot": robot, "initial": initial},
            )
            print(case.name, "captured", flush=True)
        finally:
            w.close()


def proposals(logits, boxes, labels):
    """One class per query. No task, category filter or privileged coordinates."""
    if (
        logits.ndim != 2
        or boxes.shape != (len(logits), 4)
        or not np.isfinite(logits).all()
        or not np.isfinite(boxes).all()
    ):
        raise ValueError("Unexpected detector outputs")
    indices = logits.argmax(axis=1)
    scores = 1 / (1 + np.exp(-np.clip(logits.max(axis=1), -60, 60)))
    result = []
    for i in np.argsort(-scores, kind="stable"):
        if len(result) >= LIMIT or scores[i] < THRESHOLD:
            break
        cx, cy, w, h = map(float, boxes[i])
        rect = [cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2]
        coords = np.rint(1000 * np.clip(rect, 0, 1)).astype(int).tolist()
        if coords[2] <= coords[0] or coords[3] <= coords[1]:
            continue
        result.append(
            {
                "label": labels[str(indices[i])],
                "box": coords,
                "confidence": round(float(scores[i]), 4),
            }
        )
    # A stable, spatial order avoids equating the first ID with the highest score.
    result.sort(key=lambda p: (p["box"][0] + p["box"][2], p["box"][1] + p["box"][3]))
    for i, o in enumerate(result, 1):
        o["id"] = i
    return result


def detector(weights, provider):
    import onnxruntime as ort

    model = weights / "model.onnx"
    if hashlib.sha256(model.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Wrong detector file")
    config = (weights / "config.json").read_bytes()
    if (
        hashlib.sha256(config).hexdigest()
        != "465bfb0f5f3e5113a54c63f14d8e4a5e23466be0d6965b0592b108007c365177"
    ):
        raise ValueError("Unexpected detector label mapping")
    labels = json.loads(config)["id2label"]
    if provider not in ort.get_available_providers():
        raise RuntimeError(f"Missing {provider}")
    opts = ort.SessionOptions()
    opts.enable_mem_pattern = False
    opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    opts.enable_profiling = True
    opts.profile_file_prefix = str(weights / "rt-profile")
    session = ort.InferenceSession(str(model), sess_options=opts, providers=[provider])
    if session.get_providers()[0] != provider:
        raise RuntimeError("Failed to initialize GPU")
    session.disable_fallback()
    print("GPU backend", session.get_providers()[0], flush=True)

    def detect(path):
        with Image.open(path) as src:
            pixels = np.asarray(
                src.convert("RGB").resize((640, 640), Image.Resampling.BILINEAR),
                dtype=np.float32,
            )
        tensor = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None] / 255.0)
        logits, boxes = session.run(["logits", "pred_boxes"], {"pixel_values": tensor})
        return proposals(logits[0], boxes[0], labels)

    return session, detect


def detect_all(folder, weights, provider):
    from collections import Counter

    session, detect = detector(weights, provider)
    for task, idx in CASES:
        case = folder / identifier(task, idx)
        items = detect(case / "00-0.png")
        save(case / "boxes.json", items)
        print(case.name, len(items), "detections", flush=True)
    events = json.loads(Path(session.end_profiling()).read_bytes())
    counts = Counter(
        e["args"]["provider"] for e in events if e.get("args", {}).get("provider")
    )
    if not counts.get(provider):
        raise RuntimeError("No detector graph nodes on requested GPU")
    save(folder / "providers.json", counts)
    print(counts)


def select(mode, raw, items):
    try:
        obj = json.loads(raw)
        if mode == "free":
            uv = obj["uv"]
            if (
                isinstance(uv, list)
                and len(uv) == 2
                and all(type(x) in (int, float) and 0 <= x <= 1000 for x in uv)
            ):
                return uv
        elif mode == "choice" and type(obj["id"]) is int:
            for item in items:
                if item["id"] == obj["id"]:
                    a, b, c, d = item["box"]
                    return [(a + c) / 2, (b + d) / 2]
    except (ValueError, KeyError, TypeError):
        pass
    return []


def visible_items(items, hide_labels):
    keys = ("id", "box") if hide_labels else ("id", "label", "box")
    return [{k: o[k] for k in keys} for o in items]


def ask(folder, profile, hide_labels=False):
    client = Client(profile)
    plan = json.loads((folder / "plan.json").read_bytes())
    if plan["prompt"] != PROMPT or plan["options"] != OPTIONS:
        raise ValueError("Protocol changed")
    identity = {"model": client.model, "profile": profile}
    if hide_labels:
        if json.loads((folder / "client.json").read_bytes()) != identity:
            raise ValueError("Keep the same model and profile")
        save(folder / "unlabelled-client.json", identity)
    else:
        save(folder / "client.json", identity)
    for i, (task, idx) in enumerate(CASES):
        case = folder / identifier(task, idx)
        start = json.loads((case / "start.json").read_bytes())
        parts = packet(start["goal"], [], start["robot"], "base", 0)
        common = [
            p if p["type"] == "text" else image_part((case / p["file"]).read_bytes())
            for p in parts
        ]
        items = json.loads((case / "boxes.json").read_bytes())
        candidates = visible_items(items, hide_labels)
        order = ("free", "choice") if i % 4 in (0, 3) else ("choice", "free")
        for mode in ("choice",) if hide_labels else order:
            extra = (
                [{"type": "text", "text": json.dumps(candidates)}]
                if mode == "choice"
                else []
            )
            reply = client.request(
                OPTIONS if mode == "choice" else PROMPT, common + extra
            )
            raw = reply["choices"][0]["message"]["content"]
            uv = select(mode, raw, items)
            name = "unlabelled" if hide_labels else mode
            save(
                case / (name + ".json"),
                {
                    "uv": uv,
                    "raw": raw,
                    "usage": reply.get("usage"),
                    "model": reply.get("model"),
                },
            )
            print(case.name, name, uv, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["capture", "detect", "ask", "unlabelled"])
    p.add_argument("folder", type=Path)
    p.add_argument("--weights", type=Path)
    p.add_argument(
        "--provider",
        choices=["DmlExecutionProvider", "CUDAExecutionProvider"],
        default="DmlExecutionProvider",
    )
    p.add_argument("--profile")
    args = p.parse_args()
    if args.stage == "capture":
        capture(args.folder)
    elif args.stage == "detect":
        if not args.weights:
            p.error("pass --weights")
        detect_all(args.folder, args.weights, args.provider)
    else:
        if not args.profile:
            p.error("pass --profile")
        ask(args.folder, args.profile, args.stage == "unlabelled")
