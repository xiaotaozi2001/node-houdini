"""Solve Houdini geometry with upstream NeDO cloth and optional body coupling."""

import json
import time
from dataclasses import replace

import numpy as np

from ..solver.inputs import check_start, validate_inputs
from ..solver.settings import frame_count, solver_options, step_indices
from ..solver.stitches import validate_stitches
from .binding import bindings, collision_surface
from .options import aligned_options, intervals
from .seams import validate_seam_batches


def simulate(root, data, settings, progress):
    import infer
    import torch
    from nedo.config import (
        inference_weights,
        load_checkpoint,
        load_config,
        resolve_device,
    )
    from nedo.model import ModelBuilder
    from nedo.nn.network import LearnedOptimizer
    from nedo.scene import Scene, place_panels
    from nedo.solver.deformable_body import DeformableBody, DeformableBodyConfig
    from nedo.solver.solver import Solver
    from nedo.state import Control, State

    faces, full_body, components = validate_inputs(data, settings)
    initial_pairs = check_start(
        data,
        faces,
        full_body,
        allow_initial_self=settings.get("allow_initial_self") is True,
    )
    extra = aligned_options(settings)
    collision = collision_surface(data, full_body, settings["alt"])
    attach = bindings(data, collision, settings["attach_ke"])
    if settings["db"] and not len(collision):
        raise ValueError("A deformable body requires an animated collider")
    validate_seam_batches(
        validate_stitches,
        data["stitches"],
        data["ratios"],
        data["pin"],
        faces,
        settings["stitch_stiffness"],
        settings["repeat_seams"],
    )
    rest = data["rest"]
    if settings["panels"]:
        if not len(data["stitches"]):
            raise ValueError("Panel alignment needs stitches on input 3")
        rest = place_panels(rest, data["P"], components)
    options = solver_options(settings)
    base = load_config(root / "config.yaml")
    cfg = replace(
        base,
        material=replace(base.material, **options["material"]),
        physics=replace(base.physics, **options["physics"]),
        solver=replace(base.solver, **options["solver"], **extra["solver"]),
    )
    device = resolve_device()
    torch.cuda.reset_peak_memory_stats(device)
    started = time.monotonic()
    count = frame_count(settings)
    stride = settings["substeps"]
    total = (count - 1) * stride

    def gpu(array):
        return torch.as_tensor(np.ascontiguousarray(array), device=device)

    scene = Scene.procedural(
        rest=gpu(rest),
        positions=gpu(data["P"]),
        velocity=gpu(data["v"]),
        components=components,
        faces=gpu(faces),
        body_faces=gpu(collision),
        device=device,
        pin_mask=gpu(data["pin"]) if data["pin"].any() else None,
        times=np.arange(count, dtype="d") / settings["fps"],
    )
    scene.stitch_indices = gpu(data["stitches"])
    scene.stitch_ratios = gpu(data["ratios"])
    if attach is not None:
        (
            scene.attachment_ids,
            scene.attachment_body_ids,
            scene.attachment_barycentric,
            scene.attachment_offsets,
        ) = map(gpu, attach)
    # Use the upstream float64 clock and torch.lerp, including between cache samples.
    if not settings["native"]:
        scene.body_fn = None
        scene.bodies = gpu(data["body"])
    weights = inference_weights(load_checkpoint(root / "checkpoints/2026-12-05.pt"))
    network = LearnedOptimizer(**weights["config"]["network"]).to(device).eval()
    network.load_state_dict(weights["network"])
    permutation, restore = infer.reorder_scene(scene)
    builder = ModelBuilder(
        scene.rest,
        scene.faces,
        pinned=scene.pin_mask,
        stitches=(scene.stitch_indices, scene.stitch_ratios),
    )
    fabrics = None
    if "fabrics" in data:
        from .fabrics import build_fabric_model

        model, fabrics = build_fabric_model(builder, cfg, data, permutation, restore)
    else:
        model = builder.build(
            cfg.material, cfg.physics, filter_rings=cfg.solver.filter_rings
        )
    solver = Solver(
        model,
        network,
        scene.body_faces,
        config=cfg.solver,
        prescribe_pins=scene.prescribe_before_step,
    )
    solver.energy = infer.with_scene_constraints(solver.energy, scene, extra)
    previous = gpu(data["body"][0])
    joint = None
    output = {}
    if settings["db"]:
        constraints = (
            None
            if attach is None
            else (
                scene.attachment_body_ids,
                scene.attachment_barycentric,
                scene.attachment_offsets,
            )
        )
        joint = DeformableBody(
            solver,
            previous,
            scene.body_faces,
            DeformableBodyConfig(**extra["body"]),
            scene.targets if attach is not None else None,
            attachments=constraints,
        )
        output["body"] = np.empty((count, *previous.shape), "f")
        output["body"][0] = data["body"][0]
    state = State(scene.positions.clone(), scene.velocity.clone())
    for key in ("P", "v"):
        output[key] = np.empty((count, *data[key].shape), "f")
        output[key][0] = data[key]
    metrics = []
    targets = gpu(data["targets"])
    dt = cfg.physics.dt
    stepper = joint if joint is not None else solver
    with torch.no_grad():
        for start, end, measure, save in intervals(
            total, stride, extra["check_stride"]
        ):
            controls = []
            for k in range(start + 1, end + 1):
                body = (
                    gpu(data["body"][k])
                    if settings["native"]
                    else scene.body_at(k * dt)
                )
                pins = None
                if solver.has_pins:
                    a, b, u = step_indices(k, stride)
                    pins = torch.lerp(targets[a], targets[b], u)
                target = (
                    scene.targets(body)
                    if attach is not None and joint is None
                    else None
                )
                controls.append(Control(previous, body, pins, target))
                previous = body
            energy = stepper.step_many(state, controls, compute_last_energy=measure)
            if state.frame != end:
                raise RuntimeError(f"NeDO stopped at {state.frame}, expected {end}")
            actual = joint.positions if joint is not None else body
            if measure:
                row = infer.compute_metrics(
                    state,
                    model,
                    solver,
                    joint,
                    actual,
                    energy,
                    dt,
                    time.monotonic() - started,
                )
                if any(v for k, v in row.items() if k.endswith("_dropped_last_query")):
                    raise RuntimeError(f"Collision buffer overflow at step {end}")
                if row["bad_edge_fraction"] > 0 and not settings["warn_stretch"]:
                    raise RuntimeError(f"Excessive stretch (>4x) at step {end}")
                metrics.append(row)
            if not save:
                continue
            index = end // stride
            for key, values in (("P", state.positions), ("v", state.velocity)):
                output[key][index] = (
                    (values if restore is None else values[restore]).cpu().numpy()
                )
            if joint is not None:
                output["body"][index] = actual.cpu().numpy()
            if any(not np.isfinite(q[index]).all() for q in output.values()):
                raise RuntimeError(f"Non-finite values at step {end}")
            if (
                solver.has_pins
                and np.linalg.norm(
                    output["P"][index, data["pin"]] - data["targets"][index], axis=1
                ).max()
                > 1e-4
            ):
                raise RuntimeError(f"Pin drift at step {end}")
            progress(index, count - 1, torch.cuda.max_memory_allocated() // 2**20)
    report = {
        "device": torch.cuda.get_device_name(),
        "torch": str(torch.__version__),
        "cuda": torch.version.cuda,
        "steps": state.frame,
        "frames": count,
        "initial_self_pairs": initial_pairs,
        "options": options,
        "alignment": extra,
        "attachment_count": len(scene.attachment_ids),
        "stitch_count": len(scene.stitch_indices),
        "collision_triangles": len(collision),
        "panel_alignment": bool(settings["panels"]),
        "stretched_checks": sum(row["bad_edge_fraction"] > 0 for row in metrics),
        "peak_mib": torch.cuda.max_memory_allocated() // 2**20,
        "seconds": round(time.monotonic() - started, 3),
        "metrics": metrics,
    }
    if fabrics is not None:
        report["fabrics"] = fabrics
        report["reordered"] = permutation is not None
    output["log"] = json.dumps(report, allow_nan=False)
    return output
