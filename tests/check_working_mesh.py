"""Headless test of the optional, native per-garment surface upstream of Solver."""

import sys
from pathlib import Path

import hou

assert not hou.isUIAvailable()
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.houdini.working_mesh import create_working_mesh

obj = hou.node("/obj").createNode("geo")
grid = obj.createNode("grid")
grid.setParms({"rows": 9, "cols": 10, "sizex": 0.22, "sizey": 0.24})
existing = obj.createNode("null")
existing.setInput(0, grid)
mesh = create_working_mesh(grid)
assert existing.inputs()[0] == grid
assert mesh.parm("surface_mode").evalAsString() == "auto"
assert not mesh.node("USE_IF_NEEDED").evalParm("input")
assert mesh.geometry().pointCount() == 90
grid.parm("rows").set(11)
assert mesh.geometry().pointCount() == 110
mesh.setParms({"surface_mode": 2, "min_area": 1.0, "fragment_area": 1.0})
assert mesh.geometry().primCount() and not mesh.errors()
assert mesh.geometry().pointCount() != grid.geometry().pointCount()
assert not mesh.geometry().findPrimAttrib("__work_area")
assert not mesh.geometry().findPrimAttrib("__work_piece")
mesh.parm("surface_mode").set(1)
assert mesh.geometry().pointCount() == grid.geometry().pointCount()
duplicate = obj.createNode("merge")
duplicate.setInput(0, grid)
duplicate.setInput(1, grid)
mesh.setInput(0, duplicate)
assert mesh.geometry().primCount() == duplicate.geometry().primCount()
mesh.parm("surface_mode").set(0)
assert mesh.node("USE_IF_NEEDED").evalParm("input") == 1
assert mesh.geometry().primCount() and not mesh.errors()
if not mesh.node("USE_IF_NEEDED").geometry().primCount():
    assert mesh.geometry().primCount() == duplicate.geometry().primCount()
mesh.setInput(0, grid)
assert not mesh.node("USE_IF_NEEDED").evalParm("input")
assert mesh.geometry().pointCount() == 110
assert all(n.type().name() != "stash" for n in mesh.allSubChildren())
print("Native surface, clean passthrough, input changes and manual override passed.")
