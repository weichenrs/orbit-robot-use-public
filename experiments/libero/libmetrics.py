"""Summarize official pair outcomes separately from offline, descriptive diagnostics."""

import csv
import itertools
import json
import sys
from collections import Counter
from pathlib import Path


def csvrows(p):
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def summarize(root):
    raw = csvrows(root / "pairs.csv")
    off = csvrows(root / "replay.csv")
    rows = []

    def same(x):
        return (x["tool"], tuple(x.get("v", [])))

    for r in raw:
        name = r["episode"]
        steps = [s for s in off if s["episode"] == name]
        assert len(steps) == int(r["decisions"])
        acts = [
            json.loads(p.read_bytes())["action"]
            for p in sorted((root / name).glob("*-decision.json"))
        ]
        clicks = [s for s in steps if s["tool"] == "point"]
        hits = [s for s in clicks if s["hit"] == "1"]
        assert len(clicks) == int(r["point"])
        row = dict(
            r,
            target_visible_clicks=sum(
                int(x["target_visible_pixels"]) > 0 for x in clicks
            ),
            target_hits=len(hits),
            first_surface=clicks[0]["surface"] if clicks else "",
            first_distance=clicks[0]["target_distance_px"] if clicks else "",
            close_events=sum(x["g"] == "1.0" or x["g"] == "1" for x in steps),
            longest_same_command=max(
                len(list(y)) for x, y in itertools.groupby(acts, key=same)
            ),
            repeated=sum(same(x) == same(y) for x, y in itertools.pairwise(acts)),
        )
        assert row["close_events"] == int(row["close"])
        print(
            name,
            "first",
            row["first_surface"],
            row["first_distance"],
            "hits",
            len(hits),
            "closes",
            r["close"],
            "repeat",
            row["repeated"],
            "longest",
            row["longest_same_command"],
        )
        rows.append(row)
    for mode in ("base", "orbit"):
        subset = [r for r in rows if r["mode"] == mode]
        sums = {
            k: sum(int(r[k]) for r in subset)
            if all(r[k] not in (None, "") for r in subset)
            else None
            for k in [
                "success",
                "steps",
                "decisions",
                "point",
                "target_visible_clicks",
                "target_hits",
                "close_events",
                "repeated",
                "invalid",
                "tokens",
            ]
        }
        print(
            mode,
            sums,
            "hit episodes",
            sum(bool(r["target_hits"]) for r in subset),
            "close episodes",
            sum(bool(r["close_events"]) for r in subset),
        )
        print(
            Counter(
                x["surface"]
                for x in off
                if x["episode"].endswith(mode) and x["tool"] == "point"
            )
        )
    with (root / "diagnostics.csv").open("w", encoding="utf-8-sig", newline="") as fo:
        w = csv.DictWriter(fo, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
