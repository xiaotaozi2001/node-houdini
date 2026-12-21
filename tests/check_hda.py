"""Hython integration tests on synthetic meshes. No external worker or HIP is needed."""

import os
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path
import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
source = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else root / "build/node-houdini_Repair_v1_1_2.hda"
)
hou.hda.installFile(source.resolve().as_posix())
obj = hou.node("/obj").createNode("geo")
node = obj.createNode("aic::garment_repair::1.1.2")
grid = obj.createNode("grid")
cloth = obj.createNode("attribwrangle")
cloth.setInput(0, grid)


def attributes(weight=1, rest=0, late=0):
    cloth.parm("snippet").set(
        f"f@paint = {float(weight)}; v@rest = @P + {float(rest)}; @P.y += (@Frame>2.9)*{float(late)};"
    )


attributes()
body = obj.createNode("box")
body.parm("tx").setExpression("$FF/10")
node.setInput(0, cloth)
node.setInput(1, body)
node.setParms(
    dict(
        first=1,
        last=3,
        steps=4,
        weight="paint",
        worker=(root / "scripts/solve.py").as_posix(),
    )
)
hou.setFrame(1)
m = node.hdaModule()
settings = m.settings_for(node)
times = m.sample_times(1, 3, 4)
data, top, native = m.sample(node, times, settings, None)
P = data["P"]
result = dict(
    repaired=P + 0.125,
    mask=np.ones(P.shape[:2]),
    before=np.zeros(P.shape[:2]),
    after=np.ones(P.shape[:2]),
    pairs=np.zeros((len(times), 2), "i"),
    new_self=np.zeros(len(times), "i"),
    log="[]",
)
# Synthetic fixtures do not require model downloads.
identity = m.dependencies(node)
m.pack(node, data, top, native, result, settings, identity)


def valid(t, expected):
    hou.setFrame(t)
    node.cook(force=True)
    g = node.geometry()
    assert not node.errors(), node.errors()
    np.testing.assert_array_equal(m.buf(g), expected)
    assert not g.findPrimAttrib("__aic_a")


def blocked(reason):
    try:
        node.cook(force=True)
    except hou.OperationFailed:
        pass
    assert reason in str(node.errors()), (reason, node.errors())


for t in (1, 2.75, 1.25, 2, 1.5, 3, 1.75):
    valid(t, result["repaired"][m.sample_index(times, t)])
    assert node.geometry().attribValue("repair_sample") == t
valid(4, P[0])
hou.setFrame(1.125)
blocked("not baked")
valid(2, result["repaired"][4])
node.parm("last").set(1)
valid(2, P[0])
node.parm("last").set(3)
for k, value in [
    ("last", 4),
    ("first", 0),
    ("gap", 12.0),
    ("iterations", 3),
    ("weight", "missing"),
    ("steps", 2),
    ("extra", "0.125"),
    ("native", 1),
    ("rings", 1),
    ("limit", 5),
]:
    old = node.evalParm(k)
    node.parm(k).set(value)
    blocked(k)
    node.parm(k).set(old)
attributes(weight=0.5)
blocked("mask")
attributes(rest=0.3)
blocked("rest")
attributes()
reverse = obj.createNode("reverse")
reverse.setInput(0, cloth)
node.setInput(0, reverse)
blocked("topology")
node.setInput(0, cloth)
fps = hou.fps()
hou.setFps(30)
hou.setFrame(2)
blocked("fps")
hou.setFps(fps)
hou.setFrame(2)
body.parm("tx").setExpression("$FF/5")
blocked("collider")
body.parm("tx").setExpression("$FF/10")
valid(2, result["repaired"][4])
saved = hou.Geometry()
saved.merge(node.parm("clip").evalAsGeometry())
for key in ("repaired", "mask", "before", "after"):
    damaged = result.copy()
    damaged[key] = result[key].copy()
    damaged[key].flat[0] = np.nan
    try:
        m.pack(node, data, top, native, damaged, settings, identity)
    except hou.NodeError as exc:
        assert "non-finite" in str(exc)
    else:
        raise AssertionError(f"NaN accepted in {key}")
    assert node.parm("clip").evalAsGeometry().attribValue(
        "checksum"
    ) == saved.attribValue("checksum")

for tag in ("fix4", "speed4", "meta4", "report"):
    corrupt = hou.Geometry()
    corrupt.merge(saved)
    if tag == "report":
        corrupt.setGlobalAttribValue("report", "truncated")
    else:
        corrupt.setPointFloatAttribValuesFromString(tag, np.full_like(P[0], -3))
    node.parm("clip").set(corrupt)
    blocked("damaged")
    node.parm("clip").set(saved)

if all(identity.values()):

    def expect_failed_bake(reason):
        try:
            m.bake(node)
        except hou.NodeError as exc:
            assert reason in str(exc), exc
        else:
            raise AssertionError(f"Unexpected bake success: {reason}")
        assert node.parm("clip").evalAsGeometry().attribValue(
            "checksum"
        ) == saved.attribValue("checksum")

    # Optional fault injection using a separate Python, without running NeDO.
    if os.environ.get("AI_CLOTH_PYTHON"):
        node.setInput(1, None)
        expect_failed_bake("Connect cloth then collider")
        empty = obj.createNode("null")
        node.setInput(1, empty)
        expect_failed_bake("Input 2 at 1")
        node.setInput(1, body)
        rows = grid.parm("rows")
        old_rows = rows.eval()
        rows.setExpression(f"{old_rows} + ($FF >= 2)")
        expect_failed_bake("topology changes at frame 2")
        rows.deleteAllKeyframes()
        rows.set(old_rows)
        with patch.dict(
            os.environ, {"AI_CLOTH_NEDO": str(root / "build/missing_model")}
        ):
            expect_failed_bake("Missing NeDO")
        node.parm("weight").set("bad_attribute")
        expect_failed_bake("bad_attribute")
        node.parm("weight").set("paint")
        worker = node.evalParm("worker")
        for script, reason in [
            ("raise SystemExit(7)", "exited with code 7"),
            ("pass", "produced no output"),
            (
                "import sys; from pathlib import Path; Path(sys.argv[2]).write_bytes(b'bad')",
                "Unreadable repair result",
            ),
        ]:
            with TemporaryDirectory(dir=root) as tmp:
                path = Path(tmp) / "worker.py"
                path.write_text(script, encoding="ascii")
                try:
                    node.parm("worker").set(path.as_posix())
                    expect_failed_bake(reason)
                finally:
                    node.parm("worker").set(worker)
        m.verify(node)
        valid(2, result["repaired"][4])
        print("Worker fault injection and previous clip recovery passed")

    # A different frame was damaged. Full verification must still refuse export.
    corrupt = hou.Geometry()
    corrupt.merge(saved)
    corrupt.setPointFloatAttribValuesFromString("fix8", np.zeros_like(P[0]))
    node.parm("clip").set(corrupt)
    try:
        m.verify(node)
    except hou.NodeError as exc:
        assert "damaged sample at 3" in str(exc)
    else:
        raise AssertionError("Entire-clip verification missed a damaged sample")
    node.parm("delivery").set(1)
    blocked("damaged sample at 3")
    node.parm("clip").set(saved)
    attributes(late=1)
    node.parm("delivery").set(1)
    blocked("cloth at 3")
    attributes()
    valid(2, result["repaired"][4])
    result["pairs"][0, 1] = 1
    m.pack(node, data, top, native, result, settings, identity)
    blocked("Unresolved")
    node.parm("delivery").set(0)
    valid(2, result["repaired"][4])
    assert node.geometry().attribValue("unresolved_samples") == 1
print(
    "HDA playback, interpolation times, stale settings/geometry, and pass-through passed"
)
