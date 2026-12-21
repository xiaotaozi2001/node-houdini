"""Second pass on verified samples. Preserve contact identities and point budgets."""

import igl
import numpy as np
from scipy.spatial import cKDTree

from ..collision.mesh import contact
from ..core.mesh import length
from .contact_guard import added_pairs, inspect, self_hits
from .contact_patch import bounded


def _unit(v):
    return v / np.maximum(length(v)[..., None], 1e-14)


def _normal(tri):
    return _unit(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]))


def _within(graph, pairs):
    layers = graph.labels[pairs]
    return pairs[layers[:, 0] == layers[:, 1]]


def classify(graph, pairs, first, allow):
    """Classify exact triangle pairs before mapping either face to a polygon."""
    within = _within(graph, pairs)
    initial = np.array([tuple(pair) in first for pair in within.tolist()], bool)
    locked = (allow[graph.faces[within]] == 0).all(axis=(1, 2))
    groups = {}
    for name, mask in (("initial", initial), ("later", ~initial), ("locked", locked)):
        groups[name + "_faces"] = np.unique(within[mask]).tolist()
        groups[name + "_pairs"] = int(mask.sum())
    return groups


def smooth_delta(source, repaired, index):
    """Centered filter on corrections only. Never read outside the selected range."""
    if index == 0 or index == len(source) - 1:
        return None
    sl = slice(index - 1, index + 2)
    a, b, c = repaired[sl].astype(float) - source[sl]
    return (a + c - 2 * b) * 0.25


def _panels(graph, x, pairs, allow, margin, limit):
    """Trial translations of small, entirely mobile pieces against a larger sheet."""
    f, component = graph.faces, graph.component
    owners = component[f[:, 0]]
    sizes = np.bincount(component)
    a, b = owners[pairs].T
    small = np.where(sizes[a] < sizes[b], a, b)
    large = np.where(small == a, b, a)
    y = x.copy()
    for part in np.unique(small[small != large]):
        other = np.unique(large[small == part])
        ids = np.flatnonzero(component == part)
        if len(other) != 1 or sizes[other[0]] <= 2 * len(ids) or not allow[ids].all():
            continue
        surface = f[owners == other[0]]
        gap, _, normal = contact(x[ids], x, surface)
        # Ignore sheets with no clear majority side, including mixed winding.
        side = np.sign(np.median(gap))
        if np.mean(gap * side > 0) < 0.75:
            continue
        near = gap * side <= 4 * margin
        if not near.any():
            continue
        direction = _unit(normal[near].astype(float).mean(0)) * side
        alignment = (normal[near] @ direction) * side
        depth = margin - gap[near] * side
        distance = np.max(depth / np.maximum(alignment, 0.3))
        distance = min(limit * allow[ids].min(), max(distance, 2 * margin))
        y[ids] = x[ids] + direction * distance
    return y


def _open_fold(points, faces, pairs, weights, sign, gap):
    """Solve opposing vertex projections together so neighbouring faces share motion."""
    z = points.astype(float)
    a, b = faces[pairs].transpose(1, 0, 2)
    axis = sign * _unit(_normal(z[a]) - _normal(z[b]))
    for _ in range(4):
        left = np.einsum("ijk,ik->ij", z[a], axis)
        right = np.einsum("ijk,ik->ij", z[b], axis)
        dist = left[:, :, None] - right[:, None, :]
        k, i, j = np.where((dist < gap) & (a[:, :, None] != b[:, None, :]))
        if not len(k):
            break
        u, v = a[k, i], b[k, j]
        scale = (gap - dist[k, i, j]) / np.maximum(weights[u] + weights[v], 1e-12)
        push = axis[k] * scale[:, None]
        delta = np.zeros_like(z)
        count = np.zeros(len(weights))
        for ids, direction in ((u, 1), (v, -1)):
            np.add.at(delta, ids, push * direction)
            np.add.at(count, ids, 1)
        moved = np.flatnonzero(count)
        z[moved] += delta[moved] * (1.55 * weights[moved] / count[moved])[:, None]
    return z


def _prune(f, subset, base, pairs, trial):
    """Undo edits touching new crossings. A full-mesh audit follows all trials."""
    old = set(map(tuple, pairs.tolist()))
    for _ in range(16):
        current = subset[self_hits(trial, f[subset])]
        extra = [pair for pair in current.tolist() if tuple(pair) not in old]
        if not extra:
            return trial, current
        ids = f[np.asarray(extra)]
        trial[ids] = base[ids]
    return base, pairs


def _check_step(f, base, pairs, trial):
    """Pass only surviving crossings on to the next adjustment."""
    moved = np.any(trial != base, axis=1)
    if not moved.any():
        return base, pairs
    distance = cKDTree(trial[moved]).query(trial)[0]
    subset = np.union1d(np.flatnonzero(distance[f].min(1) < 0.015), pairs)
    return _prune(f, subset, base, pairs, trial)


def _relax(graph, original, base, pairs, allow, budget, cap, margin):
    f = graph.faces
    owners = graph.component[f[:, 0]]
    local = _within(graph, pairs)
    local = local[owners[local[:, 0]] == owners[local[:, 1]]]
    local = local[(allow[f[local]] > 0).any(axis=(1, 2))]
    if not len(local):
        return base
    # Limit repeated speculative tests to the fold neighbourhood. Include every
    # original hit so pair-count improvements never depend on this culling.
    points = np.unique(f[local])
    dist = cKDTree(base[points]).query(base)[0]
    subset = np.union1d(np.flatnonzero(dist[f].min(1) < 2 * cap + 0.01), pairs)
    current = base
    for method in ("opposing", "offset", "reverse", "laplacian"):
        where = _within(graph, pairs)
        where = where[owners[where[:, 0]] == owners[where[:, 1]]]
        where = where[(allow[f[where]] > 0).any(axis=(1, 2))]
        if not len(where):
            break
        if method == "offset":
            z = current.astype(float)
            normal = igl.per_vertex_normals(z, f)
            ids = np.unique(f[where])
            z[ids] -= cap * allow[ids, None] * normal[ids]
        elif method != "laplacian":
            sign = 1 if method == "reverse" else -1
            z = _open_fold(current, f, where, allow, sign, min(0.0001, margin))
        else:
            z = current.astype(float)
            ids = np.unique(f[where])
            z[ids] += 0.25 * allow[ids, None] * (graph.adj[ids] @ z - z[ids])
        trial = bounded(base, z, cap * allow)
        trial = bounded(original, trial.astype(float), budget)
        trial, remaining = _prune(f, subset, current, pairs, trial)
        if len(remaining) < len(pairs):
            current, pairs = trial, remaining
    return current


def _audit(graph, base, before, trial, body, top):
    """Fail closed even for collisions outside a trial's neighbourhood."""
    f = graph.faces
    prior_body = set(map(tuple, before.hits.tolist()))
    for attempt in range(6):
        if np.array_equal(base, trial):
            break
        if not np.isfinite(trial).all():
            raise ValueError("Non-finite fold correction")
        a, b, c = trial[f].transpose(1, 0, 2)
        degenerate = length(np.cross(b - a, c - a)) < 1e-11
        if degenerate.any():
            trial[f[degenerate]] = base[f[degenerate]]
            continue
        after = inspect(trial, f, body, top)
        extra = added_pairs(before, after)
        hits = [i for i, j in after.hits.tolist() if (i, j) not in prior_body]
        deeper = np.flatnonzero(after.gap < np.minimum(0, before.gap))
        bad = np.union1d(deeper, np.union1d(f[extra], f[hits]))
        if not len(bad):
            return trial, after
        if not attempt:
            trial[bad] = base[bad]
        else:
            restore = graph.region(bad, min(attempt, 3))
            trial[restore] = base[restore]
    return base, before


def refine(graph, original, base, body, top, allow, settings, delta, first):
    """Refine a verified primary sample without renewing its movement budget."""
    f = graph.faces
    prior = inspect(base, f, body, top)
    limit = settings["limit_mm"] * 0.001
    budget = limit * allow
    margin = settings["offset_mm"] * 0.001
    cap = settings["fold_mm"] * 0.001
    y, cross = base, prior.cross
    if delta is not None:
        trial = bounded(original, base + delta, budget)
        y, cross = _check_step(f, y, cross, trial)
    pairs = _within(graph, cross)
    if settings["panels"] and len(pairs):
        trial = _panels(graph, y, pairs, allow, margin, limit)
        trial = bounded(original, trial.astype(float), budget)
        y, cross = _check_step(f, y, cross, trial)
    if cap and len(cross):
        y = _relax(graph, original, y, cross, allow, budget, cap, margin)
    result, after = _audit(graph, base, prior, y, body, top)
    return report(graph, original, result, body, top, allow, budget, after, first)


def report(graph, original, result, body, top, allow, budget, after, first):
    dist = length(result.astype(float) - original)
    if np.any(dist > budget):
        raise ValueError("Fold correction exceeds movement budget")
    cross = after.cross
    inter = cross[graph.labels[cross[:, 0]] != graph.labels[cross[:, 1]]]
    pinched = []
    if len(after.hits):
        folded = np.unique(self_hits(body, top))
        pinched = np.unique(after.hits[np.isin(after.hits[:, 1], folded), 0]).tolist()
    stats = dict(
        after=after.counts(graph),
        moved=int(np.count_nonzero(dist)),
        max_mm=float(dist.max() * 1000),
        residual_between=np.unique(inter).tolist(),
        residual_body=np.unique(after.hits[:, 0]).tolist(),
        pinched=pinched,
        residual_self=np.unique(cross).tolist(),
        **classify(graph, cross, first, allow),
    )
    return result, stats
