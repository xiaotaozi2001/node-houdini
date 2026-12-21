import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.layers.layout import (
    layer_components,
    layer_groups,
    layer_normals,
    layer_order,
    resolve_layers,
)


class GarmentLayersTest(unittest.TestCase):
    def setUp(self):
        self.ids = np.array(
            [[0, 1, 2, 3], [4, 5, 6, -1], [7, 8, 9, -1], [3, 2, 10, -1]]
        )

    def test_panel_ids_are_distinct_from_garments(self):
        connected = layer_components(11, self.ids)
        np.testing.assert_array_equal(connected, [0] * 4 + [1] * 3 + [2] * 3 + [0])
        points, faces, names = resolve_layers(11, self.ids, [30, 10, 10, 30], True)
        self.assertEqual(names, ["10", "30"])
        np.testing.assert_array_equal(faces, [1, 0, 0, 1])
        np.testing.assert_array_equal(points, [1] * 4 + [0] * 6 + [1])
        points2, _, _ = resolve_layers(11, self.ids, points)
        np.testing.assert_array_equal(points, points2)

    def test_string_order(self):
        keys = ["衬衫", "外套", "外套", "衬衫"]
        self.assertEqual(resolve_layers(11, self.ids, keys, True)[2], ["衬衫", "外套"])
        order = layer_order("外套， 衬衫")
        _, faces, names = resolve_layers(11, self.ids, keys, True, order)
        np.testing.assert_array_equal(faces, [1, 0, 0, 1])
        self.assertEqual(names, order)
        with self.assertRaisesRegex(ValueError, "Expected layers"):
            resolve_layers(11, self.ids, keys, True, ["衬衫"])
        with self.assertRaises(ValueError):
            layer_order("a,a")

    def test_conflicting_assignments(self):
        with self.assertRaisesRegex(ValueError, "Split shared"):
            resolve_layers(11, self.ids, [0, 1, 2, 3], True)
        with self.assertRaisesRegex(ValueError, "Split shared"):
            resolve_layers(11, self.ids, np.arange(11))
        with self.assertRaisesRegex(ValueError, "unused"):
            resolve_layers(12, self.ids, [0, 1, 2, 0], True)
        with self.assertRaises(ValueError):
            resolve_layers(11, self.ids, ["coat", "", "", "coat"], True)

    def test_groups_must_partition_the_mesh(self):
        ok = [("inner", [0, 3]), ("outer", [1, 2])]
        np.testing.assert_array_equal(layer_groups(4, ok), [0, 1, 1, 0])
        for bad in [ok[:1], ok + [("other", [1])], ok + [("missing", [])]]:
            with self.assertRaises(ValueError):
                layer_groups(4, bad)

    def test_normal_orientation(self):
        p = np.array([[0, 0, 0], [1, 0, 0], [0, 0, 1]], "f")
        n = layer_normals(p, np.array([[0, 2, 1]]))
        np.testing.assert_allclose(n, [[0, 1, 0]] * 3)
        with self.assertRaises(ValueError):
            layer_normals(p, np.array([[0, 0, 0]]))

    @unittest.skipUnless(
        find_spec("igl") and find_spec("scipy"), "Requires libigl and scipy"
    )
    def test_intersections_follow_garment_ids(self):
        from ai_cloth.layers.inspection import layer_intersections
        from ai_cloth.solver.inputs import check_start

        p = np.array(
            [[-1, 0, -1], [1, 0, -1], [0, 0, 1], [0, -1, 0], [0, 1, 0], [0, 0.5, 1]],
            "f",
        )
        f = np.arange(6).reshape(2, 3)
        empty = np.empty((0, 3))
        for labels, count in [([0] * 6, 0), ([0] * 3 + [1] * 3, 1)]:
            hits = layer_intersections(p, f, np.array(labels), empty, empty)
            self.assertEqual(len(hits["between"]), count)
            self.assertEqual(len(hits["same"]), 1 - count)
            self.assertEqual(len(hits["body"]), 0)
            data = {"P": p, "layer_ids": np.array(labels)}
            with self.assertRaisesRegex(ValueError, "self-intersection"):
                check_start(data, f, empty)
            if count:
                with self.assertRaisesRegex(ValueError, "self-intersection"):
                    check_start(data, f, empty, allow_initial_self=True)
            else:
                self.assertEqual(
                    check_start(data, f, empty, allow_initial_self=True), 1
                )
        for ids in (None, np.array([0, 0, 1, 1, 1, 1]), np.zeros(6, "f")):
            with self.assertRaisesRegex(ValueError, "valid layer"):
                check_start(
                    {"P": p, "layer_ids": ids}, f, empty, allow_initial_self=True
                )

    @unittest.skipUnless(
        find_spec("igl") and find_spec("scipy"), "Requires libigl and scipy"
    )
    def test_direct_mode_still_rejects_collider_penetration(self):
        from ai_cloth.solver.inputs import check_start

        body = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], "f")
        top = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        p = np.array([[0.1, 0.1, 0.1], [2, 0, 0], [0, 2, 0]], "f")
        data = {"P": p, "layer_ids": np.zeros(3, "i"), "body": body[None]}
        with self.assertRaisesRegex(ValueError, "inside collider"):
            check_start(data, np.array([[0, 1, 2]]), top, allow_initial_self=True)

    @unittest.skipUnless(
        find_spec("igl") and find_spec("scipy"), "Requires libigl and scipy"
    )
    def test_open_body_still_reports_surface_contacts(self):
        from ai_cloth.layers.inspection import layer_intersections

        cloth = np.array([[-1, 0, -1], [1, 0, -1], [0, 0, 1]], "f")
        body = np.array([[0, -1, 0], [0, 1, 0], [0, 0.5, 1]], "f")
        f = np.array([[0, 1, 2]])
        hits = layer_intersections(cloth, f, np.zeros(3, dtype=int), body, f)
        self.assertEqual(len(hits["body"]), 1)
        self.assertEqual(len(hits["invalid_body"]), 1)
        self.assertEqual(len(hits["inside"]), 0)
