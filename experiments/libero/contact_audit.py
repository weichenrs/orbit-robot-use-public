"""Post-run, offline diagnostic. No model calls or policy imports that execute actions."""

import argparse
import csv
import math
from pathlib import Path

from libcheck import read
from libreplay import replay_one
from libworld import World
from protocols import episode


class ContactReplay(World):
    """Sample only at recorded control boundaries, after the original OSC step."""

    def start(self, idx):
        initial = super().start(idx)
        env = self.env.env
        predicate, self.target, _ = env.parsed_problem["goal_state"][0]
        if predicate.lower() != "on" or self.target not in env.objects_dict:
            raise ValueError("Expected a movable target in an On goal")
        self.body = env.obj_body_id[self.target]
        self.z0 = self.position()[2]
        self.samples = []
        return initial

    def position(self):
        return (self.env.sim.data.body_xpos[self.body] * 1000).tolist()

    def step(self, action):
        super().step(action)
        env = self.env.env
        gripper = env.robots[0].gripper
        obj = env.objects_dict[self.target]
        g = gripper.important_geoms
        pads = [
            env.check_contact(g[side + "_fingerpad"], obj.contact_geoms)
            for side in ("left", "right")
        ]
        if bool(env._check_grasp(gripper, obj)) != all(pads):
            raise ValueError("Fingerpad checks disagree with robosuite")
        xyz = self.position()
        self.samples.append(
            {
                "any_pad": any(pads),
                "both_pads": all(pads),
                "closing_both": all(pads) and action[-1] > 0,
                "rise_mm": xyz[2] - self.z0,
                "distance_mm": math.dist(self.robot()["eef_mm"], xyz),
            }
        )


def summary(name, samples):
    return {
        "episode": name,
        "steps": len(samples),
        **{
            key: sum(int(s[key]) for s in samples)
            for key in ("any_pad", "both_pads", "closing_both")
        },
        "max_rise_mm": round(max([0.0] + [s["rise_mm"] for s in samples]), 2),
        "min_eef_origin_mm": round(min(s["distance_mm"] for s in samples), 2)
        if samples
        else "",
    }


def run(root, out, report=None):
    if not __debug__:
        raise RuntimeError("Replay requires assertions")
    rows = []
    mismatches = [] if report else None
    plan = read(root / "plan.json")
    suite = plan.get("suite", "libero_spatial")
    for task, idx in plan["cases"]:
        for mode in ("base", "orbit"):
            f = root / episode(suite, task, idx, mode)
            w = ContactReplay(task, suite)
            try:
                replay_one(w, f, mismatches)
                row = summary(f.name, w.samples)
                rows.append(row)
                print(row, flush=True)
            finally:
                w.close()
    if mismatches:
        with report.open("x", encoding="utf8", newline="") as fo:
            writer = csv.DictWriter(fo, fieldnames=list(mismatches[0]))
            writer.writeheader()
            writer.writerows(mismatches)
        raise ValueError(
            f"{len(mismatches)} RGB frames mismatched, see {report}. No verified contact table written"
        )
    with out.open("x", encoding="utf8", newline="") as fo:
        writer = csv.DictWriter(fo, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument(
        "--report",
        type=Path,
        help="Record all RGB discrepancies before failing strict replay",
    )
    a = p.parse_args()
    run(a.root, a.out, a.report)
