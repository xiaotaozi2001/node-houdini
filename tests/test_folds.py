"""Same-layer diagnostics, panel separation and temporal safety on synthetic meshes."""

from importlib.util import find_spec
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@unittest.skipUnless(
    find_spec("igl") and find_spec("scipy"), "Requires libigl and scipy"
)
class FoldTests(unittest.TestCase):
    def setUp(self):
        from ai_cloth.repair import folds
        from ai_cloth.repair.contact_patch import ClothGraph

        self.folds = folds
        self.body = np.array([[-1, -1, 0], [1, -1, 0], [0, 1, 0], [0, 0, -1]], "f")
        self.top = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]], np.int64)
        base = [(x, y, 0.1) for y in (-0.1, 0, 0.1) for x in (-0.1, 0, 0.1)]
        flap = [
            (-0.04, -0.04, 0.099),
            (0.04, -0.04, 0.102),
            (0.04, 0.04, 0.102),
            (-0.04, 0.04, 0.102),
        ]
        self.x = np.array(base + flap, "f")
        self.f = np.array(
            [
                [0, 1, 4],
                [0, 4, 3],
                [1, 2, 5],
                [1, 5, 4],
                [3, 4, 7],
                [3, 7, 6],
                [4, 5, 8],
                [4, 8, 7],
                [9, 10, 11],
                [9, 11, 12],
            ],
            np.int64,
        )
        self.graph = ClothGraph(len(self.x), self.f)
        self.graph.labels[:] = 1
        self.mask = np.r_[np.zeros(9), np.ones(4)]
        self.settings = dict(fold_mm=1.0, panels=True, offset_mm=0.55, limit_mm=4.0)

    def run_pass(self, delta=None):
        initial = set(map(tuple, self.folds.self_hits(self.x, self.f).tolist()))
        self.assertTrue(initial)
        return self.folds.refine(
            self.graph,
            self.x,
            self.x,
            self.body,
            self.top,
            self.mask,
            self.settings,
            delta,
            initial,
        )

    def test_separate_mobile_panel_both_windings(self):
        for f in (self.f, self.f[:, ::-1].copy()):
            self.graph.faces = f
            z, info = self.run_pass()
            self.assertEqual(info["after"]["self_pairs"], 0)
            self.assertEqual(info["moved"], 4)
            self.assertGreater(z[9:, 2].min(), 0.1)
            self.assertLessEqual(info["max_mm"], 4)
            np.testing.assert_array_equal(z[:9], self.x[:9])
            np.testing.assert_allclose(
                np.diff(z[9:], axis=0), np.diff(self.x[9:], axis=0), atol=1e-7
            )

    def test_blocked_and_different_layer_panels(self):
        self.mask[-1] = 0
        np.testing.assert_array_equal(self.run_pass()[0], self.x)
        self.mask[-1] = 1
        self.graph.labels[-2:] = 2
        z, info = self.run_pass()
        np.testing.assert_array_equal(z, self.x)
        self.assertGreater(info["after"]["between"], 0)
        self.assertEqual(info["initial_pairs"], 0)
        self.assertEqual(info["later_pairs"], 0)

    def test_connected_fold_with_locked_base(self):
        from ai_cloth.repair.contact_patch import ClothGraph

        self.x[9, 2] = 0.0997
        self.f[-2:] = self.f[-2:, ::-1].copy()
        self.f = np.vstack([self.f, [[5, 2, 10], [5, 10, 11]]])
        self.graph = ClothGraph(len(self.x), self.f)
        self.settings.update(panels=False)
        z, info = self.run_pass()
        np.testing.assert_array_equal(z[:9], self.x[:9])
        self.assertGreater(info["moved"], 0)
        self.assertLessEqual(info["max_mm"], self.settings["fold_mm"])
        self.assertEqual(info["after"]["self_pairs"], 0)

    def test_do_not_repair_a_crossing_already_cleared_by_smoothing(self):
        from ai_cloth.repair.contact_patch import ClothGraph

        self.x[9, 2] = 0.0997
        delta = np.zeros_like(self.x)
        delta[9, 2] = 0.001
        for connected in (False, True):
            with self.subTest(connected=connected):
                if connected:
                    self.f = np.vstack([self.f, [[5, 2, 10], [5, 10, 11]]])
                    self.graph = ClothGraph(len(self.x), self.f)
                z, info = self.run_pass(delta)
                np.testing.assert_array_equal(z, self.x + delta)
                self.assertEqual(info["after"]["self_pairs"], 0)

    def test_exact_pair_identity_and_fully_locked_subset(self):
        pairs = np.array([[1, 8], [1, 9], [2, 8]], np.int64)
        self.mask[:] = 0
        self.mask[12] = 0.5
        counts = self.folds.classify(self.graph, pairs, {(1, 8), (0, 9)}, self.mask)
        self.assertEqual(counts["initial_pairs"], 1)
        self.assertEqual(counts["later_pairs"], 2)
        self.assertEqual(counts["locked_pairs"], 2)
        self.assertEqual(counts["locked_faces"], [1, 2, 8])

    def test_motion_filter_only_sees_displacements(self):
        source = np.stack([self.x + k for k in (0.0, 0.3, -0.1)])
        self.assertIsNone(self.folds.smooth_delta(source, source, 0))
        self.assertIsNone(self.folds.smooth_delta(source, source, 2))
        np.testing.assert_array_equal(self.folds.smooth_delta(source, source, 1), 0)
        moved = source.copy()
        moved[1, :, 0] += 0.002
        delta = self.folds.smooth_delta(source, moved, 1)
        np.testing.assert_allclose(delta[:, 0], -0.001, atol=1e-7)
        np.testing.assert_array_equal(delta[:, 1:], 0)

    def test_motion_respects_current_mask_and_total_limit(self):
        self.settings.update(panels=False, fold_mm=0.0)
        self.mask[9:] = 0.25
        delta = np.zeros_like(self.x)
        delta[:, 2] = 0.05
        z, info = self.run_pass(delta)
        self.assertLessEqual(info["max_mm"], 1.0)
        np.testing.assert_array_equal(z[:9], self.x[:9])
        self.assertTrue(np.all(z[9:, 2] >= self.x[9:, 2]))

    def test_filter_cannot_introduce_contact(self):
        self.x[9:, 2] = 0.102
        self.settings.update(panels=False, fold_mm=0.0)
        shift = np.zeros_like(self.x)
        shift[9, 2] = -0.003
        y, info = self.folds.refine(
            self.graph,
            self.x,
            self.x,
            self.body,
            self.top,
            self.mask,
            self.settings,
            shift,
            set(),
        )
        np.testing.assert_array_equal(y, self.x)
        self.assertEqual(info["after"]["self_pairs"], 0)
