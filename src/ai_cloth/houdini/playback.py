"""Python SOP. Outside the requested interval, leave the input untouched."""

import hou
import numpy as np


def playback(n):
    asset = n.parent()
    geo = n.geometry()
    m = asset.hdaModule()
    t = hou.frame()
    start, end = asset.evalParm("first"), asset.evalParm("last")
    if start > end:
        raise hou.NodeError("Invalid frame range")
    if t < start - m.TIME_TOL or t > end + m.TIME_TOL:
        return
    strict = asset.evalParm("delivery")
    bank = asset.parm("clip").evalAsGeometry()
    header = m.read_header(asset, bank, strict)
    times = header["samples"]
    i = m.sample_index(times, t)
    if i is None:
        raise hou.NodeError(
            f"Frame {t:g} not baked. Add its offset to Extra Offsets and bake again."
        )
    if strict:
        m.check_all(asset, header, None)
    inputs = n.inputs()
    raw = m.check_current(
        asset, header, i, geo, inputs[3].geometry(), [s.geometry() for s in inputs[2:4]]
    )
    fixed, speed, meta = m.checked_output(bank, header, i)
    mask, pre, post = meta.T
    shift = np.linalg.norm(fixed - raw, axis=1)
    for name, arr in [
        ("P", fixed),
        ("v", speed),
        ("repair_mask", mask),
        ("repair_mm", shift * 1000),
        ("gap_before_mm", pre * 1000),
        ("gap_after_mm", post * 1000),
    ]:
        if not geo.findPointAttrib(name):
            geo.addAttrib(
                hou.attribType.Point, name, (0.0, 0.0, 0.0) if arr.ndim == 2 else 0.0
            )
        geo.setPointFloatAttribValuesFromString(
            name, np.ascontiguousarray(arr, dtype="f")
        )
    for attr in (geo.findPointAttrib("N"), geo.findVertexAttrib("N")):
        if attr:
            attr.destroy()
    for key, val in [
        ("hits_before", header["pairs"][i][0]),
        ("hits_after", header["pairs"][i][1]),
        ("active_points", int((mask > 0).sum())),
        ("new_self_hits", header["new_self"][i]),
        ("unresolved_samples", len(header["unresolved"])),
        ("repair_sample", float(times[i])),
    ]:
        if not geo.findGlobalAttrib(key):
            geo.addAttrib(hou.attribType.Global, key, val)
        geo.setGlobalAttribValue(key, val)
    if header["unresolved"]:
        raise hou.NodeWarning(
            f"Unresolved samples: {header['unresolved'][:10]}. Check before export."
        )
    if header["offline"]:
        raise hou.NodeWarning("Offline preview: backend or weights cannot be verified.")


playback(hou.pwd())
