"""Cross-platform adapter for the fixed upstream LIBERO environment. No action policy."""

import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMIT = "8f1084e3132a39270c3a13ebe37270a43ece2a01"
SRC = Path(os.getenv("LIBERO_ROOT", HERE / ("LIBERO-" + COMMIT))).resolve()
if not (SRC / "libero/libero/benchmark/__init__.py").is_file():
    raise RuntimeError(
        "Set LIBERO_ROOT to the pinned upstream checkout. See README.md."
    )
sys.path.insert(0, str(SRC))
cfg = HERE / ".local"
cfg.mkdir(exist_ok=True)
os.environ.update(
    LIBERO_CONFIG_PATH=str(cfg),
    MUJOCO_GL="glfw" if sys.platform == "win32" else os.getenv("MUJOCO_GL", "egl"),
    NUMBA_CACHE_DIR=str(cfg / "numba"),
    MPLCONFIGDIR=str(cfg / "mpl"),
)
root = SRC / "libero" / "libero"
paths = {
    k: (root / v).as_posix()
    for k, v in {
        "benchmark_root": ".",
        "assets": "assets",
        "bddl_files": "bddl_files",
        "init_states": "init_files",
        "datasets": ".",
    }.items()
}
(cfg / "config.yaml").write_text(json.dumps(paths), encoding="utf8")
import mujoco  # noqa: F401  (re-exported for offline replay)
import numpy as np
import torch
from PIL import Image

if sys.platform == "win32":
    # Robosuite 1.4.0 hardcodes a DLL path inside its own package and forces EGL.
    bind = Path(sys.prefix) / "Lib/site-packages/robosuite/utils/binding_utils.py"
    if (
        sys.prefix == sys.base_prefix
        or Path(sys.prefix).resolve() not in bind.resolve().parents
    ):
        raise RuntimeError("Use a dedicated virtual environment.")

    s = bind.read_text(encoding="utf8")
    changed = s.replace(
        'os.path.join(os.path.dirname(__file__), "mujoco.dll")',
        'os.path.join(os.path.dirname(mujoco.__file__), "mujoco.dll")',
    ).replace(
        "if macros.MUJOCO_GPU_RENDERING and",
        'if _SYSTEM != "Windows" and macros.MUJOCO_GPU_RENDERING and',
    )

    def replace_local(path, txt):
        tmp = path.with_suffix(".tmp")
        tmp.write_text(txt, encoding="utf8")
        tmp.replace(path)

    if changed != s:
        if not (HERE / ".venv").resolve() == Path(sys.prefix).resolve():
            raise RuntimeError(
                "Use experiments/libero/.venv for Windows compatibility fixes"
            )
        replace_local(bind, changed)
    macros = bind.parent.parent / "macros.py"
    src = macros.read_text(encoding="utf8")
    if 'FILE_LOGGING_LEVEL = "DEBUG"' in src:
        if (HERE / ".venv").resolve() != Path(sys.prefix).resolve():
            raise RuntimeError("Use experiments/libero/.venv")
        replace_local(
            macros,
            src.replace('FILE_LOGGING_LEVEL = "DEBUG"', "FILE_LOGGING_LEVEL = None"),
        )
from libero.libero import benchmark
from libero.libero.envs import OffScreenRenderEnv
from robosuite import macros
from robosuite.utils.camera_utils import get_camera_transform_matrix, get_real_depth_map

assert macros.IMAGE_CONVENTION == "opengl"
N = 384
CAMS = ("agentview", "robot0_eye_in_hand")


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


class World:
    def __init__(self, task, suite_name="libero_spatial"):
        if suite_name not in {"libero_spatial", "libero_goal"}:
            raise ValueError("Unsupported suite")
        suite = benchmark.get_benchmark_dict()[suite_name]()
        self.goal = suite.get_task(task).language
        with torch.serialization.safe_globals(
            [
                np.core.multiarray._reconstruct,
                np.ndarray,
                np.dtype,
                type(np.dtype("float64")),
                type(np.dtype("float32")),
            ]
        ):
            self.states = suite.get_task_init_states(task)
        self.env = OffScreenRenderEnv(
            bddl_file_name=suite.get_task_bddl_file_path(task),
            camera_names=list(CAMS),
            camera_heights=N,
            camera_widths=N,
            camera_depths=True,
        )

    def start(self, j):
        self.env.seed(0)
        self.env.reset()
        state = self.states[j]
        self.obs = self.env.set_init_state(state)
        assert not self.env.check_success()
        for _ in range(10):
            self.obs, _, done, _ = self.env.step([0.0] * 6 + [-1.0])
            assert not done
        self.t = 0
        self.success = False
        return [digest(state), digest(self.env.get_sim_state())]

    def step(self, action):
        assert not self.success and self.t < 220
        self.obs, _, done, _ = self.env.step(action)
        self.t += 1
        self.success = bool(done)
        if self.success:
            assert self.env.check_success()

    def robot(self):
        o = self.obs
        return {
            "eef_mm": np.round(o["robot0_eef_pos"] * 1000, 1).tolist(),
            "finger_gap_mm": round(float(np.ptp(o["robot0_gripper_qpos"]) * 1000), 1),
        }

    def capture(self, folder, i):
        for j, c in enumerate(CAMS):
            im = self.obs[c + "_image"][::-1]
            Image.fromarray(im).save(folder / f"{i:02}-{j}.png")
        sim = self.env.sim
        depth = get_real_depth_map(sim, self.obs["agentview_depth"][::-1, :, 0])
        mat = np.linalg.inv(get_camera_transform_matrix(sim, "agentview", N, N))
        np.savez_compressed(folder / f"{i:02}-depth.npz", depth=depth, mat=mat)
        return self.robot()

    def close(self):
        self.env.close()


def project(file, uv):
    with np.load(file) as d:
        u, v = np.rint(np.asarray(uv) * (N - 1) / 1000).astype(int)
        z = float(d["depth"][v, u])
        pt = d["mat"] @ np.array([u * z, v * z, z, 1.0])
        return np.round(pt[:3] * 1000, 1).tolist()


if __name__ == "__main__":
    w = World(2)
    try:
        print(w.goal, len(w.states))
        for _ in range(2):
            print(
                w.start(49),
                w.capture(cfg, 0),
                project(cfg / "00-depth.npz", [500, 500]),
            )
    finally:
        w.close()
