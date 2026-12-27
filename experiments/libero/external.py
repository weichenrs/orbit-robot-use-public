"""Run published policies with LeRobot's own evaluator. No Orbit control imports."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
from pathlib import Path

MODELS = {
    "20k": (
        "AmberHyunKIM/act_libero_goal_task0_20k",
        "088412b44893438ca0705a9c4d76dd01841d3103",
        "4c87f599a3f6da50f3ca18222fbf300e32cd818c2870cb813c7ecf3c14058796",
    ),
    "100k": (
        "AmberHyunKIM/act_libero_goal_task0",
        "4db937e8de09123dd9b5707ab7704710000b5f25",
        "7160d58f81a113b8ada50e70fa5fb2d84bd4fbdad2d32d0e4be018869ce9e041",
    ),
    "smol": (
        "lerobot/smolvla_libero",
        "1611e7bf8e0769ca05e39c7604fdee32a96dd82d",
        "9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8",
    ),
    "diffusion": (
        "iFaz/diffusion-libero_goal-seed3-15000",
        "895e12782989c939cc2fa7e9450237560f406fd3",
        "2292bd36050999fa78d2805f2dcc0f216bdbc765f0197ad7290b91a95d10bb7c",
    ),
    "xvla": (
        "lerobot/xvla-libero",
        "8e6aeef01f634f5d3b5be4340328f19cc2c25a65",
        "2a0e29448111df56b9485cb1f964db799205794c49baeda48ef960589ce649ab",
    ),
    "bart": (
        "facebook/bart-large",
        "cb48c1365bd826bd521f650dc2e0940aee54720c",
        "847bbeab6174d66a88898f729d52fa8d355fafe1bea101cf960dd404581df70e",
    ),
    "vlm": (
        "HuggingFaceTB/SmolVLM2-500M-Video-Instruct",
        "4cde9d208e19519c36917aa170fffc7e381aa0ad",
        "b9bfd456c9472c0acd5719d6e514c4b859891af205ee1a736552fd3497b8b0c3",
    ),
}
POLICIES = ("20k", "100k", "smol", "diffusion", "xvla")
AUX = {"smol": "vlm", "xvla": "bart"}
CAMERAS = {
    "observation.images.image": "observation.images.camera1",
    "observation.images.image2": "observation.images.camera2",
}


def check(path, key):
    filename = "tokenizer.json" if key == "bart" else "model.safetensors"
    with (path / filename).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != MODELS[key][2]:
            raise ValueError("Checkpoint hash mismatch: " + key)


def prepare(root, key):
    from huggingface_hub import snapshot_download

    for name in [AUX[key], key] if key in AUX else [key]:
        repo, rev, _ = MODELS[name]
        folder = root / name
        snapshot_download(
            repo_id=repo,
            revision=rev,
            local_dir=folder,
            allow_patterns=["*.json", "*.txt"]
            if name == "bart"
            else ["*.json", "*.txt", "*.safetensors"],
            ignore_patterns=["*/*"],
        )
        check(folder, name)
    stage(root, key)


def stage(root, key):
    """Make derived local config copies, never change the original downloads."""
    import shutil

    dest = root / "weights" / key
    dest.mkdir(exist_ok=False, parents=True)
    for path in (root / key).iterdir():
        if path.suffix == ".safetensors":
            try:
                os.link(path, dest / path.name)
            except OSError:
                shutil.copyfile(path, dest / path.name)
        elif path.suffix == ".json":
            data = json.loads(path.read_bytes())
            if path.name == "config.json" and data.get("pretrained_revision") is None:
                data.pop("pretrained_revision", None)
            text = json.dumps(data, indent=2)
            if key in AUX:
                text = text.replace(
                    MODELS[AUX[key]][0], (root / AUX[key]).resolve().as_posix()
                )
            (dest / path.name).write_text(text, encoding="utf8")


def arguments(key, weights, output, suite, tasks, count):
    if suite not in ("libero_goal", "libero_spatial", "libero_10") or (
        key == "diffusion" and suite != "libero_goal"
    ):
        raise ValueError("Suite outside the selected checkpoint protocol")
    if key in ("20k", "100k") and (suite != "libero_goal" or tasks != [0]):
        raise ValueError("Single-task ACT checkpoint requires Goal task index 0")
    if (
        count < 1
        or not tasks
        or len(set(tasks)) != len(tasks)
        or any(i not in range(10) for i in tasks)
    ):
        raise ValueError("Invalid episodes or task IDs")
    args = [
        f"--policy.path={weights}",
        "--policy.device=cuda",
        "--env.type=libero",
        f"--env.task={suite}",
        "--env.task_ids=" + json.dumps(tasks, separators=(",", ":")),
        "--eval.batch_size=1",
        f"--eval.n_episodes={count}",
        "--seed=142" if key == "xvla" else "--seed=1000",
        f"--output_dir={output}",
    ]
    if key in ("20k", "100k"):
        args.append("--policy.n_action_steps=10")
    if key == "smol":
        args.append("--rename_map=" + json.dumps(CAMERAS, separators=(",", ":")))
    if key == "xvla":
        args.extend(["--env.control_mode=absolute", "--env.episode_length=800"])
    return args


def run(root, key, out, suite, tasks, count):
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required for this reproduction")
    weights = (root / "weights" / key).resolve()
    check(weights, key)
    if key in AUX:
        check(root / AUX[key], AUX[key])
    cmd = arguments(key, weights, out.resolve(), suite, tasks, count)
    versions = {
        name: importlib.metadata.version(name)
        for name in (
            "torch",
            "torchvision",
            "lerobot",
            "hf-libero",
            "robosuite",
            "mujoco",
            "gymnasium",
        )
    }
    out.mkdir(parents=True)
    meta = {
        "model": MODELS[key],
        "device": torch.cuda.get_device_name(),
        "versions": versions,
        "conditions": [
            arg
            for arg in cmd
            if not arg.startswith(("--policy.path=", "--output_dir="))
        ],
        "suite": suite,
        "tasks": tasks,
        "count": count,
        "seed": 142 if key == "xvla" else 1000,
    }
    (out / "manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf8")
    print(meta, flush=True)
    with (out / "local.log").open("xb") as log:
        subprocess.run(
            [sys.executable, "-B", "-u", "-m", "lerobot.scripts.lerobot_eval", *cmd],
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    info = json.loads((out / "eval_info.json").read_bytes())
    outcomes = extract(info, suite, tasks, count)
    print(outcomes, flush=True)


def extract(info, suite, tasks, count):
    rows = {}
    for result in info["per_task"]:
        idx = result["task_id"]
        if result["task_group"] != suite or idx not in tasks or idx in rows:
            raise ValueError("Unexpected task")
        wins = result["metrics"]["successes"]
        if len(wins) != count or any(type(v) is not bool for v in wins):
            raise ValueError("Missing or invalid episode verdict")
        rows[idx] = [int(v) for v in wins]
    if set(rows) != set(tasks):
        raise ValueError("Incomplete evaluation")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["prepare", "run"])
    p.add_argument("key", choices=POLICIES)
    p.add_argument("--root", type=Path, default=Path(".local/external"))
    p.add_argument("--out", type=Path)
    p.add_argument(
        "--suite",
        choices=["libero_spatial", "libero_goal", "libero_10"],
        default="libero_goal",
    )
    p.add_argument("--tasks", type=int, nargs="+", default=[0])
    p.add_argument("--episodes", type=int, default=10)
    a = p.parse_args()
    if a.stage == "prepare":
        prepare(a.root, a.key)
    elif not a.out:
        p.error("--out required")
    else:
        run(a.root, a.key, a.out, a.suite, a.tasks, a.episodes)
