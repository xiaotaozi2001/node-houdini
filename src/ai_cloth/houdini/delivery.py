"""Lossless Houdini geometry sequence with source and readback verification."""

import hashlib
import json
from pathlib import Path

import hou
import numpy as np


def _signature(g, fasteners):
    """Check point order, polygon corners, path, UV and declared accessory groups."""
    if not g or not g.primCount() or not g.findPrimAttrib("path"):
        raise ValueError("Expected a nonempty output with primitive path")
    paths = g.primStringAttribValues("path")
    if len(paths) != g.primCount() or not all(p.strip() for p in paths):
        raise ValueError("Empty primitive path")
    uv = {}
    for owner, attr, read in (
        ("point", g.findPointAttrib("uv"), g.pointFloatAttribValuesAsString),
        ("vertex", g.findVertexAttrib("uv"), g.vertexFloatAttribValuesAsString),
    ):
        if attr is not None:
            if (
                attr.dataType() != hou.attribData.Float
                or attr.size() not in (2, 3)
                or attr.isArrayType()
            ):
                raise ValueError("Expected float2 or float3 UV")
            data = read("uv", float_type=hou.numericData.Float64)
            if not np.isfinite(np.frombuffer(data, "d")).all():
                raise ValueError("Nonfinite UV")
            uv[owner] = hashlib.sha256(data).hexdigest()
    if not uv:
        raise ValueError("Missing point or vertex UV")
    groups = {}
    for key in fasteners:
        group = g.findPrimGroup(key)
        if not group or not group.primCount():
            raise ValueError(f"Missing fastener group {key}")
        groups[key] = sorted(p.number() for p in group.prims())
    topology = hashlib.sha256()
    for p in g.iterPrims():
        if p.type() != hou.primType.Polygon or not p.isClosed():
            raise ValueError("Unpack accessory geometry and use closed polygons")
        vertices = p.vertices()
        topology.update(
            np.array([len(vertices), *(v.point().number() for v in vertices)], "<i8")
        )
    data = g.pointFloatAttribValuesAsString("P", float_type=hou.numericData.Float64)
    if not np.isfinite(np.frombuffer(data, "d")).all():
        raise ValueError("Nonfinite positions")
    return dict(
        points=g.pointCount(),
        faces=g.primCount(),
        uv=uv,
        fasteners=groups,
        topology=topology.hexdigest(),
        positions=hashlib.sha256(data).hexdigest(),
        paths=hashlib.sha256(json.dumps(paths).encode()).hexdigest(),
    )


def verify_sequence(node, folder, fasteners, *, write=False):
    """Review the final output again. Reject incomplete and changed sequences."""
    if (
        node.type().name()
        not in (
            "aic::cloth_inspect_bilingual::0.2",
            "aic_pkg::cloth_inspect_bilingual::0.2",
        )
        or node.isBypassed()
    ):
        raise ValueError("Select an active Inspect 0.2 SOP")
    report = node.hdaModule().review_report(node)
    if report["settings"]["stage"] != "final" or not report["passed"]:
        raise ValueError(
            "Final review has missing or affected samples, or incorrect stage"
        )
    folder = Path(folder)
    times = [row["time"] for row in report["rows"]]
    manifest = dict(
        schema=1,
        times=times,
        fps=hou.fps(),
        fasteners=list(fasteners),
        review=report["cache"],
    )
    path = folder / "delivery.json"
    if write:
        folder.mkdir(parents=True, exist_ok=False)
    elif json.loads(path.read_text(encoding="utf8")) != manifest:
        raise ValueError("Review, FPS, fasteners or sample range changed")
    files = [folder / f"sample_{i:06}.bgeo.sc" for i in range(len(times))]
    if not write and set(folder.glob("*.bgeo.sc")) != set(files):
        raise ValueError("Incomplete or unexpected sample files")
    for t, file in zip(times, files):
        g = node.geometryAtFrame(t)
        if (
            not g
            or not g.attribValue("review_checked")
            or g.attribValue("review_state") != "clear"
        ):
            raise ValueError(f"Unverified final output at {t:g}")
        try:
            source = _signature(g, fasteners)
            if write:
                g.saveToFile(file.as_posix())
            back = hou.Geometry()
            back.loadFromFile(file.as_posix())
            saved_time = json.loads(back.attribValue("review_evidence"))["sample"][
                "time"
            ]
            if saved_time != t or _signature(back, fasteners) != source:
                raise ValueError("Changed geometry or timestamp on readback")
        except (ValueError, hou.Error) as exc:
            raise ValueError(f"Frame {t:g}: {exc}") from exc
    if write:
        with path.open("x", encoding="utf8") as stream:
            json.dump(manifest, stream, ensure_ascii=False, indent=2)
    return manifest
