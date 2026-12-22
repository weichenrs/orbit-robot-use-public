import json
import unittest
from pathlib import Path

from check_trial import verify


class SummaryTest(unittest.TestCase):
    def test_reference_and_corruption(self):
        rows = json.loads(Path("evidence/final/summary.json").read_text(encoding="utf8"))
        verify(rows)
        for i, row in enumerate(rows):
            with self.subTest(case=row["case"]), self.assertRaises(ValueError):
                verify(rows[:i] + [dict(row, err="unexpected")] + rows[i+1:])
        for invalid in (rows[:-1], rows + rows[:1]):
            with self.assertRaises(ValueError):
                verify(invalid)


if __name__ == "__main__":
    unittest.main()
