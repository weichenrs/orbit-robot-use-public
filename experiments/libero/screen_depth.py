"""Does local GG-CNN2 refinement preserve the instance chosen by the VLM?
predict reads publicly reproducible depth and responses only. score is offline.
"""

import argparse
import csv
from pathlib import Path

import numpy as np
from candidates import identifier, save, select
from grasp_depth import create, finish, predict
from libcheck import read, sha
from PIL import Image
from spatial import plan

RADIUS_MM = 40
MODES = ("main", "tagged")


def points(depth, mat):
    v, u = np.indices(depth.shape)
    rays = np.stack([u * depth, v * depth, depth, np.ones_like(depth)], axis=-1)
    return (rays @ mat.T)[..., :3] * 1000


def refine(uv, xyz, quality):
    if not uv:
        return [], None
    h, w = quality.shape
    if (
        xyz.shape != (h, w, 3)
        or not np.isfinite(xyz).all()
        or not np.isfinite(quality).all()
    ):
        raise ValueError("Invalid projection")
    x, y = np.rint(np.asarray(uv) * [w - 1, h - 1] / 1000).astype(int)
    dist = np.linalg.norm(xyz - xyz[y, x], axis=2)
    masked = np.where(dist <= RADIUS_MM, quality, -np.inf)
    v, u = np.unravel_index(np.argmax(masked), masked.shape)
    return [1000 * float(u) / (w - 1), 1000 * float(v) / (h - 1)], round(
        float(dist[v, u]), 2
    )


def propose(root, out, archive, provider):
    design = plan("cameras")
    if read(root / "plan.json") != design:
        raise ValueError("Use the camera-order protocol")
    out.mkdir(parents=True)
    session = create(archive, provider, out)
    for t, j in design["cases"]:
        f = root / identifier(t, j)
        path = f / "00-depth.npz"
        with np.load(path) as d:
            depth = d["depth"]
            xyz = points(depth, d["mat"])
        q, _, _ = predict(session, depth)
        height, width = depth.shape
        quality = np.asarray(
            Image.fromarray(q).resize((width, height), Image.Resampling.BILINEAR)
        )
        row = {"depth": sha(path), "radius_mm": RADIUS_MM}
        for mode in MODES:
            raw = read(f / (mode + ".json"))["raw"]
            uv = select("free", raw, [])
            point, dist = refine(uv, xyz, quality)
            row[mode] = {"original": uv, "result": point, "change_mm": dist}
        save(out / (f.name + ".json"), row)
    counts = finish(session, provider)
    save(out / "providers.json", counts)
    print(counts, flush=True)


def score(root, out):
    from libworld import CAMS, N, World, mujoco
    from robosuite.utils.camera_utils import (
        get_camera_segmentation,
        get_camera_transform_matrix,
        get_real_depth_map,
    )
    from score_candidates import classify

    if not read(out / "providers.json") or read(root / "plan.json") != plan("cameras"):
        raise ValueError("Missing execution metadata or incorrect plan")
    records = []
    for t in range(10):
        w = World(t)
        try:
            for case, j in plan("cameras")["cases"]:
                if case != t:
                    continue
                f = root / identifier(t, j)
                data = read(out / (f.name + ".json"))
                start = read(f / "start.json")
                if (
                    w.start(j) != start["initial"]
                    or w.goal != start["goal"]
                    or w.robot() != start["robot"]
                ):
                    raise ValueError("Mismatched start")
                for i, cam in enumerate(CAMS):
                    with Image.open(f / f"00-{i}.png") as im:
                        np.testing.assert_array_equal(
                            w.obs[cam + "_image"][::-1], np.array(im)
                        )
                sim = w.env.sim
                path = f / "00-depth.npz"
                if data["depth"] != sha(path) or data["radius_mm"] != RADIUS_MM:
                    raise ValueError("Depth input or radius changed")
                with np.load(path) as d:
                    np.testing.assert_array_equal(
                        get_real_depth_map(sim, w.obs[CAMS[0] + "_depth"][::-1, :, 0]),
                        d["depth"],
                    )
                    np.testing.assert_array_equal(
                        np.linalg.inv(get_camera_transform_matrix(sim, CAMS[0], N, N)),
                        d["mat"],
                    )
                seg = get_camera_segmentation(sim, CAMS[0], N, N)
                names = w.env.env.model.geom_ids_to_instances
                obj = w.env.env.parsed_problem["goal_state"][0][1]
                ids = [g for g, v in names.items() if v == obj]
                if not ids:
                    raise ValueError("No instance ID")
                mask = (seg[:, :, 0] == int(mujoco.mjtObj.mjOBJ_GEOM)) & np.isin(
                    seg[:, :, 1], ids
                )
                for mode in MODES:
                    item = data[mode]
                    if (
                        select("free", read(f / (mode + ".json"))["raw"], [])
                        != item["original"]
                    ):
                        raise ValueError("Response changed")
                    record = {
                        "case": f.name,
                        "mode": mode,
                        "change_mm": item["change_mm"],
                    }
                    for key in ("original", "result"):
                        record[key] = classify(item[key], mask, seg, names, obj)
                    records.append(record)
                print(f.name, flush=True)
        finally:
            w.close()
    with (out / "screen.csv").open("x", encoding="utf8", newline="") as fo:
        writer = csv.DictWriter(fo, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["predict", "score"])
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--archive", type=Path)
    p.add_argument("--provider", default="DmlExecutionProvider")
    a = p.parse_args()
    if a.stage == "predict":
        if not a.archive:
            p.error("Pass --archive")
        propose(a.root, a.out, a.archive, a.provider)
    else:
        score(a.root, a.out)
