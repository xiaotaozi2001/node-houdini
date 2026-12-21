"""Canonical seam indices use the original cloth point order."""

import numpy as np


def validate_stitches(indices, ratios, pin, faces, stiffness):
    if (
        indices.shape != (len(ratios), 3)
        or indices.dtype.kind not in "iu"
        or ratios.ndim != 1
    ):
        raise ValueError("Expected one index triple and ratio per stitch")
    if not len(indices):
        return
    if not np.isfinite(stiffness) or stiffness <= 0:
        raise ValueError("Set a positive stitch stiffness")
    if indices.min() < 0 or indices.max() >= len(pin):
        raise ValueError("Stitch cloth point index out of range")
    if not np.isfinite(ratios).all() or ((ratios < 0) | (ratios > 1)).any():
        raise ValueError("stitch_ratio must be in [0,1]")
    edges = {
        tuple(sorted((a, b))) for tri in faces for a, b in zip(tri, tri[[1, 2, 0]])
    }
    seen = set()
    for row, ((i, j, k), r) in enumerate(zip(indices, ratios)):
        if i in (j, k) or (j == k and r != 0):
            raise ValueError(f"Degenerate stitch {row}")
        if j != k and tuple(sorted((j, k))) not in edges:
            raise ValueError(f"Stitch {row} targets a missing cloth edge")
        ids = (i, j if r == 0 else k) if r in (0, 1) else (i, j, k)
        if all(pin[p] for p in ids):
            raise ValueError(f"Stitch {row} has only fixed points")
        key = (
            tuple(sorted(ids))
            if len(ids) == 2
            else (i, min(j, k), max(j, k), round(float(r if j < k else 1 - r), 6))
        )
        if key in seen:
            raise ValueError(f"Duplicate stitch {row}")
        seen.add(key)
