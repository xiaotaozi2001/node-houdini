"""First-frame diagnostics for the replaceable Solver inputs."""

import json

import hou
import numpy as np


def check_model(node, dialog=True):
    m = node.hdaModule()
    s = m.sim_settings(node)
    if not m.connected(node, 0):
        raise hou.NodeError("输入 1 请接衣服。Connect cloth to input 1.")
    data, sources = m.sim_sample(node, dict(s, last=s["first"] + 1), None)
    x, y = data["P"], data["body"][0]
    if not len(x):
        raise hou.NodeError("输入 1 没有布料点。Empty cloth.")
    notes = [
        f"布料 Cloth {len(x)}    碰撞体 Body {len(y)}    pin {int(data['pin'].sum())}    attach {len(data['attach_ids'])}"
    ]
    if "fabrics" in sources:
        notes.append("逐件面密度与弯曲刚度 / Density (kg/m²) · Bending")
        for row in sources["fabrics"]:
            values = row["fabric"]
            notes.append(
                f"  {row['garment_id']} / {row['material_id']}    "
                f"{values['density']:g}    {values['edge_ke']:g}"
            )
    if node.parm("layer_mode"):
        geo = node.node("INDEX_CLOTH").geometryAtFrame(s["first"])
        labels = m.layer_display_names(json.loads(geo.attribValue("cloth_layer_names")))
        counts = np.bincount(m.layer_values(geo))
        notes.append(f"{len(labels)} 层 Layers  ·  内 → 外 / Inner to outer")
        notes.extend(
            f"  {i}   {label}    {counts[i]} pts" for i, label in enumerate(labels[:16])
        )
        if len(labels) > 16:
            notes.append("…  请核对衣片分组。Check layer grouping.")
        mode = node.parm("layer_mode").evalAsString()
        key = node.evalParm("layer_attribute")
        if mode == "connectivity" or (
            mode == "auto" and not m.auto_layer_key(geo, key)
        ):
            notes.append(
                "请核对顺序，连通块按点序编号。Check order before protecting inner layers."
            )
        elif mode == "auto":
            notes.append(f"分层属性 Layer attribute    {m.auto_layer_key(geo, key)}")
    if len(y):
        faces = data["body_faces"]
        edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
        _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
        if not len(counts) or np.any(counts != 2):
            problem = "输入 2 有开口或非流形边。请接闭合人体网格，不能接 Scatter 点云。Use a closed mesh."
            raise hou.NodeError("\n".join(notes + [problem]))
        gap = np.maximum(np.maximum(y.min(0) - x.max(0), x.min(0) - y.max(0)), 0.0)
        if gap.any():
            notes.append(
                f"首帧包围盒分离 {np.linalg.norm(gap):.3f} m。请检查衣服和人体是否配套、变换和单位是否一致。Check alignment."
            )
    elif s["db"] or s["attach_ke"]:
        raise hou.NodeError(
            "输入 2 缺少人体。Connect the body or disable coupling and attachment."
        )
    if s["panels"] and not len(data["stitches"]):
        raise hou.NodeError(
            "请接缝合线到输入 3 或关闭衣片对齐。Supply stitches or disable panel alignment."
        )
    notes.append(
        "仅初查起始两帧，烘焙时检查初始穿插及完整动画。First two samples only."
    )
    msg = "\n".join(notes)
    if dialog and hou.isUIAvailable():
        hou.ui.displayMessage(msg)
    else:
        m.sim_status(msg)
    return msg
