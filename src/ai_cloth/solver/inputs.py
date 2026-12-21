"""Validate a Houdini cloth request before constructing any GPU objects."""

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from ..core.mesh import validate_mesh, oriented_collider, mesh_edges
from .settings import check_settings, frame_count, body_count


def validate_inputs(data, s):
    check_settings(s)
    n = len(data["P"])
    pin = data["pin"]
    if pin.shape != (n,) or pin.dtype.kind != "b":
        raise ValueError("Invalid pin mask")
    if pin.all():
        raise ValueError("All points pinned. Leave at least one free point.")
    expected = dict(
        P=(n, 3), rest=(n, 3), v=(n, 3), targets=(frame_count(s), int(pin.sum()), 3)
    )
    for key, shape in expected.items():
        a = data[key]
        if a.shape != shape or a.dtype != np.float32 or not np.isfinite(a).all():
            raise ValueError(f"Invalid {key}, expected finite float32 {shape}")
    if not np.array_equal(data["P"][pin], data["targets"][0]):
        raise ValueError("Initial pin targets do not match the cloth")
    f = validate_mesh(data["P"][None], data["faces"], "cloth", [s["first"]])
    validate_mesh(data["rest"][None], f, "rest", [s["first"]])
    if len(np.unique(f)) != n:
        raise ValueError("Remove unused cloth points")
    labels = data["component"]
    if not labels.size:
        edges = mesh_edges(f)
        graph = csr_matrix((np.ones(len(edges), bool), edges.T), shape=(n, n))
        _, labels = connected_components(graph, directed=False)
    elif labels.shape != (n,) or labels.dtype.kind not in "iu" or (labels < 0).any():
        raise ValueError("Invalid component_id")
    if (labels[f] != labels[f[:, 0], None]).any():
        raise ValueError("component_id changes within a cloth triangle")
    b, t = data["body"], data["body_faces"]
    if (
        b.ndim != 3
        or b.shape != (body_count(s), b.shape[1], 3)
        or b.dtype != np.float32
    ):
        raise ValueError("Invalid collider sample count or shape")
    if b.shape[1]:
        times = s["first"] + np.arange(len(b)) / (s["substeps"] if s["native"] else 1)
        t = oriented_collider(b, validate_mesh(b, t, "collider", times))
    elif t.shape != (0, 3):
        raise ValueError("Empty collider has faces")
    return f, t, labels


def check_start(data, f, t, *, allow_initial_self=False):
    from igl.copyleft.cgal import remesh_self_intersections
    from ..collision.mesh import contact, intersections

    x = data["P"]
    pairs = remesh_self_intersections(x.astype("d"), f, detect_only=True)[2]
    initial_count = len(pairs)
    if allow_initial_self:
        layers = data.get("layer_ids")
        if (
            layers is None
            or layers.shape != (len(x),)
            or layers.dtype.kind not in "iu"
            or (layers < 0).any()
            or (layers[f] != layers[f[:, :1]]).any()
        ):
            raise ValueError("Direct bake requires one valid layer per triangle")
        hit_layers = layers[f[pairs, 0]]
        pairs = pairs[hit_layers[:, 0] != hit_layers[:, 1]]
    if len(pairs):
        raise ValueError(
            f"Initial cloth self-intersection at triangles {pairs[0].tolist()}"
        )
    if len(t):
        v = data["body"][0]
        inside = np.flatnonzero(contact(x, v, t)[0] < -1e-6)
        if inside.size:
            raise ValueError(f"Initial cloth point {inside[0]} is inside collider")
        hits = intersections(x, f, v, t)
        if len(hits):
            raise ValueError(
                f"Initial cloth triangle {hits[0, 0]} intersects collider triangle {hits[0, 1]}"
            )
    return initial_count
