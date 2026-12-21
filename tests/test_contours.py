"""Intersection-curve geometry, movement budgets and shape guards on small meshes."""

from importlib.util import find_spec
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@unittest.skipUnless(
    find_spec("igl") and find_spec("scipy"), "Requires libigl and scipy"
)
class ContourTests(unittest.TestCase):
    def setUp(self):
        from ai_cloth.repair import contours
        from ai_cloth.repair.contact_patch import ClothGraph

        self.module = contours
        self.graph_type = ClothGraph
        self.body = np.array([[-1, -1, 0], [1, -1, 0], [0, 1, 0], [0, 0, -1]], "f")
        self.top = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]], np.int64)
        self.x = np.array(
            [
                [-0.02, -0.02, 0.1],
                [0.02, -0.02, 0.1],
                [0, 0.02, 0.1],
                [-0.005, -0.002, 0.099],
                [0.005, -0.002, 0.102],
                [0.001, 0.006, 0.102],
            ],
            "f",
        )
        self.faces = np.array([[0, 1, 2], [3, 4, 5]], np.int64)
        self.graph = ClothGraph(6, self.faces)
        self.graph.labels[:] = 1
        self.settings = dict(limit_mm=4.0, offset_mm=0.55, contour_mm=3.0, shell_mm=0.0)
        self.mask = np.array([0, 0, 0, 1, 1, 1], float)

    def repair(self, original=None, delta=None):
        return self.module.settle(
            self.graph,
            self.x if original is None else original,
            self.x,
            self.x,
            self.body,
            self.top,
            self.mask,
            self.settings,
            delta,
            {(0, 1)},
        )

    def test_segment_gradient_by_finite_difference(self):
        # In this example both endpoints lie strictly inside the first triangle.
        def segment_length(p):
            a, b, c, d, e, f = p
            n = np.cross(b - a, c - a)

            def intersection(q):
                return d + (q - d) * ((a - d) @ n) / ((q - d) @ n)

            return np.linalg.norm(intersection(e) - intersection(f))

        z = self.x.astype(float)
        force, _ = self.module.descent(z, self.faces, np.array([[0, 1]]))
        numerical = np.empty_like(z)
        for i, j in np.ndindex(z.shape):
            step = np.zeros_like(z)
            step[i, j] = 1e-8
            numerical[i, j] = (
                segment_length(z - step) - segment_length(z + step)
            ) / 2e-8
        np.testing.assert_allclose(force, numerical, atol=1e-7)
        np.testing.assert_allclose(force.sum(0), 0, atol=1e-10)

    def test_half_mask_and_limited_movement(self):
        self.mask *= 0.5
        y, stats = self.repair()
        self.assertEqual(stats["after"]["self_pairs"], 0)
        self.assertGreater(stats["contour_max_mm"], 0)
        self.assertLessEqual(stats["contour_max_mm"], 1.5)
        np.testing.assert_array_equal(y[:3], self.x[:3])
        self.mask *= 0.5
        y, stats = self.repair()
        self.assertEqual(stats["after"]["self_pairs"], 1)
        np.testing.assert_array_equal(y, self.x)

    def test_preserve_the_existing_displacement_budget(self):
        source = self.x.copy()
        source[3:, 2] -= 0.0039
        y, stats = self.repair(original=source)
        self.assertLessEqual(stats["max_mm"], 4.0)
        np.testing.assert_array_equal(y, self.x)

    def test_no_edit_for_other_layers_or_locked_contacts(self):
        self.graph.labels[1] = 2
        y, stats = self.repair()
        self.assertEqual(stats["after"]["between"], 1)
        np.testing.assert_array_equal(y, self.x)
        self.graph.labels[1] = 1
        self.mask[:] = 0
        y, stats = self.repair()
        self.assertEqual(stats["locked_pairs"], 1)
        np.testing.assert_array_equal(y, self.x)

    def test_ignore_coplanar_segment_and_single_point(self):
        for heights in ((0.1, 0.1, 0.1), (0.1, 0.102, 0.102)):
            self.x[3:, 2] = heights
            force, _ = self.module.descent(self.x, self.faces, np.array([[0, 1]]))
            np.testing.assert_array_equal(force, 0)

    def test_reject_inversion_and_new_contact_from_time_filter(self):
        self.x[3:, 2] = 0.102
        for shift in ((0, 0, -0.003), (0.0, 0.0, 0)):
            delta = np.zeros_like(self.x)
            if shift[2]:
                delta[3] = shift
            else:
                self.x[5, 1] = -0.001
                delta[5, 1] = -0.002
            y, stats = self.repair(delta=delta)
            np.testing.assert_array_equal(y, self.x)
            self.assertEqual(stats["after"]["self_pairs"], 0)

    def test_double_surface_with_either_winding(self):
        # Two 7x7 sheets joined at the hem. A single vertex pierces the other sheet.
        n = 7
        self.x = np.array(
            [
                [c * 0.005, r * 0.005, 0.1 + h * 0.002]
                for h in range(2)
                for r in range(n)
                for c in range(n)
            ],
            "f",
        )
        self.x[n * n + 3 * n + 3, 2] = 0.099
        faces = []
        for h in (0, 1):
            for i, j in np.ndindex((n - 1, n - 1)):
                k = h * n * n + i * n + j
                for face in ((k, k + 1, k + n + 1), (k, k + n + 1, k + n)):
                    faces.append(face if h else face[::-1])
        for i in range(n - 1):
            k = n * n + i
            faces.extend([(i, i + 1, k), (k, i + 1, k + 1)])
        self.mask = np.ones(len(self.x))
        self.settings.update(shell_mm=6.0)
        results = []
        for winding in (1, -1):
            tri = np.array(faces, np.int64)[:, ::winding].copy()
            self.graph = self.graph_type(len(self.x), tri)
            self.assertGreater(len(self.module.self_hits(self.x, tri)), 0)
            y, stats = self.repair()
            self.assertEqual(stats["after"]["self_pairs"], 0)
            area = self.module._area(self.x, tri)
            projection = (area * self.module._area(y, tri)).sum(1)
            self.assertTrue(np.all(projection >= 0.125 * (area * area).sum(1)))
            results.append(y)
        np.testing.assert_allclose(*results, atol=1e-7)
