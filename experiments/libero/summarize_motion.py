"""Merge the offline audits for a single experiment, without requests or raw data."""

import argparse
import csv
from pathlib import Path

from libmetrics import csvrows


def summarize(root, out):
    outcomes = csvrows(root / "diagnostics.csv")
    replay = csvrows(root / "replay.csv")
    physical = csvrows(root / "contacts.csv")
    if len(outcomes) != len(physical) or len({r["episode"] for r in outcomes}) != len(
        outcomes
    ):
        raise ValueError("Unexpected episode count")
    rows = []
    for r, c in zip(outcomes, physical, strict=True):
        if (r["episode"], r["steps"]) != (c["episode"], c["steps"]):
            raise ValueError("Mismatched contact and outcome rows")
        decisions = [s for s in replay if s["episode"] == r["episode"]]
        if len(decisions) != int(r["decisions"]):
            raise ValueError("Incomplete replay")
        public = {
            k: r[k]
            for k in (
                "episode",
                "success",
                "decisions",
                "steps",
                "point",
                "close",
                "invalid",
                "tokens",
                "first_difference",
                "first_distance",
                "target_hits",
                "repeated",
                "longest_same_command",
            )
        }
        if any(s["tool"] == "look" for s in replay):
            public["look_hit"] = (
                decisions[0]["hit"] if decisions[0]["tool"] == "look" else ""
            )
        public["gripper_pixels"] = sum(
            s["tool"] == "point" and s["surface"] == "PandaGripper0" for s in decisions
        )
        for key in (
            "any_pad",
            "both_pads",
            "closing_both",
            "max_rise_mm",
            "min_eef_origin_mm",
        ):
            public[key] = c[key]
        rows.append(public)
    with out.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    summarize(a.root, a.out)
