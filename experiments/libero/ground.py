"""Development probe, not a task success test. No motor actions."""

import json
from pathlib import Path

from libagent import image_part, infer, packet, parse


def sample(client, folder):
    from libworld import World

    folder.mkdir()
    (folder / "config.json").write_text(
        json.dumps({"model": client.model, "profile": client.profile}), encoding="utf8"
    )
    for i, (task, idx) in enumerate([(2, 2), (5, 2), (2, 3), (5, 3)]):
        case = folder / f"s{task + 1:02}-i{idx:02}"
        case.mkdir()
        world = World(task)
        try:
            init = world.start(idx)
            robot = world.capture(case, 0)
            goal = world.goal
        finally:
            world.close()
        parts = packet(goal, [], robot, "base", 0)
        for mode in ["action", "locate"] if i in (0, 3) else ["locate", "action"]:
            if mode == "action":
                reply = infer(client, case, parts)
            else:
                content = [
                    p
                    if p["type"] == "text"
                    else image_part((case / p["file"]).read_bytes())
                    for p in parts
                ]
                reply = client.request(
                    'You see the main view and then the wrist view. Locate the object to manipulate in the main view based on the task. Return JSON {"uv":[u,v]} normalized 0..1000, origin top-left, u right, v down. Use an empty list if unsure.',
                    content,
                )
            raw = reply["choices"][0]["message"]["content"]
            try:
                if mode == "action":
                    a = parse(raw)
                    uv = a["v"][:2] if a["tool"] == "point" else []
                else:
                    uv = json.loads(raw)["uv"]
                if (
                    not isinstance(uv, list)
                    or len(uv) != 2
                    or not all(type(x) in (int, float) and 0 <= x <= 1000 for x in uv)
                ):
                    uv = []
            except (ValueError, KeyError, TypeError):
                uv = []
            result = {
                "task": task,
                "idx": idx,
                "initial": init,
                "mode": mode,
                "uv": uv,
                "raw": raw,
                "model": reply.get("model"),
                "usage": reply.get("usage"),
            }
            (case / (mode + ".json")).write_text(json.dumps(result), encoding="utf8")
            print(case.name, mode, uv, flush=True)


def score(folder):
    """Offline only. No client, observations verified before rendering labels."""
    import csv

    from libworld import CAMS, Image, N, World, mujoco, np
    from robosuite.utils.camera_utils import get_camera_segmentation

    records = []
    cases = sorted(folder.glob("s*-i*"))
    assert len(cases) == 4
    for path in cases:
        action, locate = [
            json.loads((path / (m + ".json")).read_bytes())
            for m in ("action", "locate")
        ]
        w = World(action["task"])
        try:
            assert w.start(action["idx"]) == action["initial"] == locate["initial"]
            for j, cam in enumerate(CAMS):
                assert np.array_equal(
                    w.obs[cam + "_image"][::-1],
                    np.array(Image.open(path / f"00-{j}.png")),
                )
            seg = get_camera_segmentation(w.env.sim, CAMS[0], N, N)
            names = w.env.env.model.geom_ids_to_instances
            obj = w.env.env.parsed_problem["goal_state"][0][1]
            ids = [g for g, label in names.items() if label == obj]
            mask = (seg[:, :, 0] == int(mujoco.mjtObj.mjOBJ_GEOM)) & np.isin(
                seg[:, :, 1], ids
            )
            y, x = np.where(mask)
            assert len(x) > 0
            for row in (action, locate):
                uv = row["uv"]
                distance = ""
                if uv:
                    u, v = np.rint(np.asarray(uv) * (N - 1) / 1000).astype(int)
                    distance = round(float(np.hypot(y - v, x - u).min()), 1)
                records.append(
                    {
                        "case": path.name,
                        "mode": row["mode"],
                        "valid": int(bool(uv)),
                        "hit": int(distance == 0),
                        "distance_px": distance,
                    }
                )
        finally:
            w.close()
    with (folder / "score.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(records)


if __name__ == "__main__":
    import sys

    score(Path(sys.argv[1]))
