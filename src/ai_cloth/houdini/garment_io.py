"""Houdini adapters shared by Constraints, Pack and Unpack (embedded in the HDA)."""

import json

import hou


def detail(g, key, value):
    if not g.findGlobalAttrib(key):
        g.addAttrib(hou.attribType.Global, key, value)
    g.setGlobalAttribValue(key, value)


def scalar(attr, kind, size=1):
    return (
        attr
        and attr.size() == size
        and attr.dataType() == kind
        and not attr.isArrayType()
    )


def int_points(g, key):
    if not scalar(g.findPointAttrib(key), hou.attribData.Int):
        raise ValueError(f"输入 Input 1 需要整数点属性 Expected integer {key}")
    return g.pointIntAttribValues(key)


def group_ids(g, name):
    group = g.findPointGroup(name)
    return tuple(p.number() for p in group.points()) if group else ()


def read_stitches(lines, name, *, bound=False):
    if lines is None or not lines.primCount():
        return ()
    owner = lines.findPrimAttrib("garment_id")
    ratio = lines.findPrimAttrib("stitch_ratio")
    ids = lines.findPointAttrib("cloth_id")
    result = []
    for line in lines.prims():
        where = f"输入 Input 2 / {name} 缝线 Stitch {line.number()}"
        if (bound and not owner) or (owner and line.attribValue(owner) != name):
            raise ValueError(f"{where} 归属错误 Check garment_id")
        if (
            line.type() != hou.primType.Polygon
            or line.isClosed()
            or len(line.vertices()) not in (2, 3)
        ):
            raise ValueError(
                f"{where} 请用两点或三点开放线 Use open lines of 2 or 3 points"
            )
        if not scalar(ids, hou.attribData.Int):
            raise ValueError(f"{where} 缺少整数点属性 Missing integer cloth_id")
        points = tuple(pt.intAttribValue(ids) for pt in line.points())
        if len(points) == 3 and not scalar(ratio, hou.attribData.Float):
            raise ValueError(f"{where} 缺少面属性 Missing float stitch_ratio")
        result.append(
            Stitch(points, line.floatAttribValue(ratio) if len(points) == 3 else 0.0)
        )
    return tuple(result)


def garment_record(g, info, stitches):
    ids = int_points(g, "local_id")
    return Garment(
        info["garment_id"],
        info["layer"],
        info["material_id"],
        ids,
        int_points(g, "component_id"),
        tuple(ids[j] for j in group_ids(g, "pin")),
        tuple(ids[j] for j in group_ids(g, "attach")),
        stitches,
        info["schema_version"],
    )


def write_stitches(g, cloth, rows, *, local):
    """Render at live endpoint positions. The last port uses dense solver indices."""
    g.clear()
    for key in ("local_id", "cloth_id"):
        g.addAttrib(hou.attribType.Point, key, 0)
    g.addAttrib(hou.attribType.Prim, "garment_id", "")
    g.addAttrib(hou.attribType.Prim, "stitch_ratio", 0.0)
    if not rows:
        detail(g, "aic_empty_stitches", 1)
        return
    xyz = buf(cloth)
    ids = int_points(cloth, "local_id")
    for name, indices, ratio in rows:
        line = g.createPolygon(is_closed=False)
        line.setAttribValue("garment_id", name)
        line.setAttribValue("stitch_ratio", float(ratio))
        for index in indices:
            pt = g.createPoint()
            pt.setPosition(xyz[index].tolist())
            pt.setAttribValue("local_id", ids[index])
            pt.setAttribValue("cloth_id", ids[index] if local else index)
            line.addVertex(pt)


def draw_lines(n, local):
    cloth = n.inputs()[0].geometry()
    rows = json.loads(cloth.attribValue("aic_lines"))
    write_stitches(n.geometry(), cloth, rows, local=local)


def cook_garment(n, operation):
    try:
        operation(n)
    except (ValueError, KeyError, TypeError, hou.Error) as exc:
        node = n.parent()
        name = node.evalParm("garment") if node.parm("garment") else node.name()
        raise hou.NodeError(f"{name} / 帧 Frame {hou.frame():g} / {exc}") from exc
