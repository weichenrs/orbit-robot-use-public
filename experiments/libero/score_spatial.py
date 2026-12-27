"""Offline spatial reference scoring. No requests or actions."""

import csv
import sys
from pathlib import Path

from candidates import identifier, select
from libcheck import read
from libworld import CAMS, Image, N, World, mujoco, np
from robosuite.utils.camera_utils import get_camera_segmentation
from score_candidates import classify
from spatial import plan


def score(root):
    design = read(root / "plan.json")
    if design not in (plan(), plan("cameras")):
        raise ValueError("Changed plan")
    records = []
    for task in range(10):
        w = World(task)
        try:
            for t, j in design["cases"]:
                if t != task:
                    continue
                f = root / identifier(t, j)
                start = read(f / "start.json")
                init = w.start(j)
                if (
                    init != start["initial"]
                    or w.goal != start["goal"]
                    or w.robot() != start["robot"]
                ):
                    raise ValueError(f"State mismatch {f.name}")
                for i, c in enumerate(CAMS):
                    with Image.open(f / f"00-{i}.png") as original:
                        np.testing.assert_array_equal(
                            w.obs[c + "_image"][::-1], np.array(original)
                        )
                seg = get_camera_segmentation(w.env.sim, CAMS[0], N, N)
                names = w.env.env.model.geom_ids_to_instances
                predicate, obj, _ = w.env.env.parsed_problem["goal_state"][0]
                ids = [g for g, v in names.items() if v == obj]
                if not ids or predicate.lower() != "on":
                    raise ValueError("Unsupported goal")
                mask = (seg[:, :, 0] == int(mujoco.mjtObj.mjOBJ_GEOM)) & np.isin(
                    seg[:, :, 1], ids
                )
                wrist = get_camera_segmentation(w.env.sim, CAMS[1], N, N)
                wrist_mask = (
                    wrist[:, :, 0] == int(mujoco.mjtObj.mjOBJ_GEOM)
                ) & np.isin(wrist[:, :, 1], ids)
                row = {
                    "case": f.name,
                    "visible_pixels": int(mask.sum()),
                    "wrist_pixels": int(wrist_mask.sum()),
                }
                for mode in design["prompts"]:
                    result = read(f / (mode + ".json"))
                    uv = select("free", result["raw"], [])
                    if uv != result["uv"]:
                        raise ValueError("Invalid point record")
                    row[mode] = classify(uv, mask, seg, names, obj)
                    row[mode + "_wrist_hit"] = int(
                        classify(uv, wrist_mask, wrist, names, obj) == "target"
                    )
                    row[mode + "_tokens"] = (result.get("usage") or {}).get(
                        "total_tokens", ""
                    )
                records.append(row)
                print(row, flush=True)
        finally:
            w.close()
    with (root / "camera_scores.csv").open("x", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    for mode in design["prompts"]:
        print(mode, sum(r[mode] == "target" for r in records), "/", len(records))


if __name__ == "__main__":
    score(Path(sys.argv[1]))
