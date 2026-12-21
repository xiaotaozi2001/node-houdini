"""Headless model replacement and cache checks, using only synthetic SOPs."""

import os
import sys
from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
lib = next(
    (Path(x) for x in sys.argv[1:] if not x.startswith("--")),
    root / "build/node-houdini_Live_0_4.hda",
)
hou.hda.installFile(lib.resolve().as_posix())
hou.setFps(30)
hou.setFrame(2)
q = hou.node("/obj").createNode("geo")
s = q.createNode("aic::cloth_solver_bilingual::0.4", exact_type_name=True)
r = q.createNode("aic::cloth_contact_repair_bilingual::0.2", exact_type_name=True)
r.setInput(0, s)
r.setInput(1, s, 1)
for n, script in [(s, "simulate_aligned.py"), (r, "repair_contacts.py")]:
    n.setParms(
        {"first": 1, "last": 3, "worker": (root / "scripts" / script).as_posix()}
    )
    for lang in (1, 0):
        n.parm("language").set(lang)
        n.parm("language").pressButton()
        assert n.parm("livepreview").eval() == 1
        assert (
            n.parm("livepreview").parmTemplate().label()
            == ("换模型时预览新输入", "Preview Changed Inputs")[lang]
        )
s.setParms({"substeps": 10, "iterations": 8})
cloth = q.createNode("grid")
cloth.setParms({"sizex": 0.36, "sizey": 0.36, "rows": 11, "cols": 11})
body = q.createNode("box")
body.parm("ty").set(-0.7)
a = q.createNode("null", "IN_CLOTH")
b = q.createNode("null", "IN_BODY")
a.setInput(0, cloth)
b.setInput(0, body)
s.setInput(0, a)
s.setInput(1, b)
m = s.hdaModule()
c = r.hdaModule()


def preview():
    result = r.geometryAtFrame(2)
    assert result and not s.errors() and not r.errors(), (s.errors(), r.errors())
    np.testing.assert_array_equal(m.buf(result), m.buf(a.geometryAtFrame(2)))
    assert not result.attribValue("sim_ready") and not result.attribValue(
        "contact_checked"
    )
    try:
        settings = c.contact_settings(r)
        c.contact_inputs(r, settings, None)
    except hou.NodeError as exc:
        assert "Bake Solver first" in str(exc)
    else:
        raise AssertionError("Cannot repair stale simulation")


preview()
assert "Check alignment" in m.check_model(s, False)
if "--gpu" in sys.argv:
    for n in (s, r):
        n.parm("interpreter").set(os.environ["AI_CLOTH_GPU_PYTHON"])
    c.contact_rebuild(r)
    ref = m.buf(r.geometryAtFrame(2)).copy()
    stamp = s.parm("clip").evalAsGeometry().attribValue("checksum")
    assert r.geometryAtFrame(2).attribValue("contact_checked")
    body.parm("ty").set(-0.8)
    preview()
    assert s.parm("clip").evalAsGeometry().attribValue("checksum") == stamp
    body.parm("ty").set(-0.7)
    np.testing.assert_array_equal(m.buf(r.geometryAtFrame(2)), ref)
    other = q.createNode("grid")
    other.setParms({"rows": 13, "cols": 12, "sizex": 0.4, "sizey": 0.36})
    a.setInput(0, other)
    preview()
    next_body = q.createNode("box")
    next_body.parm("ty").setExpression("-.65+.002*$FF")
    b.setInput(0, next_body)
    preview()
    c.contact_rebuild(r)
    geo = r.geometryAtFrame(2)
    assert geo.pointCount() == 156 and geo.attribValue("contact_checked") == 1
    assert geo.attribValue("sim_ready") == 1
    assert s.parm("clip").evalAsGeometry().attribValue("checksum") != stamp
    r.parm("limit_mm").set(11.0)
    geo = r.geometryAtFrame(2)
    assert geo and not r.errors() and not geo.attribValue("contact_checked")
    np.testing.assert_array_equal(m.buf(geo), m.buf(s.geometryAtFrame(2)))
    print("Two GPU bakes and solver/contact replacement checks passed")
print("Live inputs, preview and bilingual checks passed")
