"""Validate each seam even for sources that deliberately repeat a stitch."""

import numpy as np


def validate_seam_batches(
    validate, indices, ratios, pins, faces, stiffness, allow_repeat
):
    if not allow_repeat or not len(indices):
        validate(indices, ratios, pins, faces, stiffness)
        return
    # Split repeated effective endpoint pairs across validation batches only.
    # The optimizer receives the full constraint array in its original order.
    batches = []
    counts = {}
    for row, ((i, j, k), r) in enumerate(zip(indices, ratios, strict=True)):
        if r == 0 or r == 1:
            key = tuple(sorted((i, j if r == 0 else k)))
        else:
            key = (i, min(j, k), max(j, k), round(float(r if j < k else 1 - r), 6))
        level = counts.get(key, 0)
        if level == len(batches):
            batches.append([])
        if level >= 32:
            raise ValueError("Excessive repeated stitch constraints")
        batches[level].append(row)
        counts[key] = level + 1
    for rows in batches:
        take = np.asarray(rows)
        validate(indices[take], ratios[take], pins, faces, stiffness)
