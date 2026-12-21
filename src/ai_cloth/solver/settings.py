"""Unit conversions and sample counts shared by the HDA and NeDO worker."""

import math

# Parameter names, defaults, lower and upper bounds.
SIM_FLOATS = {
    "stitch_stiffness": (1000.0, 0.0, 1e7),
    "density": (0.2, 0.0001, 100),
    "tri_ke": (10.0, 0, 1e6),
    "tri_ka": (20.0, 0, 1e6),
    "edge_ke": (0.001, 0, 1e3),
    "friction": (0.6, 0, 10),
    "cloth_friction": (0.6, 0, 10),
    "gravity": (9.81, 0, 1000),
    "body_mm": (2.0, 0.001, 1000),
    "cloth_mm": (2.0, 0.001, 1000),
    "query_mm": (20.0, 0.001, 2000),
    "body_stiffness": (1000.0, 0, 1e7),
    "cloth_stiffness": (1000.0, 0, 1e7),
}
SIM_INTS = {
    "substeps": (13, 1, 128),
    "iterations": (30, 1, 256),
    "metrics_every": (6, 1, 240),
}
SIM_KEYS = ("first", "last", "native", "dat", "backend", *SIM_FLOATS, *SIM_INTS)


def check_settings(s):
    if not math.isfinite(s["fps"]) or s["fps"] <= 0 or s["last"] <= s["first"]:
        raise ValueError("Use positive FPS and at least two frames")
    for key in ("first", "last", *SIM_INTS):
        if type(s[key]) is not int:
            raise ValueError("Expected integer " + key)
    for key, (_, low, high) in {**SIM_FLOATS, **SIM_INTS}.items():
        if key == "stitch_stiffness" and key not in s:
            continue
        if not low <= s[key] <= high:
            raise ValueError(f"{key} must be within [{low}, {high}]")
    if s["backend"] not in ("counting", "grid"):
        raise ValueError("Invalid collision backend")
    if s["query_mm"] <= max(s["body_mm"], s["cloth_mm"]):
        raise ValueError("Query radius must exceed both contact radii")


def solver_options(s):
    check_settings(s)
    return dict(
        material={
            k: s[k]
            for k in (
                "density",
                "tri_ke",
                "tri_ka",
                "edge_ke",
                "friction",
                "cloth_friction",
            )
        },
        physics=dict(
            dt=1.0 / (s["fps"] * s["substeps"]),
            gravity=s["gravity"],
            body_contact_radius=s["body_mm"] * 0.001,
            cloth_contact_radius=s["cloth_mm"] * 0.001,
            body_contact_stiffness=s["body_stiffness"],
            cloth_contact_stiffness=s["cloth_stiffness"],
        ),
        solver=dict(
            iterations=s["iterations"],
            dat=bool(s["dat"]),
            collision_backend=s["backend"],
            query_radius=s["query_mm"] * 0.001,
        ),
    )


def frame_count(s):
    return s["last"] - s["first"] + 1


def body_count(s):
    return 1 + (frame_count(s) - 1) * (s["substeps"] if s["native"] else 1)


def step_indices(step, substeps):
    """Read exact endpoints without an out-of-range fetch at the last frame."""
    left, rem = divmod(step, substeps)
    return left, left + int(rem != 0), rem / substeps
