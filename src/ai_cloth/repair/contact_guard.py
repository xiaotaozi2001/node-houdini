"""Validate local edits against exact contact pairs on the simulated mesh."""

from dataclasses import dataclass

import numpy as np
from igl.copyleft.cgal import remesh_self_intersections

from ..collision.mesh import contact, intersections
from ..core.mesh import length, oriented_collider, validate_mesh
from .contact_patch import ClothGraph, propose


def self_hits(x, faces):
    pairs = remesh_self_intersections(x.astype(float), faces, detect_only=True)[2]
    return np.sort(pairs, axis=1)


@dataclass
class Contacts:
    hits: np.ndarray
    cross: np.ndarray
    gap: np.ndarray

    @property
    def inside(self):
        return np.flatnonzero(self.gap < 0)

    def counts(self, graph):
        a, b = graph.labels[self.cross].T
        return {
            "body": len(self.hits),
            "inside": len(self.inside),
            "self_pairs": len(a),
            "between": int(np.count_nonzero(a != b)),
            "depth_mm": max(0.0, -float(self.gap.min()) * 1000),
        }


def inspect(x, f, v, t):
    gap = contact(x, v, t)[0]
    if not np.isfinite(gap).all():
        raise ValueError("Non-finite signed distance")
    return Contacts(intersections(x, f, v, t), self_hits(x, f), gap)


def added_pairs(before, after):
    # Enforce pair identity even if a lower count would hide a new fold elsewhere.
    prior = {tuple(row) for row in before.cross.tolist()}
    new = [pair for pair in after.cross.tolist() if tuple(pair) not in prior]
    return np.asarray(new, dtype=int).reshape(-1, 2)


def invalid_points(before, after, faces):
    new = added_pairs(before, after)
    changed = np.setdiff1d(after.hits[:, 0], before.hits[:, 0])
    corners = faces[np.union1d(np.asarray(new, dtype=int).ravel(), changed)].ravel()
    deeper = np.flatnonzero(after.gap < np.minimum(0, before.gap))
    return np.union1d(corners, deeper)


def accept(graph, original, proposal, body, top, before, patches=None, budget=None):
    """Restore conflicting patches and re-evaluate the *combined* result."""
    f = graph.faces
    candidate = proposal.copy()
    retries = 3 if budget is not None else 0
    for attempt in range(3 + retries):
        if np.array_equal(candidate, original):
            break
        if not np.isfinite(candidate).all():
            raise ValueError("Invalid local displacement")
        a, b, c = candidate[f].transpose(1, 0, 2)
        invalid = length(np.cross(b - a, c - a)) < 1e-11
        if invalid.any():
            ids = f[invalid]
            if patches is not None:
                ids = np.isin(patches, patches[ids])
            candidate[ids] = original[ids]
            continue
        after = inspect(candidate, f, body, top)
        if retries and patches is not None:
            from .transfer import separate_new_folds

            new = added_pairs(before, after)
            same = new[graph.labels[new[:, 0]] == graph.labels[new[:, 1]]]
            if len(same):
                retries -= 1
                trial = separate_new_folds(original, candidate, f, same, budget)
                if not np.array_equal(trial, candidate):
                    candidate = trial
                    continue
        bad = invalid_points(before, after, f)
        if patches is not None:
            prior = {tuple(pair) for pair in before.hits.tolist()}
            added = [i for i, j in after.hits.tolist() if (i, j) not in prior]
            bad = np.union1d(bad, f[added].ravel())
        elif len(after.hits) > len(before.hits):
            bad = np.union1d(bad, f[after.hits[:, 0]].ravel())
        if len(bad):
            restore = (
                graph.region(bad, attempt + 1)
                if patches is None
                else np.isin(patches, patches[bad])
            )
            candidate[restore] = original[restore]
            continue
        if (
            len(after.hits) < len(before.hits)
            or len(after.cross) < len(before.cross)
            or len(after.inside) < len(before.inside)
        ):
            return candidate, after
        break
    return original, before


def fix_frame(
    graph,
    original,
    v,
    t,
    allow,
    margin,
    limit,
    iterations,
    relax,
    reference=None,
    patch_mm=0.0,
):
    f = graph.faces
    before = inspect(original, f, v, t)
    conflicts = []
    if len(before.hits):
        folded = np.unique(self_hits(v, t))
        conflicts = np.intersect1d(before.hits[:, 1], folded).tolist()
    patches = None
    if patch_mm:
        from .transfer import transfer_patch

        if not 0 < patch_mm <= 500 or relax or reference is None:
            raise ValueError(
                "Use a patch radius up to 500 mm, first sample and no fold relaxation"
            )
        x, patches = transfer_patch(
            graph,
            original,
            v,
            t,
            before,
            allow,
            margin,
            limit,
            iterations,
            reference,
            patch_mm * 0.001,
        )
    else:
        x = propose(
            graph,
            original,
            v,
            t,
            before.hits,
            before.inside,
            before.cross,
            allow,
            margin,
            limit * allow,
            iterations,
            relax,
            reference,
        )
    budget = limit * allow * (patches >= 0) if patches is not None else None
    y, after = accept(graph, original, x, v, t, before, patches, budget)
    dist = length(y.astype(float) - original)
    if np.any(dist > limit * allow):
        raise ValueError("Local displacement limit exceeded")
    conflicted = after.hits[np.isin(after.hits[:, 1], conflicts), 0]
    between = after.cross[
        graph.labels[after.cross[:, 0]] != graph.labels[after.cross[:, 1]]
    ]
    row = {
        "before": before.counts(graph),
        "after": after.counts(graph),
        "residual_between": np.unique(between).tolist(),
        "pinched": np.unique(conflicted).tolist(),
        "conflicts": len(conflicts),
        "moved": int(np.count_nonzero(dist)),
        "max_mm": float(dist.max() * 1000),
        "residual_body": np.unique(after.hits[:, 0]).tolist(),
        "residual_self": np.unique(after.cross).tolist(),
    }
    if patches is not None:
        row["patch_mm"] = patch_mm
    return y, row


def inputs(P, faces, body, body_faces, times, allow, margin_mm, limit_mm, iterations):
    if (
        times.ndim != 1
        or len(times) != len(P)
        or len(body) != len(P)
        or not np.isfinite(times).all()
        or np.any(np.diff(times) <= 0)
    ):
        raise ValueError("Expected aligned, increasing samples")
    if not (
        0 < margin_mm <= limit_mm <= 100
        and isinstance(iterations, int)
        and 1 <= iterations <= 30
    ):
        raise ValueError("Check contact offset, movement budget and iteration count")
    if P.dtype != np.float32 or body.dtype != np.float32:
        raise ValueError("Use float32 position samples")
    f = validate_mesh(P, faces, "cloth", times)
    t = oriented_collider(body, validate_mesh(body, body_faces, "body", times))
    if (
        allow.shape != P.shape[:2]
        or not np.isfinite(allow).all()
        or np.any((allow < 0) | (allow > 1))
    ):
        raise ValueError("Expected a per-sample movement mask in [0,1]")
    return ClothGraph(P.shape[1], f), t
