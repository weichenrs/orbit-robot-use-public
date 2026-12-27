"""Offline only. Run after all VLM calls, with no model service required."""

import csv
import json
import sys
from pathlib import Path

from candidates import CASES, LIMIT, REVISION, THRESHOLD, identifier, select
from libworld import CAMS, Image, N, World, mujoco, np
from robosuite.utils.camera_utils import get_camera_segmentation


def read(path):
    return json.loads(path.read_bytes())


def pixel(uv):
    return np.rint(np.array(uv) * (N - 1) / 1000).astype(int)


def classify(uv, mask, seg, names, obj):
    if not uv:
        return "missing"
    x, y = pixel(uv)
    if mask[y, x]:
        return "target"
    typ, gid = seg[y, x]
    if typ != int(mujoco.mjtObj.mjOBJ_GEOM):
        return "unknown"
    label = names.get(int(gid), "")
    if label and label.rsplit("_", 1)[0] == obj.rsplit("_", 1)[0]:
        return "same_class_other"
    return "other"


def score(folder):
    plan = read(folder / "plan.json")
    assert (
        plan["detector"] == REVISION
        and plan["limit"] == LIMIT
        and plan["threshold"] == THRESHOLD
    )
    assert [tuple(r) for r in plan["cases"]] == CASES
    modes = ["free", "choice"]
    if (folder / "unlabelled-client.json").exists():
        assert read(folder / "unlabelled-client.json") == read(folder / "client.json")
        modes.append("unlabelled")
    records = []
    for task, idx in CASES:
        case = folder / identifier(task, idx)
        start = read(case / "start.json")
        world = World(task)
        try:
            assert world.start(idx) == start["initial"] and world.goal == start["goal"]
            for j, cam in enumerate(CAMS):
                np.testing.assert_array_equal(
                    world.obs[cam + "_image"][::-1],
                    np.array(Image.open(case / f"00-{j}.png")),
                )
            seg = get_camera_segmentation(world.env.sim, CAMS[0], N, N)
            names = world.env.env.model.geom_ids_to_instances
            obj = world.env.env.parsed_problem["goal_state"][0][1]
            ids = [g for g, v in names.items() if v == obj]
            mask = (seg[:, :, 0] == int(mujoco.mjtObj.mjOBJ_GEOM)) & np.isin(
                seg[:, :, 1], ids
            )
            assert mask.any()
            items = read(case / "boxes.json")
            centers = [
                select("choice", json.dumps({"id": item["id"]}), items)
                for item in items
            ]
            labels = [
                item["label"]
                for uv, item in zip(centers, items, strict=True)
                if classify(uv, mask, seg, names, obj) == "target"
            ]
            row = {
                "case": case.name,
                "candidates": len(items),
                "target_center_available": int(bool(labels)),
                "target_center_labels": "|".join(labels),
            }
            for mode in modes:
                r = read(case / (mode + ".json"))
                uv = select("free" if mode == "free" else "choice", r["raw"], items)
                assert uv == r["uv"]
                row[mode] = classify(uv, mask, seg, names, obj)
                row[mode + "_tokens"] = (r.get("usage") or {}).get("total_tokens", "")
            records.append(row)
            print(row, flush=True)
        finally:
            world.close()
    report = "ablation.csv" if "unlabelled" in modes else "comparison.csv"
    with (folder / report).open("w", newline="", encoding="utf8") as fo:
        writer = csv.DictWriter(fo, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    for mode in modes:
        print(mode, sum(row[mode] == "target" for row in records), "/", len(records))


if __name__ == "__main__":
    score(Path(sys.argv[1]))
