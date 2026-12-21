"""Apply only the verified point positions. Mark untested times as interpolated."""

import hou
import numpy as np


def play(n):
    node = n.parent()
    m = node.hdaModule()
    geo = n.geometry()
    t = hou.frame()
    mode = node.parm("view").evalAsString()
    if (
        mode == "input"
        or t < node.evalParm("first") - m.TIME_TOL
        or t > node.evalParm("last") + m.TIME_TOL
    ):
        return
    bank = node.parm("clip").evalAsGeometry()
    h = m.contact_header(node, bank)
    indexed = n.inputs()[1].geometry() if "scope" in h else geo
    m.check_contact_layers(indexed, h)
    times = [r["time"] for r in h["rows"]]
    i = m.sample_index(times, t)
    for dep in m.contact_dependencies(h["settings"], times, i, t):
        m.contact_sample(node, bank, h, dep)
    original = m.buf(geo)
    a, b = [s.geometry() for s in n.inputs()[1:3]]
    if m.fingerprint(m.topology(a, t, 1), m.topology(b, t, 2)) != h["top"]:
        raise hou.NodeError("Contact topology changed. Bake again.")
    mask = m.contact_mask(indexed, h["settings"])
    if i is None:
        j = int(np.searchsorted(times, t))
        u = (t - times[j - 1]) / (times[j] - times[j - 1])
        deltas = []
        for idx in (j - 1, j):
            src, corrected = m.contact_sample(node, bank, h, idx)
            deltas.append(corrected - src)
        delta = m.interpolate_positions(*deltas, u)
        x = (original + delta).astype("f")
        over = (
            np.linalg.norm(x.astype(float) - original, axis=1)
            > mask * h["settings"]["limit_mm"] * 0.001
        )
        x[over] = original[over]
        row = None
    else:
        row = h["rows"][i]
        if "scope" in h and row["rest_digest"] != m.scope_rest(geo):
            raise hou.NodeError(f"Contact rest changed at {t:g}. Bake again.")
        x = m.buf(bank, f"fixed{i}")
        if "output_digest" in row and m.fingerprint(x) != row["output_digest"]:
            raise hou.NodeError("Damaged contact sample")
        if m.fingerprint(original, m.buf(b), mask, x) != row["digest"]:
            raise hou.NodeError(
                f"Contact inputs or cache changed at {t:g}. Bake again."
            )
    d = np.linalg.norm(x - original, axis=1) * 1000.0
    if "scope" in h:
        for key, value in [
            ("contact_version", bank.attribValue("checksum")[:16]),
            ("contact_original", m.fingerprint(original)),
        ]:
            if not geo.findGlobalAttrib(key):
                geo.addAttrib(hou.attribType.Global, key, "")
            geo.setGlobalAttribValue(key, value)
        geo.setGlobalAttribValue("contact_state", "checked" if row else "interpolated")
    geo.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(x))
    if not geo.findPointAttrib("contact_move_mm"):
        geo.addAttrib(hou.attribType.Point, "contact_move_mm", 0.0)
    geo.setPointFloatAttribValuesFromString(
        "contact_move_mm", np.ascontiguousarray(d, "f")
    )
    for name, key in m.contact_groups(h["settings"]).items():
        group = geo.findPrimGroup(name) or geo.createPrimGroup(name)
        group.clear()
        if row and row[key]:
            group.add([geo.prim(j) for j in row[key]])
    for key, value in [
        ("contact_checked", int(row is not None)),
        ("contact_body_pairs", row["after"]["body"] if row else -1),
        ("contact_self_pairs", row["after"]["self_pairs"] if row else -1),
        ("contact_layer_pairs", row["after"]["between"] if row else -1),
        ("contact_inside", row["after"]["inside"] if row else -1),
    ]:
        if not geo.findGlobalAttrib(key):
            geo.addAttrib(hou.attribType.Global, key, 0)
        geo.setGlobalAttribValue(key, value)
    if "fold_mm" in h["settings"]:
        for key in ("initial_pairs", "later_pairs", "locked_pairs"):
            geo.setGlobalAttribValue("contact_" + key, row[key] if row else -1)
    if row and h["settings"].get("contour_mm"):
        before, after = row["pre_contour"], row["after"]
        removed = (
            before["self_pairs"]
            - before["between"]
            - after["self_pairs"]
            + after["between"]
        )
        geo.setGlobalAttribValue("contact_contour_removed", removed)
        geo.setGlobalAttribValue("contact_contour_max_mm", row["contour_max_mm"])
    if d.any():
        for attr in (geo.findPointAttrib("N"), geo.findVertexAttrib("N")):
            if attr:
                attr.destroy()
    if mode in ("heat", "issues"):
        color = np.full_like(x, [0.03, 0.23, 0.26])
        if mode == "heat":
            ratio = np.clip(d / h["settings"]["limit_mm"], 0, 1)[:, None]
            color += ratio * np.array([0.97, 0.28, -0.24])
        elif row:
            ids = m.topology(a, t, 1)
            for name, rgb in [
                ("residual_self", [0.7, 0.04, 1.0]),
                ("residual_between", [1.0, 0.5, 0.02]),
                ("residual_body", [1.0, 0.03, 0.02]),
                ("pinched", [1.0, 0.05, 0.45]),
            ]:
                points = ids[row[name]].ravel()
                color[points[points >= 0]] = rgb
            if "locked_faces" in row:
                points = ids[row["locked_faces"]].ravel()
                color[points[points >= 0]] = [1.0, 0.78, 0.04]
        else:
            color[:] = [0.23, 0.23, 0.23]
        if not geo.findPointAttrib("Cd"):
            geo.addAttrib(hou.attribType.Point, "Cd", (0.0, 0.0, 0.0))
        geo.setPointFloatAttribValuesFromString("Cd", np.ascontiguousarray(color))


def render_contact(n):
    node = n.parent()
    if node.parm("contour_mm"):
        geo = n.geometry()
        for key, default in (
            ("contact_contour_removed", -1),
            ("contact_contour_max_mm", -1.0),
        ):
            if not geo.findGlobalAttrib(key):
                geo.addAttrib(hou.attribType.Global, key, default)
            geo.setGlobalAttribValue(key, default)
    if node.parm("fold_mm"):
        geo = n.geometry()
        for name in ("initial", "later", "locked"):
            key = "contact_" + name + "_pairs"
            if not geo.findGlobalAttrib(key):
                geo.addAttrib(hou.attribType.Global, key, -1)
            geo.setGlobalAttribValue(key, -1)
            group = geo.findPrimGroup("contact_" + name)
            if group:
                group.clear()
    if not node.parm("livepreview"):
        return play(n)
    geo = n.geometry()
    if node.parm("target_garment"):
        for key in (
            "contact_body_pairs",
            "contact_self_pairs",
            "contact_layer_pairs",
            "contact_inside",
        ):
            if not geo.findGlobalAttrib(key):
                geo.addAttrib(hou.attribType.Global, key, -1)
            geo.setGlobalAttribValue(key, -1)
        for key in ("contact_state", "contact_version", "contact_original"):
            if not geo.findGlobalAttrib(key):
                geo.addAttrib(hou.attribType.Global, key, "")
            geo.setGlobalAttribValue(key, "input" if key == "contact_state" else "")
    if not geo.findGlobalAttrib("contact_checked"):
        geo.addAttrib(hou.attribType.Global, "contact_checked", 0)
    geo.setGlobalAttribValue("contact_checked", 0)
    if geo.findGlobalAttrib("sim_ready") and not geo.attribValue("sim_ready"):
        if node.evalParm("livepreview"):
            return
        raise hou.NodeError("Bake Solver first")
    try:
        play(n)
    except (hou.NodeError, hou.NodeWarning) as exc:
        if node.parm("target_garment"):
            geo.setGlobalAttribValue("contact_state", "stale")
        if not node.evalParm("livepreview") or not any(
            k in str(exc) for k in ("changed", "Press Bake")
        ):
            raise
        raise hou.NodeWarning(
            "预览当前输入。请重新烘焙修复。Input preview only. " + str(exc)
        ) from exc


render_contact(hou.pwd())
