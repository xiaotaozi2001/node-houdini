"""Draw verified contact locations. Unsampled and stale outputs never inherit a pass."""

import json

import hou
import numpy as np


def draw(n):
    node = n.parent()
    m = node.hdaModule()
    g = n.geometry()
    t = hou.frame()

    def detail(key, value):
        if not g.findGlobalAttrib(key):
            g.addAttrib(hou.attribType.Global, key, value)
        g.setGlobalAttribValue(key, value)

    state, reason, row, h = "missing", "", None, None
    try:
        grid = m.review_times(m.review_settings(node))
        i = m.sample_index(grid, t)
        if i is None:
            reason = "该时刻未采样。Time outside the review grid."
        else:
            bank, h = m.review_header(node)
            if h is None:
                reason = "请扫描范围。Scan Range first."
            else:
                row = m.review_sample(
                    node, bank, h, i, t, [s.geometry() for s in n.inputs()[1:3]]
                )
                state = m.review_status(row)
    except (hou.NodeError, ValueError) as exc:
        state, reason = "stale", str(exc)
    detail("review_state", state)
    detail("review_checked", int(row is not None))
    # Downstream tools must not inherit the repair verdict after manual edits.
    detail("contact_checked", int(row is not None))
    for name, key in (
        ("contact_body_pairs", "body"),
        ("contact_layer_pairs", "between"),
        ("contact_inside", "inside"),
    ):
        detail(name, len(row[key]) if row else -1)
    detail(
        "contact_self_pairs", len(row["between"]) + len(row["within"]) if row else -1
    )
    detail("review_time", float(t))
    detail("review_reason", reason)
    detail(
        "review_evidence",
        json.dumps(dict(layout=h["layout"], sample=row), ensure_ascii=False)
        if row
        else "",
    )
    color = (
        np.full((g.pointCount(), 3), [0.04, 0.38, 0.39], dtype="f")
        if row and node.evalParm("heat")
        else None
    )
    for key, rgb in (
        ("within", [0.68, 0.07, 1.0]),
        ("between", [1.0, 0.45, 0.01]),
        ("body", [1.0, 0.025, 0.01]),
        ("inside", [1.0, 0.0, 0.3]),
    ):
        name = "review_" + key
        detail(name + "_count", len(row[key]) if row else -1)
        if key == "inside":
            group = g.findPointGroup(name) or g.createPointGroup(name)
        else:
            group = g.findPrimGroup(name) or g.createPrimGroup(name)
        group.clear()
        if not row or not row[key]:
            continue
        if key == "inside":
            points = row[key]
            group.add([g.point(j) for j in points])
        else:
            ids = {a for a, b in row[key]}
            if key != "body":
                ids.update(b for a, b in row[key])
            group.add([g.prim(j) for j in ids])
            points = [p for j in ids for p in row["faces"][str(j)]["points"]]
        if color is not None:
            color[points] = rgb
    if color is not None:
        if not g.findPointAttrib("Cd"):
            g.addAttrib(hou.attribType.Point, "Cd", (0.0, 0.0, 0.0))
        g.setPointFloatAttribValuesFromString("Cd", color)
    if reason:
        raise hou.NodeWarning(f"{t:g} | 未检查 / Unchecked. {reason}")


draw(hou.pwd())
