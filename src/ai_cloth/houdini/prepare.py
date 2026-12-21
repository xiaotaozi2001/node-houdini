"""Cook-time checks for the simulation branch of node-houdini Prepare."""

from itertools import pairwise

import hou
import numpy as np


def select_cut(kwargs, stage):
    """Let the native picker display this cut's input without unlocking the asset."""
    import soputils

    asset = kwargs["node"]
    parent = asset.parent()
    previous = parent.displayNode()
    # Houdini cannot set the display flag inside a locked HDA. Use a sibling
    # only while picking and keep the actual parameter edit on the undo stack.
    with hou.undos.disabler():
        view = parent.createNode("object_merge", "PICK_FACES")
    try:
        with hou.undos.disabler():
            view.parm("objpath1").set(asset.node(stage).path())
        soputils.selectGroupParm(
            {
                **kwargs,
                "nodepath": view.path(),
                "geometrytype": hou.geometryType.Primitives,
                "use_asterisk_to_select_all": True,
            }
        )
    finally:
        with hou.undos.disabler():
            try:
                if previous and view.isDisplayFlagSet():
                    previous.setDisplayFlag(True)
            finally:
                view.destroy()


def check_cleanup(sop):
    asset = sop.parent()
    cleaned = sop.geometry()
    stages = [s.geometry() for s in sop.inputs()[1:]] + [cleaned]
    if not stages[0].primCount():
        raise hou.NodeError("The working garment has no faces.")
    for i, (before, after) in enumerate(pairwise(stages), 1):
        if not after.primCount():
            raise hou.NodeError(f"Remove Faces {i} removed every face.")
        if (
            asset.evalParm(f"remove{i}").strip()
            and before.primCount() == after.primCount()
        ):
            raise hou.NodeError(
                f"Remove Faces {i} matched no primitives. Check the preceding cuts."
            )
    if cleaned.countPrimType(hou.primType.Polygon) != cleaned.primCount():
        raise hou.NodeError("Unpack or convert the working garment to polygons first.")
    if not np.isfinite(asset.hdaModule().buf(cleaned)).all():
        raise hou.NodeError("Non-finite position in the working garment.")
    if asset.evalParm("remesh"):
        size = asset.evalParm("targetsize")
        if not np.isfinite(size) or size <= 0:
            raise hou.NodeError("Use a positive Target Edge Length.")


def report_proxy(sop):
    mesh = sop.parent().hdaModule()
    proxy = sop.geometry()
    index, source, cleaned = [s.geometry() for s in sop.inputs()[1:]]
    faces = mesh.topology(index, hou.frame(), 1)
    points = mesh.buf(proxy)
    try:
        mesh.validate_mesh(points[None], mesh.triangles(faces), "proxy")
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc
    if len(np.unique(faces[faces >= 0])) != proxy.pointCount():
        raise hou.NodeError("Remove unused points from the simulation surface.")

    lengths, users = mesh.proxy_edges(points, faces)
    stats = {
        "prep_source_faces": source.primCount(),
        "prep_removed_faces": source.primCount() - cleaned.primCount(),
        "prep_proxy_faces": proxy.primCount(),
        "prep_boundary_edges": int(np.sum(users == 1)),
        "prep_nonmanifold_edges": int(np.sum(users > 2)),
        "prep_min_edge": float(lengths.min()),
        "prep_mean_edge": float(lengths.mean()),
        "prep_max_edge": float(lengths.max()),
    }
    for name, value in stats.items():
        if not proxy.findGlobalAttrib(name):
            proxy.addAttrib(hou.attribType.Global, name, value)
        proxy.setGlobalAttribValue(name, value)
