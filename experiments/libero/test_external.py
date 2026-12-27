"""Contract tests with no models, simulation or downloads."""

import csv
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from external import MODELS, arguments, extract
from external_report import FIELDS, check_log, rows, video_length


class ExternalTests(unittest.TestCase):
    def test_published_act_settings(self):
        for name in ("20k", "100k"):
            args = arguments(name, Path("model"), Path("run"), "libero_goal", [0], 10)
            for option in (
                "--policy.device=cuda",
                "--policy.n_action_steps=10",
                "--seed=1000",
                "--eval.n_episodes=10",
                "--eval.batch_size=1",
                "--env.task_ids=[0]",
            ):
                self.assertIn(option, args)
            with self.assertRaises(ValueError):
                arguments(name, Path("model"), Path("run"), "libero_goal", [1], 10)

    def test_smol_original_camera_names(self):
        args = arguments(
            "smol", Path("model"), Path("run"), "libero_spatial", [2, 5], 1
        )
        self.assertIn("--env.task_ids=[2,5]", args)
        self.assertIn(
            '"observation.images.image2":"observation.images.camera2"', args[-1]
        )

    def test_counts_failures_and_rejects_missing_results(self):
        report = {
            "per_task": [
                {
                    "task_group": "libero_goal",
                    "task_id": 0,
                    "metrics": {"successes": [False, True]},
                }
            ]
        }
        self.assertEqual(extract(report, "libero_goal", [0], 2), {0: [0, 1]})
        with self.assertRaises(ValueError):
            extract(report, "libero_goal", [0, 1], 2)
        with self.assertRaises(ValueError):
            extract(report, "libero_goal", [0], 3)
        report["per_task"][0]["metrics"]["successes"] = [True, None]
        with self.assertRaises(ValueError):
            extract(report, "libero_goal", [0], 2)

    def test_xvla_recipe(self):
        args = arguments(
            "xvla", Path("model"), Path("run"), "libero_spatial", [2, 5], 1
        )
        for flag in (
            "--env.control_mode=absolute",
            "--env.episode_length=800",
            "--seed=142",
        ):
            self.assertIn(flag, args)

    def test_export_rejects_bad_aggregates_and_reward_disagreement(self):
        meta = {
            "model": MODELS["100k"],
            "suite": "libero_goal",
            "tasks": [0],
            "count": 2,
            "seed": 1000,
        }
        metrics = {"max_rewards": [1.0, 0.0], "successes": [True, False]}
        info = {
            "per_task": [
                {"task_id": 0, "task_group": "libero_goal", "metrics": metrics}
            ],
            "overall": {"n_episodes": 2, "pc_success": 50.0},
        }
        self.assertEqual(
            rows(meta, info)[1], ("100k", "libero_goal", 0, 1, 1000, 0, 0.0)
        )
        info["overall"]["pc_success"] = 100
        with self.assertRaises(ValueError):
            rows(meta, info)
        info["overall"]["pc_success"] = 50
        metrics["max_rewards"][1] = 1
        with self.assertRaises(ValueError):
            rows(meta, info)

    def test_exclude_incomplete_or_partial_loads(self):
        with TemporaryDirectory() as folder:
            log = Path(folder) / "local.log"
            for content in (
                b"loading",
                b"Missing key(s) when loading model: [x]\nEnd of eval",
                b"Unexpected key(s) when loading model: [y]\nEnd of eval",
            ):
                log.write_bytes(content)
                with self.assertRaises(ValueError):
                    check_log(log)
            log.write_bytes(b"INFO End of eval\n")
            check_log(log)

    def test_long_suite_keeps_upstream_action_modes(self):
        for policy in ("xvla", "smol"):
            args = arguments(
                policy, Path("weights"), Path("run"), "libero_10", [0, 1], 1
            )
            self.assertIn("--env.task=libero_10", args)
            self.assertEqual("--env.control_mode=absolute" in args, policy == "xvla")
        for policy in ("20k", "100k", "diffusion"):
            with self.assertRaises(ValueError):
                arguments(policy, Path("weights"), Path("run"), "libero_10", [0], 1)

    def test_recorder_checks_declared_video_length(self):
        row = ("smol", "libero_goal", 0, 0, 1000, 1, 1.0)
        with TemporaryDirectory() as folder, patch.dict(sys.modules, cv2=MagicMock()):
            base = Path(folder)
            with self.assertRaises(ValueError):
                video_length(base, row)
            video = base / "videos/libero_goal_0/eval_episode_0.mp4"
            video.parent.mkdir(parents=True)
            video.touch()
            capture = sys.modules["cv2"].VideoCapture.return_value
            capture.get.return_value = 2
            capture.grab.side_effect = [True, True, False]
            self.assertEqual(video_length(base, row), 2)
            capture.grab.side_effect = [True, False]
            with self.assertRaises(ValueError):
                video_length(base, row)
            self.assertEqual(capture.release.call_count, 2)

    def test_object_suite(self):
        for model in ("smol", "xvla"):
            opts = arguments(
                model, Path("weights"), Path("out"), "libero_object", list(range(10)), 1
            )
            self.assertIn("--env.task=libero_object", opts)
        with self.assertRaises(ValueError):
            arguments(
                "diffusion", Path("weights"), Path("out"), "libero_object", [0], 1
            )

    def test_published_coverage_is_complete_and_unique(self):
        file = Path(__file__).with_name("external.csv")
        expected = set()
        for key in ("100k", "20k"):
            expected.update((key, "libero_goal", 0, i) for i in range(10))
        for suite in ("libero_goal", "libero_spatial", "libero_object", "libero_10"):
            for key in ("smol", "xvla"):
                expected.update((key, suite, i, 0) for i in range(10))
        expected.update(("diffusion", "libero_goal", i, 0) for i in range(10))
        expected.update(("smol", "libero_goal", 0, i) for i in range(1, 10))
        expected.update(
            ("smol", "libero_spatial", idx, i) for idx in (2, 5) for i in (1, 2)
        )
        with file.open(encoding="utf8", newline="") as stream:
            data = csv.reader(stream)
            self.assertEqual(next(data), [*FIELDS, "video_frames"])
            for key, suite, idx, i, seed, win, reward, frames in data:
                expected.remove((key, suite, int(idx), int(i)))
                self.assertEqual(seed, "142" if key == "xvla" else "1000")
                self.assertIn(win, ("0", "1"))
                self.assertEqual(float(reward), int(win))
                limit = (
                    800
                    if key == "xvla"
                    else {"libero_10": 520, "libero_goal": 300}.get(suite, 280)
                )
                self.assertTrue(0 < int(frames) <= limit)
        self.assertFalse(expected)
