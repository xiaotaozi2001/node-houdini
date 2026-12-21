"""Houdini 0.3 configuration, attachment groups and optional collision faces."""

import hou
import numpy as np


def sim_profile(node):
    m = node.hdaModule()
    key = node.parm("profile").evalAsString()
    if key == "custom":
        values = {
            name: 0
            for name in (
                "require_rest",
                "alt",
                "panels",
                "repeat_seams",
                "native",
                "db",
                "attach_ke",
            )
        }
        result = {"fps": hou.fps(), "parameters": values}
    else:
        with hou.InterruptableOperation(
            "Read NeDO YAML", open_interrupt_dialog=True
        ) as op:
            result = m.sim_process(node, op, profile=key)
    fps = result["fps"]
    if abs(hou.fps() - fps) > 1e-6:
        raise hou.NodeError(
            f"{key} needs {fps:g} fps. Set the scene frame rate before applying this preset."
        )
    values = result["parameters"]
    for name in values:
        parm = node.parmTuple(name)
        if not parm or any(
            p.isLocked() or p.keyframes() or p.getReferencedParm() != p for p in parm
        ):
            raise hou.NodeError(
                f"Cannot replace a locked or animated parameter: {name}"
            )
    with hou.undos.group("Apply NeDO cloth parameters"):
        for name, value in values.items():
            if name in ("backend", "regularization"):
                field = node.parm(name)
                field.set(field.menuItems().index(value))
            elif isinstance(value, list):
                node.parmTuple(name).set(tuple(value))
            else:
                node.parm(name).set(value)
    m.sim_status(
        f"NeDO | {key} | {fps:g} fps | {node.evalParm('substeps')} substeps | {node.evalParm('iterations')} iterations"
    )


def aligned_settings(node, s):
    m = node.hdaModule()
    for k in m.ALIGN_DEFAULTS:
        if k in ("rowreserve", "pairreserve"):
            s[k] = list(node.parmTuple(k).eval())
        elif k == "regularization":
            s[k] = node.parm(k).evalAsString()
        else:
            s[k] = node.evalParm(k)
    try:
        m.aligned_options(s)
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc


def constraint_data(node, s):
    m = node.hdaModule()
    geo = node.node("INDEX_CLOTH").geometryAtFrame(s["first"])
    if s["require_rest"] and not geo.findPointAttrib("rest"):
        raise hou.NodeError(
            "Missing rest on input 1. Supply the rest shape or turn off Require Rest Attribute."
        )
    group = geo.findPointGroup("attach")
    ids = np.array([pt.number() for pt in group.points()] if group else [], "int64")
    if s["attach_ke"] and geo.findPointAttrib("attach_order"):
        order = np.asarray(geo.pointIntAttribValues("attach_order"))[ids]
        if not np.array_equal(np.sort(order), np.arange(len(ids))):
            raise hou.NodeError(
                "attach_order must number the attach group from 0 without gaps."
            )
        ids = ids[np.argsort(order)]
    if s["attach_ke"] and not len(ids):
        raise hou.NodeError(
            "Create an attach point group or set Attachment Stiffness to 0."
        )
    result = {"attach_ids": ids}
    attrs = ("attach_tri", "attach_bary", "attach_offset")
    if s["attach_ke"] and any(geo.findPointAttrib(k) for k in attrs):
        for k in attrs:
            attr = geo.findPointAttrib(k)
            integer = k == "attach_tri"
            kind = hou.attribData.Int if integer else hou.attribData.Float
            if (
                not attr
                or attr.dataType() != kind
                or attr.size() != 3
                or attr.isArrayType()
            ):
                raise hou.NodeError(
                    f"Expected {k} with three components on cloth points"
                )
            if integer:
                result[k] = (
                    np.frombuffer(geo.pointIntAttribValuesAsString(k), "i")
                    .reshape(-1, 3)[ids]
                    .astype("int64")
                )
            else:
                result[k] = m.buf(geo, k)[ids]
    if s["alt"]:
        if not m.connected(node, 1) or not m.connected(node, 3):
            raise hou.NodeError(
                "Alternate collision needs input 2 and triangle topology on input 4."
            )
        g = node.node("INDEX_ALT").geometryAtFrame(s["first"])
        body = node.node("INDEX_BODY").geometryAtFrame(s["first"])
        if g.pointCount() != body.pointCount() or not np.array_equal(
            m.buf(g), m.buf(body)
        ):
            raise hou.NodeError(
                "Input 4 must preserve all input 2 points in the same order at the first frame."
            )
        result["collision_faces"] = m.triangles(m.topology(g, s["first"], 4))
    return result


def constraint_hash(node, arrays):
    return node.hdaModule().fingerprint(*(arrays[k] for k in sorted(arrays)))
