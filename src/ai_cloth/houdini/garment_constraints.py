"""Author local constraints on a copy of the current SOP sample."""

import json

import hou
import numpy as np


def bind_topology(node):
    # Store only a connectivity digest. No mesh or point positions are frozen.
    geo = node.node("INDEX").geometry()
    node.parm("binding").set(fingerprint(topology(geo, hou.frame(), 1)))


def mask_values(g, key):
    attr = g.findPointAttrib(key)
    if not scalar(attr, hou.attribData.Float):
        raise ValueError(f"输入 Input 1 需要浮点遮罩 Expected float point mask {key}")
    values = np.frombuffer(g.pointFloatAttribValuesAsString(key), "f")
    bad = np.flatnonzero(~np.isfinite(values))
    if len(bad):
        raise ValueError(f"输入 Input 1 无效遮罩 Invalid {key} point {bad[0]}")
    return values


def select_group(node, g, key, masks):
    name = node.evalParm(key + "_group").strip()
    source = g.findPointGroup(name) if name else None
    if name and not source:
        raise ValueError(f"输入 Input 1 找不到点组 Missing point group {name}")
    group = g.findPointGroup(key) or g.createPointGroup(key)
    if source and source != group:
        group.add(source.points())
    mask = node.evalParm(key + "_mask").strip()
    if mask:
        values = mask_values(g, mask)
        masks.append(values)
        chosen = np.flatnonzero(values > node.evalParm(key + "_threshold"))
        if len(chosen):
            group.add([g.point(int(i)) for i in chosen])


def tag_faces(g, key, value):
    attr = g.findPrimAttrib(key)
    if attr:
        kind = hou.attribData.Int if type(value) is int else hou.attribData.String
        if not scalar(attr, kind):
            raise ValueError(f"输入 Input 1 属性类型不符 Check primitive {key}")
        values = (
            g.primIntAttribValues(key)
            if type(value) is int
            else g.primStringAttribValues(key)
        )
        for i, old in enumerate(values):
            if old != value:
                raise ValueError(
                    f"输入 Input 1 面 Face {i} {key}={old} 与参数不一致。"
                    f"Split garments and shared points or match {key}={value}"
                )
    else:
        g.addAttrib(hou.attribType.Prim, key, value)
        if isinstance(value, str):
            g.setPrimStringAttribValues(key, [value] * g.primCount())


def constrain(n):
    node = n.parent()
    g = n.geometry()
    name = node.evalParm("garment").strip()
    material = node.evalParm("material_id").strip()
    if ASSET_SCHEMA == FABRIC_SCHEMA and not material:
        material = name
    layer = node.evalParm("layer")
    faces = topology(g, hou.frame(), 1)
    if g.findPointAttrib("layer"):
        if any(i != layer for i in int_points(g, "layer")):
            raise ValueError(
                "输入 Input 1 点层号冲突 Check point layer or split garments"
            )
        g.findPointAttrib("layer").destroy()
    for key, value in (
        ("garment_id", name),
        ("material_id", material),
        ("layer", layer),
    ):
        tag_faces(g, key, value)
    if not g.findPrimAttrib("source_prim"):
        g.addAttrib(hou.attribType.Prim, "source_prim", 0)
        g.setPrimIntAttribValuesFromString(
            "source_prim", np.arange(len(faces), dtype="i")
        )
    if not scalar(g.findPrimAttrib("source_prim"), hou.attribData.Int):
        raise ValueError("输入 Input 1 需要整数面属性 Expected integer source_prim")

    source = next((k for k in ("local_id", "id") if g.findPointAttrib(k)), "")
    ids = int_points(g, source) if source else tuple(range(g.pointCount()))
    if source != "local_id":
        g.addAttrib(hou.attribType.Point, "local_id", 0)
        g.setPointIntAttribValues("local_id", ids)
    if not g.findPointAttrib("component_id"):
        g.addAttrib(hou.attribType.Point, "component_id", 0)
        g.setPointIntAttribValuesFromString(
            "component_id", layer_components(len(ids), faces)
        )
    components = np.asarray(int_points(g, "component_id"))
    for key in ("P", "rest", "v"):
        if not g.findPointAttrib(key):
            # Explicit defaults avoid zero rest shapes when only one branch has rest.
            g.addAttrib(hou.attribType.Point, key, (0.0, 0.0, 0.0))
            if key == "rest":
                g.setPointFloatAttribValuesFromString(key, buf(g))
        if not scalar(g.findPointAttrib(key), hou.attribData.Float, 3):
            raise ValueError(f"输入 Input 1 需要三维浮点属性 Expected float3 {key}")
        if key != "v":
            check_panels(buf(g, key), faces, components, key)
        elif not np.isfinite(buf(g, key)).all():
            raise ValueError("输入 Input 1 速度无效 Invalid v")

    masks = []
    for key in ("pin", "attach"):
        select_group(node, g, key, masks)
    tri = ("attach_tri", "attach_bary", "attach_offset")
    explicit = any(g.findPointAttrib(k) for k in tri)
    if explicit:
        for k in tri:
            kind = hou.attribData.Int if k == "attach_tri" else hou.attribData.Float
            if not scalar(g.findPointAttrib(k), kind, 3):
                raise ValueError(
                    f"输入 Input 1 附着属性不完整 Check {k} (3 components)"
                )
    if g.findPointAttrib("attach_order"):
        order = int_points(g, "attach_order")
        group = group_ids(g, "attach")
        if sorted(order[i] for i in group) != list(range(len(group))):
            raise ValueError("输入 Input 1 请检查附着顺序 Check attach_order")

    lines = n.inputGeometry(1) if len(node.inputs()) > 1 else None
    stitches = read_stitches(lines, name)
    if node.evalParm("paint_seams"):
        a, b = [mask_values(g, node.evalParm(k)) for k in ("side_a", "side_b")]
        masks.extend([a, b])
        threshold = node.evalParm("seam_threshold")
        stitches += painted_pairs(
            a > threshold, b > threshold, int_points(g, node.evalParm("pair_attr")), ids
        )
    top = fingerprint(faces)
    if stitches and not source and node.evalParm("binding") != top:
        raise ValueError(
            "输入 Input 2 临时点号需确认拓扑。Supply local_id or review endpoints and Bind Topology"
        )
    info = {
        "schema_version": ASSET_SCHEMA,
        "garment_id": name,
        "layer": layer,
        "material_id": material,
        "id_source": source or "temporary",
        "topology": top,
        "point_keys": fingerprint(np.asarray(ids, dtype="i")),
        "mask": fingerprint(*masks),
        "explicit": explicit,
        "source": node.inputs()[0].path(),
        "fps": hou.fps(),
        "units": "m",
        "up": "Y",
    }
    if ASSET_SCHEMA == FABRIC_SCHEMA:
        info["fabric"] = {
            key: node.evalParm(key)
            for key in FABRIC_LIMITS
            if node.evalParm("override_" + key)
        }
        validate_fabric(name, info["fabric"])
    part = garment_record(g, info, stitches)
    joint = assemble_garments([part], schema=ASSET_SCHEMA)
    rows = [(name, row.points, row.ratio) for row in joint.seams]
    for key in "abcd":
        g.findPrimAttrib("__aic_" + key).destroy()
    for key, value in (
        ("aic_piece", json.dumps(info)),
        ("aic_lines", json.dumps(rows)),
        ("pin_count", len(part.pins)),
        ("attach_count", len(part.attached)),
        ("stitch_count", len(rows)),
    ):
        detail(g, key, value)


def show_counts(node):
    geo = node.geometry()
    if not geo:
        raise hou.NodeError("\n".join(node.errors()))
    text = (
        f"{node.evalParm('garment')}   固定 Pin {geo.attribValue('pin_count')}   "
        f"附着 Attach {geo.attribValue('attach_count')}   缝合 Stitches {geo.attribValue('stitch_count')}"
    )
    if hou.isUIAvailable():
        hou.ui.displayMessage(text)
    return text
