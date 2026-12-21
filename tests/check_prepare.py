"""Headless Houdini checks using synthetic garments only."""

import sys
from pathlib import Path
from unittest.mock import patch

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
path = (
    Path(sys.argv[1]) if len(sys.argv) > 1 else root / "build/node-houdini_Prepare_0_1.hda"
)
hou.hda.installFile(path.resolve().as_posix())
parent = hou.node("/obj").createNode("geo")
node = parent.createNode("aic::cloth_prepare::0.1")
assert node.inputLabels() == ("Original Garment", "Working Mesh (Optional)")
assert node.outputLabels() == ("Simulation Surface", "Original Garment")
assert node.evalParm("remesh") and node.evalParm("freeze")
assert np.isclose(node.evalParm("targetsize"), 0.01)

grid = parent.createNode("grid")
grid.setParms({"rows": 5, "cols": 5, "sizex": 0.12, "sizey": 0.12})
source = parent.createNode("attribwrangle")
source.setInput(0, grid)
source.parm("snippet").set(
    "v@uv = @P; i@group_cuff = @ptnum < 5; @P.x += 0.001 * @Frame;"
)
tag = parent.createNode("attribwrangle")
tag.setInput(0, source)
tag.parm("class").set("primitive")
tag.parm("snippet").set("i@id = @primnum; i@group_hem = @primnum < 2;")
node.setInput(0, tag)
original = parent.createNode("null")
original.setInput(0, node, 1)


def mesh(n, frame=1):
    g = n.geometryAtFrame(frame)
    assert g and not n.errors(), n.errors()
    return g.freeze()


def surface(g):
    return g.pointFloatAttribValuesAsString("P"), [
        [pt.number() for pt in poly.points()] for poly in g.iterPrims()
    ]


def check_original():
    for frame in (1, 6.5):
        a, b = mesh(tag, frame), mesh(original, frame)
        assert surface(a) == surface(b)
        assert a.pointFloatAttribValues("uv") == b.pointFloatAttribValues("uv")
        assert a.primIntAttribValues("id") == b.primIntAttribValues("id")
        assert len(b.findPointGroup("cuff").points()) == 5
        assert not b.findGlobalAttrib("prep_source_faces")


check_original()
node.setParms({"remesh": 0, "restframe": 3})
unmodified = mesh(node, 10)
assert surface(unmodified) == surface(mesh(tag, 3))
assert unmodified.attribValue("prep_removed_faces") == 0
assert unmodified.attribValue("prep_boundary_edges") == 16
assert unmodified.attribValue("prep_nonmanifold_edges") == 0
# The four edges of a quad count, its diagonal does not.
for name in ("prep_mean_edge", "prep_min_edge", "prep_max_edge"):
    assert np.isclose(unmodified.attribValue(name), 0.03)
node.parm("freeze").set(0)
assert surface(mesh(node, 4.25)) == surface(mesh(tag, 4.25))


def pick(kwargs):
    # Exercise the native selection setup in headless Houdini. Only the
    # interactive geometry click itself is replaced by a known selection.
    import soputils

    view, _, output = soputils.getSelectionNode(kwargs)
    assert kwargs["geometrytype"] == hou.geometryType.Primitives
    assert kwargs["use_asterisk_to_select_all"]
    view.setDisplayFlag(True)
    view.setOutputForViewFlag(output)
    assert surface(mesh(view)) == surface(mesh(last))
    kwargs["parmtuple"].set((selection,))


last = tag
for i, selection in enumerate(("hem", "0", "0-1"), 1):
    assert surface(mesh(node.node(f"STAGE_{i - 1}"))) == surface(mesh(last))
    parm = node.parm(f"remove{i}")
    action = parm.parmTemplate().tags()["script_action"]
    stage = f"STAGE_{i - 1}"
    assert action == f"kwargs['node'].hdaModule().select_cut(kwargs, '{stage}')"
    before = parent.children()
    shown = parent.displayNode()
    with patch("soputils.selectGroupParm", side_effect=pick):
        node.hdaModule().select_cut({"node": node, "parmtuple": parm.tuple()}, stage)
    assert parm.eval() == selection
    assert parent.children() == before and parent.displayNode() == shown
    cut = parent.createNode("blast")
    cut.setInput(0, last)
    cut.setParms({"group": selection, "grouptype": "prims"})
    last = cut
    assert surface(mesh(node)) == surface(mesh(last))
assert mesh(node).primIntAttribValues("id") == tuple(range(5, 16))
assert mesh(node).attribValue("prep_removed_faces") == 5


def interrupt(kwargs):
    hou.node(kwargs["nodepath"]).setDisplayFlag(True)
    raise hou.OperationInterrupted


before = parent.children()
shown = parent.displayNode()
with patch("soputils.selectGroupParm", side_effect=interrupt):
    try:
        node.hdaModule().select_cut({"node": node}, "STAGE_0")
    except hou.OperationInterrupted:
        pass
    else:
        raise AssertionError("Expected the simulated interruption")
assert parent.children() == before and parent.displayNode() == shown
assert mesh(node).attribValue("prep_removed_faces") == 5

node.setParms({"remesh": 1, "freeze": 1, "restframe": 1})
native = parent.createNode("remesh::2.0")
native.setInput(0, last)
native.parm("targetsize").set(0.01)
proxy = mesh(node)
assert surface(proxy) == surface(mesh(native))
assert surface(proxy) == surface(mesh(node, 8.25))
assert proxy.attribValue("prep_proxy_faces") == proxy.primCount()
assert not proxy.findPrimAttrib("__aic_a")
assert proxy.primCount() > mesh(last).primCount()
paint = parent.createNode("attribpaint")
paint.setInput(0, node)
paint.parm("attribname1").set("pin")
assert surface(mesh(paint)) == surface(proxy)
node.parm("targetsize").set(0.02)
assert mesh(node).primCount() < proxy.primCount()
check_original()
print(
    "Ordered cuts, frozen remesh, live original and downstream Attribute Paint passed"
)

node.setParms({"remesh": 0, "remove1": "", "remove2": "", "remove3": ""})
node.setInput(1, last)
assert surface(mesh(node)) == surface(mesh(last))
assert mesh(node).attribValue("prep_source_faces") == 11
check_original()
node.setInput(1, None)
assert surface(mesh(node)) == surface(mesh(tag))

for parms, expected in [
    ({"remove2": "unknown"}, "Remove Faces 2 matched no primitives"),
    ({"remove2": "*"}, "Remove Faces 2 removed every face"),
    ({"remove2": "", "remesh": 1, "targetsize": 0}, "positive Target Edge Length"),
]:
    node.setParms(parms)
    node.geometry()
    assert expected in " ".join(node.errors()), node.errors()
    check_original()
node.setParms({"targetsize": 0.01, "remesh": 0})
assert surface(mesh(node)) == surface(mesh(tag))
print("External surface, invalid selections and recovery passed")
