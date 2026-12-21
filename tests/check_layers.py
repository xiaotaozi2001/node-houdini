"""Headless checks for editable garments, independent of NeDO example files."""

import os
import sys
from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
lib = next(
    (Path(x) for x in sys.argv[1:] if not x.startswith("--")),
    root / "build/node-houdini_Layers_0_5.hda",
)
hou.hda.installFile(lib.resolve().as_posix())
hou.setFps(30)
hou.setFrame(2)
q = hou.node("/obj").createNode("geo")
s = q.createNode("aic::cloth_solver_bilingual::0.5", exact_type_name=True)
r = q.createNode("aic::cloth_contact_repair_bilingual::0.3", exact_type_name=True)
r.setInput(0, s)
r.setInput(1, s, 1)
for n, script in [(s, "simulate_aligned.py"), (r, "repair_contacts.py")]:
    n.setParms(
        {"first": 1, "last": 9, "worker": (root / "scripts" / script).as_posix()}
    )
    for lang in (1, 0):
        n.parm("language").set(lang)
        n.parm("language").pressButton()
        assert n.parm("livepreview").eval()
    if "--gpu" in sys.argv:
        n.parm("interpreter").set(os.environ["AI_CLOTH_GPU_PYTHON"])
s.setParms(
    {
        "substeps": 16,
        "iterations": 18,
        "layer_colors": 1,
        "body_mm": 7.0,
        "cloth_mm": 2.0,
    }
)
m, c = s.hdaModule(), r.hdaModule()
assert s.parm("profile").evalAsString() == "custom"
s.parm("alt").set(True)
m.sim_profile(s)
assert not s.evalParm("alt")
body = q.createNode("box")
body.setParms({"ty": -0.51, "sizex": 0.22, "sizez": 0.22})
s.setInput(1, body)
merge = q.createNode("merge")
cloth = []
for i in range(5):
    grid = q.createNode("grid")
    grid.setParms(
        {
            "sizex": 0.31 + 0.01 * i,
            "sizey": 0.32,
            "ty": 0.035 + 0.009 * i,
            "rows": 25,
            "cols": 25,
        }
    )
    w = q.createNode("attribwrangle")
    w.setInput(0, grid)
    w.parm("class").set("primitive")
    w.parm("snippet").set(f'i@layer={10 + i}; s@name="piece{i}"; i@group_piece{i}=1;')
    cloth.append(w)
s.setInput(0, merge)
merge.setInput(0, cloth[0])
merge.setInput(1, cloth[1])


def mode(name, order=""):
    s.parm("layer_mode").set(s.parm("layer_mode").menuItems().index(name))
    s.parm("layer_order").set(order)


def check(count, ready=False):
    g = r.geometryAtFrame(2)
    assert g and not r.errors() and not s.errors(), (
        s.errors(),
        r.errors(),
        s.node("PREPARE_LAYERS").errors(),
    )
    assert g.attribValue("cloth_layer_count") == count
    assert bool(g.attribValue("sim_ready")) == ready
    assert bool(g.attribValue("contact_checked")) == ready
    assert not g.findPrimAttrib("__aic_a")
    return g


check(2)
s.setInput(1, None)
assert not len(m.sim_sample(s, m.sim_settings(s), None)[0]["body_faces"])
try:
    c.contact_rebuild(r)
except hou.NodeError as exc:
    assert "Connect a closed body" in str(exc)
else:
    raise AssertionError("Body-free contact repair was accepted")
s.setInput(1, body)
for index, piece in enumerate(cloth[:2]):
    piece.parm("snippet").set(f's@path="/garments/{index}";')
assert "/garments/1" in check(2).attribValue("cloth_layer_names")
soups = q.createNode("polysoup")
soups.setInput(0, merge)
assert soups.geometry().countPrimType(hou.primType.PolySoup)
s.setInput(0, soups)
converted = check(2)
assert converted.countPrimType(hou.primType.Polygon) == merge.geometry().primCount()
assert "/garments/0" in converted.attribValue("cloth_layer_names")
s.setInput(0, merge)
for index, piece in enumerate(cloth[:2]):
    piece.parm("snippet").set(
        f'i@layer={10 + index}; s@name="piece{index}"; i@group_piece{index}=1;'
    )
mode("groups", "piece0,missing")
preview = r.geometryAtFrame(2)
assert preview and "missing" in preview.attribValue("cloth_layer_error")
assert not preview.attribValue("sim_ready") and not r.errors()
np.testing.assert_array_equal(m.buf(preview), m.buf(merge.geometry()))
try:
    m.check_model(s, False)
except hou.NodeError as exc:
    assert "missing" in str(exc)
else:
    raise AssertionError("Invalid layer group was accepted")
mode("groups", "piece1,piece0")
assert check(2).pointIntAttribValues("cloth_layer")[0] == 1
mode("attribute", "piece0,piece1")
s.parm("layer_attribute").set("name")
assert check(2).pointIntAttribValues("cloth_layer")[0] == 0
mode("connectivity")
check(2)
mode("single")
check(1)
s.setInput(0, cloth[0])
mode("stack")
s.parm("layer_count").set(5)
p = m.buf(check(5)).reshape(5, 625, 3)
np.testing.assert_allclose(np.diff(p[:, :, 1], axis=0), 0.008, atol=1e-7)
if "--gpu" in sys.argv:
    c.contact_rebuild(r)
    check(5, True)
    s.parm("layer_count").set(3)
    check(3)
    print("Generated five layers and switched to three.", flush=True)
mode("auto")
s.parm("layer_attribute").set("layer")
s.setInput(0, merge)
for count in (2, 5):
    for i in range(count):
        merge.setInput(i, cloth[i])
    g = check(count)
    assert str(count) + " 层" in m.check_model(s, False)
    r.parm("lock_inner").set(1)
    mask = c.contact_mask(g, c.contact_settings(r))
    assert not mask[:625].any() and mask[625:].all()
    r.parm("lock_inner").set(0)
    if "--gpu" in sys.argv:
        assert not any(len(arr) for arr in m.check_layer_start(s, False).values())
        assert r.evalParm("auto_solver")
        if count == 2:
            r.parm("auto_solver").set(False)
            try:
                c.contact_bake(r)
            except hou.NodeError as exc:
                assert "Bake Solver first" in str(exc)
            else:
                raise AssertionError("Accepted a stale solver with auto update off")
            r.parm("auto_solver").set(True)
        r.parm("bake").pressButton()
        check(count, True)
        end = r.geometryAtFrame(9)
        assert end.attribValue("contact_checked")
        assert m.buf(end)[:, 1].mean() < m.buf(merge.geometry())[:, 1].mean()
        assert end.attribValue("contact_layer_pairs") >= 0
        rows = c.contact_header(r, r.parm("clip").evalAsGeometry())["rows"]
        assert not any(
            row["after"][k]
            for row in rows
            for k in ("body", "inside", "self_pairs", "between")
        )
        if count == 2:
            # Cross the second panel through the first after a successful bake.
            clip = s.parm("clip").evalAsGeometry().attribValue("checksum")
            assert not s.evalParm("allow_initial_self")
            s.parm("allow_initial_self").set(True)
            check(2)
            tilt = q.createNode("xform")
            tilt.setInput(0, cloth[1])
            tilt.parm("rx").set(35)
            proxy = q.createNode("null", "TEST_PROXY")
            proxy.setInput(0, tilt)
            proxy.bypass(True)
            merge.setInput(1, proxy)
            try:
                m.sim_bake(s)
            except hou.NodeError as exc:
                assert all(
                    k in str(exc) for k in ("Frame 1", "Between", "prim", "TEST_PROXY")
                ), str(exc)
            else:
                raise AssertionError("Bake accepted intersecting garments")
            assert s.parm("clip").evalAsGeometry().attribValue("checksum") == clip
            merge.setInput(1, cloth[1])
            s.parm("allow_initial_self").set(False)
            check(2, True)
            r.parm("limit_mm").set(11.0)
            assert not r.geometryAtFrame(2).attribValue("contact_checked")
            r.parm("bake").pressButton()
            assert s.parm("clip").evalAsGeometry().attribValue("checksum") == clip
            check(2, True)
        mode("attribute", ",".join(str(10 + i) for i in reversed(range(count))))
        check(count)
        mode("auto")
        check(count, True)
        print("GPU", count, "layers", end.attribValue("sim_device"), flush=True)
cloth[1].parm("snippet").set("i@layer=10;")
check(4)
cloth[1].parm("snippet").set("i@layer=@Frame>1?11:10;")
try:
    m.check_model(s, False)
except hou.NodeError as exc:
    assert "membership changed" in str(exc)
else:
    raise AssertionError("Changing garment membership was accepted")
print("Custom layer checks passed")
