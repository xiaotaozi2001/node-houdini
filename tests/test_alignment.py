"""Independent tests for the NeDO 0.3 options, geometry and step boundaries."""

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.alignment.binding import bindings, collision_surface
from ai_cloth.alignment.options import ALIGN_DEFAULTS, aligned_options, intervals
from ai_cloth.alignment.profiles import read_profile
from ai_cloth.alignment.seams import validate_seam_batches
from ai_cloth.solver.stitches import validate_stitches


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.faces = np.array([[0, 1, 2]], "i")
        self.data = {
            "P": np.array([[0.25, 0.25, 0.125], [0.5, 0.25, 0.1]], "f"),
            "body": np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]]], "f"),
            "pin": np.zeros(2, bool),
            "attach_ids": np.array([0]),
            "attach_tri": np.array([[0, 1, 2]]),
            "attach_bary": np.array([[0.5, 0.25, 0.25]], "f"),
            "attach_offset": np.array([[0, 0, 0.125]], "f"),
        }

    def test_intervals_split_inside_saved_frame(self):
        stream = list(intervals(84, 12, 30))
        self.assertEqual([b for _, b, check, _ in stream if check], [30, 60, 84])
        self.assertEqual(
            [b for _, b, _, save in stream if save], list(range(12, 85, 12))
        )
        self.assertEqual(
            [k for a, b, _, _ in stream for k in range(a + 1, b + 1)],
            list(range(1, 85)),
        )
        with self.assertRaises(ValueError):
            list(intervals(100, 0, 10))

    def test_controls(self):
        settings = {
            **ALIGN_DEFAULTS,
            "metrics_every": 6,
            "substeps": 10,
            "stitch_stiffness": 4.0,
        }
        result = aligned_options(settings)
        self.assertEqual(result["check_stride"], 60)
        self.assertIsNone(result["body"])
        coupled = aligned_options({**settings, "db": 1, "rings": 1, "check_steps": 30})
        self.assertEqual(coupled["body"]["regularization"], "membrane")
        self.assertEqual(coupled["solver"]["filter_rings"], 1)
        self.assertEqual(coupled["check_stride"], 30)
        for override in (
            {"rings": -1},
            {"rowreserve": [0, 8]},
            {"query_scale": 0},
            {"target_ke": float("nan")},
            {"regularization": "other"},
        ):
            with self.subTest(override=override), self.assertRaises(ValueError):
                aligned_options({**settings, **override})

    def test_binding(self):
        ids, tri, bary, offset = bindings(self.data, self.faces, 100.0)
        np.testing.assert_array_equal(ids, [0])
        np.testing.assert_array_equal(tri, self.faces)
        np.testing.assert_allclose(bary.sum(1), 1)
        np.testing.assert_allclose(offset, [[0.0, 0.0, 0.125]])
        self.assertIsNone(bindings(self.data, self.faces, 0.0))
        for key, val in (
            ("attach_ids", np.array([3])),
            ("attach_tri", np.array([[0, 1, 3]])),
            ("attach_bary", np.array([[1.0, 1.0, 1.0]])),
            ("attach_offset", np.array([[np.nan, 0.0, 0.0]])),
            ("pin", np.array([True, False])),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                bindings({**self.data, key: val}, self.faces, 1.0)

    @unittest.skipUnless(importlib.util.find_spec("igl"), "requires libigl")
    def test_nearest_face_local_coordinates(self):
        del self.data["attach_tri"]
        _, tri, bary, offset = bindings(self.data, self.faces, 100.0)
        np.testing.assert_array_equal(tri, self.faces)
        np.testing.assert_allclose(bary, [[0.5, 0.25, 0.25]])
        np.testing.assert_allclose(offset, [[0.0, 0.0, 0.125]])

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "requires scipy")
    def test_alternate_closed_surface(self):
        pts = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [5, 5, 5]]], "f")
        alt = np.array([[0, 2, 1], [0, 1, 3], [1, 2, 3], [0, 3, 2]])
        d = {"body": pts, "collision_faces": alt}
        np.testing.assert_array_equal(collision_surface(d, self.faces, True), alt)
        np.testing.assert_array_equal(
            collision_surface(d, self.faces, False), self.faces
        )
        with self.assertRaises(ValueError):
            collision_surface({**d, "collision_faces": alt[:-1]}, self.faces, True)

    def test_repeated_endpoints(self):
        ids = np.array([[0, 1, 2], [1, 0, 2]])
        ratios = np.array([0.0, 0.0])
        args = (validate_stitches, ids, ratios, np.zeros(3, bool), self.faces, 10.0)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_seam_batches(*args, False)
        validate_seam_batches(*args, True)
        ids[-1, 2] = 99
        with self.assertRaises(ValueError):
            validate_seam_batches(*args, True)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "requires PyYAML")
    def test_profile_override_and_units(self):
        import yaml

        base = {
            "physics": {
                "dt": 1 / 300,
                "body_contact_radius": 0.004,
                "cloth_contact_radius": 0.002,
                "gravity": 9.81,
                "body_contact_stiffness": 1000,
                "cloth_contact_stiffness": 1000,
            },
            "solver": {
                "filter_rings": 2,
                "query_radius": 0.02,
                "dat": True,
                "collision_backend": "counting",
                "iterations": 30,
            },
            "material": {
                "tri_ke": 10.0,
                "tri_ka": 20.0,
                "edge_ke": 0.001,
                "density": 0.2,
                "friction": 0.5,
            },
        }
        plan = {
            "base_config": "../../config.yaml",
            "solver": {"filter_rings": 1},
            "save_stride": 12,
            "check_stride": 30,
            "deformable_body": {"target_stiffness": 112.0},
            "exclude_hand_contact": True,
            "attachment_stiffness": 98.0,
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "examples/configs/jump.yaml"
            path.parent.mkdir(parents=True)
            (root / "config.yaml").write_text(yaml.safe_dump(base), encoding="utf8")
            path.write_text(yaml.safe_dump(plan), encoding="utf8")
            result = read_profile(root, "jump")
            self.assertEqual(result["fps"], 25)
            p = result["parameters"]
            self.assertEqual(
                [
                    p[k]
                    for k in (
                        "body_mm",
                        "cloth_mm",
                        "rings",
                        "db",
                        "target_ke",
                        "alt",
                        "attach_ke",
                    )
                ],
                [4, 2, 1, 1, 112, 1, 98],
            )
            self.assertNotIn("warn_stretch", p)
            with self.assertRaises(ValueError):
                read_profile(root, "../jump")
            plan["solver"]["unknown"] = 1
            path.write_text(yaml.safe_dump(plan), encoding="utf8")
            with self.assertRaises(ValueError):
                read_profile(root, "jump")
