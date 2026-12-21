"""Hython tests for 0.7/0.8 optional repairs and temporal cache invalidation."""

from pathlib import Path
import sys

import hou
import numpy as np


assert not hou.isUIAvailable()
library = Path(sys.argv[1]).resolve().as_posix()
hou.hda.installFile(library)
obj = hou.node("/obj").createNode("geo")
source = obj.createNode("python")
source.parm("python").set("""
import hou
g = hou.pwd().geometry()
g.addAttrib(hou.attribType.Prim, "layer", "")
pin = g.createPointGroup("pin")
for piece in range(2):
    pos = [(x,y,.1) for y in (-.1,0,.1) for x in (-.1,0,.1)]
    h = .099 if piece == 0 or hou.frame() >= 2 else .101
    pos += [(-.04,-.04,h),(.04,-.04,.102),(.04,.04,.102),(-.04,.04,.102)]
    points = g.createPoints([(x+piece*.4,y,z) for x,y,z in pos])
    if piece == 0:
        pin.add(points)
    for face in [(0,1,4),(0,4,3),(1,2,5),(1,5,4),(3,4,7),(3,7,6),(4,5,8),(4,8,7),(9,10,11),(9,11,12)]:
        poly = g.createPolygon()
        poly.setAttribValue("layer","coat")
        for i in face:
            poly.addVertex(points[i])
""")
edit = obj.createNode("xform")
edit.setInput(0, source)
body = obj.createNode("box")
body.parm("tz").set(-0.5)
types = {d.nodeTypeName() for d in hou.hda.definitionsInFile(library)}
kind = "aic::cloth_contact_repair_bilingual::0.8"
curves = kind in types
if not curves:
    kind = "aic::cloth_contact_repair_bilingual::0.7"
r = obj.createNode(kind, exact_type_name=True)
r.setInput(0, edit)
r.setInput(1, body)
r.setParms(
    dict(
        first=1,
        last=4,
        steps=1,
        relax=0,
        layers=0,
        fold_mm=1.0,
        panels=1,
        target_garment="coat",
        stabilize=1,
    )
)
m = r.hdaModule()
m.contact_bake(r)
hou.setFrame(2)
g = r.geometry()
assert g and g.attribValue("contact_state") == "checked", r.errors()
assert (
    g.attribValue("contact_initial_pairs") == g.attribValue("contact_locked_pairs") > 0
)
assert g.attribValue("contact_later_pairs") == 0
assert len(g.findPrimGroup("contact_locked").prims()) > 0
assert all(p.number() < 10 for p in g.findPrimGroup("contact_locked").prims())
assert np.array_equal(m.buf(g)[:13], m.buf(edit.geometry())[:13])
assert not np.array_equal(m.buf(g)[-4:], m.buf(edit.geometry())[-4:])
assert r.geometryAtFrame(2.5).attribValue("contact_locked_pairs") == -1
for lang in (1, 0):
    r.parm("language").set(lang)
    r.parm("language").pressButton()
    assert r.evalParm("fold_mm") == 1 and r.evalParm("stabilize")
    assert r.geometry().attribValue("contact_state") == "checked"
before = r.parm("clip").evalAsGeometry().attribValue("checksum")
edit.parm("tx").setExpression("if($FF==3,.001,0)")
assert r.geometryAtFrame(2).attribValue("contact_state") == "stale"
assert r.geometryAtFrame(1).attribValue("contact_state") == "checked"
assert r.geometryAtFrame(1.5).attribValue("contact_state") == "stale"
edit.parm("tx").deleteAllKeyframes()
edit.parm("tx").set(0)
r.parm("target_garment").set("")
try:
    m.contact_bake(r)
except hou.NodeError as exc:
    assert "Select one garment" in str(exc)
else:
    raise AssertionError("Unexpected permission to translate detached panels")
assert r.parm("clip").evalAsGeometry().attribValue("checksum") == before
r.setParms(dict(target_garment="coat", panels=0))
m.contact_bake(r)
assert r.geometryAtFrame(2).attribValue("contact_later_pairs") > 0
m.contact_rollback(r)
assert r.geometryAtFrame(2).attribValue("contact_later_pairs") == 0
assert r.parm("clip").evalAsGeometry().attribValue("checksum") == before
print("Locked and later groups, temporal dependencies, masks and rollback passed")

if curves:
    assert r.evalParm("contour_mm") == r.evalParm("shell_mm") == 0
    assert r.geometry().attribValue("contact_contour_removed") == -1
    source.parm("python").set("""
import hou
g = hou.pwd().geometry()
g.addAttrib(hou.attribType.Prim, "layer", "")
points = g.createPoints([(-.02,-.02,.1),(.02,-.02,.1),(0,.02,.1),
                         (-.005,-.002,.099),(.005,-.002,.102),(.001,.006,.102)])
g.createPointGroup("pin").add(points[:3])
for ids in ((0,1,2),(3,4,5)):
    poly = g.createPolygon()
    poly.setAttribValue("layer","coat")
    for i in ids:
        poly.addVertex(points[i])
""")
    r.setParms(dict(last=6, panels=0, fold_mm=0.0, contour_mm=3.0, shell_mm=7.0))
    m.contact_bake(r)
    first = r.parm("clip").evalAsGeometry().attribValue("checksum")
    for lang in (1, 0):
        r.parm("language").set(lang)
        r.parm("language").pressButton()
        assert r.evalParm("contour_mm") == 3 and r.evalParm("shell_mm") == 7
    g = r.geometryAtFrame(2)
    assert g.attribValue("contact_contour_removed") == 1
    assert g.attribValue("contact_self_pairs") == 0
    assert 0 < g.attribValue("contact_contour_max_mm") <= 3
    np.testing.assert_array_equal(m.buf(g)[:3], m.buf(source.geometry())[:3])
    assert r.geometryAtFrame(2.5).attribValue("contact_contour_removed") == -1
    edit.parm("tx").setExpression("if($FF==5,.001,0)")
    for frame in (3, 2.5, 4):
        assert r.geometryAtFrame(frame).attribValue("contact_state") == "stale"
    for frame in (1, 2, 6):
        assert r.geometryAtFrame(frame).attribValue("contact_state") == "checked"
    edit.parm("tx").deleteAllKeyframes()
    edit.parm("tx").set(0)
    for key, bad in (("target_garment", ""), ("contour_mm", 0.0), ("contour_mm", 14.0)):
        current = r.evalParm(key)
        r.parm(key).set(bad)
        try:
            m.contact_bake(r)
        except hou.NodeError:
            pass
        else:
            raise AssertionError("Invalid curve settings accepted")
        r.parm(key).set(current)
        assert r.parm("clip").evalAsGeometry().attribValue("checksum") == first
    r.setParms(dict(contour_mm=0.0, shell_mm=0.0))
    m.contact_bake(r)
    assert r.geometryAtFrame(2).attribValue("contact_self_pairs") == 1
    m.contact_rollback(r)
    assert r.parm("clip").evalAsGeometry().attribValue("checksum") == first
    assert r.geometryAtFrame(2).attribValue("contact_contour_removed") == 1
    print("Curve repair, two-sample dependencies, limits and rollback passed")


if len(sys.argv) == 3:
    hou.hipFile.load(Path(sys.argv[2]).resolve().as_posix(), suppress_save_prompt=True)
    hou.hda.installFile(library)
    q = hou.node("/obj/MATERIALS")
    solver = q.node("SOLVE")
    solver.hdaModule().sim_verify(solver)
    repair = q.createNode(kind, exact_type_name=True)
    repair.setInput(0, q.node("OUT_CLOTH"))
    repair.setInput(1, solver, 1)
    repair.setParms(
        dict(
            first=1,
            last=12,
            steps=2,
            relax=0,
            layers=0,
            fold_mm=1.0,
            panels=1,
            target_garment="coat",
            stabilize=1,
        )
    )
    if curves:
        repair.setParms(dict(contour_mm=3.0, shell_mm=7.0))
    repair.hdaModule().contact_bake(repair)
    check = q.node("FINAL_REVIEW")
    check.setInput(0, repair)
    check.hdaModule().review_scan(check)
    report = check.hdaModule().review_summary(check)
    assert report["passed"] and report["checked"] == 45
    for t in (12.0, 1.0, 5.25, 3.5, 11.75):
        raw = q.node("OUT_CLOTH").geometryAtFrame(t)
        fixed = repair.geometryAtFrame(t)
        for name in ("P", "uv"):
            assert raw.pointFloatAttribValuesAsString(
                name
            ) == fixed.pointFloatAttribValuesAsString(name)
    print("Clean four-garment example passed unchanged")
