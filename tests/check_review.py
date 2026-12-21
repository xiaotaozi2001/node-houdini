"""Headless integration checks on six disjoint patches with actual contacts."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
import numpy as np

assert not hou.isUIAvailable()
hou.hda.installFile(Path(sys.argv[1]).resolve().as_posix())
hou.setFps(24)
hou.setFrame(25)
q = hou.node("/obj").createNode("geo")
source = q.createNode("python")
source.parm("python").set("""
import hou
g=hou.pwd().geometry()
g.clear()
g.addAttrib(hou.attribType.Point,"allow",0.0)
g.addAttrib(hou.attribType.Point,"cloth_layer",0)
g.addAttrib(hou.attribType.Prim,"cloth_layer",0)
g.addAttrib(hou.attribType.Prim,"garment_id","")
pin=g.createPointGroup("pin")
attach=g.createPointGroup("attach")
for i in range(6):
    f=g.createPolygon()
    f.setAttribValue("cloth_layer", int(i!=4))
    f.setAttribValue("garment_id","other" if i==3 else "coat")
    for j,xyz in enumerate([(-.03,-.04,-.002),(.03,-.04,.01),(0,.04,.01)]):
        p=g.createPoint()
        p.setPosition((xyz[0]+(i-2.5)*.12,xyz[1],xyz[2]))
        p.setAttribValue("cloth_layer",int(i!=4))
        p.setAttribValue("allow",.5 if i!=5 and j==0 else 0.)
        if i==1:pin.add(p)
        if i==2:attach.add(p)
        f.addVertex(p)
""")
body = q.createNode("box")
body.parm("tz").set(-0.5)
repair = q.createNode("aic::cloth_contact_repair_bilingual::0.5", exact_type_name=True)
repair.setInput(0, source)
repair.setInput(1, body)
repair.setParms(
    dict(
        first=25,
        last=26,
        steps=2,
        weight="allow",
        target_garment="coat",
        lock_inner=1,
        limit_mm=8.0,
    )
)
m = repair.hdaModule()
m.contact_bake(repair)
original = m.buf(source.geometry())


def clip():
    return repair.parm("clip").evalAsGeometry().attribValue("checksum")


first = clip()
for t in (25.5, 25.25, 26, 24.75, 25, 26.25):
    g = repair.geometryAtFrame(t)
    assert g and not repair.errors(), repair.errors()
    d = np.linalg.norm(m.buf(g).astype(float) - original, axis=1) * 1000
    assert np.all(d[1:] == 0), d
    if 25 <= t <= 26:
        assert 0 < d[0] <= 4, d
        assert g.attribValue("contact_checked") == int(t != 25.25)
    else:
        assert d[0] == 0 and g.attribValue("contact_state") == "input"
print("Protected positions and movement budget passed", flush=True)
repair.parm("target_garment").set("missing")
assert repair.geometry().attribValue("contact_state") == "stale"
try:
    m.contact_bake(repair)
except hou.NodeError:
    pass
else:
    raise AssertionError("Invalid garment accepted")
assert clip() == first
repair.setParms(dict(target_garment="coat", limit_mm=1.0))
m.contact_bake(repair)
second = clip()
assert first != second
np.testing.assert_array_equal(m.buf(repair.geometry()), original)
m.contact_rollback(repair)
assert clip() == first and repair.evalParm("limit_mm") == 8
m.contact_rollback(repair)
assert clip() == second and repair.evalParm("limit_mm") == 1
m.contact_rollback(repair)
repair.parm("view").set("input")
np.testing.assert_array_equal(m.buf(repair.geometry()), original)
repair.parm("view").set("result")

manual = q.createNode("xform", "MANUAL_EDIT")
manual.setInput(0, repair)
check = q.createNode("aic::cloth_inspect_bilingual::0.2", exact_type_name=True)
for i, n in enumerate([manual, body, source]):
    check.setInput(i, n)
check.setParms(dict(first=25, last=26, steps=4, stage="final", heat=1))
r = check.hdaModule()
assert check.geometry().attribValue("review_state") == "missing"
r.review_scan(check)
report = r.review_report(check)
assert report["checked"] == 5 and len(report["issues"]) == 5 and not report["passed"]
for row in report["rows"]:
    assert 0 < row["meta"]["max_mm"] <= 4
    assert row["inside"] == [3, 6, 9, 12, 15], row["inside"]
    assert row["faces"]["3"]["garment"] == 1 and row["faces"]["3"]["points"] == [
        9,
        10,
        11,
    ]
for node in (check, repair):
    for lang in (1, 0):
        node.parm("language").set(lang)
        node.parm("language").pressButton()
        assert check.geometry().attribValue("review_state") == "issues"
assert check.geometryAtFrame(25.125).attribValue("review_state") == "missing"
r.review_jump(check, 1)
assert hou.frame() == 25.25
manual.parm("tx").setExpression("if($FF == 25.25,0.0001,0)")
assert check.geometry().attribValue("review_state") == "stale"
report = r.review_report(check)
assert report["checked"] == 4 and report["missing"][0]["time"] == 25.25
manual.parm("tx").deleteAllKeyframes()
manual.parm("tx").set(0)
assert check.geometry().attribValue("review_state") == "issues"
hou.setFps(25)
assert (
    not r.review_report(check)["passed"] and len(r.review_report(check)["missing"]) == 5
)
check.node("SHOW_CONTACTS").cook(force=True)
assert check.geometry().attribValue("review_checked") == 0
hou.setFps(24)
hou.setFrame(25)
with TemporaryDirectory() as folder:
    path = Path(folder) / "review.json"
    check.parm("diagnostic").set(path.as_posix())
    try:
        r.review_export(check)
    except hou.NodeError:
        pass
    else:
        raise AssertionError("Unexplained exception")
    check.parm("note").set("diagnostic only")
    r.review_export(check)
    assert not json.loads(path.read_text(encoding="utf8"))["passed"]
    try:
        r.review_export(check)
    except hou.NodeError:
        pass
    else:
        raise AssertionError("Overwrote report")
print(
    "Rollback, comparison, time coverage, language, manual edits and diagnostic checks passed"
)
