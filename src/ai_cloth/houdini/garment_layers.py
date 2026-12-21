"""Normalize editable source garments without changing point order or sewing ids."""

import json

import hou
import numpy as np


def unpack_soups(geo):
    if geo.countPrimType(hou.primType.PolySoup):
        polygons = hou.Geometry()
        hou.sopNodeTypeCategory().nodeVerb("convert").execute(polygons, [geo])
        geo.clear()
        geo.merge(polygons)


def auto_layer_key(geo, key):
    for name in (key, "path", "name"):
        if name and (geo.findPrimAttrib(name) or geo.findPointAttrib(name)):
            return name
    return ""


def layer_attribute(geo, name):
    prim = geo.findPrimAttrib(name)
    point = geo.findPointAttrib(name)
    if prim and point:
        raise ValueError(
            f"点和面都有 {name}，请只保留一种。Ambiguous point and primitive layers."
        )
    attr = prim or point
    if not attr:
        return None
    if attr.size() != 1 or attr.isArrayType():
        raise ValueError(
            f"需要单个整数或字符串。Expected scalar layer attribute: {name}"
        )
    if attr.dataType() == hou.attribData.Int:
        read = geo.primIntAttribValues if prim else geo.pointIntAttribValues
    elif attr.dataType() == hou.attribData.String:
        read = geo.primStringAttribValues if prim else geo.pointStringAttribValues
    else:
        raise ValueError(f"层属性需为整数或字符串。Expected integer or string: {name}")
    return read(name), bool(prim)


def stack_layers(node, geo, ids):
    count = node.evalParm("layer_count")
    gap = node.evalParm("layer_gap") * 0.001
    if count < 2 or gap <= 0:
        raise ValueError(
            "叠层至少两层，间距需大于零。Use at least two copies and a positive gap."
        )
    if connected(node, 2) or geo.findPointAttrib("attach_order"):
        raise ValueError(
            "带缝合线或 attach_order 时请先分层再合并。Merge sewn garments before solving."
        )
    n = geo.pointCount()
    p = buf(geo).copy()
    normal = layer_normals(p, triangles(ids))
    source = hou.Geometry()
    source.merge(geo)
    for _ in range(1, count):
        geo.merge(source)
    points = np.arange(n * count, dtype="i") // n
    faces = np.arange(len(ids) * count, dtype="i") // len(ids)
    x = p + np.arange(count, dtype="f")[:, None, None] * gap * normal
    geo.setPointFloatAttribValuesFromString("P", np.ascontiguousarray(x, dtype="f"))
    if geo.findPointAttrib("component_id"):
        values = np.asarray(source.pointIntAttribValues("component_id"))
        if values.shape != (n,):
            raise ValueError("Expected one integer component_id per point.")
        keys, panel = np.unique(values, return_inverse=True)
        unique = np.tile(panel, count) + len(keys) * points
        geo.setPointIntAttribValuesFromString("component_id", unique.astype("i"))
    return points, faces, list(map(str, range(count)))


def garment_layout(node, geo, ids):
    mode = node.parm("layer_mode").evalAsString()
    n = geo.pointCount()
    if mode == "stack":
        return stack_layers(node, geo, ids)
    if mode == "single":
        return resolve_layers(n, ids, np.zeros(n, dtype="i"))
    order = [] if mode == "auto" else layer_order(node.evalParm("layer_order"))
    if mode == "groups":
        groups = []
        for name in order:
            group = geo.findPrimGroup(name)
            members = [p.number() for p in group.prims()] if group else []
            groups.append((name, members))
        return resolve_layers(n, ids, layer_groups(len(ids), groups), True)[:2] + (
            order,
        )
    if mode in ("auto", "attribute"):
        key = node.evalParm("layer_attribute").strip()
        if mode == "auto":
            key = auto_layer_key(geo, key)
        attr = layer_attribute(geo, key) if key else None
        if attr:
            return resolve_layers(n, ids, *attr, order=order)
        if mode == "attribute":
            raise ValueError(
                f"找不到层属性 {key}。Set it on points or primitives before Merge."
            )
    return resolve_layers(n, ids, layer_components(n, ids), order=order)


def prepare_layers(node, geo):
    issue = geo.findGlobalAttrib("cloth_layer_error")
    if issue:
        issue.destroy()
    try:
        ids = topology(geo, hou.frame(), 1)
        points, faces, names = garment_layout(node, geo, ids)
    except (ValueError, hou.NodeError) as exc:
        if not node.evalParm("livepreview"):
            raise hou.NodeError(str(exc)) from exc
        # Restore the original cloth even if a copy operation was partly complete.
        geo.clear()
        geo.merge(hou.pwd().inputs()[0].geometry())
        if not geo.findGlobalAttrib("cloth_layer_error"):
            geo.addAttrib(hou.attribType.Global, "cloth_layer_error", "")
        geo.setGlobalAttribValue("cloth_layer_error", str(exc))
        return
    finally:
        for key in "abcd":
            attr = geo.findPrimAttrib("__aic_" + key)
            if attr:
                attr.destroy()
    for attr in (geo.findPointAttrib("cloth_layer"), geo.findPrimAttrib("cloth_layer")):
        if attr:
            attr.destroy()
    geo.addAttrib(hou.attribType.Point, "cloth_layer", 0)
    geo.addAttrib(hou.attribType.Prim, "cloth_layer", 0)
    geo.setPointIntAttribValuesFromString(
        "cloth_layer", np.ascontiguousarray(points, dtype="i")
    )
    geo.setPrimIntAttribValuesFromString(
        "cloth_layer", np.ascontiguousarray(faces, dtype="i")
    )
    for key, value in (
        ("cloth_layer_count", len(names)),
        ("cloth_layer_names", json.dumps(names, ensure_ascii=False)),
    ):
        if not geo.findGlobalAttrib(key):
            geo.addAttrib(hou.attribType.Global, key, value)
        geo.setGlobalAttribValue(key, value)
    if node.evalParm("layer_colors"):
        if not geo.findPointAttrib("Cd"):
            geo.addAttrib(hou.attribType.Point, "Cd", (0.0, 0.0, 0.0))
        palette = np.array(
            [
                [0.03, 0.48, 0.54],
                [0.92, 0.35, 0.07],
                [0.34, 0.22, 0.76],
                [0.15, 0.69, 0.32],
                [0.91, 0.18, 0.36],
                [0.96, 0.72, 0.18],
            ],
            "f",
        )
        geo.setPointFloatAttribValuesFromString("Cd", palette[points % len(palette)])
