"""Headless M1 acceptance checks. All geometry comes from editable synthetic SOPs."""

import argparse
import sys
from pathlib import Path
from unittest.mock import patch

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "scripts"))
from build_garment_example import LAST, network

parser = argparse.ArgumentParser()
parser.add_argument("library", type=Path)
parser.add_argument("--legacy", type=Path)
parser.add_argument("--gpu", action="store_true")
args = parser.parse_args()
hou.hda.installFile(args.library.resolve().as_posix())
q = network()
s, r = q.node("SOLVE"), q.node("CHECK_AND_REPAIR")
m, c = s.hdaModule(), r.hdaModule()
u = q.node("UNPACK")
a, b = (q.node(k + "_CONSTRAINTS") for k in ("OUTER", "INNER"))
pack_a, pack_b = q.node("OUTER_PACK"), q.node("INNER_PACK")
merge = q.node("GARMENTS")
swap = q.node("SWAP_OUTER").parm("input")
manual = q.node("MANUAL_EDIT")
paint = q.node("PIN_PAINT").parm("snippet")
lines = q.node("LOCAL_SEAMS").parm("snippet")
original = paint.unexpandedString()
sewing = lines.unexpandedString()


def sample():
    return m.sim_sample(s, m.sim_settings(s), None)


def reject(action, *words):
    try:
        action()
    except hou.NodeError as exc:
        assert all(word in str(exc) for word in words), str(exc)
        print("Rejected", *words)
    else:
        raise AssertionError(words)


def state(ready=False, checked=False, frame=3):
    g = r.geometryAtFrame(frame)
    assert g and not s.errors() and not r.errors(), (r.errors(), s.errors())
    assert g.attribValue("sim_ready") == int(ready), (frame, s.warnings())
    assert g.attribValue("contact_checked") == int(checked), (frame, r.warnings())
    assert manual.isBypassed()
    return g


def snapshot():
    g = u.geometryAtFrame(2)
    assert g and not u.errors(), u.errors()
    keys = [
        (p.prims()[0].attribValue("garment_id"), p.attribValue("local_id"))
        for p in g.points()
    ]
    assert len(set(keys)) == len(keys) and ("inner", 0) in keys and ("outer", 0) in keys
    positions = {
        keys[p.number()]: tuple(
            p.attribValue(k) for k in ("P", "v", "uv", "rest", "component_id")
        )
        for p in g.points()
    }
    faces = {
        (p.attribValue("garment_id"), p.attribValue("source_prim")): (
            p.attribValue("layer"),
            tuple(keys[v.number()] for v in p.points()),
        )
        for p in g.prims()
    }
    groups = {
        k: {keys[p.number()] for p in g.findPointGroup(k).points()}
        for k in ("pin", "attach", "hem")
    }
    seams = s.inputGeometryAtFrame(2, 2)
    rows = [
        (
            tuple(keys[p.attribValue("cloth_id")] for p in line.points()),
            line.attribValue("stitch_ratio"),
        )
        for line in seams.prims()
    ]
    assert len(rows) == 9 and len(rows[4][0]) == 3
    assert all(key[0] == "inner" for row, ratio in rows for key in row)
    data, src = sample()
    assert data["targets"].shape[1] == len(groups["pin"])
    assert {keys[i] for i in data["attach_ids"]} == groups["attach"]
    assert src["garments"][0]["units"] == "m" and src["garments"][0]["fps"] == 25
    assert np.allclose(data["targets"][-1, :, 0] - data["targets"][0, :, 0], 0.008)
    return positions, faces, groups, rows


def checksum(node):
    return node.parm("clip").evalAsGeometry().attribValue("checksum")


def bake():
    r.parm("bake").pressButton()
    g = state(True, True, LAST)
    state(True, False, 4.5)
    m.sim_verify(s)
    bank = s.parm("clip").evalAsGeometry()
    header = m.sim_header(s, bank, m.sim_settings(s))
    report = header["report"]
    assert report["steps"] == (LAST - 1) * 16
    assert report["attachment_count"] == 6 and report["stitch_count"] == 9
    assert report["device"] == g.attribValue("sim_device")
    rows = c.contact_header(r, r.parm("clip").evalAsGeometry())["rows"]
    assert len(rows) == LAST
    for row in rows:
        f = row["time"]
        solved = s.geometryAtFrame(f)
        repaired = r.geometryAtFrame(f)
        for group in ("pin", "attach"):
            pts = [p.number() for p in solved.findPointGroup(group).points()]
            np.testing.assert_array_equal(m.buf(solved)[pts], m.buf(repaired)[pts])
            if group == "pin":
                np.testing.assert_allclose(
                    m.buf(solved)[pts], m.buf(u.geometryAtFrame(f))[pts], atol=1e-4
                )
    print(
        "GPU",
        g.pointCount(),
        "pts",
        {
            k: report[k]
            for k in (
                "device",
                "torch",
                "cuda",
                "steps",
                "seconds",
                "peak_mib",
                "stretched_checks",
                "attachment_count",
                "stitch_count",
            )
        },
        "residual maxima",
        {
            k: max(row["after"][k] for row in rows)
            for k in ("inside", "body", "between", "self_pairs")
        },
        flush=True,
    )
    return checksum(s), checksum(r)


def interrupt_bake():
    # Let the real subprocess start. Inject the same exception as Esc in its progress callback.
    process = m.sim_process
    interrupted = []

    class Cancel:
        def updateLongProgress(self, value, note):
            interrupted.append(note)
            raise hou.OperationInterrupted("test cancellation")

    def run(node, op, *params, **kwargs):
        return process(
            node, op if kwargs.get("layer_check") else Cancel(), *params, **kwargs
        )

    with patch.dict(m.sim_bake.__globals__, sim_process=run):
        try:
            m.sim_bake(s)
        except hou.OperationInterrupted:
            assert interrupted
        else:
            raise AssertionError("Expected cancellation")


state()
assert "Pin 13" in a.hdaModule().show_counts(a)
assert "Attach 6" in b.hdaModule().show_counts(b)
assert "inner" in u.hdaModule().show_packages(u)
assert not any(n.type().name() == "stash" for n in q.allSubChildren())
before = snapshot()
if args.gpu:
    base = bake()
merge.setInput(0, pack_b)
merge.setInput(1, pack_a)
assert snapshot() == before
state()
if args.gpu:
    reversed_clip = bake()
    assert reversed_clip[0] != base[0]
merge.setInput(0, pack_a)
merge.setInput(1, pack_b)
if args.gpu:
    # A single successful clip is retained, not a history of all orders.
    state()
print("M1-A remapping passed")

inner_settings = (
    b.evalParm("attach_mask"),
    b.evalParm("attach_threshold"),
    lines.unexpandedString(),
)
swap.set(1)
a.parm("pin_threshold").set(0.3)
assert snapshot()[-1] == before[-1]
assert state().pointCount() == 303
assert len(snapshot()[2]["pin"]) == 45
assert (
    b.evalParm("attach_mask"),
    b.evalParm("attach_threshold"),
    lines.unexpandedString(),
) == inner_settings
if args.gpu:
    good = bake()
    assert good[0] not in (base[0], reversed_clip[0])
swap.setExpression("$F<5")
reject(sample, "Input 1", "outer", "Frame 5")
if args.gpu:
    reject(lambda: m.sim_bake(s), "Input 1", "outer", "Frame 5")
    assert good == (checksum(s), checksum(r))
swap.deleteAllKeyframes()
swap.set(1)
state(args.gpu, args.gpu)
print("M1-B replacement and frame checks passed")

for parm, value, words in (
    (paint, original + "\ni@local_id=0;", ("outer", "local_id 0")),
    (paint, original + "\ni@group_attach=(@ptnum==0);", ("outer", "pin + attach")),
    (
        lines,
        sewing.replace("pt, id);", "pt, id==5 ? 999 : id);"),
        ("Input 2", "inner", "cloth_id 999"),
    ),
    (lines, sewing.replace("0.12", "2.0"), ("inner", "stitch_ratio")),
    (b.parm("material_id"), "denim", ("material_id", "shared", "denim")),
    (a.parm("garment"), "inner", ("duplicate garment_id",)),
):
    saved = parm.unexpandedString()
    parm.set(value)
    reject(sample, *words)
    if args.gpu:
        assert good == (checksum(s), checksum(r))
    parm.set(saved)
s.setInput(2, None)
reject(sample, "Input 3", "inner")
s.setInput(2, u, 1)
body = s.inputs()[1]
s.setInput(1, None)
reject(sample, "Input 2", "inner", "local_id")
s.setInput(1, body)
s.parm("attach_ke").set(0)
reject(sample, "Attachment Stiffness")
s.parm("attach_ke").set(1000)
pack_b.setInput(1, None)
reject(sample, "Input 2", "inner")
pack_b.setInput(1, b, 1)
state(args.gpu, args.gpu)
print("M1-C invalid inputs passed")

for n in (a, b, pack_a, pack_b, u, s, r):
    wires = n.inputConnections()
    for language in (1, 0):
        n.parm("language").set(language)
        n.parm("language").pressButton()
        assert n.inputConnections() == wires
        assert abs(a.evalParm("pin_threshold") - 0.3) < 1e-5
        state(args.gpu, args.gpu)
# Reorder actual points, then restore. Also test a pure ID permutation with P unchanged.
sort = q.createNode("sort")
sort.setInput(0, manual)
sort.parm("ptsort").set("rev")
a.setInput(0, sort)
assert sort.geometry().point(0).attribValue("local_id") != 0
state()
a.setInput(0, manual)
for suffix in ("i@local_id = @numpt-@ptnum-1;", "f@hold *= 0.99;"):
    paint.set(original + "\n" + suffix)
    state()
    paint.set(original)
    state(args.gpu, args.gpu)
if args.gpu:
    interrupt_bake()
    assert good == (checksum(s), checksum(r))
    state(True, True)
    r.parm("limit_mm").set(11.0)
    state(True, False)
    new = bake()
    assert new[0] == good[0] and new[1] != good[1]
if args.legacy:
    hou.hda.installFile(args.legacy.resolve().as_posix())
    direct = q.createNode("aic::cloth_solver_bilingual::0.5", exact_type_name=True)
    direct.setInput(0, manual)
    assert direct.geometry().pointCount() == 195 and not direct.errors()
    assert direct.type().name() != s.type().name()
state(args.gpu, args.gpu)
assert a.inputs()[0] == manual
print(
    "M1-D cache, language and compatibility checks passed",
    "GPU" if args.gpu else "preview only",
)

# Separate seam streams must never silently follow a post-Unpack point sort.
sort.setInput(0, u)
s.setInput(0, sort)
reject(sample, "Input 1", "outer", "before Constraints")
s.setInput(0, u)
anchor = q.node("ATTACH_PAINT").parm("snippet")
raw = anchor.unexpandedString()
anchor.set(raw.replace("i@local_id = @ptnum;", ""))
reject(sample, "inner", "Bind Topology")
b.parm("bind_topology").pressButton()
assert len(sample()[0]["stitches"]) == 9
q.node("LEFT").parm("rows").set(10)
reject(sample, "inner", "Bind Topology")
q.node("LEFT").parm("rows").set(9)
anchor.set(raw)

# Attribute Paint A/B needs explicit pairs. Include an invalid and a valid pair.
anchor.set(
    raw
    + """
f@stitch_A = @ptnum==5;
f@stitch_B = @ptnum==54;
i@pair_id = @ptnum;
"""
)
b.setInput(1, None)
b.parm("paint_seams").set(1)
reject(sample, "inner", "Missing endpoint")
anchor.set(anchor.unexpandedString() + "\ni@pair_id=1;")
assert sample()[0]["stitches"].tolist() == [[200, 249, 249]]
b.parm("paint_seams").set(0)
assert not len(sample()[0]["stitches"])
b.setInput(1, q.node("LOCAL_SEAMS"))

# Body vertex IDs remain in collider space, independent of the garment offset.
anchor.set(raw)
tri = sample()[0]["body_faces"][0].tolist()
# Houdini's VEX array is not int3. Build a fixed tuple explicitly.
explicit = q.createNode("python")
explicit.setInput(0, q.node("ATTACH_PAINT"))
b.setInput(0, explicit)


def target(points):
    explicit.parm("python").set(f"""
g = hou.pwd().geometry()
g.addAttrib(hou.attribType.Point, 'attach_tri', {tuple(points)})
g.addAttrib(hou.attribType.Point, 'attach_bary', (1.0, 0.0, 0.0))
g.addAttrib(hou.attribType.Point, 'attach_offset', (0.0, 0.0, 0.0))
""")


target(tri)
assert sample()[0]["attach_tri"].tolist() == [tri] * 6
target([100, 101, 102])
reject(sample, "Input 2", "inner", "local_id", "Invalid attachment")
b.setInput(0, q.node("ATTACH_PAINT"))
state(args.gpu, args.gpu)
print("Temporary IDs, paint pairs, empty stitches and explicit attachments passed")
