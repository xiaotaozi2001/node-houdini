"""Validate the two lattice samples and propose a capture radius on demand."""

import hou
import numpy as np


def measure_radius(node):
    g = node.node("INDEX_REST").geometry()
    mesh = node.hdaModule()
    faces = mesh.topology(g, node.evalParm("restframe"), 2)
    lengths, _ = mesh.proxy_edges(mesh.buf(g), faces)
    mean = float(lengths.mean())
    if not np.isfinite(mean) or mean <= 0:
        raise hou.NodeError(
            "Cannot measure a positive edge length on the rest lattice."
        )
    target = node.parm("radius")
    if target.keyframes():
        raise hou.NodeError(
            "Remove capture radius animation or expressions before measuring."
        )
    target.set(mean)


def check_lattice(sop):
    node = sop.parent()
    radius = node.evalParm("radius")
    if not np.isfinite(radius) or radius <= 0:
        raise hou.NodeError("Set a positive capture radius.")
    if node.evalParm("minpt") > node.evalParm("maxpt"):
        raise hou.NodeError("Minimum Points must not exceed Maximum Points.")
    start, live = [n.geometry() for n in sop.inputs()[1:3]]
    mesh = node.hdaModule()
    rest_faces = mesh.topology(start, node.evalParm("restframe"), 2)
    port = 3 if len(node.inputs()) > 2 and node.inputs()[2] else 2
    live_faces = mesh.topology(live, hou.frame(), port)
    if start.pointCount() != live.pointCount() or not np.array_equal(
        rest_faces, live_faces
    ):
        raise hou.NodeError("Rest and animated lattice connectivity must match.")
    if not np.isfinite(mesh.buf(start)).all() or not np.isfinite(mesh.buf(live)).all():
        raise hou.NodeError("Non-finite positions in the deformation lattice.")


def preserve_animation(sop):
    """Restore keyed positions after capture, using weights frozen at rest."""
    node = sop.parent()
    mesh = node.hdaModule()
    result = sop.geometry()
    rest, current = [n.geometry() for n in sop.inputs()[1:3]]
    name = node.evalParm("animmask").strip()
    attr = rest.findPointAttrib(name)
    if (
        not attr
        or attr.dataType() != hou.attribData.Float
        or attr.size() != 1
        or attr.isArrayType()
    ):
        raise hou.NodeError(
            f"Expected a float point weight on the rest garment: {name}"
        )
    if (
        rest.pointCount() != current.pointCount()
        or rest.pointCount() != result.pointCount()
        or not np.array_equal(
            mesh.topology(rest, node.evalParm("restframe"), 1),
            mesh.topology(current, hou.frame(), 1),
        )
    ):
        raise hou.NodeError("Animated garment connectivity must match its rest frame.")
    weight = np.frombuffer(rest.pointFloatAttribValuesAsString(name), dtype="f")
    if not np.isfinite(weight).all() or np.any((weight < 0) | (weight > 1)):
        raise hou.NodeError(f"Expected finite point weights between 0 and 1: {name}")
    live = mesh.buf(current)
    if not np.isfinite(live).all():
        raise hou.NodeError("Non-finite positions on the animated garment.")
    points = mesh.buf(result).copy()
    # Copy endpoints directly so fully protected points are bit-identical.
    fixed = weight == 1
    points[fixed] = live[fixed]
    blend = (weight > 0) & (weight < 1)
    points[blend] += (live[blend] - points[blend]) * weight[blend, None]
    result.setPointFloatAttribValuesFromString("P", points)
