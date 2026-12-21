"""Turn official input sequences into editable SOPs, without reading solved rollouts."""

import hou
import numpy as np


def mesh(x, faces):
    g = hou.Geometry()
    g.createPoints(x.tolist())
    g.createPolygons(faces[:, [0, 2, 1]].tolist())
    return g


def cloth_geo(garment):
    x = garment["cloth_positions"]
    g = mesh(x, garment["triangles"])
    for name, source in (("rest", "rest"), ("v", "cloth_velocities")):
        g.addAttrib(hou.attribType.Point, name, (0.0, 0.0, 0.0))
        g.setPointFloatAttribValuesFromString(
            name, np.ascontiguousarray(garment[source], "f")
        )
    g.addAttrib(hou.attribType.Point, "component_id", 0)
    g.setPointIntAttribValuesFromString(
        "component_id", np.ascontiguousarray(garment["component_id"], "i")
    )
    if "cloth_vertex_ids" in garment:
        ids = garment["cloth_vertex_ids"].astype("int64")
        if len(np.unique(ids)) != len(ids) or (ids < 0).any() or (ids >= len(x)).any():
            raise ValueError("Invalid attachment points")
        g.createPointGroup("attach").add([g.point(int(i)) for i in ids])
        order = np.full(len(x), -1, "i")
        order[ids] = np.arange(len(ids))
        g.addAttrib(hou.attribType.Point, "attach_order", -1)
        g.setPointIntAttribValuesFromString("attach_order", order)
        for key, src in (
            ("attach_tri", "body_vertex_ids"),
            ("attach_bary", "barycentric"),
            ("attach_offset", "local_offset"),
        ):
            integer = key == "attach_tri"
            a = np.zeros(x.shape, dtype="i" if integer else "f")
            a[ids] = garment[src]
            if integer:
                g.addAttrib(hou.attribType.Point, key, (0, 0, 0))
                g.setPointIntAttribValuesFromString(key, a)
            else:
                g.addAttrib(hou.attribType.Point, key, (0.0, 0.0, 0.0))
                g.setPointFloatAttribValuesFromString(key, a)
    return g


def seam_geo(garment):
    g = hou.Geometry()
    rows = garment["stitch_indices"]
    ids = rows.ravel()
    g.createPoints(garment["cloth_positions"][ids].tolist())
    g.addAttrib(hou.attribType.Point, "cloth_id", 0)
    g.setPointIntAttribValuesFromString("cloth_id", np.ascontiguousarray(ids, "i"))
    for poly in g.createPolygons(np.arange(len(ids)).reshape(-1, 3).tolist()):
        poly.setIsClosed(False)
    g.addAttrib(hou.attribType.Prim, "stitch_ratio", 0.0)
    g.setPrimFloatAttribValuesFromString(
        "stitch_ratio", np.ascontiguousarray(garment["stitch_ratio"], "f")
    )
    return g


def load_source(node):
    from pathlib import Path

    path = Path(node.evalParm("source"))
    role = node.evalParm("part")
    try:
        info = path.stat()
        key = (str(path), info.st_mtime_ns, info.st_size)
        cached = node.cachedUserData("source_arrays")
        if cached is None or cached[0] != key:
            with np.load(path, allow_pickle=False) as source:
                arrays = {name: source[name] for name in source.files}
            node.setCachedUserData("source_arrays", (key, arrays))
        else:
            arrays = cached[1]
        if role == "cloth":
            geo = cloth_geo(arrays)
        elif role == "seams":
            geo = seam_geo(arrays)
        elif role == "alternate":
            geo = mesh(arrays["vertices"][0], arrays["body_triangles_without_hands"])
        else:
            xyz = arrays["vertices"]
            u = max(
                0.0, min(hou.frame() - 1.0, min(len(xyz), node.evalParm("samples")) - 1)
            )
            i = int(u)
            pos = xyz[i] if i == u else xyz[i] + (xyz[i + 1] - xyz[i]) * (u - i)
            geo = mesh(pos, arrays["body_triangles"])
        node.geometry().merge(geo)
    except (OSError, ValueError, KeyError, IndexError) as exc:
        raise hou.NodeError(
            "Cannot load NeDO source. Connect your own SOP directly to IN_CLOTH or IN_BODY. "
            + str(exc)
        ) from exc


load_source(hou.pwd())
