"""Static garment-to-triangle bindings and optional collision topology."""

import numpy as np

from ..core.mesh import oriented_collider, validate_mesh


def collision_surface(data, body_faces, use_alternate):
    if not use_alternate:
        return body_faces
    if not len(body_faces):
        raise ValueError("Alternate collision faces need an animated body on input 2")
    xyz = data["body"]
    alt = validate_mesh(xyz, data["collision_faces"], "alternate collider")
    return oriented_collider(xyz, alt)


def nearest_bindings(x, body, faces):
    """Match the triangle-local basis used in nedo.scene.attachment_targets."""
    import igl

    xyz = body.astype("d")
    _, indices, closest = igl.point_mesh_squared_distance(x.astype("d"), xyz, faces)
    ids = faces[indices]
    a, b, c = xyz[ids].transpose(1, 0, 2)
    u, v = b - a, c - a
    lengths = np.linalg.norm(u, axis=1, keepdims=True)
    tangent = u / lengths
    normal = np.cross(u, v)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    side = np.cross(normal, tangent)

    def dot(left, right):
        return np.sum(left * right, axis=1)

    z = dot(closest - a, side) / dot(v, side)
    y = (dot(closest - a, tangent) - z * dot(v, tangent)) / lengths[:, 0]
    bary = np.column_stack([1 - y - z, y, z])
    delta = x - closest
    offsets = np.column_stack([dot(delta, axis) for axis in (tangent, side, normal)])
    return ids, bary.astype("f"), offsets.astype("f")


def bindings(data, faces, stiffness):
    ids = data["attach_ids"]
    n = len(ids)
    if ids.shape != (n,) or ids.dtype.kind not in "iu" or len(np.unique(ids)) != n:
        raise ValueError("Invalid or repeated attachment IDs")
    if not stiffness:
        return None
    if not n or not len(faces):
        raise ValueError(
            "Attachment stiffness needs an attach point group on input 1 and a collider on input 2"
        )
    if ids.min() < 0 or ids.max() >= len(data["P"]) or data["pin"][ids].any():
        raise ValueError(
            "Invalid attachment index or a point belongs to both pin and attach"
        )
    if "attach_tri" in data:
        tri, bary, offsets = [
            data[key] for key in ("attach_tri", "attach_bary", "attach_offset")
        ]
    else:
        tri, bary, offsets = nearest_bindings(data["P"][ids], data["body"][0], faces)
    if (
        any(a.shape != (n, 3) for a in (tri, bary, offsets))
        or tri.dtype.kind not in "iu"
    ):
        raise ValueError(
            "Expected three body IDs, barycentric weights and local offsets per attachment"
        )
    if (
        not np.isfinite(offsets).all()
        or not np.isfinite(bary).all()
        or bary.min() < -1e-5
        or bary.max() > 1 + 1e-5
        or not np.allclose(bary.sum(1), 1.0, atol=1e-5)
    ):
        raise ValueError("Invalid attachment weights or offsets")
    active = set(map(tuple, np.sort(faces, axis=1)))
    if any(tuple(row) not in active for row in np.sort(tri, axis=1)):
        raise ValueError("Attachment target is not an active body triangle")
    return (
        ids.astype("int64"),
        tri.astype("int64"),
        bary.astype("f"),
        offsets.astype("f"),
    )
