"""Input contract for the optional modular garment path of the layered Solver."""

import json

import hou
import numpy as np


def garment_manifest(geo, frame, faces):
    if not geo or not geo.findGlobalAttrib("aic_garments"):
        return []
    if (
        not geo.findGlobalAttrib("schema_version")
        or geo.attribValue("schema_version") not in SUPPORTED_SCHEMAS
    ):
        raise hou.NodeError("输入 Input 1 未知衣物版本 Unknown schema_version. Rebake.")
    items = json.loads(geo.attribValue("aic_garments"))
    if not items or any(
        p["schema_version"] != geo.attribValue("schema_version") for p in items
    ):
        raise hou.NodeError("输入 Input 1 无效衣物包 Invalid schema_version. Rebake.")
    # Sorting a merged mesh invalidates the separate global seam stream. Reject
    # changes made downstream of the identity boundary, including on frame one.
    if not geo.findPointAttrib("local_id") or not geo.findPrimAttrib("garment_id"):
        raise hou.NodeError(
            f"输入 Input 1 帧 Frame {frame:g} 丢失身份 Missing local_id or garment_id. Rebake."
        )
    ids = np.frombuffer(geo.pointIntAttribValuesAsString("local_id"), "i")
    names = geo.primStringAttribValues("garment_id")
    materials = (
        geo.primStringAttribValues("material_id")
        if geo.findPrimAttrib("material_id")
        else ()
    )
    point = face = 0
    for piece in items:
        stop = point + piece["points"]
        end = face + piece["faces"]
        if piece["schema_version"] == FABRIC_SCHEMA and set(materials[face:end]) != {
            piece["material_id"]
        }:
            raise hou.NodeError(
                f"输入 Input 1 / {piece['garment_id']} / 帧 Frame {frame:g} 材质归属改变。Material changed. Rebake."
            )
        local = faces[face:end].copy()
        local[local >= 0] -= point
        if (
            piece["point_keys"] != fingerprint(ids[point:stop])
            or piece["topology"] != fingerprint(local)
            or set(names[face:end]) != {piece["garment_id"]}
        ):
            raise hou.NodeError(
                f"输入 Input 1 / {piece['garment_id']} / 帧 Frame {frame:g} "
                "点序或拓扑改变。Edit mesh before Constraints. Rebake."
            )
        point, face = stop, end
    if point != len(ids) or face != len(faces):
        raise hou.NodeError(
            f"输入 Input 1 帧 Frame {frame:g} 解包后拓扑变化。Topology changed. Rebake."
        )
    return items


def check_garment_frame(geo, before, frame, faces):
    other = garment_manifest(geo, frame, faces)
    name = changed_garment(before, other)
    if name:
        old = next((p for p in before if p["garment_id"] == name), None)
        new = next((p for p in other if p["garment_id"] == name), None)
        if (
            old
            and new
            and any(old.get(k) != new.get(k) for k in ("fabric", "material_id"))
        ):
            raise hou.NodeError(
                f"输入 Input 1 / {name} / 帧 Frame {frame:g} 材质已改变。Fabric changed. Rebake."
            )
        raise hou.NodeError(
            f"输入 Input 1 / {name} / 帧 Frame {frame:g} 衣物拓扑、层序或约束改变。"
            "Garment topology, layer or constraints changed. Rebake."
        )


def check_garment_targets(geo, data, s):
    rows = json.loads(geo.attribValue("aic_lines"))
    for i, (name, ids, ratio) in enumerate(rows):
        triple = ids if len(ids) == 3 else [*ids, ids[-1]]
        if (
            i >= len(data["stitches"])
            or not np.array_equal(data["stitches"][i], triple)
            or data["ratios"][i] != np.float32(ratio)
        ):
            raise hou.NodeError(
                f"输入 Input 3 / {name} 缝线 Stitch {i} {ids} "
                "缺失或不匹配。Connect the matching Unpack output 2."
            )
    if len(rows) != len(data["stitches"]):
        raise hou.NodeError(
            "输入 Input 3 缝线多余 Unexpected stitches. Check Unpack output 2."
        )
    if not len(data["attach_ids"]):
        return
    faces = data.get("collision_faces", data["body_faces"])
    active = set(map(tuple, np.sort(faces, axis=1))) if "attach_tri" in data else None
    for j, index in enumerate(data["attach_ids"]):
        point = geo.point(int(index))
        name = point.prims()[0].attribValue("garment_id")
        where = f"{name} / 点 Point local_id {point.attribValue('local_id')}"
        if not len(faces):
            raise hou.NodeError(
                f"输入 Input 2 / {where} 附着缺少人体 Connect body for attach"
            )
        if not s["attach_ke"]:
            raise hou.NodeError(
                f"输入 Input 1 / {where} 请设置附着刚度 Set positive Attachment Stiffness"
            )
        if active is not None:
            tri = data["attach_tri"][j]
            bary = data["attach_bary"][j]
            offset = data["attach_offset"][j]
            if (
                tuple(sorted(tri)) not in active
                or not np.isfinite(offset).all()
                or not np.isclose(bary.sum(), 1.0, atol=1e-5)
                or bary.min() < -1e-5
                or bary.max() > 1 + 1e-5
            ):
                raise hou.NodeError(
                    f"输入 Input 2 / {where} 附着目标无效 Invalid attachment {tri.tolist()}"
                )
