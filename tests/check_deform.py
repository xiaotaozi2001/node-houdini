"""Hython regression checks for two-input capture and explicit Point Deform lattices."""

import argparse
from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("path", nargs="?", type=Path)
parser.add_argument("--animation-mask", action="store_true")
args = parser.parse_args()
version = "0.2" if args.animation_mask else "0.1"
path = args.path or root / f"build/node-houdini_Deform_{version.replace('.', '_')}.hda"
hou.hda.installFile(path.resolve().as_posix())
obj = hou.node("/obj").createNode("geo")
source = obj.createNode("grid")
source.setParms({"rows": 8, "cols": 9, "sizex": 0.02, "sizey": 0.02})
source.parm("ty").setExpression("0.1 * ($FF - 10)")
rest = obj.createNode("grid")
rest.setParms({"rows": 4, "cols": 4, "sizex": 0.03, "sizey": 0.03})
live = obj.createNode("xform")
live.setInput(0, rest)
live.parm("ty").setExpression("0.001 * ($FF - 10)")
deform = obj.createNode(f"aic::cloth_deform::{version}", exact_type_name=True)
deform.setInput(0, source)
deform.setInput(1, live)
deform.parm("restframe").set(10)
deform.parm("radius").set(0.08)
deform.parm("measure").pressButton()
assert abs(deform.evalParm("radius") - 0.01) < 1e-7


def positions(node, frame):
    g = node.geometryAtFrame(frame)
    assert g and not node.errors(), (
        node.errors(),
        deform.node("CHECK_LATTICE").errors(),
    )
    return np.frombuffer(g.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)


original = positions(source, 10)
for n in (2, 3):
    if n == 3:
        deform.setInput(1, rest)
        deform.setInput(2, live)
    for frame in (10.0, 10.5, 17.0, 25.0):
        expected = original + [0, 0.001 * (frame - 10.0), 0]
        np.testing.assert_allclose(
            positions(deform, frame), expected, atol=2e-7, rtol=0
        )
    assert not deform.geometry().findPrimAttrib("__aic_a")


def rejected():
    try:
        deform.cook(force=True)
    except hou.OperationFailed:
        pass
    assert deform.errors() or deform.node("CHECK_LATTICE").errors()


deform.setInput(2, source)
rejected()
deform.setInput(2, live)
deform.setParms({"minpt": 5, "maxpt": 4})
rejected()
deform.setParms({"minpt": 1, "maxpt": 100, "radius": 0})
rejected()
if args.animation_mask:
    deform.parm("radius").set(0.01)
    mask = obj.createNode("attribwrangle")
    mask.setInput(0, source)
    # Weight changes after capture must not move the protected boundary.
    mask.parm("snippet").set(
        "f@follow = @Frame > 10 ? 0. : float(@ptnum%3)*.5; i@local_id=@ptnum;"
    )
    deform.setInput(0, mask)
    for port in (2, 3):
        deform.setInput(1, rest if port == 3 else live)
        deform.setInput(2, live if port == 3 else None)
        for frame in (10.0, 10.5, 17.0, 25.0):
            deform.parm("animmask").set("")
            full = positions(deform, frame)
            keyed = positions(mask, frame)
            deform.parm("animmask").set("follow")
            actual = positions(deform, frame)
            np.testing.assert_array_equal(actual[::3], full[::3])
            np.testing.assert_array_equal(actual[2::3], keyed[2::3])
            np.testing.assert_allclose(
                actual[1::3], (full[1::3] + keyed[1::3]) / 2, atol=2e-7, rtol=0
            )
            g = deform.geometryAtFrame(frame)
            assert not g.findPrimAttrib("__aic_a")
            assert g.pointIntAttribValues("local_id") == tuple(range(len(actual)))
    hou.setFrame(11)
    for bad in ("missing", "local_id"):
        deform.parm("animmask").set(bad)
        rejected()
    deform.parm("animmask").set("follow")
    for bad in ("-0.01", "1.01"):
        mask.parm("snippet").set(f"f@follow={bad};")
        rejected()
    mask.parm("snippet").set("f@follow=1;")
    source.parm("rows").setExpression("if($FF>10,9,8)")
    rejected()
    print(
        "Animation mask passed: rest weights, exact endpoints, blending and input validation."
    )
print(
    "Deform passed: measured edge size, rest hold, animated lattice, explicit third port and invalid inputs."
)
