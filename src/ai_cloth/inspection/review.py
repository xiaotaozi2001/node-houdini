"""Contact evidence in the input meshes' original point and primitive numbering."""

import numpy as np

from ..core.mesh import oriented_collider, validate_mesh
from ..repair.contact_guard import inspect


def mapping(ids, faces, count):
    """Match Houdini's triangle/quad split and reject mismatched face IDs."""
    if ids.shape != (len(faces),) or ids.dtype.kind not in "iu":
        raise ValueError("Missing triangle to primitive mapping")
    if ids.min() < 0 or ids.max() >= count:
        raise ValueError("Invalid primitive index")
    return ids


def review(
    P, faces, body, body_faces, times, prim, collider_prim, layers, progress=None
):
    if (
        times.shape != (len(P),)
        or len(body) != len(P)
        or not np.isfinite(times).all()
        or np.any(np.diff(times) <= 0)
    ):
        raise ValueError("Expected one cloth and one body per increasing time")
    f = validate_mesh(P, faces, "cloth", times)
    t = oriented_collider(body, validate_mesh(body, body_faces, "body", times))
    if layers.ndim != 1 or layers.dtype.kind not in "iu" or (layers < 0).any():
        raise ValueError("Invalid layer labels")
    mapping(prim, f, len(layers))
    mapping(collider_prim, t, len(t))
    rows = []
    for i, (x, v) in enumerate(zip(P, body)):
        contacts = inspect(x, f, v, t)
        hits = contacts.hits
        pairs = prim[contacts.cross]
        between = layers[pairs[:, 0]] != layers[pairs[:, 1]]
        # Preserve each triangle hit, even if two triangles map to the same quad.
        rows.append(
            dict(
                time=float(times[i]),
                inside=contacts.inside.tolist(),
                depth_mm=max(0.0, -float(contacts.gap.min()) * 1000),
                body=np.column_stack(
                    (prim[hits[:, 0]], collider_prim[hits[:, 1]])
                ).tolist(),
                within=pairs[~between].tolist(),
                between=pairs[between].tolist(),
            )
        )
        if progress:
            progress(i + 1, len(P))
    return rows
