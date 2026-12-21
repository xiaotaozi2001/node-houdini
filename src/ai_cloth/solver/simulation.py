"""Worker-only bridge to the upstream cloth model and time integrator."""

from dataclasses import replace
import json
import time
import numpy as np

from .settings import frame_count, solver_options, step_indices
from .inputs import validate_inputs, check_start


def simulate(root, data, settings, progress):
    import torch
    import infer
    from nedo.config import load_checkpoint, load_config, resolve_device
    from nedo.model import ModelBuilder
    from nedo.nn.network import LearnedOptimizer
    from nedo.scene import Scene
    from nedo.solver.solver import Solver
    from nedo.state import State, Control

    f, t, components = validate_inputs(data, settings)
    check_start(data, f, t)
    options = solver_options(settings)
    base = load_config(root / "config.yaml")
    cfg = replace(
        base,
        **{key: replace(getattr(base, key), **val) for key, val in options.items()},
    )
    device = resolve_device()
    torch.cuda.reset_peak_memory_stats(device)
    started = time.monotonic()
    frames = frame_count(settings)
    steps = settings["substeps"]

    def gpu(a):
        return torch.as_tensor(np.ascontiguousarray(a), device=device)

    def between(series, k):
        a, b, u = step_indices(k, steps)
        if a == b:
            return series[a]
        return torch.lerp(series[a], series[b], u)

    scene = Scene.procedural(
        rest=gpu(data["rest"]),
        positions=gpu(data["P"]),
        velocity=gpu(data["v"]),
        faces=gpu(f),
        body_faces=gpu(t.astype(np.int64, copy=False)),
        components=components,
        times=np.arange(frames) / settings["fps"],
        device=device,
        pin_mask=gpu(data["pin"]) if data["pin"].any() else None,
    )
    ckpt = load_checkpoint(root / "checkpoints/2026-12-05.pt")
    network = LearnedOptimizer(**ckpt["config"]["network"]).to(device).eval()
    network.load_state_dict(ckpt["network"])
    from .stitches import validate_stitches

    stiffness = settings.get("stitch_stiffness", 0.0)
    if "stitches" in data:
        validate_stitches(data["stitches"], data["ratios"], data["pin"], f, stiffness)
        scene.stitch_indices = gpu(data["stitches"].astype("int64"))
        scene.stitch_ratios = gpu(data["ratios"].astype("f"))
    _, restore = infer.reorder_scene(scene)
    model = ModelBuilder(
        scene.rest,
        scene.faces,
        pinned=scene.pin_mask,
        stitches=(scene.stitch_indices, scene.stitch_ratios),
    ).build(cfg.material, cfg.physics, filter_rings=cfg.solver.filter_rings)
    solver = Solver(model, network, scene.body_faces, config=cfg.solver)
    solver.energy = infer.with_scene_constraints(
        solver.energy, scene, {"stitch_stiffness": stiffness}
    )
    state = State(scene.positions.clone(), scene.velocity.clone())
    positions = np.empty((frames, len(data["P"]), 3), "f")
    velocities = np.empty_like(positions)
    positions[0], velocities[0] = data["P"], data["v"]
    # Keep only one output interval's worth of collision samples on the GPU.
    targets = gpu(data["targets"])
    body = data["body"]
    previous = gpu(body[0])
    metrics = []
    pinned = data["pin"]
    with torch.no_grad():
        for i in range(1, frames):
            offset = (i - 1) * steps
            interval = gpu(
                body[offset : offset + steps + 1]
                if settings["native"]
                else body[i - 1 : i + 1]
            )
            controls = []
            for j in range(1, steps + 1):
                current = interval[j] if settings["native"] else between(interval, j)
                target = between(targets, offset + j) if solver.has_pins else None
                controls.append(Control(previous, current, target))
                previous = current
            measure = i % settings["metrics_every"] == 0 or i == frames - 1
            energy = solver.step_many(state, controls, compute_last_energy=measure)
            if state.frame != i * steps:
                raise RuntimeError(f"NeDO stopped at step {state.frame}")
            if measure:
                row = infer.compute_metrics(
                    state,
                    model,
                    solver,
                    None,
                    current,
                    energy,
                    cfg.physics.dt,
                    time.monotonic() - started,
                )
                if any(v for k, v in row.items() if k.endswith("_dropped_last_query")):
                    raise RuntimeError(
                        f"Collision buffer overflow at step {state.frame}"
                    )
                if row["bad_edge_fraction"] > 0:
                    raise RuntimeError(f"Excessive stretch (>4x) at step {state.frame}")
                metrics.append(row)
            for dst, values in (
                (positions, state.positions),
                (velocities, state.velocity),
            ):
                dst[i] = (values if restore is None else values[restore]).cpu().numpy()
                if not np.isfinite(dst[i]).all():
                    raise RuntimeError(
                        f"Non-finite result at frame {settings['first'] + i}"
                    )
            if (
                solver.has_pins
                and np.max(
                    np.linalg.norm(positions[i, pinned] - data["targets"][i], axis=1)
                )
                > 1.0e-4
            ):
                raise RuntimeError(f"Pin drift at frame {settings['first'] + i}")
            progress(i, frames - 1, torch.cuda.max_memory_allocated() // 2**20)
    report = dict(
        device=torch.cuda.get_device_name(),
        torch=str(torch.__version__),
        cuda=torch.version.cuda,
        steps=state.frame,
        frames=frames,
        stitch_count=len(scene.stitch_indices),
        stitch_stiffness=stiffness,
        options=options,
        peak_mib=torch.cuda.max_memory_allocated() // 2**20,
        seconds=round(time.monotonic() - started, 3),
        metrics=metrics,
    )
    return dict(P=positions, v=velocities, log=json.dumps(report, allow_nan=False))
