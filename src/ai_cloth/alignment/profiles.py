"""Read only the pinned checkout's cloth YAML. Never load geometry in a preset callback."""

from ..solver.settings import solver_options
from .options import ALIGN_DEFAULTS, CLOTH_PRESETS, aligned_options


def read_profile(root, case):
    import yaml

    if case not in CLOTH_PRESETS:
        raise ValueError(f"Unknown cloth preset {case}")
    path = root / "examples/configs" / (case + ".yaml")
    plan = yaml.safe_load(path.read_text(encoding="utf8"))
    if (path.parent / plan["base_config"]).resolve() != (
        root / "config.yaml"
    ).resolve():
        raise ValueError("Unexpected NeDO base config")
    base = yaml.safe_load((root / "config.yaml").read_text(encoding="utf8"))
    mat, phy, sol = [
        base[k] | (plan.get(k) or {}) for k in ("material", "physics", "solver")
    ]
    mapping = {
        "material": {
            "density",
            "tri_ke",
            "tri_ka",
            "edge_ke",
            "friction",
            "cloth_friction",
        },
        "physics": {
            "dt",
            "gravity",
            "body_contact_radius",
            "body_contact_stiffness",
            "cloth_contact_radius",
            "cloth_contact_stiffness",
        },
        "solver": {
            "iterations",
            "filter_rings",
            "dat",
            "collision_backend",
            "query_radius",
            "grid_row_reserve",
            "graph_pair_reserve",
        },
    }
    for key, supported in mapping.items():
        extra = set(plan.get(key) or {}) - supported
        if extra:
            raise ValueError(f"Unsupported NeDO {key} overrides: {sorted(extra)}")
    deform = plan.get("deformable_body") or {}
    if deform is True:
        deform = {}
    if set(deform) - {
        "regularization",
        "membrane_stiffness",
        "target_stiffness",
        "query_radius_scale",
    }:
        raise ValueError("Unsupported deformable body overrides")
    stride = plan["save_stride"]
    fps = 1 / (phy["dt"] * stride)
    p = dict(ALIGN_DEFAULTS)
    p.update(
        {k: mat[k] for k in ("density", "tri_ke", "tri_ka", "edge_ke", "friction")}
    )
    p.update(
        cloth_friction=mat.get("cloth_friction", mat["friction"]),
        gravity=phy["gravity"],
        body_mm=phy["body_contact_radius"] * 1000,
        cloth_mm=phy["cloth_contact_radius"] * 1000,
        body_stiffness=phy["body_contact_stiffness"],
        cloth_stiffness=phy["cloth_contact_stiffness"],
        query_mm=sol["query_radius"] * 1000,
        iterations=sol["iterations"],
        backend=sol["collision_backend"],
        dat=int(sol["dat"]),
        rings=sol["filter_rings"],
        substeps=stride,
        check_steps=plan["check_stride"],
        rowreserve=sol.get("grid_row_reserve", [0, 0]),
        pairreserve=sol.get("graph_pair_reserve", [0, 0]),
        stitch_stiffness=plan.get("stitch_stiffness", 0.0),
        attach_ke=plan.get("attachment_stiffness", 0.0),
        db=int(bool(plan.get("deformable_body"))),
        target_ke=deform.get("target_stiffness", 100.0),
        membrane_ke=deform.get("membrane_stiffness", 800.0),
        regularization=deform.get("regularization", "membrane"),
        query_scale=deform.get("query_radius_scale", 1.2),
        alt=int(bool(plan.get("exclude_hand_contact"))),
        panels=int("stitch_stiffness" in plan),
        repeat_seams=int(case == "rumba"),
        require_rest=int(case != "sphere"),
        native=int(case == "sphere"),
    )
    # An artist's stop-on-stretch choice is independent of the preset.
    p.pop("warn_stretch")
    s = dict(p, first=1, last=2, metrics_every=1, warn_stretch=0, fps=fps)
    solver_options(s)
    aligned_options(s)
    return {"case": case, "fps": fps, "parameters": p}
