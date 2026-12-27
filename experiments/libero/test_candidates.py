"""Perception and selection checks without a model or network."""

import unittest

import numpy as np
from candidates import proposals, select, visible_items


class CandidateTests(unittest.TestCase):
    def test_projection_and_stable_ids(self):
        logits = np.array([[2.0, -2.0], [-4.0, -5.0], [0.0, 4.0]])
        boxes = np.array(
            [[0.7, 0.25, 0.2, 0.1], [0.05, 0.5, 0.6, 0.4], [0.1, 0.4, 0.4, 0.4]]
        )
        items = proposals(logits, boxes, {"0": "cup", "1": "chair"})
        self.assertEqual([item["label"] for item in items], ["chair", "cup"])
        self.assertEqual([item["id"] for item in items], [1, 2])
        self.assertEqual(items[0]["box"], [0, 200, 300, 600])
        self.assertEqual(select("choice", '{"id":2}', items), [700.0, 250.0])
        self.assertEqual(select("choice", '{"id":1}', items), [150.0, 400.0])

    def test_hide_labels_preserves_order_and_geometry(self):
        items = [
            {"id": i, "label": "chair", "box": [i, 2, 5, 6], "confidence": 0.78}
            for i in (1, 2)
        ]
        visible = visible_items(items, False)
        hidden = visible_items(items, True)
        self.assertEqual(hidden, [{"id": i, "box": [i, 2, 5, 6]} for i in (1, 2)])
        self.assertEqual(visible, [dict(o, label="chair") for o in hidden])
        self.assertIn("confidence", items[0])

    def test_no_match(self):
        items = [{"id": 1, "box": [0, 0, 50, 50]}]
        for raw in ("{}", '{"id":0}', '{"id":2}', '{"id":true}', "[]", "invalid"):
            self.assertEqual(select("choice", raw, items), [])
        self.assertEqual(select("choice", '{"id":1}', []), [])
        self.assertEqual(select("free", '{"uv":[1001,2]}', items), [])
        self.assertEqual(select("free", '{"uv":[0,1000]}', items), [0, 1000])

    def test_invalid_model_output(self):
        with self.assertRaises(ValueError):
            proposals(np.array([[np.nan, 0]]), np.zeros((1, 4)), {})

    def test_no_task_filter(self):
        boxes = np.array([[0.5, 0.55, 0.1, 0.1], [0.2, 0.3, 0.1, 0.1]])
        results = proposals(
            np.array([[1.0, 0.0], [0.4, 0.3]]), boxes, {"0": "truck", "1": "kite"}
        )
        self.assertEqual([r["label"] for r in results], ["truck", "truck"])


if __name__ == "__main__":
    unittest.main()
