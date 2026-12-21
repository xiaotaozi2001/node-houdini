"""Cook-time checks for Houdini's live collision proxy."""

import hou
import numpy as np


def check_closed(mesh, points, faces):
    try:
        mesh.validate_mesh(points[None], faces, "collider", [hou.frame()])
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc
    n = len(points)
    u = faces.astype(np.int64, copy=False)
    v = u[:, [1, 2, 0]]
    forward = np.sort((u * n + v).ravel())
    if np.any(forward[1:] == forward[:-1]) or not np.array_equal(
        forward, np.sort((v * n + u).ravel())
    ):
        raise hou.NodeError(
            "Collider has open, non-manifold or inconsistently oriented edges. Check the mesh or fill simple boundary loops."
        )


def check_collider(sop):
    asset = sop.parent()
    start, end = (asset.evalParm(name) for name in ("start", "release"))
    if not np.isfinite([start, end]).all() or end <= start:
        raise hou.NodeError("Restore at Frame must be later than Hold Until Frame.")
    for slot in ("1", "2"):
        selector = asset.evalParm("group" + slot)
        if not selector:
            continue
        src = sop.inputs()[2].geometry()
        try:
            found = selector.strip() and src.globPoints(selector)
        except hou.OperationFailed:
            found = False
        if not found:
            raise hou.NodeError(
                "Point Group " + slot + " does not select any input points."
            )
        offset = asset.parmTuple("shift" + slot).eval()
        radius = asset.evalParm("radius" + slot)
        if radius < 0 or not np.isfinite([radius, *offset]).all():
            raise hou.NodeError(
                "Invalid radius or offset for Point Group " + slot + "."
            )
    if asset.evalParm("strict"):
        mesh = asset.hdaModule()
        ids = mesh.topology(sop.inputs()[1].geometry(), hou.frame(), 1)
        check_closed(mesh, mesh.buf(sop.geometry()), mesh.triangles(ids))
