"""Synthetic seams and independent contact diagnostics."""

import importlib.util
import unittest

import numpy as np
from test_contacts import V, T, F, X
from ai_cloth.solver.stitches import validate_stitches


class StitchTests(unittest.TestCase):
    def test_constraints(self):
        pin = np.array([False, False, True, True])
        validate_stitches(
            np.array([[3, 0, 0], [3, 1, 2]]), np.array([0, 0.5]), pin, F, 10
        )
        for ids, ratios in [
            ([[3, 0, 0], [0, 3, 3]], [0, 0]),
            ([[3, 0, 1], [3, 1, 0]], [0.25, 0.75]),
            ([[0, 1, 3]], [0.5]),
            ([[3, 1, 2]], [1.2]),
            ([[3, 2, 2]], [0]),
            ([[4, 0, 0]], [0]),
        ]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                validate_stitches(np.array(ids), np.array(ratios), pin, F, 10)


@unittest.skipUnless(importlib.util.find_spec("igl"), "requires worker environment")
class InspectionTests(unittest.TestCase):
    def test_face_crossing_without_inside_points(self):
        from ai_cloth.inspection.scan import scan

        cloth = np.stack([X, X + 0.1])
        values, rows = scan(cloth, F, np.stack([V, V]), T, [1, 1.25])
        self.assertTrue((values[:, :, 0] > 0).all())
        self.assertEqual(rows[0]["body_faces"], [0])
        self.assertEqual(rows[1]["pairs"], 0)
        self.assertTrue((values[0, :, 1] == 1).all())

    def test_self(self):
        from ai_cloth.inspection.scan import scan

        cloth = (
            np.array(
                [
                    [
                        [0, 0, 0],
                        [2, 0, 0],
                        [0, 2, 0],
                        [0.5, 0.5, -1],
                        [0.5, 0.5, 1],
                        [1, 0.5, 1],
                    ]
                ],
                dtype="f",
            )
            + 3
        )
        values, rows = scan(cloth, np.arange(6).reshape(2, 3), V[None], T, [1])
        self.assertEqual(rows[0]["self_faces"], [0, 1])
        self.assertTrue((values[0, :, 2] == 1).all())
