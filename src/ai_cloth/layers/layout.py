"""Assign whole polygons to authored garment layers, independent of sewing panels."""

import numpy as np


def layer_components(n, ids):
    """Connected components ordered by their first point, for triangles and quads."""
    root = np.arange(n, dtype="i")
    rows, cols = np.nonzero(ids[:, 1:] >= 0)
    a, b = ids[rows, 0], ids[rows, cols + 1]
    while True:
        x, y = root[a], root[b]
        different = x != y
        if not different.any():
            return np.unique(root, return_inverse=True)[1].astype("i")
        a, b = a[different], b[different]
        x, y = x[different], y[different]
        np.minimum.at(root, np.maximum(x, y), np.minimum(x, y))
        while not np.array_equal(root, root[root]):
            root = root[root]


def layer_order(text):
    if not text.strip():
        return []
    keys = [v.strip() for v in text.replace("，", ",").split(",")]
    if not all(keys) or len(keys) != len(set(keys)):
        raise ValueError(
            "请按内到外填写不重复的层名。Use unique comma-separated layers."
        )
    return keys


def layer_groups(count, groups):
    labels = np.full(count, -1, dtype="i")
    for index, (name, members) in enumerate(groups):
        if not len(members):
            raise ValueError(
                f"缺少面组或面组为空。Missing or empty primitive group: {name}"
            )
        if (labels[members] >= 0).any():
            raise ValueError(f"面组重叠。Overlapping primitive group: {name}")
        labels[members] = index
    missing = np.flatnonzero(labels < 0)
    if len(missing):
        raise ValueError(
            f"面 {missing[0]} 没有分层。Assign every primitive to one group."
        )
    return labels


def resolve_layers(n, ids, values, primitive=False, order=()):
    """Return point ids, primitive ids and stable inner-to-outer names."""
    values = np.asarray(values)
    if (
        values.shape != (len(ids) if primitive else n,)
        or values.dtype.kind not in "iuU"
    ):
        raise ValueError("Use one integer or string layer per point or primitive.")
    labels, first, inverse = np.unique(values, return_index=True, return_inverse=True)
    inverse = inverse.reshape(-1)
    names = list(map(str, labels))
    if any(not k.strip() for k in names):
        raise ValueError("空层名。Set a layer on every garment before Merge.")
    if order:
        if len(order) != len(set(order)) or set(order) != set(names):
            raise ValueError(
                "层顺序必须包含所有层各一次。Expected layers: " + ", ".join(names[:24])
            )
        sorted_names = list(order)
    else:
        sorted_names = (
            [names[i] for i in np.argsort(first)] if values.dtype.kind == "U" else names
        )
    rank = {v: i for i, v in enumerate(sorted_names)}
    dense = np.asarray([rank[k] for k in names], dtype="i")[inverse]
    rows, cols = np.nonzero(ids >= 0)
    vertices = ids[rows, cols]
    points = np.full(n, -1, dtype="i")
    faces = dense if primitive else dense[ids[:, 0]]
    points[vertices] = faces[rows]
    if (points < 0).any():
        raise ValueError("请先清除孤立点。Remove unused points before solving.")
    if not primitive:
        points = dense
    bad = np.flatnonzero(points[vertices] != faces[rows])
    if len(bad):
        j = bad[0]
        raise ValueError(
            f"面 {rows[j]} 的点 {vertices[j]} 跨层。拆开共享点或统一层号。"
            "Split shared points or assign a single layer to the whole face."
        )
    return points, faces, sorted_names


def layer_normals(p, triangles):
    a, b, c = p[triangles].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    total = np.zeros_like(p)
    for corner in triangles.T:
        np.add.at(total, corner, normal)
    size = np.linalg.norm(total, axis=1, keepdims=True)
    if np.any(size <= 1e-12):
        raise ValueError(
            "法线无效，请检查面朝向。Check polygon winding and degenerate faces."
        )
    return total / size
