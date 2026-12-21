"""Headless HDA exercise using a synthetic grid, a closed box and an external worker."""

import os
import sys
from pathlib import Path

import hou
import numpy as np

root = Path(__file__).resolve().parents[1]
assert not hou.isUIAvailable()
lib = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else root / "build/node-houdini_Contact_Repair_Bilingual_0_1.hda"
)
hou.hda.installFile(lib.resolve().as_posix())
hou.setFps(30)
hou.setFrame(1)
parent = hou.node("/obj").createNode("geo")
node = parent.createNode(
    "aic::cloth_contact_repair_bilingual::0.1", exact_type_name=True
)
node.setParms(
    {
        "first": 1,
        "last": 3,
        "steps": 2,
        "weight": "mask",
        "interpreter": os.environ["AI_CLOTH_GPU_PYTHON"],
        "worker": (root / "scripts/repair_contacts.py").as_posix(),
    }
)
grid = parent.createNode("grid")
grid.setParms({"rows": 5, "cols": 5, "sizex": 0.2, "sizey": 0.2})
cloth = parent.createNode("attribwrangle")
cloth.setInput(0, grid)
code = """
@P.y=0.505;
if (@ptnum==12) @P.y=0.498;
i@group_pin=(@ptnum==0);
i@group_attach=(@ptnum==1);
f@mask=@ptnum==3 ? 0.0 : 1.0;
"""
cloth.parm("snippet").set(code)
box = parent.createNode("box")
node.setInput(0, cloth)
node.setInput(1, box)
m = node.hdaModule()
m.contact_bake(node)
bank = node.parm("clip").evalAsGeometry()
h = m.contact_header(node, bank)
assert len(h["rows"]) == 5
assert all(row["before"]["body"] > 0 and row["after"]["body"] == 0 for row in h["rows"])
assert not m.contact_issues(node)
for lang in (1, 0):
    node.parm("language").set(lang)
    node.parm("language").pressButton()
    assert node.parm("bake").parmTemplate().label() == ("烘焙修复", "Bake Repair")[lang]
    for mode in (1, 2, 3, 0):
        node.parm("view").set(mode)
        for f in (1, 1.25, 1.5, 3):
            g = node.geometryAtFrame(f)
            assert g and not node.errors(), (
                node.errors(),
                node.node("SHOW_CONTACTS").errors(),
            )
            raw = m.buf(cloth.geometryAtFrame(f))
            if mode == 1:
                np.testing.assert_array_equal(m.buf(g), raw)
                continue
            assert g.attribValue("contact_checked") == int(f != 1.25)
            assert g.attribValue("contact_body_pairs") == (-1 if f == 1.25 else 0)
            np.testing.assert_array_equal(m.buf(g)[[0, 1, 3]], raw[[0, 1, 3]])
            assert m.buf(g)[12, 1] > 0.5
            if mode > 1:
                assert g.findPointAttrib("Cd")
old = bank.attribValue("checksum")
node.parm("offset_mm").set(20.0)
try:
    m.contact_header(node, bank)
except hou.NodeError as exc:
    assert "changed" in str(exc)
else:
    raise AssertionError("stale settings")
node.parm("offset_mm").set(0.55)
cloth.parm("snippet").set(code + "i@group_pin = @ptnum==12;")
try:
    m.contact_sample(node, bank, h, 0)
except hou.NodeError as exc:
    assert "changed" in str(exc)
else:
    raise AssertionError("stale locks")
assert old == node.parm("clip").evalAsGeometry().attribValue("checksum")
m.contact_bake(node)
assert len(m.contact_issues(node)) == 5
m.contact_jump(node, 1)
assert hou.frame() == 1.5
print(
    "Bilingual contact bake, protected pins, display, interpolation and cache validation passed"
)
