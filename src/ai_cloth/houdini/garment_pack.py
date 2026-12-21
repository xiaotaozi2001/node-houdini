"""One native PackedGeometry per garment. Only local seam IDs travel through Merge."""

import json

import hou
import numpy as np


def show_packages(node):
    geo = node.geometry()
    if not geo:
        raise hou.NodeError("\n".join(node.errors()))
    if geo.findGlobalAttrib("aic_garments"):
        pieces = json.loads(geo.attribValue("aic_garments"))
    else:
        pieces = [
            json.loads(p.getEmbeddedGeometry().attribValue("aic_piece"))
            for p in geo.prims()
        ]
    text = "\n".join(
        f"{p['garment_id']}  层 Layer {p['layer']}  {p['material_id']}  "
        f"{p['id_source']}  {p['source']}  {p.get('fabric', '')}"
        for p in pieces
    )
    if hou.isUIAvailable():
        hou.ui.displayMessage(text)
    return text


def pack_garment(n):
    cloth = n.inputGeometry(0)
    if not cloth.findGlobalAttrib("aic_piece"):
        raise ValueError("输入 Input 1 请接约束网格 Connect Constraints output 1")
    info = json.loads(cloth.attribValue("aic_piece"))
    name = info["garment_id"]
    lines = n.inputGeometry(1) if len(n.parent().inputs()) > 1 else None
    stitches = read_stitches(lines, name, bound=True)
    if len(stitches) != cloth.attribValue("stitch_count"):
        raise ValueError(
            f"{name} 输入口 Input 2 缝线数量不符 Connect matching Constraints output 2"
        )
    assemble_garments([garment_record(cloth, info, stitches)], schema=ASSET_SCHEMA)
    out = n.geometry()
    out.clear()
    packed = out.createPackedGeometry(cloth)
    for key in ("garment_id", "material_id", "layer", "schema_version"):
        value = info[key]
        out.addAttrib(hou.attribType.Prim, key, value)
        packed.setAttribValue(key, value)
    out.addAttrib(hou.attribType.Prim, "aic_stitches", "")
    packed.setAttribValue("aic_stitches", json.dumps(stitches))


def unpack_garments(n):
    source = n.inputGeometry(0)
    parts, meshes, manifest, orders = [], [], [], []
    modes = set()
    for prim in source.prims():
        where = f"输入 Input 1 包 Package {prim.number()}"
        if prim.type() != hou.primType.PackedGeometry or not source.findPrimAttrib(
            "aic_stitches"
        ):
            raise ValueError(f"{where} 请接 Pack 输出 Expected node-houdini Pack")
        if prim.fullTransform() != hou.hmath.identityTransform():
            raise ValueError(f"{where} 请在打包前变换 Transform before Pack")
        g = prim.getEmbeddedGeometry()
        info = json.loads(g.attribValue("aic_piece"))
        for key in ("schema_version", "garment_id", "layer", "material_id"):
            if prim.attribValue(key) != info[key]:
                raise ValueError(
                    f"{where} 包属性冲突 Mismatched {key} / {info['garment_id']}"
                )
        stitches = tuple(
            Stitch(tuple(points), ratio)
            for points, ratio in json.loads(prim.attribValue("aic_stitches"))
        )
        part = garment_record(g, info, stitches)
        if len(stitches) != g.attribValue("stitch_count"):
            raise ValueError(f"{where} {part.name} 缝线丢失 Missing packed stitches")
        if info["point_keys"] != fingerprint(np.asarray(part.ids, dtype="i")):
            raise ValueError(
                f"{where} {part.name} 点序已变 Edit local_id before Constraints"
            )
        if info["explicit"] and part.attached:
            active = list(group_ids(g, "attach"))
            info["binding"] = fingerprint(
                np.asarray(g.pointIntAttribValues("attach_tri"), dtype="i").reshape(
                    -1, 3
                )[active],
                buf(g, "attach_bary")[active],
                buf(g, "attach_offset")[active],
            )
        if part.attached:
            modes.add(info["explicit"])
        if len(modes) > 1:
            raise ValueError(
                f"{where} {part.name} 附着方式不同 Use explicit bindings on all attached garments or none"
            )
        order = np.zeros(len(part.ids), dtype="i")
        group = list(group_ids(g, "attach"))
        if g.findPointAttrib("attach_order"):
            order[:] = int_points(g, "attach_order")
        else:
            order[group] = np.arange(len(group))
        order[group] += sum(len(p.attached) for p in parts)
        orders.append(order)
        info["signature"] = fingerprint(
            *[
                np.asarray(values, dtype="i")
                for values in (
                    part.ids,
                    part.components,
                    part.pins,
                    part.attached,
                    g.primIntAttribValues("source_prim"),
                    order[group],
                )
            ]
        )
        info["points"] = len(part.ids)
        info["faces"] = g.primCount()
        info["stitches"] = stitches
        manifest.append(info)
        parts.append(part)
        meshes.append(g)

    joint = assemble_garments(parts, schema=ASSET_SCHEMA)
    out = n.geometry()
    out.clear()
    for g in meshes:
        out.merge(g)
    for key in ("aic_piece", "aic_lines", "pin_count", "attach_count", "stitch_count"):
        attr = out.findGlobalAttrib(key)
        if attr:
            attr.destroy()
    if modes == {False}:
        for key in ("attach_tri", "attach_bary", "attach_offset"):
            attr = out.findPointAttrib(key)
            if attr:
                attr.destroy()
    if out.findPointAttrib("attach_order"):
        out.setPointIntAttribValuesFromString("attach_order", np.concatenate(orders))
    out.setPointIntAttribValues("component_id", joint.components)
    rows = [
        (joint.keys[row.points[0]][0], row.points, row.ratio) for row in joint.seams
    ]
    detail(out, "aic_lines", json.dumps(rows))
    detail(out, "aic_garments", json.dumps(manifest, ensure_ascii=False))
    detail(out, "schema_version", ASSET_SCHEMA)
    for key, values in (("pin", joint.pins), ("attach", joint.attached)):
        if sorted(group_ids(out, key)) != sorted(values):
            raise ValueError(f"输入 Input 1 合并后点组不符 Check merged {key} group")
        detail(out, key + "_count", len(values))
    detail(out, "stitch_count", len(rows))
