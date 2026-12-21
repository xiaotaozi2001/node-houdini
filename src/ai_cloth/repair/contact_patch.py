"""Generate bounded local displacements on a previously simulated cloth mesh."""

import igl
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components

from ..core.mesh import length, mesh_edges

# Probe the face interior as well as the edges. Final acceptance uses exact tests.
BARY = (
    np.array([(a, b, 6 - a - b) for a in range(7) for b in range(7 - a)], dtype=float)
    / 6
)


class ClothGraph:
    def __init__(self, n, faces):
        self.faces = faces
        i, j = mesh_edges(faces).T
        edges = np.concatenate([i, j]), np.concatenate([j, i])
        self.adj = csr_matrix((np.ones(2 * len(i)), edges), shape=(n, n))
        self.adj.data /= np.repeat(
            np.maximum(np.diff(self.adj.indptr), 1), np.diff(self.adj.indptr)
        )
        self.component = connected_components(self.adj, directed=False)[1]
        self.labels = self.component[faces[:, 0]]

    def region(self, points, rings=1):
        mask = np.zeros(self.adj.shape[0], bool)
        mask[points] = True
        for _ in range(rings):
            mask |= self.adj @ mask > 0
        return mask


class Projector:
    """Use nearest body features for trial directions only."""

    def __init__(self, body, faces):
        self.body = np.ascontiguousarray(body, dtype=float)
        self.faces = faces
        self.tree = igl.AABB()
        self.tree.init(self.body, faces)
        a, b, c = self.body[faces].transpose(1, 0, 2)
        normal = np.cross(b - a, c - a)
        self.normal = normal / length(normal)[:, None]

    def correction(self, x, faces, margin, allow):
        probes = (BARY @ x[faces]).reshape(-1, 3)
        d, idx, cp = self.tree.squared_distance(self.body, self.faces, probes)
        offset = probes - cp
        normal = self.normal[idx]
        dist = np.sqrt(d)
        gap = np.where((normal * offset).sum(1) < 0, -dist, dist)
        rows = np.argmin(gap.reshape(len(faces), -1), axis=1)
        ids = rows + len(BARY) * np.arange(len(faces))
        use = gap[ids] < margin
        ids = ids[use]
        basis = BARY[rows[use]]
        corners = faces[use]
        direction = normal[ids].copy()
        valid = dist[ids] > 1.0e-9
        direction[valid] = offset[ids[valid]] / gap[ids[valid], None]
        mobile = allow[corners] * basis
        scale = (margin - gap[ids]) / np.maximum((basis * mobile).sum(1), 0.1)
        delta = direction * scale[:, None]
        disp = np.zeros_like(x)
        count = np.zeros(len(x))
        np.add.at(disp, corners, mobile[:, :, None] * delta[:, None, :])
        np.add.at(count, corners, mobile > 0)
        return disp / np.maximum(1, count[:, None])


def bounded(original, proposal, budget):
    shift = proposal - original
    scale = np.minimum(1.0, budget / np.maximum(length(shift), 1.0e-15))
    x = (original + scale[:, None] * shift).astype("f")
    over = length(x.astype(float) - original) > budget
    if over.any():
        x[over] = original[over] + shift[over] * scale[over, None] * 0.999
        over = length(x.astype(float) - original) > budget
        x[over] = original[over]
    return x


def separate_layers(x, reference, faces, pairs, allow, margin):
    """Choose the original side only where both triangles have a clear reference."""
    corners = faces[pairs]

    def planes(points):
        a, b, c = points[corners[:, 0]].transpose(1, 0, 2)
        normal = np.cross(b - a, c - a)
        normal /= np.maximum(length(normal)[:, None], 1e-15)
        return normal, np.einsum(
            "ijk,ik->ij", points[corners[:, 1]] - a[:, None, :], normal
        )

    _, old = planes(reference)
    normal, current = planes(x)
    side = np.where(old.min(1) > 0, 1, np.where(old.max(1) < 0, -1, 0))
    gap = (current * side[:, None]).min(1)
    mobile = allow[corners].mean(2).sum(1)
    step = np.maximum(margin - gap, 0) * side / np.maximum(mobile, 1e-9)
    shift = normal * step[:, None]
    delta = np.zeros_like(x)
    count = np.zeros(len(x))
    for i, sign in enumerate((-1, 1)):
        ids = corners[:, i]
        np.add.at(delta, ids, sign * shift[:, None, :])
        np.add.at(count, ids, (step != 0)[:, None])
    x += delta * (allow / np.maximum(count, 1))[:, None]


def propose(
    graph,
    original,
    v,
    t,
    hits,
    negative,
    cross,
    allow,
    margin,
    budget,
    iterations,
    relax,
    reference=None,
):
    f = graph.faces
    seed = np.union1d(f[hits[:, 0]].ravel(), negative)
    between = graph.labels[cross[:, 0]] != graph.labels[cross[:, 1]]
    layers = cross[between] if reference is not None else cross[:0]
    if len(layers):
        seed = np.union1d(seed, f[layers].ravel())
    if relax and len(cross):
        same = cross[~between]
        self_ids = np.unique(f[same])
        seed = np.union1d(seed, self_ids)
    else:
        self_ids = np.empty(0, int)
    if not len(seed):
        return original
    region = graph.region(seed, 2)
    active = np.flatnonzero(region)
    mobile = allow * region
    adj = graph.adj[active]
    faces = f[graph.region(seed)[f].any(1)]
    projector = Projector(v, t)
    x = original.astype(float)
    for i in range(iterations):
        if len(layers) and i < 3:
            separate_layers(x, reference, f, layers, mobile, margin)
        if i < 3 and len(self_ids):
            lap = graph.adj[self_ids] @ x - x[self_ids]
            x[self_ids] += 0.52 * mobile[self_ids, None] * lap
        step = projector.correction(x, faces, margin, mobile)
        if not step.any() and (not (len(self_ids) or len(layers)) or i >= 3):
            break
        smooth = adj @ step
        step[active] += mobile[active, None] * smooth * 0.46
        x += step
        x = bounded(original, x, budget).astype(float)
    return bounded(original, x, budget)
