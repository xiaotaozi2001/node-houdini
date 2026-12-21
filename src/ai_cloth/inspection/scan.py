"""Measure signed gaps, triangle contacts and self-intersections without moving points."""

import numpy as np
from igl.copyleft.cgal import remesh_self_intersections
from ..collision.mesh import contact, intersections
from ..core.mesh import validate_mesh, oriented_collider


def scan(P, faces, body, body_faces, times, progress=None):
    if (
        len(times) != len(P)
        or len(body) != len(P)
        or not np.isfinite(times).all()
        or np.any(np.diff(times) <= 0)
    ):
        raise ValueError("Expected one cloth and collider per increasing time")
    f = validate_mesh(P, faces, "cloth", times)
    t = oriented_collider(body, validate_mesh(body, body_faces, "body", times))
    values = np.zeros_like(P, dtype="f")
    rows = []
    for i, (x, b) in enumerate(zip(P, body)):
        gap = contact(x, b, t)[0] * 1000.0
        if not np.isfinite(gap).all():
            raise ValueError(f"Invalid distances at {times[i]}")
        hit = intersections(x, f, b, t)
        cross = remesh_self_intersections(x.astype("d"), f, detect_only=True)[2]
        body_ids = np.unique(hit[:, 0])
        self_ids = np.unique(cross)
        values[i, :, 0] = gap
        values[i, f[body_ids].ravel(), 1] = 1
        values[i, f[self_ids].ravel(), 2] = 1
        rows.append(
            dict(
                time=float(times[i]),
                pairs=len(hit),
                self_pairs=len(cross),
                inside=int((gap < 0).sum()),
                depth_mm=max(0.0, -float(gap.min())),
                body_faces=body_ids.tolist(),
                self_faces=self_ids.tolist(),
            )
        )
        if progress:
            progress(i + 1, len(P))
    return values, rows
