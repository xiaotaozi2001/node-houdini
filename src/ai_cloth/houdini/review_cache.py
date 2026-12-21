"""Sample the selected SOP, publish validated evidence and verify one time on playback."""

import hashlib
import json

import hou
import numpy as np


REVIEW_KEYS = ("body", "inside", "within", "between")


def review_settings(node):
    return dict(
        first=node.evalParm("first"),
        last=node.evalParm("last"),
        steps=node.evalParm("steps"),
        extra=node.evalParm("extra"),
        fps=hou.fps(),
        stage=node.parm("stage").evalAsString(),
        source=node.parm("source").evalAsString(),
        reference=any(c.inputIndex() == 2 for c in node.inputConnections()),
        native=True,
        weight="",
    )


def review_times(settings):
    try:
        return sample_times(*(settings[k] for k in ("first", "last", "steps", "extra")))
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc


def review_meta(node, g, t, s):
    def detail(key, default=None):
        return g.attribValue(key) if g.findGlobalAttrib(key) else default

    if not detail("sim_ready", 1):
        raise hou.NodeError(f"Solver preview at {t:g}. Bake Solver.")
    if detail("contact_state") == "stale":
        raise hou.NodeError(f"Repair preview at {t:g}. Bake Repair.")
    source = s["source"]
    if abs(t - round(t)) <= TIME_TOL:
        source = "frame"
    elif detail("sim_interpolated"):
        source = "frame_interpolation"
    elif source == "auto":
        source = "sop_sample"
    meta = dict(
        source=source,
        solver=detail("sim_version"),
        repair=detail("contact_version"),
        repair_state=detail("contact_state"),
        max_mm=None,
    )
    if s["reference"]:
        ref = node.node("INDEX_REFERENCE").geometryAtFrame(float(t))
        if (
            not ref
            or ref.pointCount() != g.pointCount()
            or (ref.findGlobalAttrib("sim_ready") and not ref.attribValue("sim_ready"))
            or not np.array_equal(topology(ref, t, 3), topology(g, t, 1))
            or review_layout(ref)[3] != review_layout(g)[3]
        ):
            raise hou.NodeError(
                f"Input 3 at {t:g} needs matching point order, faces and labels"
            )
        x = buf(ref)
        if not np.isfinite(x).all():
            raise hou.NodeError(f"Invalid reference positions at {t:g}")
        meta["reference"] = fingerprint(x)
        meta["max_mm"] = float(
            np.linalg.norm(buf(g).astype(float) - x, axis=1).max() * 1000
        )
    return meta


def _review_digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def _store_json(bank, name, item):
    text = json.dumps(item, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    bank.addAttrib(hou.attribType.Global, name, "")
    bank.setGlobalAttribValue(name, text)
    return _review_digest(text)


def _checked_json(bank, name, digest):
    if not bank.findGlobalAttrib(name):
        raise hou.NodeError("Incomplete review cache")
    text = bank.attribValue(name)
    if _review_digest(text) != digest:
        raise hou.NodeError("Damaged review cache")
    return json.loads(text)


def _location(row, top, pieces, layers, owners):
    """Report original Houdini point IDs and face IDs, including both sides of pairs."""
    cloth, collider = top

    def points(face):
        return face[face >= 0].tolist()

    def valid(idx, count):
        if type(idx) != int or not 0 <= idx < count:
            raise hou.NodeError("Invalid review index")
        return idx

    faces = {}
    body_faces = {}
    for key in ("body", "within", "between"):
        for a, b in row[key]:
            valid(a, len(cloth))
            if key == "body":
                body_faces[b] = points(collider[valid(b, len(collider))])
            else:
                valid(b, len(cloth))
                if (layers[a] != layers[b]) != (key == "between"):
                    raise hou.NodeError("Mismatched contact layers")
            for j in (a,) if key == "body" else (a, b):
                if j not in faces:
                    faces[j] = dict(
                        garment=int(pieces[j]),
                        layer=int(layers[j]),
                        points=points(cloth[j]),
                    )
    row["faces"] = faces
    row["collider_faces"] = body_faces
    row["inside_garments"] = [int(owners[valid(j, len(owners))]) for j in row["inside"]]


_scanning = set()


def review_scan(node):
    key = node.sessionId()
    if key in _scanning:
        raise hou.NodeError("复查正在进行。Scan already running.")
    _scanning.add(key)
    try:
        return _review_scan(node)
    finally:
        _scanning.discard(key)


def _review_scan(node):
    s = review_settings(node)
    times = review_times(s)
    meta, layout = [], []

    def capture(g):
        t = times[len(meta)]
        current = review_layout(g)
        if not layout:
            layout.extend(current)
        if current[3] != layout[3]:
            raise hou.NodeError(f"Garment IDs or layers changed at {t:g}")
        meta.append(review_meta(node, g, t, s))

    with hou.InterruptableOperation(
        "Inspect output", "Sampling inputs", open_interrupt_dialog=True
    ) as op:
        data, top, _ = sample(node, times, s, op, capture)
        info, pieces, layers, signature = layout
        owners = review_owners(top[0], pieces, data["P"].shape[1])
        for ids, key in zip(top, ("prim", "collider_prim")):
            data[key] = np.repeat(np.arange(len(ids)), 1 + (ids[:, 3] >= 0))
        data["layers"] = layers
        result = sim_process(node, op, data, s)
        rows = json.loads(str(result["report"]))
        if len(rows) != len(times):
            raise hou.NodeError("Missing review samples")
        bank = hou.Geometry()
        index = []
        for i, row in enumerate(rows):
            if (
                row["time"] != times[i]
                or not np.isfinite(row["depth_mm"])
                or row["depth_mm"] < 0
            ):
                raise hou.NodeError("Invalid review sample")
            _location(row, top, pieces, layers, owners)
            row["meta"] = meta[i]
            row["positions"] = fingerprint(data["P"][i], data["body"][i])
            index.append(_store_json(bank, f"sample_{i}", row))
            op.updateProgress(0.93 + 0.06 * (i + 1) / len(times))
        digest = _store_json(
            bank,
            "manifest",
            dict(
                schema=1,
                settings=s,
                top=fingerprint(*top),
                signature=signature,
                layout=info,
                index=index,
            ),
        )
        bank.addAttrib(hou.attribType.Global, "checksum", "")
        bank.setGlobalAttribValue("checksum", digest)
        if s != review_settings(node):
            raise hou.NodeError("Review settings changed")
        node.parm("clip").set(bank)
    return rows


def review_header(node):
    bank = node.parm("clip").evalAsGeometry()
    if not bank or not bank.findGlobalAttrib("checksum"):
        return None, None
    h = _checked_json(bank, "manifest", bank.attribValue("checksum"))
    if h["schema"] != 1 or h["settings"] != review_settings(node):
        raise hou.NodeError("Review range, source, stage or FPS changed. Rescan.")
    return bank, h


def review_sample(node, bank, h, i, t, inputs=None):
    row = _checked_json(bank, f"sample_{i}", h["index"][i])
    if inputs is None:
        inputs = [
            node.node("INDEX_" + k).geometryAtFrame(float(t)) for k in ("CLOTH", "BODY")
        ]
    a, b = inputs
    if (
        not a
        or not b
        or abs(t - row["time"]) > TIME_TOL
        or fingerprint(topology(a, t, 1), topology(b, t, 2)) != h["top"]
        or review_layout(a)[3] != h["signature"]
        or fingerprint(buf(a), buf(b)) != row["positions"]
        or review_meta(node, a, t, h["settings"]) != row["meta"]
    ):
        raise hou.NodeError(f"Review inputs changed at {t:g}. Rescan.")
    return row
