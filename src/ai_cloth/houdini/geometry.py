"""SOP sampling. Two private primitive wrangles expose point indices in bulk."""

import hou
import numpy as np


def buf(g, name="P"):
    return np.frombuffer(g.pointFloatAttribValuesAsString(name), dtype="f").reshape(
        -1, 3
    )


def topology(g, frame, port):
    if (
        not g
        or not g.primCount()
        or g.countPrimType(hou.primType.Polygon) != g.primCount()
    ):
        raise hou.NodeError(
            f"Input {port} at {frame}: use unpacked triangles or convex quads"
        )
    ids = np.column_stack(
        [
            np.frombuffer(g.primIntAttribValuesAsString("__aic_" + k), dtype="i")
            for k in "abcd"
        ]
    )
    bad = np.flatnonzero(ids[:, 3] < -1)
    if len(bad):
        raise hou.NodeError(
            f"Input {port}, face {bad[0]}, frame {frame}: expected triangle or quad"
        )
    return ids


def triangles(ids):
    quad = ids[:, 3] >= 0
    index = np.arange(len(ids)) + np.cumsum(quad) - quad
    tri = np.empty((len(ids) + int(quad.sum()), 3), dtype="i")
    tri[index] = ids[:, [0, 2, 1]]
    tri[index[quad] + 1] = ids[quad][:, [0, 3, 2]]
    return tri


def reference_data(g, name):
    x = buf(g)

    def read(key, size):
        attr = g.findPointAttrib(key)
        if (
            attr is None
            or attr.size() != size
            or attr.dataType() != hou.attribData.Float
            or attr.isArrayType()
        ):
            raise hou.NodeError(
                f"Input 1 needs a {size}-component float point attribute: {key}"
            )
        a = np.frombuffer(g.pointFloatAttribValuesAsString(key), "f").copy()
        if not np.isfinite(a).all():
            raise hou.NodeError(f"Non-finite {key} on input 1")
        return a

    rest = read("rest", 3).reshape(-1, 3) if g.findPointAttrib("rest") else x.copy()
    allow = read(name, 1) if name else np.ones(len(x), "f")
    return rest, allow


def sample(node, times, settings, progress, cloth_callback=None):
    topology_nodes = [node.node("INDEX_CLOTH"), node.node("INDEX_BODY")]
    clips = [[], []]
    top = []
    for i, t in enumerate(times):
        for j, source in enumerate(topology_nodes):
            g = source.geometryAtFrame(float(t))
            ids = topology(g, t, j + 1)
            x = buf(g).copy()
            if j == 0 and cloth_callback is not None:
                cloth_callback(g)
            if not i and not j:
                rest, allow = reference_data(g, settings["weight"])
            if not i:
                top.append(ids)
            elif x.shape != clips[j][0].shape or not np.array_equal(ids, top[j]):
                raise hou.NodeError(f"Input {j + 1}: topology changes at frame {t}")
            if not np.isfinite(x).all():
                raise hou.NodeError(f"Input {j + 1}: invalid position at frame {t}")
            clips[j].append(x)
        if progress is not None:
            progress.updateProgress(0.35 * (i + 1) / len(times))
    positions, body = map(np.stack, clips)
    native = positions.copy()
    if not settings["native"]:
        for i, t in enumerate(times):
            if t != np.floor(t):
                a, b = np.searchsorted(times, [np.floor(t), np.ceil(t)])
                positions[i] = interpolate_positions(
                    native[a], native[b], t - np.floor(t)
                )
    return (
        dict(
            P=positions,
            body=body,
            rest=rest,
            allow=allow,
            times=times,
            faces=triangles(top[0]),
            body_faces=triangles(top[1]),
        ),
        top,
        native,
    )
