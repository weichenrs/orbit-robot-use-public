"""Configure a project-local LeRobot --target install for offline LIBERO runs."""

import argparse
import json
import os
import shutil
from pathlib import Path


def setup(root, upstream):
    deps = root / "deps"
    if (
        not (deps / "robosuite-1.4.0.dist-info").is_dir()
        or not (deps / "hf_libero-0.1.5.dist-info").is_dir()
    ):
        raise ValueError(
            "Expected isolated robosuite 1.4.0 and hf-libero 0.1.5 in deps"
        )
    bench = deps / "libero/libero"
    source = upstream / "libero/libero/assets"
    if not (bench / "assets").exists():
        shutil.copytree(source, bench / "assets")

    changes = {
        "macros.py": [('FILE_LOGGING_LEVEL = "DEBUG"', "FILE_LOGGING_LEVEL = None")]
    }
    if os.name == "nt":
        changes["utils/binding_utils.py"] = [
            (
                'os.path.join(os.path.dirname(__file__), "mujoco.dll")',
                'os.path.join(os.path.dirname(mujoco.__file__), "mujoco.dll")',
            ),
            (
                "if macros.MUJOCO_GPU_RENDERING and",
                'if _SYSTEM != "Windows" and macros.MUJOCO_GPU_RENDERING and',
            ),
        ]
    for name, edits in changes.items():
        p = deps / "robosuite" / name
        original = updated = p.read_text(encoding="utf8")
        for old, new in edits:
            if new not in updated:
                if updated.count(old) != 1:
                    raise ValueError(f"Unexpected source in {name}")
                updated = updated.replace(old, new)
        if original != updated:
            # Replace the directory entry, protecting any installation-cache hardlinks.
            tmp = p.with_suffix(".tmp")
            with tmp.open("x", encoding="utf8") as f:
                f.write(updated)
            tmp.replace(p)

    config = root / "config/config.yaml"
    config.parent.mkdir(exist_ok=True)
    dirs = {
        "benchmark_root": ".",
        "assets": "assets",
        "bddl_files": "bddl_files",
        "init_states": "init_files",
        "datasets": "datasets",
    }
    data = {k: (bench / v).resolve().as_posix() for k, v in dirs.items()}
    if not config.exists():
        with config.open("x", encoding="utf8") as f:
            json.dump(data, f)
    elif json.loads(config.read_bytes()) != data:
        raise ValueError("Existing LIBERO config differs. Use a fresh directory.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "upstream", type=Path, help="Checkout of the pinned original LIBERO repository"
    )
    p.add_argument("--root", type=Path, default=Path(".local/external"))
    a = p.parse_args()
    setup(a.root, a.upstream)
