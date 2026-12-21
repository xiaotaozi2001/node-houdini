"""Immutable scan, indexed by input positions, topology and sampled time."""

import hashlib
import json
import hou
import numpy as np


def inspect_settings(node):
    return dict(
        first=node.evalParm("first"),
        last=node.evalParm("last"),
        steps=node.evalParm("steps"),
        extra=node.evalParm("extra"),
        fps=hou.fps(),
        native=True,
        weight="",
    )


def inspect_scan(node):
    s = inspect_settings(node)
    try:
        times = sample_times(s["first"], s["last"], s["steps"], s["extra"])
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc
    with hou.InterruptableOperation(
        "Inspect Cloth", "Sampling inputs", open_interrupt_dialog=True
    ) as op:
        data, top, _ = sample(node, times, s, op)
        result = sim_process(node, op, data, s)
        rows = json.loads(str(result["report"]))
        values = result["values"]
        if (
            values.shape != data["P"].shape
            or not np.isfinite(values).all()
            or len(rows) != len(times)
        ):
            raise hou.NodeError("Incomplete inspection results")
        bank = hou.Geometry()
        bank.createPoints(data["P"][0].tolist())
        mapping = np.repeat(np.arange(len(top[0])), 1 + (top[0][:, 3] >= 0))
        for i, row in enumerate(rows):
            if row["time"] != times[i]:
                raise hou.NodeError("Unexpected sample time")
            for key in ("body_faces", "self_faces"):
                row[key] = np.unique(mapping[row[key]]).tolist()
            name = f"contact{i}"
            bank.addAttrib(hou.attribType.Point, name, (0.0, 0.0, 0.0))
            bank.setPointFloatAttribValuesFromString(
                name, np.ascontiguousarray(values[i], "f")
            )
            row["digest"] = fingerprint(data["P"][i], data["body"][i], values[i])
            op.updateProgress(0.93 + 0.06 * (i + 1) / len(times))
        header = json.dumps(
            dict(settings=s, rows=rows, top=fingerprint(*top)), allow_nan=False
        )
        for key, v in [
            ("manifest", header),
            ("checksum", hashlib.sha256(header.encode()).hexdigest()),
        ]:
            bank.addAttrib(hou.attribType.Global, key, "")
            bank.setGlobalAttribValue(key, v)
        if s != inspect_settings(node):
            raise hou.NodeError("Scan settings changed")
        node.parm("clip").set(bank)
    inspect_summary(node, False)


def inspect_read(node, bank):
    if not bank or not bank.findGlobalAttrib("manifest"):
        raise hou.NodeWarning("Press Scan Range to inspect this cloth.")
    text = bank.attribValue("manifest")
    if hashlib.sha256(text.encode()).hexdigest() != bank.attribValue("checksum"):
        raise hou.NodeError("Damaged contact scan")
    h = json.loads(text)
    if h["settings"] != inspect_settings(node):
        raise hou.NodeError("Scan range or FPS changed. Rescan.")
    return h


def issues(node):
    h = inspect_read(node, node.parm("clip").evalAsGeometry())
    return [r for r in h["rows"] if r["inside"] or r["pairs"] or r["self_pairs"]]


def inspect_jump(node, direction):
    times = [r["time"] for r in issues(node)]
    if not times:
        return inspect_summary(node, False)
    if direction < 0:
        times.reverse()
    hou.setFrame(
        next((t for t in times if (t - hou.frame()) * direction > TIME_TOL), times[0])
    )


def inspect_summary(node, dialog=True):
    rows = issues(node)
    msg = f"{len(rows)} issue samples | deepest vertex {max((r['depth_mm'] for r in rows), default=0):.3f} mm"
    print(msg)
    if hou.isUIAvailable():
        hou.ui.setStatusMessage(msg)
        if dialog:
            lines = ["Frame    Body pairs    Inside points    Self pairs    Depth (mm)"]
            lines += [
                f"{r['time']:g}    {r['pairs']}    {r['inside']}    {r['self_pairs']}    {r['depth_mm']:.3f}"
                for r in rows
            ]
            hou.ui.displayMessage(msg, details="\n".join(lines), details_expanded=True)
