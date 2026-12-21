"""Bounded affine corrections on a single garment after deformation transfer."""

import numpy as np
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from ..collision.mesh import contact
from ..core.mesh import length
from .contact_patch import BARY, bounded


def _regions(points, seeds, folds, radius):
    """Group neighbouring contacts without a dense all-pairs seed matrix."""
    xyz = points[seeds].astype(float)
    # Thin the seed cloud only for clustering. Distances use all the seeds.
    _, first, inverse = np.unique(
        np.floor((xyz - xyz.min(0)) / (radius / 8)),
        axis=0,
        return_index=True,
        return_inverse=True,
    )
    tree = cKDTree(xyz[first])
    edges = tree.sparse_distance_matrix(tree, 0.8 * radius, output_type="coo_matrix")
    count, labels = connected_components(edges, directed=False)
    labels = labels[inverse.ravel()]
    dist, closest = cKDTree(xyz).query(points)
    group = labels[closest]
    # An affine map preserves incidence in the core of a fold. Avoid a large
    # influence on ordinary smooth patches without nearby self-intersections.
    core = np.full(count, radius / 4)
    core[group[folds[dist[folds] < radius / 4]]] = radius
    centers = np.zeros((count, 3))
    np.add.at(centers, labels, xyz)
    centers /= np.bincount(labels)[:, None]
    scale = 0.6 * core
    np.maximum.at(scale, labels, length(xyz - centers[labels]))
    weight = np.clip(2.5 - 1.5 * dist / core[group], 0, 1)
    return group, weight, centers, scale


def _nearby(surface, points, reach):
    """Cull distant triangles for trial distances only, retaining a safety band."""
    vertices, faces = surface
    xyz = vertices[faces]
    keep = (
        (xyz.max(1) >= points.min(0) - reach) & (xyz.min(1) <= points.max(0) + reach)
    ).all(1)
    if not keep.any():
        return None
    ids, inverse = np.unique(faces[keep], return_inverse=True)
    return vertices[ids], inverse.reshape(-1, 3).astype(np.int64)


def _probes(x, y, indices, triangles, surface, side, margin, limit, refine):
    """Use closest features for directions. Exact triangle tests decide acceptance."""
    base = x[indices]
    gap, _, normal = contact(y[indices], *surface)
    if refine:
        near = np.zeros(len(x), bool)
        near[indices[(side * gap < 4 * margin) & (side * gap >= -limit)]] = True
        faces = triangles[near[triangles].any(1)]
        if not len(faces):
            return
        base = (BARY @ x[faces]).reshape(-1, 3)
        gap, _, normal = contact((BARY @ y[faces]).reshape(-1, 3), *surface)
    gap *= side
    use = (gap < margin) & (gap >= -limit)
    if use.any():
        yield base[use], margin - gap[use], normal[use] * side


def _step(basis, depths, normals):
    # Project the four coefficients per coordinate onto the active half spaces.
    delta = np.zeros((4, 3))
    for i in np.argsort(-depths, kind="stable"):
        b, n = basis[i], normals[i]
        remaining = depths[i] - b @ delta @ n
        if remaining > 0:
            delta += np.outer(b, n) * (remaining / (b @ b))
    return delta


def _separating_axis(p, q):
    """Find the direction of least overlap of two non-degenerate triangles."""
    a = np.roll(p, -1, axis=0) - p
    b = np.roll(q, -1, axis=0) - q
    axes = np.vstack(
        (
            np.cross(a[0], a[1]),
            np.cross(b[0], b[1]),
            np.cross(a[:, None], b[None, :]).reshape(-1, 3),
        )
    )
    axes = axes[length(axes) > 1e-12]
    if not len(axes):
        return None
    axes /= length(axes)[:, None]
    axes = np.vstack((axes, -axes))
    gaps = (p @ axes.T).min(0) - (q @ axes.T).max(0)
    best = gaps.argmax()
    if gaps[best] < -0.0005:
        return None  # Deep or ambiguous overlap belongs to the rollback path.
    return axes[best]


def separate_new_folds(original, candidate, faces, pairs, budget):
    """Resolve shallow new overlaps caused by clipping the affine field.

    Only propose changes to the new pairs. The caller must inspect the whole
    mesh again, including the previously intersecting pairs and the body.
    """
    z = candidate.astype(float)
    for a, b in faces[pairs]:
        axis = _separating_axis(z[a], z[b])
        if axis is None:
            continue
        for _ in range(6):
            i = a[np.argmin(z[a] @ axis)]
            j = b[np.argmax(z[b] @ axis)]
            gap = (z[i] - z[j]) @ axis
            if i == j or gap > 2e-7:
                break
            # Sub-micron clearance for the float32 handoff.
            delta = (5e-7 - gap) * axis
            for point, sign in ((i, 1), (j, -1)):
                shift = z[point] - original[point] + sign * delta * 0.6
                scale = min(1.0, budget[point] / max(1e-12, length(shift)))
                z[point] = original[point] + shift * scale
    return bounded(original, z, budget)


def transfer_patch(
    graph, x, body, top, before, allow, margin, limit, iterations, reference, radius
):
    """Return candidate positions and independently reversible patch IDs."""
    f, labels = graph.faces, graph.labels
    empty = np.full(len(x), -1, dtype=int)
    selected = np.unique(labels[(allow[f] > 0).any(1)])
    if not len(selected):
        return x, empty
    if len(selected) != 1 or reference is None:
        raise ValueError("Transfer repair requires one editable layer and a reference")
    mobile = labels == selected[0]
    pairs = before.cross
    affected = pairs[mobile[pairs[:, 0]] != mobile[pairs[:, 1]]]
    moving = affected[mobile[affected]]
    fixed = affected[~mobile[affected]]
    hits = before.hits[:, 0]
    seeds = np.unique(
        np.concatenate(
            (
                f[moving].ravel(),
                f[hits[mobile[hits]]].ravel(),
                before.inside,
            )
        )
    )
    seeds = seeds[allow[seeds] > 0]
    if not len(seeds):
        return x, empty

    surfaces = []
    for layer in np.unique(labels[fixed]):
        faces = f[labels == layer]
        ids = np.unique(f[moving[labels[fixed] == layer]])
        gap = contact(reference[ids], reference, faces)[0]
        # Open sheets need an unambiguous reference side. Reversing the
        # winding reverses both the sign and the normal.
        if np.all(gap > 0) or np.all(gap < 0):
            surfaces.append(((x, faces), float(np.sign(gap[0]))))
    surfaces.append(((body, top), 1.0))
    folds = np.unique(f[pairs[mobile[pairs].all(1)]])
    group, weight, centers, scale = _regions(x, seeds, folds, radius)
    active = (weight > 0) & (allow > 0)
    patches = np.where(active, group, -1)
    y = x.copy()
    for k, center in enumerate(centers):
        ids = np.flatnonzero(patches == k)
        if not len(ids):
            continue
        triangles = f[mobile & (patches[f] == k).any(1)]
        sample = np.unique(triangles)
        nearby = []
        for surface, side in surfaces:
            subset = _nearby(surface, x[sample], 3 * limit + 4 * margin)
            if subset is not None:
                nearby.append((subset, side))

        def basis(z):
            return np.column_stack(((z - center) / scale[k], np.ones(len(z))))

        coefficients = np.zeros((4, 3))
        local = basis(x[ids])
        for iteration in range(iterations):
            probes = [
                row
                for surface, side in nearby
                for row in _probes(
                    x, y, sample, triangles, surface, side, margin, limit, iteration > 0
                )
            ]
            if not probes:
                if not iteration:
                    continue  # A face can intersect even with all its vertices clear.
                break
            coord, depth, normal = (np.concatenate(col) for col in zip(*probes))
            coefficients += _step(basis(coord), depth, normal)
            proposal = x[ids] + (local @ coefficients) * weight[ids, None]
            result = bounded(x[ids], proposal, limit * allow[ids])
            if np.array_equal(y[ids], result):
                break
            y[ids] = result
    return y, patches
