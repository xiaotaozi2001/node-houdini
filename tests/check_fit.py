"""Synthetic checks for a native VOP workflow in a clean Houdini process."""

import sys
from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
path = (
    Path(sys.argv[1]).resolve()
    if len(sys.argv) > 1
    else root / "build/node-houdini_Fit_VOP.hda"
)
hou.hda.installFile(path.as_posix())
obj = hou.node("/obj").createNode("geo")
source = obj.createNode("circle")
source.setParms({"type": 1, "divs": 7, "radx": 0.15, "rady": 0.15, "tz": -0.003})
# A plane facing +Z lets us measure the push precisely on both sides.
surface = obj.createNode("grid")
surface.parm("orient").set(0)
if surface.geometry().prim(0).normal()[2] < 0:
    flip = obj.createNode("reverse")
    flip.setInput(0, surface)
    surface = flip
assert surface.geometry().prim(0).normal()[2] > 0.99
index = obj.createNode("attribwrangle")
index.setInput(0, source)
index.parm("class").set("primitive")
index.parm("snippet").set('i@__aic_a=98765; s@layer="coat";')
n = obj.createNode("aic::cloth_fit_vop::0.1", exact_type_name=True)
n.setInput(0, index)
n.setInput(1, surface)
assert not [
    c
    for c in n.allSubChildren()
    if c.type().name() in {"python", "attribwrangle", "snippet", "stash"}
]
assert n.node("FIT_BY_SURFACE/CLOSEST_TRIANGLE")
assert n.node("FIT_BY_SURFACE/SIGNED_GAP")


def points(g):
    return np.array(g.pointFloatAttribValues("P")).reshape(-1, 3)


def fitted():
    g = n.geometry()
    assert g and not n.errors(), (n.errors(), n.node("FIT_BY_SURFACE").errors())
    assert g.pointCount() == source.geometry().pointCount()
    assert g.primCount() == source.geometry().pointCount() - 2
    assert all(p.numVertices() == 3 for p in g.prims())
    assert not g.findPrimAttrib("__aic_a")
    assert set(g.primStringAttribValues("layer")) == {"coat"}
    return points(g)


raw = points(source.geometry())
assert source.geometry().prim(0).numVertices() == 7
np.testing.assert_allclose(fitted()[:, :2], raw[:, :2], atol=1e-6)
np.testing.assert_allclose(fitted()[:, 2], 0.004, atol=1e-6)
n.parm("limit_mm").set(2.0)
np.testing.assert_allclose(fitted()[:, 2], -0.001, atol=1e-6)
n.setParms({"limit_mm": 25.0, "lift_mm": 10.0})
np.testing.assert_allclose(fitted()[:, 2], 0.007, atol=1e-6)
n.parm("reverse").set(1)
np.testing.assert_allclose(fitted()[:, 2], -0.013, atol=1e-6)
n.setParms({"reverse": 0, "group": "0"})
np.testing.assert_allclose(fitted()[1:], raw[1:], atol=1e-6)
np.testing.assert_allclose(fitted()[0, 2], 0.007, atol=1e-6)
n.setParms({"group": "", "lift_mm": 0.0})
source.parm("tz").set(0.01)
source.parm("divs").set(13)
np.testing.assert_allclose(fitted()[:, 2], 0.01, atol=1e-6)
n.parm("overlap").set(1)
np.testing.assert_allclose(fitted()[:, 2], 0.01, atol=1e-6)
print(
    "Native Fit VOP passed topology change, group, clearance, lift, limit and normal reversal checks"
)
