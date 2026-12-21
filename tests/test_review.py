"""Synthetic tests for pair classification, inside points and original face IDs."""

import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@unittest.skipUnless(
    find_spec("igl") and find_spec("scipy"), "Requires libigl and scipy"
)
class ReviewTests(unittest.TestCase):
    def setUp(self):
        from ai_cloth.inspection.review import review

        self.review = review
        self.body = np.array([[-1, -1, 0], [1, -1, 0], [0, 1, 0], [0, 0, -1]], "f")
        self.t = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]])
        self.x = np.array(
            [
                [-2, -2, -0.25],
                [2, -2, -0.25],
                [0, 2, -0.25],
                [-0.5, 0, -1.5],
                [0.5, 0, -1.5],
                [0, 0, 0.5],
            ],
            "f",
        )

    def run_sample(self, layers, prim=(0, 1)):
        return self.review(
            self.x[None],
            np.arange(6).reshape(2, 3),
            self.body[None],
            self.t,
            np.array([25.25]),
            np.array(prim),
            np.array([3, 2, 1, 0]),
            np.array(layers),
        )[0]

    def test_faces_cross_body_with_all_points_outside(self):
        row = self.run_sample([1, 2])
        self.assertEqual(row["inside"], [])
        self.assertEqual(row["time"], 25.25)
        self.assertEqual({b for a, b in row["body"] if a == 0}, {0, 1, 2})
        self.assertEqual(row["between"], [[0, 1]])
        self.assertFalse(row["within"])

    def test_layers_independent_of_piece_connectivity(self):
        row = self.run_sample([2, 2], (1, 0))
        self.assertFalse(row["between"])
        self.assertEqual(row["within"], [[1, 0]])

    def test_inside_indices(self):
        self.x[3] = [0.0, 0.0, -0.1]
        row = self.run_sample([0, 0])
        self.assertEqual(row["inside"], [3])
        self.assertGreater(row["depth_mm"], 0)

    def test_invalid_face_map(self):
        for ids in [(0, -1), (0, 2), (0,), (0.0, 1.0)]:
            with self.assertRaises(ValueError):
                self.run_sample([1, 2], ids)
