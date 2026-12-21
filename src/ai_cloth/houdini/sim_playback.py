"""Houdini replay reads completed frames only. No imports of the GPU stack."""

import hou
import numpy as np


def playback(n):
    node = n.parent()
    geo = n.geometry()
    module = node.hdaModule()
    settings = module.sim_settings(node)
    body = n.name() == "READ_COUPLED_BODY"
    if body and not settings.get("db"):
        return
    frame = hou.frame()
    if frame < settings["first"] - 1e-6 or frame > settings["last"] + 1e-6:
        return
    bank = node.parm("clip").evalAsGeometry()
    if not bank or not bank.findGlobalAttrib("manifest"):
        raise hou.NodeWarning("Unbaked cloth. Press Bake Simulation to run NeDO.")
    header = module.sim_header(node, bank, settings)
    offset = frame - settings["first"]
    if abs(offset - round(offset)) <= 1.0e-6:
        offset = round(offset)
    i = int(np.floor(offset))
    u = offset - i
    module.sim_validate_frame(node, header, i)
    x, v = module.sim_frame(bank, header, i, body)
    if u:
        module.sim_validate_frame(node, header, i + 1)
        end, velocity = module.sim_frame(bank, header, i + 1, body)
        x = module.interpolate_positions(x, end, u)
        v = module.interpolate_positions(v, velocity, u)
    if not geo.findPointAttrib("v"):
        geo.addAttrib(hou.attribType.Point, "v", (0.0, 0.0, 0.0))
    for key, a in (("P", x), ("v", v)):
        geo.setPointFloatAttribValuesFromString(key, np.ascontiguousarray(a, dtype="f"))
    for normal in (geo.findPointAttrib("N"), geo.findVertexAttrib("N")):
        if normal:
            normal.destroy()
    if not body and "fabrics" in header["report"]:
        import json

        if not geo.findGlobalAttrib("sim_fabrics"):
            geo.addAttrib(hou.attribType.Global, "sim_fabrics", "")
        geo.setGlobalAttribValue(
            "sim_fabrics", json.dumps(header["report"]["fabrics"], ensure_ascii=False)
        )
    for key, value in [
        ("sim_frame", float(frame)),
        ("sim_step", float(offset * settings["substeps"])),
        ("sim_time", float(offset / settings["fps"])),
        ("sim_interpolated", int(bool(u))),
        ("sim_device", header["report"]["device"]),
        ("sim_stretched_checks", int(header["report"].get("stretched_checks", 0))),
        ("sim_version", bank.attribValue("checksum")[:16]),
    ]:
        if not geo.findGlobalAttrib(key):
            geo.addAttrib(hou.attribType.Global, key, value)
        geo.setGlobalAttribValue(key, value)


def render_sample(n):
    node = n.parent()
    if not node.parm("livepreview"):
        return playback(n)
    geo = n.geometry()
    if n.name() == "READ_COUPLED_BODY" and not node.evalParm("db"):
        return
    if not geo.findGlobalAttrib("sim_ready"):
        geo.addAttrib(hou.attribType.Global, "sim_ready", 0)
    geo.setGlobalAttribValue("sim_ready", 0)
    if node.parm("layer_mode") and geo.findGlobalAttrib("cloth_layer_error"):
        raise hou.NodeWarning(
            "分层无效，预览输入。Layer preview. " + geo.attribValue("cloth_layer_error")
        )
    try:
        playback(n)
    except (hou.NodeError, hou.NodeWarning) as exc:
        message = str(exc)
        stale = any(
            key in message
            for key in (
                "changed",
                "Rebake",
                "Unbaked",
                "Missing rest",
                "input 4",
                "attach point group",
                "same order",
                "Input 3",
            )
        )
        if not node.evalParm("livepreview") or not stale:
            raise
        raise hou.NodeWarning(
            "当前预览输入，未使用旧缓存。检查换模输入后重新烘焙。Input preview only. "
            + message
        ) from exc
    if node.evalParm("first") - 1e-6 <= hou.frame() <= node.evalParm("last") + 1e-6:
        geo.setGlobalAttribValue("sim_ready", 1)


render_sample(hou.pwd())
