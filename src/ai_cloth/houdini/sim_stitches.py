"""Read static line constraints from the third port at the first frame."""

import hou
import numpy as np


def seam_data(node, start):
    ids, ratios = [], []
    if connected(node, 2):
        g = node.inputGeometryAtFrame(start, 2)
        if g and not g.primCount() and g.findGlobalAttrib("aic_empty_stitches"):
            return np.empty((0, 3), "int64"), np.empty(0, "f")
        if not g:
            raise hou.NodeError(f"Input 3 missing stitches at frame {start}")
        attr = g.findPointAttrib("cloth_id")
        ratio = g.findPrimAttrib("stitch_ratio")
        if (
            not g.primCount()
            or not attr
            or attr.dataType() != hou.attribData.Int
            or attr.size() != 1
            or attr.isArrayType()
        ):
            raise hou.NodeError(
                "Input 3 needs open lines with integer point attribute cloth_id"
            )
        for p in g.prims():
            if (
                p.type() != hou.primType.Polygon
                or p.isClosed()
                or len(p.vertices()) not in (2, 3)
            ):
                raise hou.NodeError(
                    f"Stitch {p.number()} must be an open two- or three-point line"
                )
            row = [pt.intAttribValue(attr) for pt in p.points()]
            if len(set(row)) != len(row):
                raise hou.NodeError(f"Repeated cloth_id on stitch {p.number()}")
            if len(row) == 2:
                ids.append([*row, row[1]])
                ratios.append(0.0)
            else:
                if (
                    not ratio
                    or ratio.dataType() != hou.attribData.Float
                    or ratio.size() != 1
                    or ratio.isArrayType()
                ):
                    raise hou.NodeError(
                        "Three-point stitches require float primitive attribute stitch_ratio"
                    )
                ids.append(row)
                ratios.append(p.floatAttribValue(ratio))
    return np.asarray(ids, "int64").reshape(-1, 3), np.asarray(ratios, "f")
