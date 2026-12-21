"""Sample rest data once, pin positions at output frames and bodies on their own clock."""

import hou
import numpy as np


def sim_settings(node):
    s = {key: node.evalParm(key) for key in SIM_KEYS}
    s["fps"] = hou.fps()
    s["backend"] = node.parm("backend").evalAsString()
    if node.parm("rings") and node.parm("profile"):
        node.hdaModule().aligned_settings(node, s)
    if node.parm("allow_initial_self") and node.evalParm("allow_initial_self"):
        s["allow_initial_self"] = True
    try:
        check_settings(s)
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc
    return s


def connected(node, port):
    return len(node.inputs()) > port and node.inputs()[port] is not None


def sim_vector(geo, key, default):
    attr = geo.findPointAttrib(key)
    if not attr:
        return default
    if (
        attr.dataType() != hou.attribData.Float
        or attr.size() != 3
        or attr.isArrayType()
    ):
        raise hou.NodeError(f"Expected a three-component float point attribute: {key}")
    return buf(geo, key)


def sim_pins(geo):
    mask = np.zeros(geo.pointCount(), bool)
    group = geo.findPointGroup("pin")
    if group:
        mask[[p.number() for p in group.points()]] = True
    return mask


def initial(node, s):
    start = s["first"]
    geo = input_sample(node.node("INDEX_CLOTH"), start, 1)
    if node.parm("layer_mode") and geo and geo.findGlobalAttrib("cloth_layer_error"):
        raise hou.NodeError(geo.attribValue("cloth_layer_error"))
    ids = topology(geo, start, 1)
    x = buf(geo)
    c = geo.findPointAttrib("component_id")
    if c and (c.dataType() != hou.attribData.Int or c.size() != 1 or c.isArrayType()):
        raise hou.NodeError("Expected integer point attribute component_id")
    return dict(
        P=x,
        v=sim_vector(geo, "v", np.zeros_like(x)),
        rest=sim_vector(geo, "rest", x),
        component=np.frombuffer(geo.pointIntAttribValuesAsString("component_id"), "i")
        if c
        else np.empty(0, "i"),
        pin=sim_pins(geo),
        faces=triangles(ids),
    ), ids


def input_sample(index, t, port):
    geo = index.geometryAtFrame(float(t))
    if not geo:
        error = "\n".join(index.errors())
        raise hou.NodeError(f"输入 Input {port} / 帧 Frame {t:g} / {error}")
    return geo


def moving_sample(index, t, port, ids=None, count=None, *, garments=None):
    geo = input_sample(index, t, port)
    current = topology(geo, t, port)
    if garments is not None:
        check_garment_frame(geo, garments, t, current)
    if ids is not None and (
        geo.pointCount() != count or not np.array_equal(current, ids)
    ):
        raise hou.NodeError(f"Input {port} topology changed at frame {t:g}")
    x = buf(geo)
    if not np.isfinite(x).all():
        raise hou.NodeError(f"Input {port} has non-finite points at frame {t:g}")
    return geo, current, x


def sim_sample(node, s, op):
    if not connected(node, 0):
        raise hou.NodeError("Connect initial cloth to input 1")
    data, ids = initial(node, s)
    layout = None
    garments = None
    if node.parm("layer_mode"):
        start = node.node("INDEX_CLOTH").geometryAtFrame(s["first"])
        layout = layer_signature(start)
        garments = garment_manifest(start, s["first"], ids)
        if s.get("allow_initial_self"):
            data["layer_ids"] = layer_values(start)
    data["stitches"], data["ratios"] = seam_data(node, s["first"])
    try:
        args = (
            data["stitches"],
            data["ratios"],
            data["pin"],
            data["faces"],
            s["stitch_stiffness"],
        )
        if s.get("repeat_seams"):
            node.hdaModule().validate_seam_batches(validate_stitches, *args, True)
        else:
            validate_stitches(*args)
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc
    pin = data["pin"]
    k = frame_count(s)
    targets = np.empty((k, int(pin.sum()), 3), "f")
    targets[0] = data["P"][pin]
    for i in range(1, k):
        t = s["first"] + i
        geo, _, points = moving_sample(
            node.node("INDEX_CLOTH"), t, 1, ids, len(pin), garments=garments
        )
        if layout and layer_signature(geo) != layout:
            raise hou.NodeError(
                f"第 {t} 帧衣层变化。Layer membership changed at frame {t}."
            )
        if not np.array_equal(sim_pins(geo), pin):
            raise hou.NodeError(f"Pin membership changed at frame {t}")
        targets[i] = points[pin]
        if op:
            op.updateProgress(0.05 * i / k)
    count = body_count(s)
    b = np.empty((count, 0, 3), "f")
    body_ids = np.empty((0, 4), "i")
    if connected(node, 1):
        index = node.node("INDEX_BODY")
        stride = s["substeps"] if s["native"] else 1
        for i in range(count):
            t = s["first"] + i / stride
            _, current, points = moving_sample(
                index, t, 2, body_ids if i else None, b.shape[1]
            )
            if not i:
                body_ids = current
                b = np.empty((count, len(points), 3), "f")
            b[i] = points
            if op:
                op.updateProgress(0.05 + 0.2 * (i + 1) / count)
    data.update(body=b, body_faces=triangles(body_ids), targets=targets)
    sources = sim_sources(data, ids, body_ids)
    if layout:
        sources["layers"] = layout
    if "rings" in s:
        module = node.hdaModule()
        extra = module.constraint_data(node, s)
        data.update(extra)
        sources["constraints"] = module.constraint_hash(node, extra)
    if garments:
        sources["garments"] = garments
        check_garment_targets(start, data, s)
        if garments[0]["schema_version"] == FABRIC_SCHEMA:
            try:
                sources["fabrics"] = resolve_fabrics(garments, s)
            except (KeyError, ValueError) as exc:
                raise hou.NodeError(f"输入 Input 1 / 材质 Fabric / {exc}") from exc
            data["fabrics"] = np.asarray(
                json.dumps(sources["fabrics"], allow_nan=False)
            )
    return data, sources


def sim_start_hash(data, ids):
    return fingerprint(
        ids, *(data[key] for key in ("P", "v", "rest", "component", "pin"))
    )


def sim_sources(data, ids, body_ids):
    return dict(
        start=sim_start_hash(data, ids),
        seams=fingerprint(data["stitches"], data["ratios"]),
        body_top=fingerprint(body_ids),
        targets=[fingerprint(t) for t in data["targets"]],
        body=[fingerprint(x) for x in data["body"]] if data["body"].shape[1] else [],
    )
