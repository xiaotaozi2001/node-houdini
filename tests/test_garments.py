import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.core.garments import (
    Garment,
    Stitch,
    assemble_garments,
    changed_garment,
    check_panels,
    painted_pairs,
)


class AssemblyTest(unittest.TestCase):
    a = Garment("scarf", 1, "cotton", (0, 9, 4), (0, 0, 0), pins=(9,))
    b = Garment(
        "coat",
        1,
        "cotton",
        (0, 7, 3, 4),
        (0, 1, 1, 1),
        attached=(3,),
        seams=(Stitch((0, 7, 4), 0.2), Stitch((4, 3))),
    )

    def test_round_trip(self):
        for order in ((self.a, self.b), (self.b, self.a)):
            result = assemble_garments(order)
            self.assertEqual([result.keys[i] for i in result.pins], [("scarf", 9)])
            self.assertEqual([result.keys[i] for i in result.attached], [("coat", 3)])
            self.assertEqual(len(set(result.components)), 3)
            for actual, local in zip(result.seams, self.b.seams):
                self.assertEqual(
                    tuple(result.keys[i] for i in actual.points),
                    tuple(("coat", k) for k in local.points),
                )
                self.assertEqual(actual.ratio, local.ratio)
        self.assertEqual(assemble_garments([self.a]).pins, (1,))

    def test_invalid_data(self):
        for data, reason in [
            ({"ids": (0, 0, 1, 2)}, "local_id 0"),
            ({"ids": (-1, 0, 1, 2)}, "local_id -1"),
            ({"pins": (3,)}, "pin"),
            ({"attached": (73,)}, "target 73"),
            ({"seams": (Stitch((0, 9)),)}, "cloth_id 9"),
            ({"seams": (Stitch((0, 0)),)}, "endpoints"),
            ({"seams": (Stitch((0, 7, 3), 1.5),)}, "stitch_ratio"),
            ({"seams": (Stitch((0, 7), float("nan")),)}, "stitch_ratio"),
            ({"name": "scarf"}, "garment_id"),
            ({"material": "wool"}, "material_id"),
            ({"version": 2}, "schema_version"),
        ]:
            with self.subTest(data=data), self.assertRaisesRegex(ValueError, reason):
                assemble_garments((self.a, self.b._replace(**data)))

    def test_manifest(self):
        a, b = [{"garment_id": k, "signature": "one"} for k in ("coat", "scarf")]
        self.assertIsNone(changed_garment([a, b], [a, b]))
        for current in ([a], [a, dict(b, signature="two")]):
            self.assertEqual(changed_garment([a, b], current), "scarf")
        self.assertEqual(changed_garment([a, b], [b, a]), "coat")

    def test_paint_pairing_uses_ids(self):
        a, b = [1, 1, 0, 0], [0, 0, 1, 1]
        pairs = painted_pairs(a, b, [2, 1, 1, 2], self.b.ids)
        self.assertEqual(pairs, (Stitch((7, 3)), Stitch((0, 4))))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            painted_pairs(a, b, [1, 1, 2, 2], self.b.ids)
        with self.assertRaisesRegex(ValueError, "Missing endpoint"):
            painted_pairs(a, b, [1, 2, 3, 4], self.b.ids)

    def test_second_half_of_quad(self):
        x = np.array([[0, 0, 0], [0, 0, 1], [1, 0, 1], [1, 0, 0]], float)
        face = np.array([[0, 1, 2, 3]])
        panel = np.zeros(4, int)
        check_panels(x, face, panel)
        with self.assertRaisesRegex(ValueError, "component_id"):
            check_panels(x, face, np.arange(4))
        x[3] = x[2]
        with self.assertRaisesRegex(ValueError, "Degenerate rest face 0"):
            check_panels(x, face, panel, "rest")
        x[3, 0] = np.inf
        with self.assertRaisesRegex(ValueError, "point 3"):
            check_panels(x, face, panel)
