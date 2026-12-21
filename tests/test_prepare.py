"""Polygon measurements shared by Prepare and Deform, outside Houdini."""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.houdini.proxy import proxy_edges


class EdgeTests(unittest.TestCase):
    def test_mixed_mesh_ignores_quad_diagonal_and_counts_shared_edge_once(self):
        points = np.array([[0, 0, 0], [1, 0, 0], [1, 2, 0], [0, 2, 0], [2, 0, 0]])
        faces = np.array([[0, 1, 2, 3], [2, 1, 4, -1]])
        lengths, users = proxy_edges(points, faces)
        np.testing.assert_allclose(np.sort(lengths), [1, 1, 1, 2, 2, np.sqrt(5)])
        np.testing.assert_array_equal(lengths[users == 2], [2])
        self.assertEqual(np.sum(users == 1), 5)

    def test_three_triangles_sharing_one_edge(self):
        points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1]])
        faces = np.array([[0, 1, 2, -1], [1, 0, 3, -1], [0, 1, 4, -1]])
        _, users = proxy_edges(points, faces)
        np.testing.assert_array_equal(np.sort(users), [1, 1, 1, 1, 1, 1, 3])
