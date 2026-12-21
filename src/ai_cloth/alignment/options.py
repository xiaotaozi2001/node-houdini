"""Houdini-independent controls shared by the worker and the embedded interface."""

import math

CLOTH_PRESETS = (
    "jump",
    "two-layers",
    "ballet",
    "rumba",
    "kick",
    "basketball",
    "breakdancing",
    "sphere",
)
ALIGN_DEFAULTS = {
    "rings": 2,
    "check_steps": 0,
    "attach_ke": 0.0,
    "db": 0,
    "target_ke": 100.0,
    "membrane_ke": 800.0,
    "regularization": "membrane",
    "query_scale": 1.2,
    "alt": 0,
    "panels": 0,
    "require_rest": 0,
    "rowreserve": [0, 0],
    "pairreserve": [0, 0],
    "warn_stretch": 0,
    "repeat_seams": 0,
}


def aligned_options(s):
    for k in ("db", "alt", "panels", "require_rest", "warn_stretch", "repeat_seams"):
        if s[k] not in (0, 1):
            raise ValueError("Invalid switch " + k)
    for k, hi in (("rings", 8), ("check_steps", 100000)):
        if type(s[k]) is not int or not 0 <= s[k] <= hi:
            raise ValueError("Invalid " + k)
    for k in ("attach_ke", "target_ke", "membrane_ke", "query_scale"):
        if not math.isfinite(s[k]) or not 0 <= s[k] <= 1e7:
            raise ValueError("Invalid " + k)
    if not 0 < s["query_scale"] <= 20 or s["regularization"] not in (
        "membrane",
        "laplacian",
        "none",
    ):
        raise ValueError("Invalid deformable body parameters")
    solver = {"filter_rings": s["rings"]}
    for key, name in [
        ("rowreserve", "grid_row_reserve"),
        ("pairreserve", "graph_pair_reserve"),
    ]:
        pair = s[key]
        if (
            len(pair) != 2
            or any(type(v) is not int or v < 0 or v > 16777216 for v in pair)
            or (0 in pair and any(pair))
        ):
            raise ValueError(f"Use two positive counts or two zeros for {key}")
        solver[name] = pair if any(pair) else None
    return {
        "solver": solver,
        "body": {
            "target_stiffness": s["target_ke"],
            "membrane_stiffness": s["membrane_ke"],
            "regularization": s["regularization"],
            "query_radius_scale": s["query_scale"],
        }
        if s["db"]
        else None,
        "attachment_stiffness": s["attach_ke"],
        "stitch_stiffness": s["stitch_stiffness"],
        "check_stride": s["check_steps"] or s["metrics_every"] * s["substeps"],
    }


def intervals(total, stride, check):
    """Respect NeDO's metric boundaries even between two recorded frames."""
    if min(total, stride, check) <= 0:
        raise ValueError("Invalid NeDO step schedule")
    start = 0
    while start < total:
        end = min((start // stride + 1) * stride, (start // check + 1) * check, total)
        yield start, end, end % check == 0 or end == total, end % stride == 0
        start = end
