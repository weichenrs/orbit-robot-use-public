"""Post-run replay for forensics only. No LLM, no changes to the recorded actions.
Identify which surface was actually sampled at each point using robosuite's segmentation.
"""

import csv
import sys
from pathlib import Path

from libcheck import read
from libworld import CAMS, Image, N, World, mujoco, np
from protocols import episode
from robosuite.utils.camera_utils import get_camera_segmentation


def replay_one(w, f, mismatches=None):
    a = read(f / "start.json")
    e = read(f / "end.json")
    assert w.start(a["idx"]) == a["initial"] and w.goal == a["goal"]
    sim = w.env.sim
    instances = w.env.env.model.geom_ids_to_instances
    pred = w.env.env.parsed_problem["goal_state"][0]
    assert pred[0].lower() == "on"
    obj = pred[1]
    ids = [gid for gid, label in instances.items() if label == obj]
    assert ids
    result = []
    matches = 0
    for i in range(e["decisions"] + 1):
        for j, c in enumerate(CAMS):
            original = np.array(Image.open(f / f"{i:02}-{j}.png"))
            replayed = w.obs[c + "_image"][::-1]
            if not np.array_equal(replayed, original):
                delta = np.abs(replayed.astype(np.int16) - original)
                if mismatches is None:
                    raise ValueError(
                        f"{f.name} frame {i} camera {j} RGB replay mismatch: "
                        f"{np.count_nonzero(delta)} channel values, max delta {delta.max()}"
                    )
                mismatches.append(
                    {
                        "episode": f.name,
                        "frame": i,
                        "camera": j,
                        "channels": int(np.count_nonzero(delta)),
                        "max_delta": int(delta.max()),
                    }
                )
            else:
                matches += 1
        if i == e["decisions"]:
            break
        r = read(f / f"{i:02}-decision.json")
        assert r["robot"] == w.robot()
        a = r["action"]
        record = {
            "episode": f.name,
            "decision": i + 1,
            "tool": a["tool"],
            "x": "",
            "y": "",
            "surface": "",
            "target_visible_pixels": "",
            "target_distance_px": "",
            "hit": "",
            "g": "",
            "gap_after": r["after"]["finger_gap_mm"],
        }
        if a["tool"] in ("point", "move"):
            record["g"] = a["v"][-1]
        if a["tool"] in ("point", "look"):
            seg = get_camera_segmentation(sim, CAMS[0], N, N)
            x, y = [round(k * (N - 1) / 1000) for k in a["v"][:2]]
            geom = int(mujoco.mjtObj.mjOBJ_GEOM)
            mask = (seg[:, :, 0] == geom) & np.isin(seg[:, :, 1], ids)
            yy, xx = np.where(mask)
            typ, gid = map(int, seg[y, x])
            name = (
                instances.get(gid, sim.model.geom_id2name(gid) or "scene")
                if typ == geom
                else "other"
            )
            distance = (
                round(float(np.hypot(yy - y, xx - x).min()), 1) if yy.size else ""
            )
            record.update(
                x=x,
                y=y,
                surface=name,
                target_visible_pixels=len(yy),
                target_distance_px=distance,
                hit=int(mask[y, x]),
            )
        result.append(record)
        for step in r["steps"]:
            w.step(step["action"])
            assert w.robot() == step["measured"] and w.success == step["done"]
    assert w.success == e["success"] and w.t == e["steps"]
    print(
        f.name,
        "matched views",
        matches,
        "hits",
        sum(x["hit"] == 1 for x in result),
        "surfaces",
        sorted({x["surface"] for x in result}),
        flush=True,
    )
    return result


if __name__ == "__main__":
    root = Path(sys.argv[1])
    plan = read(root / "plan.json")
    suite = plan.get("suite", "libero_spatial")
    results = []
    for task, idx in plan["cases"]:
        for mode in ("base", "orbit"):
            f = root / episode(suite, task, idx, mode)
            assert (f / "end.json").exists()
            w = World(task, suite)
            try:
                results += replay_one(w, f)
            finally:
                w.close()
    with (root / "replay.csv").open("w", encoding="utf-8-sig", newline="") as fo:
        writer = csv.DictWriter(fo, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
