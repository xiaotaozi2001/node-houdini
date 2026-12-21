"""Synthetic contact patches, layer ordering, safety rollback and movement limits."""

import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@unittest.skipUnless(
    find_spec("igl") and find_spec("scipy"), "Requires libigl and scipy"
)
class ContactTests(unittest.TestCase):
    def setUp(self):
        from ai_cloth.repair import contact_guard as guard

        self.g = guard
        self.v = np.array([[-1, -1, 0], [1, -1, 0], [0, 1, 0], [0, 0, -1]], "f")
        self.t = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]], np.int64)
        self.f = np.array([[0, 1, 2], [3, 4, 5]], np.int64)
        self.graph = guard.ClothGraph(6, self.f)
        self.x = np.array(
            [
                [-0.05, -0.05, -0.002],
                [0.05, -0.05, 0.01],
                [0, 0.05, 0.01],
                [-0.05, -0.05, 0.2],
                [0.05, -0.05, 0.2],
                [0, 0.05, 0.2],
            ],
            "f",
        )

    def fix(self, mask=None, ref=None, limit=0.012):
        return self.g.fix_frame(
            self.graph,
            self.x,
            self.v,
            self.t,
            np.ones(6) if mask is None else mask,
            0.00055,
            limit,
            9,
            True,
            ref,
        )

    def test_lift_protect_and_keep_other_layer(self):
        y, r = self.fix(np.array([1.0, 0.0, 0.0, 1.0, 1.0, 1.0]))
        self.assertGreater(r["before"]["body"], 0)
        self.assertEqual(r["after"]["body"], 0)
        self.assertEqual(r["after"]["inside"], 0)
        np.testing.assert_array_equal(y[1:], self.x[1:])
        self.assertGreater(y[0, 2], 0)

    def test_unresolved_keeps_original(self):
        for mask in [np.zeros(6), np.full(6, 0.01)]:
            y, r = self.fix(mask)
            np.testing.assert_array_equal(y, self.x)
            self.assertGreater(r["after"]["body"], 0)

    def test_reference_separates_layers_without_moving_lower_sheet(self):
        self.x[:3, 2] = 0.12
        self.x[3:, 2] = [0.118, 0.125, 0.125]
        ref = self.x.copy()
        ref[3:, 2] = 0.13
        y, r = self.fix(np.array([0.0, 0.0, 0.0, 1.0, 1.0, 1.0]), ref)
        self.assertEqual(r["before"]["between"], 1)
        self.assertEqual(r["after"]["between"], 0)
        self.assertGreater(y[3:, 2].min(), 0.12)
        np.testing.assert_array_equal(y[:3], self.x[:3])
        np.testing.assert_array_equal(self.fix()[0], self.x)

    def transfer(self, mask, ref, radius=120, limit=0.012, relax=False):
        return self.g.fix_frame(
            self.graph,
            self.x,
            self.v,
            self.t,
            mask,
            0.00055,
            limit,
            5,
            relax,
            ref,
            radius,
        )

    def test_transfer_reference_is_winding_independent(self):
        self.x[:3, 2] = 0.12
        self.x[3:, 2] = [0.118, 0.125, 0.125]
        ref = self.x.copy()
        ref[3:, 2] = 0.13
        mask = np.array([0.0, 0.0, 0.0, 0.5, 1.0, 1.0])
        for winding in (self.f, self.f[:, ::-1].copy()):
            self.graph = self.g.ClothGraph(6, winding)
            y, row = self.transfer(mask, ref)
            self.assertEqual(row["before"]["between"], 1)
            self.assertEqual(row["after"]["between"], 0)
            self.assertEqual(row["patch_mm"], 120)
            np.testing.assert_array_equal(y[:3], self.x[:3])
            self.assertTrue(np.all(y[3:, 2] > 0.12))
            self.assertLessEqual(np.linalg.norm(y[3] - self.x[3]), 0.006)
        # No clear side in the first sample, or not enough displacement.
        np.testing.assert_array_equal(self.transfer(mask, self.x)[0], self.x)
        np.testing.assert_array_equal(self.transfer(mask, ref, limit=0.001)[0], self.x)

    def test_transfer_body_locality_and_permissions(self):
        self.graph.labels[:] = 1
        mask = np.ones(6)
        mask[1] = 0
        y, row = self.transfer(mask, self.x)
        self.assertEqual(row["after"]["inside"], 0)
        self.assertEqual(row["after"]["body"], 0)
        self.assertGreater(y[0, 2], 0)
        np.testing.assert_array_equal(y[[1, 3, 4, 5]], self.x[[1, 3, 4, 5]])
        np.testing.assert_array_equal(self.transfer(np.zeros(6), self.x)[0], self.x)
        for radius in (-1, float("nan"), 501):
            with self.assertRaises(ValueError):
                self.transfer(mask, self.x, radius)
        with self.assertRaises(ValueError):
            self.transfer(mask, self.x, relax=True)
        with self.assertRaises(ValueError):
            self.transfer(mask, None)
        self.graph.labels[0] = 0
        with self.assertRaises(ValueError):
            self.transfer(mask, self.x)

    def test_transfer_discards_only_the_conflicting_patch(self):
        self.x[3:, 0] += 0.2
        self.x[3:, 2] = 0.02
        before = self.g.inspect(self.x, self.f, self.v, self.t)
        trial = self.x.copy()
        trial[0, 2] = 0.002
        trial[3, 2] = -0.003
        # The second patch trades the original collision for a new one.
        expected = trial.copy()
        expected[3:] = self.x[3:]
        y, after = self.g.accept(
            self.graph,
            self.x,
            trial,
            self.v,
            self.t,
            before,
            np.array([0, 0, 0, 1, 1, 1]),
        )
        np.testing.assert_array_equal(y, expected)
        self.assertEqual(len(after.hits), 0)

    def test_transfer_rechecks_shallow_fold_and_keeps_fixed_triangle(self):
        self.graph.labels[:] = 1
        self.x[3:, 2] = 0.0101
        before = self.g.inspect(self.x, self.f, self.v, self.t)
        trial = self.x.copy()
        trial[0, 2] = 0.002
        trial[2, 2] = 0.0102
        self.assertEqual(len(self.g.self_hits(trial, self.f)), 1)
        budget = np.array([0.012, 0.0, 0.012, 0.0, 0.0, 0.0])
        patches = np.where(budget > 0, 0, -1)
        y, after = self.g.accept(
            self.graph, self.x, trial, self.v, self.t, before, patches, budget
        )
        self.assertEqual(len(after.cross), 0)
        self.assertEqual(len(after.hits), 0)
        self.assertEqual(len(self.g.inspect(y, self.f, self.v, self.t).cross), 0)
        np.testing.assert_array_equal(y[budget == 0], self.x[budget == 0])
        self.assertTrue(np.all(np.linalg.norm(y - self.x, axis=1) <= budget))

    def test_new_intersection_is_rejected(self):
        self.x[3:, 2] = 0.012
        before = self.g.inspect(self.x, self.f, self.v, self.t)
        trial = self.x.copy()
        trial[0, 2] = 0.014
        self.assertEqual(len(self.g.self_hits(trial, self.f)), 1)
        y, _ = self.g.accept(self.graph, self.x, trial, self.v, self.t, before)
        np.testing.assert_array_equal(y, self.x)

    def test_clear_is_exact_and_no_motion_without_approval(self):
        self.x[:3, 2] = 0.03
        result, row = self.fix()
        self.assertEqual(row["moved"], 0)
        np.testing.assert_array_equal(result, self.x)
        mask = np.ones(6)
        mask[0] = 0
        self.x[0, 2] = -0.001
        np.testing.assert_array_equal(self.fix(mask)[0], self.x)

    def test_invalid_inputs(self):
        params = [
            self.x[None],
            self.f,
            self.v[None],
            self.t,
            np.array([1.0]),
            np.ones((1, 6)),
            0.55,
            12.0,
            9,
        ]
        self.g.inputs(*params)
        for i, value in [
            (3, self.t[:-1]),
            (5, np.full((1, 6), np.nan)),
            (5, np.full((1, 6), 1.1)),
            (6, 13),
            (8, 0),
        ]:
            bad = params.copy()
            bad[i] = value
            with self.assertRaises(ValueError):
                self.g.inputs(*bad)
