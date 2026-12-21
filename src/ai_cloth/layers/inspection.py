"""Exact initial garment checks in the external geometry environment."""

import numpy as np

from ai_cloth.collision.mesh import contact, intersections
from ai_cloth.core.mesh import oriented_collider, validate_mesh
from ai_cloth.repair.contact_guard import self_hits


def layer_intersections(x, faces, layers, body, body_faces):
    f = validate_mesh(x[None], faces, "cloth")
    cross = self_hits(x, f)
    pairs = layers[f[cross, 0]]
    different = pairs[:, 0] != pairs[:, 1]
    hits = np.empty((0, 2), dtype=int)
    inside = np.empty(0, dtype=int)
    invalid_body = np.empty(0, dtype="U1")
    if len(body):
        t = validate_mesh(body[None], body_faces, "body")
        hits = intersections(x, f, body, t)
        try:
            t = oriented_collider(body[None], t)
        except ValueError as exc:
            invalid_body = np.array([str(exc)])
        else:
            inside = np.flatnonzero(contact(x, body, t)[0] < -1e-6)
    return {
        "between": cross[different],
        "same": cross[~different],
        "body": hits,
        "inside": inside,
        "invalid_body": invalid_body,
    }
