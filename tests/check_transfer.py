"""Hython integration test for post-deform, garment-scoped patch repair."""

import sys
from pathlib import Path

import hou
import numpy as np


assert not hou.isUIAvailable()
hou.hda.installFile(Path(sys.argv[1]).resolve().as_posix())
q = hou.node("/obj").createNode("geo")
cloth = q.createNode("python")
cloth.parm("python").set("""
import hou
g = hou.pwd().geometry()
g.addAttrib(hou.attribType.Prim, "layer", "")
g.addAttrib(hou.attribType.Point, "allow", 1.0)
g.addAttrib(hou.attribType.Point, "uv", (0.,0.,0.))
pin = g.createPointGroup("pin")
attach = g.createPointGroup("attach")
for layer in ("lining", "shell"):
    f = g.createPolygon()
    f.setAttribValue("layer", layer)
    for j, (x, y) in enumerate([(-.05,-.05),(.05,-.05),(0,.05)]):
        p = g.createPoint()
        z = .12 if layer=="lining" else .125
        if layer=="shell":
            if j == 0:
                z -= .007 * min(1., max(0., hou.frame()-1))
                p.setAttribValue("allow", 0.5)
            elif j == 1:
                pin.add(p)
            else:
                attach.add(p)
        p.setPosition((x,y,z))
        p.setAttribValue("uv", (x,y,0.))
        f.addVertex(p)
""")
body = q.createNode("box")
body.parm("tz").set(-0.5)
r = q.createNode("aic::cloth_contact_repair_bilingual::0.6", exact_type_name=True)
r.setInput(0, cloth)
r.setInput(1, body)
r.setParms(
    dict(
        first=1,
        last=2,
        steps=2,
        weight="allow",
        target_garment="shell",
        layers=1,
        relax=0,
        patch_mm=120,
        limit_mm=12,
    )
)
m = r.hdaModule()
m.contact_bake(r)
bank = r.parm("clip").evalAsGeometry()
rows = m.contact_header(r, bank)["rows"]
assert rows[-1]["before"]["between"] == 1 and rows[-1]["after"]["between"] == 0
for t in (2, 1.25, 1, 1.5, 2.25):
    a, b = cloth.geometryAtFrame(t), r.geometryAtFrame(t)
    assert b and not r.errors(), r.errors()
    assert a.pointFloatAttribValuesAsString("uv") == b.pointFloatAttribValuesAsString(
        "uv"
    )
    dist = np.linalg.norm(m.buf(b) - m.buf(a), axis=1) * 1000
    assert not dist[[0, 1, 2, 4, 5]].any()
    assert (0 < dist[3] <= 6) if t == 2 else not dist.any()
    assert b.attribValue("contact_checked") == int(t in (1, 1.5, 2))
hou.setFrame(2)
for lang in (1, 0):
    r.parm("language").set(lang)
    r.parm("language").pressButton()
    assert r.evalParm("patch_mm") == 120
    assert r.geometry().attribValue("contact_state") == "checked"
for key, value in (("relax", 1), ("layers", 0), ("target_garment", "")):
    old = r.evalParm(key)
    r.parm(key).set(value)
    assert r.geometry().attribValue("contact_state") == "stale"
    try:
        m.contact_bake(r)
    except hou.NodeError as exc:
        assert "Select one garment" in str(exc)
    else:
        raise AssertionError("Invalid patch configuration")
    assert r.parm("clip").evalAsGeometry().attribValue("checksum") == bank.attribValue(
        "checksum"
    )
    r.parm(key).set(old)
r.parm("patch_mm").set(0)
assert r.geometry().attribValue("contact_state") == "stale"
m.contact_bake(r)
m.contact_rollback(r)
assert r.evalParm("patch_mm") == 120
assert r.geometry().attribValue("contact_layer_pairs") == 0
print(
    "Transfer patch, pin/attach, half mask, UV, layer strings, language and rollback passed"
)


def check_gpu_example(hip):
    """Introduce a known local distortion on the synthetic four-garment shot."""
    hou.hipFile.load(hip.resolve().as_posix(), suppress_save_prompt=True)
    hou.hda.installFile(Path(sys.argv[1]).resolve().as_posix())
    parent = hou.node("/obj/MATERIALS")
    solver = parent.node("SOLVE")
    solver.hdaModule().sim_verify(solver)
    source = parent.createNode("attribwrangle", "TRANSFER_TEST")
    source.setInput(0, parent.node("OUT_CLOTH"))
    source.parm("snippet").set("""
if (i@cloth_layer==2 && !@group_pin && @P.x>0.08 && abs(@P.z)<.025
    && @P.y>.33 && @P.y<.40)
    @P.x -= .007 * clamp(@Frame-1,0,1);
""")
    repair = parent.createNode(
        "aic::cloth_contact_repair_bilingual::0.6", exact_type_name=True
    )
    repair.setInput(0, source)
    repair.setInput(1, solver, 1)
    repair.setParms(
        dict(
            target_garment="coat",
            layers=1,
            relax=0,
            patch_mm=100.0,
            first=1,
            last=2,
            steps=2,
            limit_mm=12.0,
        )
    )
    module = repair.hdaModule()
    module.contact_bake(repair)
    clip = repair.parm("clip").evalAsGeometry()
    last = module.contact_header(repair, clip)["rows"][-1]
    assert last["before"]["between"] > 0
    assert last["after"]["between"] == 0
    review = parent.createNode(
        "aic::cloth_inspect_bilingual::0.2", exact_type_name=True
    )
    review.setInput(0, repair)
    review.setInput(1, solver, 1)
    review.setInput(2, source)
    review.setParms(dict(first=1, last=2, steps=2, stage="final"))
    review.hdaModule().review_scan(review)
    assert review.hdaModule().review_summary(review)["passed"]
    for frame in (1.0, 1.5, 2.0):
        raw = source.geometryAtFrame(frame)
        fixed = repair.geometryAtFrame(frame)
        locked = module.layer_values(raw) != 2
        locked[[pt.number() for pt in raw.findPointGroup("pin").points()]] = True
        np.testing.assert_array_equal(
            module.buf(raw)[locked], module.buf(fixed)[locked]
        )
        assert raw.pointFloatAttribValuesAsString(
            "uv"
        ) == fixed.pointFloatAttribValuesAsString("uv")
        assert raw.primStringAttribValues("path") == fixed.primStringAttribValues(
            "path"
        )
    print("GPU example, injected distortion and protected attributes passed")


if len(sys.argv) == 3:
    check_gpu_example(Path(sys.argv[2]))
