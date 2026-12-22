"""Public paths shared with pending feature branches."""
import importlib
import json
import unittest
from pathlib import Path


class LayoutTest(unittest.TestCase):
    def test_original_imports_share_state(self):
        for package, names in {
            "orbit.simulation": ["engine"],
            "orbit.perception": ["can_pose", "vision"],
            "orbit.planning": ["planner", "task_plan"],
            "orbit.control": ["track"],
            "experiments": ["probe", "twin_probe", "compare"],
            "benchmarks": ["check", "trial"],
        }.items():
            for name in names:
                with self.subTest(module=name):
                    self.assertIs(importlib.import_module(name),
                                  importlib.import_module(f"{package}.{name}"))

    def test_runtime_files(self):
        import studio
        import check

        root = Path(__file__).resolve().parents[1]
        self.assertEqual(studio.ROOT, root)
        for name in ("index.html", "app.js", "render.js", "style.css", "three.js"):
            asset = studio.web_asset(name)
            self.assertEqual(asset, root / "web" / name)
            self.assertTrue(asset.is_file())
        layouts = json.loads((check.root / "layouts.json").read_text(encoding="utf-8"))
        self.assertEqual(len(layouts), 5)
