"""Standalone Houdini regression checks using only synthetic polygons."""

import sys
from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
path = (
    Path(sys.argv[1]) if len(sys.argv) > 1 else root / "build/node-houdini_Collider_0_1.hda"
)
hou.hda.installFile(path.resolve().as_posix())
obj = hou.node("/obj").createNode("geo")
box = obj.createNode("box")
box.parm("tx").setExpression("$FF*0.01")
group = obj.createNode("attribwrangle")
group.setInput(0, box)
group.parm("snippet").set("i@group_anchor = @ptnum == 0;")
node = obj.createNode("aic::cloth_collider::0.1")
node.setInput(0, group)
original = obj.createNode("null")
original.setInput(0, node, 1)


def points(src, t):
    g = src.geometryAtFrame(float(t))
    assert g and not src.errors(), (src.errors(), node.node("CHECK_COLLIDER").errors())
    return np.frombuffer(g.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)


def rejected():
    try:
        node.cook(force=True)
    except hou.OperationFailed:
        pass
    assert node.errors() or node.node("CHECK_COLLIDER").errors(), (
        "Invalid proxy accepted"
    )


np.testing.assert_array_equal(points(node, 1), points(group, 1))
node.setParms(
    {
        "start": 3,
        "release": 10,
        "group1": "anchor",
        "group2": "1",
        "radius1": 0.01,
        "radius2": 0.01,
        "shift1y": -0.02,
        "shift2x": 0.03,
    }
)
for t, w in [(1, 1), (3, 1), (4.75, 0.84375), (6.5, 0.5), (10, 0), (12, 0)]:
    target = points(group, t)
    offsets = np.zeros_like(target)
    offsets[0, 1] = -0.02 * w
    offsets[1, 0] = 0.03 * w
    np.testing.assert_allclose(points(node, t), target + offsets, atol=2e-7, rtol=0)
    np.testing.assert_array_equal(points(original, t), target)
assert not node.geometry().findPrimAttrib("__aic_a")
node.parm("release").set(3)
rejected()
node.parm("release").set(10)
node.parm("group1").set("missing_group")
rejected()
node.setParms({"group1": "", "group2": ""})
np.testing.assert_array_equal(points(node, 2), points(group, 2))
cut = obj.createNode("blast")
cut.setInput(0, box)
cut.setParms({"grouptype": "prims", "group": "0"})
node.setInput(0, cut)
rejected()
node.parm("strict").set(0)
np.testing.assert_array_equal(points(node, 3), points(cut, 3))
node.setParms({"strict": 1, "fill": 1})
for t in [1, 6.5, 14]:
    fixed = points(node, t)
    assert len(fixed) == 9 and node.geometryAtFrame(t).primCount() == 9, (
        fixed.shape,
        node.geometryAtFrame(t).primCount(),
    )
    np.testing.assert_array_equal(points(original, t), points(cut, t))
print(
    "Collider passed: two groups, animated source, subframes, invalid inputs, closure and original output."
)
