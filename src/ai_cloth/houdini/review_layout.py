"""Identity and physical layers are independent, including on Point Deform outputs."""

import json

import hou
import numpy as np


def _labels(values):
    unique = {}
    ids = np.fromiter(
        (unique.setdefault(v, len(unique)) for v in values), "i", count=len(values)
    )
    if "" in unique:
        raise hou.NodeError("Missing garment or layer label on a face")
    return list(unique), ids


def review_layout(g):
    """Return compact per-primitive indices, preserving the original labels."""
    count = g.primCount()
    names = None
    for key in ("garment_id", "layer", "path"):
        attr = g.findPrimAttrib(key)
        if attr and attr.dataType() == hou.attribData.String:
            if attr.size() != 1 or attr.isArrayType():
                raise hou.NodeError("Expected one string per face for " + key)
            names, pieces = _labels(g.primStringAttribValues(key))
            break
    if names is None:
        key, names, pieces = "", ["cloth"], np.zeros(count, "i")

    layer = g.findPrimAttrib("cloth_layer")
    point_layer = g.findPointAttrib("cloth_layer")
    if not layer and not point_layer:
        layer = g.findPrimAttrib("layer")
    if layer:
        if layer.size() != 1 or layer.isArrayType():
            raise hou.NodeError("Expected one layer per face")
        if layer.dataType() == hou.attribData.Int:
            layers = np.frombuffer(g.primIntAttribValuesAsString(layer.name()), "i")
            if (layers < 0).any():
                raise hou.NodeError("Layer numbers must be non-negative")
            layer_names = None
        elif layer.dataType() == hou.attribData.String:
            layer_names, layers = _labels(g.primStringAttribValues(layer.name()))
        else:
            raise hou.NodeError("Expected integer or string layer names")
    elif not point_layer:
        layer_names, layers = ["unlabelled"], np.zeros(count, "i")
    if point_layer:
        if (
            point_layer.dataType() != hou.attribData.Int
            or point_layer.size() != 1
            or point_layer.isArrayType()
        ):
            raise hou.NodeError("Expected one integer cloth_layer per point")
        vertex = layer_values(g)
        top = topology(g, hou.frame(), 1)
        if layer and (
            layer_names is not None or not np.array_equal(layers, vertex[top[:, 0]])
        ):
            raise hou.NodeError("Conflicting point and primitive cloth_layer")
        layers = vertex[top[:, 0]]
        if (layers < 0).any() or np.any((top >= 0) & (vertex[top] != layers[:, None])):
            raise hou.NodeError("Mixed layer IDs on a face")
        layer_names = None
    info = dict(garment_attribute=key, garments=names, layer_names=layer_names)
    arrays = [pieces, layers, np.frombuffer(json.dumps(info).encode(), "u1")]
    if g.findPointAttrib("local_id"):
        arrays.append(np.frombuffer(g.pointIntAttribValuesAsString("local_id"), "i"))
    return info, pieces, layers, fingerprint(*arrays)


def review_owners(top, pieces, size):
    """Shared seams between distinct garments have no unique editing permission."""
    valid = top >= 0
    points = top[valid]
    labels = np.broadcast_to(pieces[:, None], top.shape)[valid]
    owners = np.full(size, -1, dtype="i")
    owners[points] = labels
    owners[points[owners[points] != labels]] = -1
    return owners
