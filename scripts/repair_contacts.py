"""Run a bounded local contact pass on already simulated Houdini samples."""

import json
import multiprocessing
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.repair.contact_guard import fix_frame, inputs, self_hits
from ai_cloth.repair.contours import settle
from ai_cloth.repair.folds import refine, smooth_delta


def configure(graph, top, options, settings=None, first=None):
    global context
    context = graph, top, options, settings, first


def repair(sample):
    parent = multiprocessing.parent_process()
    if parent and not parent.is_alive():
        raise InterruptedError("Contact repair cancelled")
    graph, top, options, settings, first = context
    if len(sample) == 6:
        p, primary, body, allow, delta, reference = sample
        if reference is not None:
            return settle(
                graph, p, reference, primary, body, top, allow, settings, delta, first
            )
        return refine(graph, p, primary, body, top, allow, settings, delta, first)
    p, body, allow = sample
    return fix_frame(graph, p, body, top, allow, *options)


def run(source, output):
    with np.load(source, allow_pickle=False) as data:
        s = json.loads(str(data["settings"]))
        p, b, times, allow = (data[k] for k in ("P", "body", "times", "allow"))
        graph, top = inputs(
            p,
            data["faces"],
            b,
            data["body_faces"],
            times,
            allow,
            s["offset_mm"],
            s["limit_mm"],
            s["passes"],
        )
        if "layer_ids" in data and data["layer_ids"].size:
            ids = data["layer_ids"]
            if (
                ids.shape != (p.shape[1],)
                or ids.dtype.kind not in "iu"
                or ids.min() < 0
            ):
                raise ValueError("Invalid cloth_layer point IDs")
            corners = ids[graph.faces]
            if np.any(corners != corners[:, :1]):
                raise ValueError("A triangle spans multiple garment layers")
            graph.labels = corners[:, 0].copy()
    options = (s["offset_mm"] * 0.001, s["limit_mm"] * 0.001, s["passes"], s["relax"])
    radius = s.get("patch_mm", 0.0)
    if radius and not s.get("target_garment", "").strip():
        raise ValueError("Select one garment for transfer repair")
    options += (p[0] if s["layers"] else None, radius)
    second = "fold_mm" in s
    if second and (
        not 0 <= s["fold_mm"] <= s["limit_mm"]
        or (s["panels"] and not s["target_garment"].strip())
    ):
        raise ValueError("Check the fold budget and target garment")
    first = set(map(tuple, self_hits(p[0], graph.faces).tolist())) if second else None
    args = graph, top, options, s, first
    contour, shell = s.get("contour_mm", 0), s.get("shell_mm", 0)
    if (
        not 0 <= contour <= s["limit_mm"]
        or not 0 <= shell <= 50
        or (shell and not contour)
        or (contour and (not second or not s.get("target_garment", "").strip()))
    ):
        raise ValueError(
            "Check the contour budget, reference radius and target garment"
        )
    stages = ["primary"] if second else []
    if contour:
        stages.append("pre_contour")
    total = len(p) * (1 + len(stages))
    result = np.empty_like(p)
    rows = []
    workers = min(4, os.cpu_count() or 1, len(p))
    with ProcessPoolExecutor(
        max_workers=workers, initializer=configure, initargs=args
    ) as pool:
        for i, (x, row) in enumerate(pool.map(repair, zip(p, b, allow))):
            result[i] = x
            row["time"] = float(times[i])
            rows.append(row)
            print("AIC_PROGRESS", i + 1, total, 0, flush=True)
        for step, stage in enumerate(stages, 1):
            primary = result.copy()
            jobs = (
                (
                    p[i],
                    primary[i],
                    b[i],
                    allow[i],
                    smooth_delta(p, primary, i) if s["stabilize"] else None,
                    p[0] if stage == "pre_contour" else None,
                )
                for i in range(len(p))
            )
            for i, (x, stats) in enumerate(pool.map(repair, jobs)):
                result[i] = x
                rows[i][stage] = rows[i]["after"]
                rows[i].update(stats)
                print("AIC_PROGRESS", step * len(p) + i + 1, total, 0, flush=True)
    np.savez(output, repaired=result, report=json.dumps(rows, allow_nan=False))


if __name__ == "__main__":
    run(*sys.argv[1:])
