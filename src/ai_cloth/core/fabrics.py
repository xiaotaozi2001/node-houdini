"""Resolve per-garment cloth properties before a joint solve. No DCC or GPU imports."""

import math

import numpy as np

FABRIC_LIMITS = {"density": (0.0001, 100), "edge_ke": (0.0, 1000)}


def validate_fabric(name, values):
    if not isinstance(values, dict) or not set(values) <= FABRIC_LIMITS.keys():
        raise ValueError(
            f"{name} 仅支持面密度和弯曲刚度。Only density and edge_ke can vary by garment"
        )
    for key, value in values.items():
        lo, hi = FABRIC_LIMITS[key]
        if type(value) not in (int, float) or not lo <= value <= hi:
            raise ValueError(f"{name} 材质数值越界。Expected {key} in [{lo}, {hi}]")


def resolve_fabrics(pieces, settings):
    """Resolve each override independently. Equal material IDs must agree."""
    table = []
    for item in pieces:
        name = item["garment_id"]
        overrides = item["fabric"]
        validate_fabric(name, overrides)
        table.append(
            {
                "garment_id": name,
                "material_id": item["material_id"],
                "points": item["points"],
                "fabric": {
                    key: overrides.get(key, settings[key]) for key in FABRIC_LIMITS
                },
            }
        )
    validate_table(table)
    return table


def validate_table(table):
    names, materials = set(), {}
    if not table:
        raise ValueError("Empty garment material table")
    for row in table:
        name, material = row["garment_id"], row["material_id"]
        values = row["fabric"]
        validate_fabric(name, values)
        if not name.strip() or name in names or not material.strip():
            raise ValueError(
                f"{name} 请检查衣物和材质名称。Invalid garment_id or material_id"
            )
        if (
            type(row["points"]) is not int
            or row["points"] <= 0
            or values.keys() != FABRIC_LIMITS.keys()
        ):
            raise ValueError(f"{name} 材质数据不完整。Incomplete fabric or point count")
        if material in materials and materials[material] != values:
            raise ValueError(
                f"{name} 同名材质数值冲突，请换用独立材质名。Conflicting material_id {material}"
            )
        names.add(name)
        materials[material] = values


def material_owners(table, count, faces):
    validate_table(table)
    sizes = [item["points"] for item in table]
    if sum(sizes) != count:
        raise ValueError("Material point count differs from cloth")
    owner = np.repeat(np.arange(len(table)), sizes)
    if np.any(owner[faces] != owner[faces[:, :1]]):
        raise ValueError("Garment boundary crosses a triangle")
    return owner


def validate_readback(table, results):
    """Gate cache publication on complete model readback, including zero stiffness."""
    if not isinstance(results, list) or len(results) != len(table):
        raise ValueError("Missing NeDO garment material readback")
    for row, result in zip(table, results):
        if result.get("request") != row:
            raise ValueError("NeDO material request differs from Houdini")
        area, length, hinges = (
            result["area_m2"],
            result["hinge_length_m"],
            result["hinges"],
        )
        if (
            not math.isfinite(area)
            or area <= 0
            or not math.isfinite(length)
            or length < 0
            or type(hinges) is not int
            or hinges < 0
            or (length == 0) != (hinges == 0)
        ):
            raise ValueError("Invalid garment rest geometry readback")
        for key, expected in (
            ("mass_kg", area * row["fabric"]["density"]),
            ("bending_weight", length * row["fabric"]["edge_ke"]),
        ):
            if not math.isclose(result[key], expected, rel_tol=1e-5):
                raise ValueError(
                    f"{row['garment_id']} 模型读回不符。NeDO {key} mismatch"
                )
