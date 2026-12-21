"""Shorten intersection curves on a previously checked cloth sample."""

import igl
import numpy as np
from scipy.spatial import cKDTree

from ..core.mesh import length
from .contact_guard import inspect, self_hits
from .contact_patch import bounded
from .folds import _audit, _prune, _unit, _within, report


def _dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def _area(x, faces):
    a, b, c = x[faces].astype(float).transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def _segments(x, faces, pairs):
    """Intersect all six edges with the opposite triangle, retaining both endpoints."""
    triangles = faces[pairs]
    u = triangles.reshape(-1, 6)
    v = np.roll(triangles, -1, axis=2).reshape(-1, 6)
    target = np.repeat(triangles[:, ::-1], 3, axis=1)
    a, b, c = x[target].transpose(2, 0, 1, 3)
    b, c = b - a, c - a
    e, h = x[v] - x[u], x[u] - a
    k = np.cross(e, c)
    det = _dot(b, k)
    valid = np.abs(det) > 1e-16
    inv = np.divide(1, det, out=np.zeros_like(det), where=valid)
    beta = _dot(h, k) * inv
    gamma = _dot(e, np.cross(h, b)) * inv
    s = _dot(c, np.cross(h, b)) * inv
    tol = 1e-8
    valid &= (beta >= -tol) & (gamma >= -tol) & (beta + gamma <= 1 + tol)
    valid &= (s >= -tol) & (s <= 1 + tol)
    p = x[u] + e * s[..., None]
    # A vertex on the opposite plane may be found twice. Ignore point contacts
    # and coplanar overlaps, which have no unambiguous segment derivative.
    rows = np.arange(len(pairs))
    start = valid.argmax(1)
    distance = length(p - p[rows, start, None]) * valid
    end = distance.argmax(1)
    i = np.flatnonzero((valid.sum(1) >= 2) & (distance.max(1) > 1e-10))
    direction = _unit(p[i, end[i]] - p[i, start[i]])
    for j, tangent in ((start[i], direction), (end[i], -direction)):
        edge = e[i, j]
        normal = _unit(np.cross(b[i, j], c[i, j]))
        # Implicit differentiation of the moving edge-plane intersection.
        plane = normal * (_dot(tangent, edge) / _dot(normal, edge))[:, None]
        along = tangent - plane
        yield u[i, j], 1 - s[i, j], along
        yield v[i, j], s[i, j], along
        yield target[i, j, 0], 1 - beta[i, j] - gamma[i, j], plane
        yield target[i, j, 1], beta[i, j], plane
        yield target[i, j, 2], gamma[i, j], plane


def descent(x, faces, pairs):
    """Negative length gradient and accumulated endpoint weights."""
    force = np.zeros_like(x, dtype=float)
    weight = np.zeros(len(x))
    for ids, amount, vector in _segments(x.astype(float), faces, pairs):
        np.add.at(force, ids, vector * amount[:, None])
        np.add.at(weight, ids, amount)
    return force, weight


def _rotated(tree, rest, posed, ids, normals, radius):
    """Transport reference directions with a weighted rigid fit in each neighbourhood."""
    dist, near = tree.query(rest[ids], k=min(96, len(rest)))
    weight = np.maximum(0, 1 - (dist / radius) ** 2) ** 2
    weight /= weight.sum(1, keepdims=True)
    a, b = rest[near], posed[near]
    a -= np.einsum("ij,ijk->ik", weight, a)[:, None]
    b -= np.einsum("ij,ijk->ik", weight, b)[:, None]
    u, s, v = np.linalg.svd(np.einsum("ij,ijk,ijl->ikl", weight, a, b))
    u[:, :, 2] *= np.sign(np.linalg.det(u @ v))[:, None]
    result = np.einsum("ij,ijk->ik", normals[ids], u @ v)
    result[s[:, 1] < 1e-12] = 0
    return result


def _separate(graph, reference, base, points, allow, radius, margin, cap):
    """Infer the usual side of opposing sheets on each connected piece."""
    ref = reference.astype(float)
    normal = igl.per_vertex_normals(ref, graph.faces)
    zone = graph.region(points, 6)
    z = base.astype(float)
    for part in np.unique(graph.component[points]):
        ids = np.flatnonzero(zone & (graph.component == part))
        if len(ids) < 6:
            continue
        rest, n = ref[ids], normal[ids]
        tree = cKDTree(rest)
        # Bound memory even for dense or coincident input points.
        dist, near = tree.query(rest, k=min(48, len(ids)))
        a, j = np.where((dist < radius) & (near > np.arange(len(ids))[:, None]))
        b = near[a, j]
        opposed = _dot(n[a], n[b]) < -0.7
        a, b = a[opposed], b[opposed]
        if not len(a):
            continue
        gap = _dot(rest[a] - rest[b], _unit(n[a] - n[b]))
        side = np.sign(np.median(gap))
        if (gap * side > 0).mean() < 0.65:
            continue
        depth = np.clip(0.6 * (margin - side * gap), 0, cap)
        strength = np.zeros(len(base))
        for indices in (a, b):
            np.maximum.at(strength, ids[indices], depth)
        for _ in range(2):
            strength = np.maximum(strength, 0.72 * (graph.adj @ strength))
        active = np.flatnonzero((strength[ids] > 0) & (allow[ids] > 0))
        for start in range(0, len(active), 2048):
            idx = active[start : start + 2048]
            direction = _rotated(
                tree, rest, base[ids].astype(float), idx, n, 2.5 * radius
            )
            p = ids[idx]
            z[p] += direction * (strength[p] * side * allow[p])[:, None]
    return z


def _project(z, faces, normal, area, allow, clip, passes):
    """Push small or flipped triangles back towards the input orientation."""
    for _ in range(passes):
        deficit = area * 0.23 - _dot(_area(z, faces), normal)
        bad = np.flatnonzero(deficit > 0)
        if not len(bad):
            break
        tri = faces[bad]
        p = z[tri].astype(float)
        grad = np.cross(
            np.roll(p, -1, axis=1) - np.roll(p, 1, axis=1), normal[bad, None]
        )
        scale = deficit[bad] / np.maximum((_dot(grad, grad) * allow[tri]).sum(1), 1e-14)
        step = grad * (allow[tri] * scale[:, None])[:, :, None]
        idx, inv = np.unique(tri.ravel(), return_inverse=True)
        delta = np.zeros((len(idx), 3))
        np.add.at(delta, inv, step.reshape(-1, 3))
        z[idx] = clip(z[idx] + delta * (1.35 / np.bincount(inv))[:, None], idx)
    return z


def _contract(graph, original, reference, base, pairs, allow, budget, cap, settings):
    f = graph.faces
    active = _within(graph, pairs)
    active = active[(allow[f[active]] > 0).any((1, 2))]
    if not len(active):
        return base
    points = np.unique(f[active])
    zone = graph.region(points, 6)
    subset = np.union1d(np.flatnonzero(zone[f].any(1)), pairs)
    faces = f[subset]
    area = _area(base, faces)
    normal, size = _unit(area), length(area)
    weights = allow * zone
    local = cap * weights

    def clip(proposal, idx=slice(None)):
        z = bounded(base[idx], proposal, local[idx])
        return bounded(original[idx], z.astype(float), budget[idx])

    z, remaining = base.copy(), pairs
    radius = settings["shell_mm"] * 0.001
    if radius:
        margin = min(settings["offset_mm"] * 0.001, 0.0003)
        guess = _separate(graph, reference, base, points, weights, radius, margin, cap)
        z = _project(clip(guess), faces, normal, size, weights, clip, 9)
        remaining = subset[self_hits(z, faces)]
    iterations = 32
    for i in range(iterations):
        affected = _within(graph, remaining)
        affected = affected[(weights[f[affected]] > 0).any((1, 2))]
        if not len(affected):
            break
        force, weight = descent(z, f, affected)
        if not np.any(force):
            break
        step = min(0.0005, cap) * (0.03 + 0.97 * (1 - i / iterations) ** 1.5)
        scale = (
            step * weights / np.maximum(length(force), np.maximum(0.1 * weight, 1e-10))
        )
        trial = _project(
            clip(z + force * scale[:, None]), faces, normal, size, weights, clip, 3
        )
        if np.array_equal(trial, z):
            break
        z = trial
        remaining = subset[self_hits(z, faces)]
    # Reverting a new crossing can leave a skinny triangle next to a reverted point.
    for _ in range(8):
        z, remaining = _prune(f, subset, base, pairs, z)
        if len(remaining) >= len(pairs):
            return base
        bad = _dot(_area(z, faces), normal) < size * 0.125
        if not bad.any():
            return z
        z[faces[bad]] = base[faces[bad]]
    return base


def settle(graph, original, reference, base, body, top, allow, settings, delta, first):
    """Accept only a subset of the previous sample's contacts under both budgets."""
    f = graph.faces
    prior = inspect(base, f, body, top)
    budget = allow * (settings["limit_mm"] * 0.001)
    cap = settings["contour_mm"] * 0.001
    z = _contract(
        graph, original, reference, base, prior.cross, allow, budget, cap, settings
    )
    if delta is not None:
        # Keep the second temporal filter away from the active folds.
        far = ~graph.region(np.unique(f[prior.cross]), 6)
        ids = np.flatnonzero(far & (allow > 0) & np.any(delta != 0, axis=1))
        if len(ids):
            z = z.copy()
            y = bounded(base[ids], base[ids] + delta[ids], cap * allow[ids])
            z[ids] = bounded(original[ids], y.astype(float), budget[ids])
    over = length(z.astype(float) - base) > cap * allow
    if over.any():
        z[over] = base[over]
    area = _area(base, f)
    for _ in range(5):
        z, after = _audit(graph, base, prior, z, body, top)
        bad = _dot(_area(z, f), area) < 0.125 * _dot(area, area)
        if not bad.any():
            break
        z[f[bad]] = base[f[bad]]
    else:
        z, after = base, prior
    result, stats = report(graph, original, z, body, top, allow, budget, after, first)
    stats["contour_max_mm"] = float(length(z.astype(float) - base).max() * 1000)
    return result, stats
