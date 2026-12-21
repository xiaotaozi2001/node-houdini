"""Measurements for simulation surfaces using the SOP topology buffer."""

import numpy as np


def proxy_edges(points, faces):
    """Return polygon edge lengths and incident face counts, excluding quad diagonals."""
    quads = faces[:, 3] >= 0
    edges = np.concatenate(
        [
            faces[:, [0, 1]],
            faces[:, [1, 2]],
            faces[~quads][:, [2, 0]],
            faces[quads][:, [2, 3]],
            faces[quads][:, [3, 0]],
        ]
    )
    edges, users = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    lengths = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1)
    return lengths, users
