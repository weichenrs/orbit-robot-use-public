"""Check upstream LIBERO verdicts and export a path-free, episode-level CSV."""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

from external import MODELS, POLICIES, arguments, extract

FIELDS = (
    "policy",
    "suite",
    "task_id",
    "episode",
    "start_seed",
    "success",
    "max_reward",
)


def rows(meta, info):
    key = next((k for k in POLICIES if tuple(meta["model"]) == MODELS[k]), None)
    if key is None:
        raise ValueError("Unknown model or revision")
    suite, tasks, count = meta["suite"], meta["tasks"], meta["count"]
    flags = arguments(key, Path("weights"), Path("run"), suite, tasks, count)
    if f"--seed={meta['seed']}" not in flags:
        raise ValueError("Seed mismatch")
    wins = extract(info, suite, tasks, count)
    result = []
    for task in info["per_task"]:
        idx = task["task_id"]
        rewards = task["metrics"]["max_rewards"]
        for i, (win, r) in enumerate(zip(wins[idx], rewards, strict=True)):
            if type(r) not in (float, int) or r != win:
                raise ValueError("Check benchmark reward vs success before reporting")
            result.append((key, suite, idx, i, meta["seed"], win, r))
    overall = info["overall"]
    if overall["n_episodes"] != len(result) or not math.isclose(
        overall["pc_success"],
        100 * sum(row[-2] for row in result) / len(result),
        abs_tol=1e-5,
    ):
        raise ValueError("Upstream aggregate mismatch")
    return result


def check_log(path):
    # A valid JSON file can outlive a failed run. LeRobot loads some policies
    # non-strictly, so a nominal exit alone cannot rule out missing tensors.
    with path.open("rb") as f:
        complete = False
        for line in f:
            if (
                b"key(s) when loading model:" in line
                or b"Traceback (most recent call last)" in line
            ):
                raise ValueError("Check the upstream log before counting episodes")
            if b"End of eval" in line:
                complete = True
    if not complete:
        raise ValueError("Upstream evaluation did not finish")


def collect(dirs):
    table = {}
    for d in dirs:
        check_log(d / "local.log")
        meta = json.loads((d / "manifest.json").read_bytes())
        info = json.loads((d / "eval_info.json").read_bytes())
        for row in rows(meta, info):
            ident = row[:5]
            if ident in table:
                raise ValueError(
                    "Duplicate episode. Keep repeats and preflights separate."
                )
            table[ident] = row
    return sorted(table.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", nargs="+", type=Path)
    opts = parser.parse_args()
    data = collect(opts.folders)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(FIELDS)
    writer.writerows(data)
