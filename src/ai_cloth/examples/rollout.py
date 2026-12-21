"""The upstream NeDO rollout contract, including a shorter final interval."""

import itertools
import json
from pathlib import Path

import numpy as np


def verify_mesh(positions, faces, samples, label):
    if (
        positions.ndim != 3
        or positions.shape[0] != samples
        or positions.shape[2] != 3
        or positions.dtype != np.float32
        or faces.ndim != 2
        or faces.shape[1] != 3
        or faces.dtype.kind not in "iu"
    ):
        raise ValueError(f"Invalid {label} dimensions or type")
    if faces.size and (faces.min() < 0 or faces.max() >= positions.shape[1]):
        raise ValueError(f"Out-of-range {label} triangle")
    for i in range(0, samples, 32):
        if not np.isfinite(positions[i : i + 32]).all():
            raise ValueError(f"Non-finite {label} positions")


def validate_samples(data, steps):
    times = data["times"]
    saved = data["saved_steps"]
    interval = float(data["dt"])
    if (
        times.ndim != 1
        or len(times) < 2
        or times[0] != 0
        or not np.isfinite(times).all()
        or np.any(np.diff(times) <= 0)
        or saved.shape != times.shape
        or saved.dtype.kind not in "iu"
        or saved[0] != 0
        or saved[-1] != steps
        or not np.isfinite(interval)
        or interval <= 0
    ):
        raise ValueError("Invalid sample timestamps or incomplete final step")
    # infer.py always records the last step even if it is off the stride.
    stride = int(saved[1])
    if (
        stride <= 0
        or np.any(np.diff(saved.astype(np.int64))[:-1] != stride)
        or not 0 < int(saved[-1]) - int(saved[-2]) <= stride
    ):
        raise ValueError("Missing rollout samples")
    if not np.allclose(times, saved * (interval / stride), rtol=1e-7, atol=1e-9):
        raise ValueError("NeDO step/time mismatch")
    x = data["positions"]
    verify_mesh(x, data["faces"], len(times), "surface")
    verify_mesh(data["body_positions"], data["body_faces"], len(times), "body")
    if (
        not x.shape[1]
        or not len(data["faces"])
        or data["component_id"].shape != (x.shape[1],)
    ):
        raise ValueError("Empty surface or invalid component IDs")
    if "face_component_id" in data and data["face_component_id"].shape != (
        len(data["faces"]),
    ):
        raise ValueError("Invalid face component IDs")


def read_rollout(folder, case):
    path = Path(folder)
    result = json.loads((path / "result.json").read_text(encoding="utf8"))
    steps = result["steps"]
    if (
        result["case"] != case
        or result["status"] != "complete"
        or result.get("failure")
        or steps <= 0
        or not np.isfinite(result["seconds"])
        or result["seconds"] < 0
        or steps != result["total_steps"]
    ):
        raise ValueError("Wrong case or incomplete NeDO result")
    rows = [
        json.loads(line)
        for line in (path / "metrics.jsonl").read_text(encoding="utf8").splitlines()
        if line.strip()
    ]
    if (
        not rows
        or rows[-1]["step"] != steps
        or any(a["step"] >= b["step"] for a, b in itertools.pairwise(rows))
    ):
        raise ValueError("Missing or unordered solver metrics")
    json.dumps(rows, allow_nan=False)
    with np.load(path / "rollout.npz", allow_pickle=False) as archive:
        if json.loads(str(archive["metadata_json"])) != result:
            raise ValueError("NeDO summary and rollout disagree")
        data = {
            k: archive[k]
            for k in (
                "dt",
                "positions",
                "body_positions",
                "faces",
                "body_faces",
                "component_id",
                "times",
                "saved_steps",
            )
        }
        if "face_component_id" in archive:
            data["face_component_id"] = archive["face_component_id"]
    validate_samples(data, steps)
    step_dt = data["times"][-1] / steps
    if any(
        row["step"] <= 0
        or abs(row["time"] - row["step"] * step_dt) > 1e-6
        or not 0 <= row["bad_edge_fraction"] <= 1
        for row in rows
    ):
        raise ValueError("NeDO metrics and sample times disagree")
    worst_edge = max(rows, key=lambda row: row["edge_max"])
    worst_depth = max(
        (row for row in rows if "body_max_depth_mm" in row),
        key=lambda row: row["body_max_depth_mm"],
        default=None,
    )
    report = {
        "case": case,
        "steps": steps,
        "samples": len(data["times"]),
        "points": data["positions"].shape[1],
        "seconds": result["seconds"],
        "fps": 1 / float(data["dt"]),
        "duration": float(data["times"][-1]),
        "edge_max": float(worst_edge["edge_max"]),
        "edge_time": worst_edge["time"],
        "stretched_checks": sum(row["bad_edge_fraction"] > 0 for row in rows),
        "depth_mm": worst_depth["body_max_depth_mm"] if worst_depth else None,
        "depth_time": worst_depth["time"] if worst_depth else None,
        "dropped": max(
            (
                v
                for row in rows
                for k, v in row.items()
                if k.endswith("_dropped_last_query")
            ),
            default=None,
        ),
        "checks": len(rows),
    }
    return data, report


def check_pair(active, reference):
    for key in (
        "times",
        "saved_steps",
        "faces",
        "body_faces",
        "component_id",
        "face_component_id",
    ):
        if not np.array_equal(active.get(key), reference.get(key)):
            raise ValueError(f"Incompatible NeDO runs: {key}")
    for key in ("positions", "body_positions"):
        if not np.array_equal(active[key][0], reference[key][0]):
            raise ValueError(f"Different starting mesh: {key}")


def sample_pair(times, seconds):
    """Clamp to the recorded range. Return exact samples without interpolation."""
    t = float(np.clip(seconds, times[0], times[-1]))
    b = int(np.searchsorted(times, t))
    if b == 0 or abs(float(times[b]) - t) < 1e-8:
        return b, b, 0.0
    if abs(t - float(times[b - 1])) < 1e-8:
        return b - 1, b - 1, 0.0
    return b - 1, b, float((t - times[b - 1]) / (times[b] - times[b - 1]))
