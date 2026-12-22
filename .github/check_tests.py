"""Fail CI on incomplete coverage. Run from the repository root."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
loader = unittest.defaultTestLoader
if sys.argv[1:] == ["fast"]:
    suite = loader.loadTestsFromNames(["test_instance_lab", "test_task_plan", "test_transport"])
elif sys.argv[1:] == ["full"]:
    suite = loader.discover(".")
else:
    raise SystemExit("usage: python .github/check_tests.py fast|full")

suite.addTests(loader.loadTestsFromName("test_trial_summary"))
result = unittest.TextTestRunner(verbosity=2).run(suite)
if not result.testsRun or result.skipped:
    raise SystemExit(f"Incomplete coverage: ran {result.testsRun}, skipped {len(result.skipped)}")
sys.exit(not result.wasSuccessful())
