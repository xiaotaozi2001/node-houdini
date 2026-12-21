"""Exercise the two-output preparation workflow with native Vellum in hython."""

from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
build = Path(__file__).resolve().parents[1] / "build"
for asset in ("Prepare", "Collider", "Deform"):
    hou.hda.installFile((build / f"node-houdini_{asset}_0_1.hda").as_posix())

obj = hou.node("/obj").createNode("geo")
hou.setFps(30)
hou.setFrame(1)


def stage(kind, *connections):
    node = obj.createNode(kind)
    for port, (source, output) in enumerate(connections):
        node.setInput(port, source, output)
    return node


def xyz(node):
    g = node.geometry()
    assert g and not node.errors(), (node.name(), node.errors())
    return np.frombuffer(g.pointFloatAttribValuesAsString("P"), "f").reshape(-1, 3)


grid = stage("grid")
grid.setParms({"rows": 8, "cols": 8, "sizex": 0.12, "sizey": 0.12, "ty": 0.05})
prep = stage("aic::cloth_prepare::0.1", (grid, 0))
box = stage("box")
box.setParms({"ty": -0.5})
body = stage("aic::cloth_collider::0.1", (box, 0))
body.setParms({"group1": "0", "shift1x": 0.002, "release": 3})
cloth = stage("vellumconstraints", (prep, 0))
cloth.parm("constrainttype").set("cloth")
cloth.setInput(2, body, 0)
sim = stage("vellumsolver", *((cloth, i) for i in range(3)))
result = stage("aic::cloth_deform::0.1", (prep, 1), (sim, 0))
rest = stage("timeshift", (sim, 0))
rest.parm("frame").deleteAllKeyframes()
rest.parm("frame").set(1)
reference = stage("pointdeform", (grid, 0), (rest, 0), (sim, 0))
reference.parm("radius").set(0.01)
assert len(xyz(prep)) != len(xyz(grid))
for frame in range(1, 6):
    hou.setFrame(frame)
    np.testing.assert_allclose(xyz(result), xyz(reference), atol=2e-7, rtol=0)
assert xyz(result)[:, 1].mean() < xyz(grid)[:, 1].mean() - 0.01
print(
    "Vellum passed: Prepare to solver, staged collider and original garment transfer."
)
