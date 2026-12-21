"""Report input primitive numbers, before the worker triangulates quads."""

import json
from itertools import islice

import hou
import numpy as np


def check_layer_start(node, dialog=True, *, require_clean=False):
    m = node.hdaModule()
    frame = node.evalParm("first")
    if not m.connected(node, 0):
        raise hou.NodeError("请将衣服接入第 1 口。Connect garments to input 1.")
    data, ids = m.initial(node, {"first": frame})
    cloth = node.node("INDEX_CLOTH").geometryAtFrame(frame)
    names = m.layer_display_names(json.loads(cloth.attribValue("cloth_layer_names")))
    points = m.layer_values(cloth)
    body = np.empty((0, 3), dtype="f")
    body_ids = np.empty((0, 4), dtype="i")
    if m.connected(node, 1):
        _, body_ids, body = m.moving_sample(node.node("INDEX_BODY"), frame, 2)
    request = dict(
        P=data["P"],
        faces=data["faces"],
        layers=points,
        body=body,
        body_faces=m.triangles(body_ids),
    )
    with hou.InterruptableOperation(
        "Check First Frame", open_interrupt_dialog=True
    ) as op:
        hits = m.sim_process(node, op, request, {}, layer_check=True)
    prims = np.repeat(np.arange(len(ids)), 1 + (ids[:, 3] >= 0))

    def describe(t):
        return f"{names[points[data['faces'][t, 0]]]}  prim {prims[t]}"

    def examples(items):
        seen = set()
        for item in items:
            if item not in seen:
                seen.add(item)
                yield item

    lines = [f"帧 Frame {frame}    衣层 Layers {len(names)}"]
    for key, title in [
        ("between", "层间相交 Between"),
        ("same", "层内自交 Within"),
        ("body", "人体相交 Body"),
        ("inside", "人体内点 Inside"),
    ]:
        hits_here = hits[key]
        if not len(body) and key in ("body", "inside"):
            continue
        if key == "inside" and len(hits["invalid_body"]):
            lines.append(
                "碰撞体未通过闭合检查，跳过内外判定。" + str(hits["invalid_body"][0])
            )
            continue
        lines.append(f"{title}   {len(hits_here)}")
        if key == "inside":
            lines.extend(f"  {names[points[j]]}  point {j}" for j in hits_here[:4])
        elif key == "body":
            lines.extend(islice(examples("  " + describe(i) for i, _ in hits_here), 4))
        else:
            pairs = (f"  {describe(i)}  ↔  {describe(j)}" for i, j in hits_here)
            lines.extend(islice(examples(pairs), 4))
    allow_self = node.parm("allow_initial_self") and node.evalParm("allow_initial_self")
    blocked = any(len(a) for k, a in hits.items() if k != "same" or not allow_self)
    if len(hits["same"]):
        if allow_self:
            lines.append(
                "原网格直算已启用，已有层内自交可能保留。Existing folds may remain."
            )
        elif not any(len(a) for k, a in hits.items() if k != "same"):
            lines.append(
                "需要保留原网格时可勾选「允许首帧层内自交」。"
                "Allow Initial Self-Intersections Within a Layer to bake as is."
            )
    if blocked:
        source = node.inputs()[0]
        bypassed = [
            n.name()
            for n in (source, *source.inputAncestors(follow_subnets=False))
            if isinstance(n, hou.SopNode) and n.isBypassed()
        ]
        if bypassed:
            lines.append(
                "请检查上游旁路节点 / Check bypassed nodes  " + ", ".join(bypassed[:6])
            )
        lines.append("请先调整初始位置或网格。Fix the initial fit before baking.")
    message = "\n".join(lines)
    if require_clean and blocked:
        raise hou.NodeError(message)
    if dialog and hou.isUIAvailable():
        hou.ui.displayMessage(message)
    else:
        m.sim_status(message)
    return hits
