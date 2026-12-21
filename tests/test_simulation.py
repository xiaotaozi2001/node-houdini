"""Synthetic solver inputs. No Houdini or CUDA runtime needed."""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.solver.settings import (
    SIM_INTS,
    SIM_FLOATS,
    solver_options,
    body_count,
    step_indices,
)
from ai_cloth.solver.inputs import validate_inputs


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.s = dict(
            first=1001,
            last=1025,
            fps=24.0,
            native=0,
            dat=1,
            backend="counting",
            **{k: spec[0] for k, spec in {**SIM_INTS, **SIM_FLOATS}.items()},
        )
        x = np.array(
            [[0, 0, 0], [1, 0, 0], [0, 0, 1], [3, 0, 0], [4, 0, 0], [3, 0, 1]], "f"
        )
        self.data = dict(
            P=x,
            rest=x,
            v=np.zeros_like(x),
            component=np.empty(0, "i"),
            faces=np.array([[0, 1, 2], [3, 4, 5]]),
            body_faces=np.empty((0, 3), "i"),
            body=np.empty((25, 0, 3), "f"),
            pin=np.arange(6) == 0,
            targets=np.zeros((25, 1, 3), "f"),
        )

    def test_units_and_endpoints(self):
        self.assertEqual(body_count(self.s), 25)
        self.assertEqual(body_count(dict(self.s, native=1)), 313)
        opt = solver_options(self.s)
        self.assertAlmostEqual(opt["physics"]["dt"], 1 / 312)
        self.assertEqual(opt["physics"]["cloth_contact_radius"], 0.002)
        self.assertEqual(step_indices(312, 13), (24, 24, 0))
        self.assertEqual(step_indices(1, 13), (0, 1, 1 / 13))
        self.assertEqual(
            solver_options(dict(self.s, fps=30, substeps=10))["physics"]["dt"], 1 / 300
        )

    def test_invalid_parameters(self):
        for bad in (
            dict(first=1025),
            dict(query_mm=1),
            dict(density=float("nan")),
            dict(substeps=2.5),
            dict(iterations=0),
        ):
            with self.subTest(**bad), self.assertRaises(ValueError):
                solver_options(dict(self.s, **bad))

    def test_connected_pieces_and_pin_targets(self):
        f, t, labels = validate_inputs(self.data, self.s)
        np.testing.assert_array_equal(labels, [0, 0, 0, 1, 1, 1])
        self.assertEqual(t.shape, (0, 3))
        for bad in (
            dict(component=np.arange(6)),
            dict(targets=np.zeros((24, 1, 3), "f")),
            dict(pin=np.ones(6, bool)),
            dict(body=np.empty((26, 0, 3), "f")),
        ):
            with self.subTest(keys=list(bad)), self.assertRaises(ValueError):
                validate_inputs(dict(self.data, **bad), self.s)
        self.data["targets"][0, 0, 0] = 1
        with self.assertRaisesRegex(ValueError, "Initial pin"):
            validate_inputs(self.data, self.s)
