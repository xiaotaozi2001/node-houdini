"""Per-garment input contract and readback gates without Houdini, Torch or NeDO."""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.core.fabrics import (
    material_owners,
    resolve_fabrics,
    validate_fabric,
    validate_readback,
    validate_table,
)
from ai_cloth.core.garments import FABRIC_SCHEMA, Garment, assemble_garments


class FabricTests(unittest.TestCase):
    def setUp(self):
        self.settings = {"density": 0.2, "edge_ke": 0.001}
        self.first = {
            "garment_id": "shirt",
            "material_id": "poplin",
            "points": 3,
            "fabric": {},
        }
        self.second = {
            "garment_id": "coat",
            "material_id": "twill",
            "points": 4,
            "fabric": {"density": 0.6, "edge_ke": 0.0},
        }

    def test_inheritance_and_conflicts(self):
        table = resolve_fabrics([self.first, self.second], self.settings)
        self.assertEqual(table[0]["fabric"], self.settings)
        self.assertEqual(table[1]["fabric"], self.second["fabric"])
        other = {**self.second, "material_id": "poplin"}
        with self.assertRaisesRegex(ValueError, "Conflicting material_id"):
            resolve_fabrics([self.first, other], self.settings)
        other["fabric"] = {"density": 0.2}
        matching = resolve_fabrics([other, self.first], self.settings)
        self.assertEqual(matching[0]["fabric"], matching[1]["fabric"])
        with self.assertRaisesRegex(ValueError, "garment_id"):
            resolve_fabrics([self.first, self.first], self.settings)

    def test_bad_values_and_unavailable_parameters(self):
        for values in (
            {"density": 0},
            {"density": float("nan")},
            {"edge_ke": -0.1},
            {"edge_ke": float("inf")},
            {"edge_ke": True},
            {"tri_ke": 0.3},
            {"tri_ka": 3},
            {"friction": 0.7},
        ):
            with self.subTest(values=values), self.assertRaises(ValueError):
                validate_fabric("shirt", values)
        with self.assertRaises(ValueError):
            validate_table([self.first])

    def test_owner_count_and_connectivity(self):
        table = resolve_fabrics([self.first, self.second], self.settings)
        faces = np.array([[0, 1, 2], [3, 4, 5], [5, 6, 3]])
        np.testing.assert_array_equal(
            material_owners(table, 7, faces), [0, 0, 0, 1, 1, 1, 1]
        )
        with self.assertRaisesRegex(ValueError, "count"):
            material_owners(table, 8, faces)
        with self.assertRaisesRegex(ValueError, "boundary"):
            material_owners(table, 7, np.array([[0, 3, 4]]))

    def test_readback_and_no_hinges(self):
        table = resolve_fabrics([self.first, self.second], self.settings)
        results = [
            {
                "request": table[0],
                "area_m2": 0.05,
                "mass_kg": 0.01,
                "hinges": 0,
                "hinge_length_m": 0.0,
                "bending_weight": 0.0,
            },
            {
                "request": table[1],
                "area_m2": 0.1,
                "mass_kg": 0.06,
                "hinges": 1,
                "hinge_length_m": 0.4,
                "bending_weight": 0.0,
            },
        ]
        validate_readback(table, results)
        for change in (
            {"mass_kg": 0.01},
            {"bending_weight": 1e-6},
            {"hinges": 0},
            {"area_m2": float("nan")},
            {"request": table[0]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_readback(table, [results[0], {**results[1], **change}])
        with self.assertRaises(ValueError):
            validate_readback(table, None)

    def test_version_boundary(self):
        a = Garment("shirt", 0, "light", (0, 1, 2), (0, 0, 0), version=FABRIC_SCHEMA)
        b = a._replace(name="coat", material="heavy")
        self.assertEqual(len(assemble_garments([a, b], schema=FABRIC_SCHEMA).keys), 6)
        with self.assertRaisesRegex(ValueError, "schema_version"):
            assemble_garments([a, b])
        with self.assertRaisesRegex(ValueError, "schema_version"):
            assemble_garments([a, b._replace(version=1)], schema=FABRIC_SCHEMA)
