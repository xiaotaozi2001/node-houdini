"""Guarded publication and verification of local contact edits."""

import hashlib
import json

import hou
import numpy as np


def contact_settings(node):
    keys = (
        "first",
        "last",
        "steps",
        "passes",
        "offset_mm",
        "limit_mm",
        "weight",
        "layers",
        "relax",
    )
    if node.parm("lock_inner"):
        keys += ("lock_inner",)
    if node.parm("target_garment"):
        keys += ("target_garment",)
    if node.parm("patch_mm"):
        keys += ("patch_mm",)
    if node.parm("fold_mm"):
        keys += ("fold_mm", "panels", "stabilize")
    if node.parm("contour_mm"):
        keys += ("contour_mm", "shell_mm")
    return dict({k: node.evalParm(k) for k in keys}, fps=hou.fps(), native=True)


def contact_mask(geo, s):
    w = np.ones(geo.pointCount(), dtype=float)
    if s["weight"]:
        _, a = reference_data(geo, s["weight"])
        w[:] = a
        if np.any((w < 0) | (w > 1)):
            raise hou.NodeError("Expected a point mask in [0,1]")
    for name in ("pin", "attach"):
        group = geo.findPointGroup(name)
        if group:
            w[[p.number() for p in group.points()]] = 0
    if s.get("lock_inner"):
        ids = layer_values(geo)
        if len(ids) != len(w):
            raise hou.NodeError("请接入多层解算器。Missing cloth_layer from Solver.")
        w[ids < s["lock_inner"]] = 0
    if "target_garment" in s:
        scope_mask(geo, s, w)
    return w


def check_contact_layers(geo, header):
    if "scope" in header and review_layout(geo)[3] != header["scope"]:
        raise hou.NodeError("Contact garment identity changed. Bake again.")
    if "layout" in header and layer_signature(geo) != header["layout"]:
        raise hou.NodeError(
            "衣层已改变，请重新修复。Contact layers changed. Bake again."
        )


class _PendingSimulation(hou.NodeError):
    """Preview geometry cannot be published as an already simulated garment."""


def contact_inputs(node, s, op):
    contour, shell = s.get("contour_mm", 0), s.get("shell_mm", 0)
    if (
        not 0 <= contour <= s["limit_mm"]
        or not 0 <= shell <= 50
        or (shell and not contour)
    ):
        raise hou.NodeError(
            "相交线修复位移不得超过总上限，搜索相对表面时须启用修复。"
            "Check Intersection Curve Adjustment and Opposing Surface Search."
        )
    if contour and not s["target_garment"].strip():
        raise hou.NodeError(
            "相交线修复需指定衣物。Select one garment to repair curves."
        )
    if "fold_mm" in s:
        if not 0 <= s["fold_mm"] <= s["limit_mm"]:
            raise hou.NodeError(
                "层内位移预算不得超过总上限。Fold budget exceeds Movement Limit."
            )
        if s["panels"] and not s["target_garment"].strip():
            raise hou.NodeError(
                "分离独立衣片时请指定衣物。Select one garment to separate panels."
            )
    radius = s.get("patch_mm", 0)
    if radius and (
        not 0 < radius <= 500
        or not s["target_garment"].strip()
        or not s["layers"]
        or s["relax"]
    ):
        raise hou.NodeError(
            "回传修形需指定单件衣物，启用按首帧分层，关闭松弛自交褶皱。"
            "Select one garment, enable Separate Layers Using First Sample "
            "and disable Relax Local Folds. Use a radius up to 500 mm."
        )
    try:
        times = sample_times(s["first"], s["last"], s["steps"])
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc
    mask = []
    layout = {}

    def capture(g):
        if (
            node.parm("livepreview")
            and g.findGlobalAttrib("sim_ready")
            and not g.attribValue("sim_ready")
        ):
            raise _PendingSimulation(
                "请先烘焙解算，或点击重烘焙解算与修复。Bake Solver first."
            )
        if "lock_inner" in s:
            if not mask:
                layout["layout"] = layer_signature(g)
                layout["layer_ids"] = layer_values(g)
                if "target_garment" in s:
                    layout["scope"] = review_layout(g)[3]
                    layout["rests"] = []
                    if not len(layout["layer_ids"]):
                        layout["layer_ids"] = scope_layers(g)
            check_contact_layers(g, layout)
            if "scope" in layout:
                layout["rests"].append(scope_rest(g))
        mask.append(contact_mask(g, s))

    data, top, _ = sample(node, times, s, op, capture)
    data["allow"] = np.stack(mask)
    data.update(layout)
    return data, top


GROUPS = {
    "contact_body": "residual_body",
    "contact_self": "residual_self",
    "contact_layers": "residual_between",
    "contact_pinched": "pinched",
}


def contact_groups(settings):
    if "fold_mm" not in settings:
        return GROUPS
    return dict(
        GROUPS,
        contact_initial="initial_faces",
        contact_later="later_faces",
        contact_locked="locked_faces",
    )


def contact_dependencies(settings, times, index, t):
    """Also verify the primary samples contributing to the filtered delta."""
    check = set()
    if settings["layers"] or "fold_mm" in settings:
        check.add(0)
    if settings.get("stabilize"):
        if index is None:
            right = int(np.searchsorted(times, t))
            samples = (right - 1, right)
        else:
            samples = (index,)
        # The optional contour stage filters the output of the first filter.
        for i in samples:
            if 0 < i < len(times) - 1:
                check.update((i - 1, i + 1))
                if settings.get("contour_mm"):
                    check.update(j for j in (i - 2, i + 2) if 0 <= j < len(times))
        check.difference_update(samples)
    check.discard(index)
    return sorted(check)


def contact_store(node, s, data, top, result, op):
    rows = json.loads(str(result["report"]))
    corrected = result["repaired"]
    if (
        corrected.shape != data["P"].shape
        or corrected.dtype != np.float32
        or not np.isfinite(corrected).all()
        or len(rows) != len(data["times"])
    ):
        raise hou.NodeError("Incomplete contact result")
    bank = hou.Geometry()
    bank.createPoints(data["P"][0].tolist())
    mapping = np.repeat(np.arange(len(top[0])), 1 + (top[0][:, 3] >= 0))
    for i, row in enumerate(rows):
        if row.get("patch_mm", 0) != s.get("patch_mm", 0):
            raise hou.NodeError("返修版本不匹配。Update the repair worker.")
        original = data["P"][i]
        x = corrected[i]
        mask = data["allow"][i]
        d = np.linalg.norm(x.astype(float) - original, axis=1)
        if row["time"] != data["times"][i] or np.any(d > mask * s["limit_mm"] * 0.001):
            raise hou.NodeError("Invalid sample time or movement budget")
        if "scope" in data and not np.array_equal(x[mask == 0], original[mask == 0]):
            raise hou.NodeError("Protected positions changed")
        before, after = row["before"], row["after"]
        if any(
            not 0 <= after[k] <= before[k]
            for k in ("body", "self_pairs", "inside", "between", "depth_mm")
        ):
            raise hou.NodeError("Contact check failed")
        if row["moved"] != np.count_nonzero(d):
            raise hou.NodeError("Unexpected movement count")
        if "fold_mm" in s:
            if "primary" not in row:
                raise hou.NodeError("需要新版层内返修脚本。Update the repair worker.")
            within = after["self_pairs"] - after["between"]
            if (
                row["initial_pairs"] + row["later_pairs"] != within
                or not 0 <= row["locked_pairs"] <= within
                or any(after[k] > row["primary"][k] for k in after)
            ):
                raise hou.NodeError("Inconsistent fold repair counts")
        if s.get("contour_mm"):
            if "pre_contour" not in row:
                raise hou.NodeError("需要新版相交线修复脚本。Update the repair worker.")
            previous = row["pre_contour"]
            if (
                any(after[k] > previous[k] for k in after)
                or after["self_pairs"] - after["between"]
                > previous["self_pairs"] - previous["between"]
                or not 0 <= row["contour_max_mm"] <= s["contour_mm"]
            ):
                raise hou.NodeError("Invalid contour pass result")
        for key in contact_groups(s).values():
            ids = row[key]
            if any(type(j) != int or not 0 <= j < len(mapping) for j in ids):
                raise hou.NodeError("Invalid contact face index")
            row[key] = np.unique(mapping[ids]).tolist()
        name = f"fixed{i}"
        bank.addAttrib(hou.attribType.Point, name, (0.0, 0.0, 0.0))
        bank.setPointFloatAttribValuesFromString(name, np.ascontiguousarray(x))
        row["digest"] = fingerprint(original, data["body"][i], mask, x)
        if node.parm("livepreview"):
            row["output_digest"] = fingerprint(x)
        if "scope" in data:
            row["original_digest"] = fingerprint(original)
            row["rest_digest"] = data["rests"][i]
        if op:
            op.updateProgress(0.93 + 0.06 * (i + 1) / len(rows))
    header = json.dumps(
        {
            "settings": s,
            "rows": rows,
            "top": fingerprint(*top),
            **({"layout": data["layout"]} if "layout" in data else {}),
            **({"scope": data["scope"]} if "scope" in data else {}),
        },
        allow_nan=False,
    )
    for name, val in [
        ("manifest", header),
        ("checksum", hashlib.sha256(header.encode()).hexdigest()),
    ]:
        bank.addAttrib(hou.attribType.Global, name, "")
        bank.setGlobalAttribValue(name, val)
    if contact_settings(node) != s:
        raise hou.NodeError("Contact settings changed")
    if "scope" in data:
        save_previous(node, bank)
        return
    node.parm("clip").set(bank)


def contact_bake(node):
    if node.parm("livepreview"):
        return node.hdaModule().contact_update(node)
    _bake_contacts(node)


def _bake_contacts(node):
    s = contact_settings(node)
    with hou.InterruptableOperation(
        "Repair Contacts", "Sampling inputs", open_interrupt_dialog=True
    ) as op:
        data, top = contact_inputs(node, s, op)
        result = sim_process(node, op, data, s)
        contact_store(node, s, data, top, result, op)
    contact_summary(node, False)


def contact_header(node, bank):
    if not bank or not bank.findGlobalAttrib("manifest"):
        raise hou.NodeWarning("Press Bake Repair to check contacts.")
    text = bank.attribValue("manifest")
    if hashlib.sha256(text.encode()).hexdigest() != bank.attribValue("checksum"):
        raise hou.NodeError("Damaged contact manifest")
    h = json.loads(text)
    if h["settings"] != contact_settings(node):
        raise hou.NodeError("Contact settings changed. Bake again.")
    return h


def contact_sample(node, bank, h, i):
    row = h["rows"][i]
    t = row["time"]
    a, b = [node.node(key).geometryAtFrame(t) for key in ("INDEX_CLOTH", "INDEX_BODY")]
    check_contact_layers(a, h)
    if "scope" in h and row["rest_digest"] != scope_rest(a):
        raise hou.NodeError(f"Contact rest changed at {t:g}. Bake again.")
    source = buf(a)
    x = buf(bank, f"fixed{i}")
    if "output_digest" in row and fingerprint(x) != row["output_digest"]:
        raise hou.NodeError("Damaged contact sample")
    if (
        fingerprint(topology(a, t, 1), topology(b, t, 2)) != h["top"]
        or fingerprint(source, buf(b), contact_mask(a, h["settings"]), x)
        != row["digest"]
    ):
        raise hou.NodeError(f"Contact inputs or cache changed at {t:g}. Bake again.")
    return source, x


def contact_issues(node):
    h = contact_header(node, node.parm("clip").evalAsGeometry())
    return [
        r["time"]
        for r in h["rows"]
        if any(r["after"][k] for k in ("body", "self_pairs", "inside"))
    ]


def contact_jump(node, direction):
    times = contact_issues(node)
    if not times:
        return contact_summary(node, False)
    if direction < 0:
        times.reverse()
    hou.setFrame(
        next((t for t in times if direction * (t - hou.frame()) > TIME_TOL), times[0])
    )


def contact_summary(node, dialog=True):
    rows = contact_header(node, node.parm("clip").evalAsGeometry())["rows"]
    zh = node.parm("language") and node.parm("language").evalAsString() == "zh"
    title = (
        "相交或穿入采样数（原始 → 修复后）"
        if zh
        else "Affected samples (input → repaired)"
    )
    lines = [title]
    for key, label in [
        ("body", "人体相交"),
        ("inside", "负距离"),
        ("self_pairs", "布料自交"),
        ("between", "其中层间相交"),
    ]:
        a, b = [sum(r[stage][key] > 0 for r in rows) for stage in ("before", "after")]
        lines.append(f"{label if zh else key}    {a} → {b} / {len(rows)}")
    message = "\n".join(lines)
    if node.parm("fold_mm"):
        extra = []
        for key, label in (
            ("initial_pairs", "首采样已有"),
            ("later_pairs", "首采样未见"),
            ("locked_pairs", "其中完全锁定"),
        ):
            extra.append(f"{label if zh else key}    {sum(row[key] for row in rows)}")
        message += "\n" + ("层内相交对累计" if zh else "Within-layer pair totals")
        message += "\n" + "\n".join(extra)
        if node.parm("contour_mm") and node.evalParm("contour_mm"):

            def within(counts):
                return counts["self_pairs"] - counts["between"]

            removed = sum(within(r["pre_contour"]) - within(r["after"]) for r in rows)
            peak = max(r["contour_max_mm"] for r in rows)
            label = (
                "相交线修复消除的层内相交对"
                if zh
                else "Within-layer pairs removed by curve repair"
            )
            distance = "追加位移峰值" if zh else "Peak extra movement"
            message += f"\n{label}    {removed}\n{distance}    {peak:.3f} mm"
    print(message)
    if hou.isUIAvailable():
        hou.ui.setStatusMessage(" | ".join(lines))
        if dialog:
            hou.ui.displayMessage(message)
