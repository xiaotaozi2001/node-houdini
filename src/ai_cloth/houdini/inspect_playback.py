"""Visualize a verified sample without moving any cloth point."""

import hou
import numpy as np


def draw(n):
    node = n.parent()
    m = node.hdaModule()
    g = n.geometry()
    t = hou.frame()
    if (
        t < node.evalParm("first") - m.TIME_TOL
        or t > node.evalParm("last") + m.TIME_TOL
    ):
        return
    bank = node.parm("clip").evalAsGeometry()
    h = m.inspect_read(node, bank)
    i = m.sample_index([r["time"] for r in h["rows"]], t)
    if i is None:
        raise hou.NodeError(
            "Time not scanned. Adjust Samples per Frame or Extra Offsets."
        )
    row = h["rows"][i]
    a, b = [s.geometry() for s in n.inputs()[1:3]]
    meta = m.buf(bank, f"contact{i}")
    if (
        m.fingerprint(m.topology(a, t, 1), m.topology(b, t, 2)) != h["top"]
        or m.fingerprint(m.buf(g), m.buf(b), meta) != row["digest"]
    ):
        raise hou.NodeError("Inputs changed or scan damaged. Scan Range again.")
    gap, hit, cross = meta.T
    for name, data in [
        ("inspect_gap_mm", gap),
        ("inspect_hit", hit),
        ("inspect_self", cross),
    ]:
        if not g.findPointAttrib(name):
            g.addAttrib(hou.attribType.Point, name, 0.0)
        g.setPointFloatAttribValuesFromString(name, np.ascontiguousarray(data))
    for name, key in [("inspect_body", "body_faces"), ("inspect_self", "self_faces")]:
        group = g.findPrimGroup(name) or g.createPrimGroup(name)
        group.clear()
        if row[key]:
            group.add([g.prim(idx) for idx in row[key]])
    for key in ("inside", "pairs", "self_pairs", "depth_mm", "time"):
        name = "inspect_" + key
        if not g.findGlobalAttrib(name):
            g.addAttrib(hou.attribType.Global, name, row[key])
        g.setGlobalAttribValue(name, row[key])
    if node.evalParm("heat"):
        color = np.full_like(meta, [0.025, 0.38, 0.39])
        color[gap < node.evalParm("near")] = [1.0, 0.58, 0.03]
        color[(hit > 0) | (gap < 0)] = [1.0, 0.035, 0.015]
        color[cross > 0] = [0.76, 0.04, 1.0]
        if not g.findPointAttrib("Cd"):
            g.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
        g.setPointFloatAttribValuesFromString("Cd", color)


draw(hou.pwd())
