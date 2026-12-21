"""Hython integration checks, optionally exercising a real GPU via --gpu."""

import os
import sys
import tempfile
import time
from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
path = next(
    (Path(x) for x in sys.argv[1:] if not x.startswith("--")),
    root / "build/node-houdini_Solver_0_2.hda",
)
hou.hda.installFile(path.resolve().as_posix())
parent = hou.node("/obj").createNode("geo")
node = parent.createNode("aic::cloth_solver::0.2")
assert node.type().maxNumOutputs() == 2
node.setParms(
    dict(
        first=1001,
        last=1005,
        substeps=10,
        iterations=12,
        worker=(root / "scripts/simulate.py").as_posix(),
    )
)
grid = parent.createNode("grid")
grid.setParms(dict(rows=15, cols=15, sizex=0.35, sizey=0.35))
cloth = parent.createNode("attribwrangle")
cloth.setInput(0, grid)
snippet = """
v@rest = @P;
f@paint = @ptnum / 224.0;
v@uv = @P;
i@group_pin = @ptnum == 0 || @ptnum == 14;
@P.x += (@Frame-1001)*0.0005;
"""
cloth.parm("snippet").set(snippet)
node.setInput(0, cloth)
m = node.hdaModule()
hou.setFrame(1001)
hou.setFps(30)
s = m.sim_settings(node)
data, src = m.sim_sample(node, s, None)
assert data["targets"].shape == (5, 2, 3)
assert data["body"].shape == (5, 0, 3)
assert data["faces"].shape == (392, 3)
assert data["targets"][-1, 0, 0] > data["targets"][0, 0, 0]
collider = parent.createNode("box")
collider.parm("ty").setExpression("-0.7 + 0.001*($FF-1001)")
node.setInput(1, collider)
node.parm("native").set(1)
dense, _ = m.sim_sample(node, m.sim_settings(node), None)
assert dense["body"].shape == (41, 8, 3)
np.testing.assert_allclose(
    dense["body"][1, :, 1] - dense["body"][0, :, 1], 0.0001, atol=2e-7
)
node.setInput(1, None)
node.parm("native").set(0)
print("HDA sampling and input ports passed", flush=True)
if "--gpu" not in sys.argv:
    sys.exit(0)
node.parm("interpreter").set(os.environ["AI_CLOTH_GPU_PYTHON"])
node.parm("probe").pressButton()
for fps in (30, 24):
    hou.setFps(fps)
    hou.setFrame(1001)
    node.parm("substeps").set(10 if fps == 30 else 13)
    node.parm("last").set(1001 + fps)
    node.parm("bake").pressButton()
    m.sim_verify(node)
    bank = node.parm("clip").evalAsGeometry()
    header = m.sim_header(node, bank, m.sim_settings(node))
    assert header["report"]["frames"] == fps + 1
    for i in [fps, 1, fps // 2, 0, *range(fps + 1)]:
        x = node.geometryAtFrame(1001 + i)
        assert x and not node.errors(), node.errors()
        positions = m.buf(x)
        raw = cloth.geometryAtFrame(1001 + i)
        assert x.findPointAttrib("uv") and x.findPointAttrib("paint")
        np.testing.assert_array_equal(m.buf(x, "uv"), m.buf(raw, "uv"))
        assert len(x.findPointGroup("pin").points()) == 2
        np.testing.assert_allclose(
            positions[[0, 14]], m.buf(raw)[[0, 14]], rtol=0, atol=1.0e-4
        )
        assert abs(x.attribValue("sim_time") - i / fps) < 1.0e-6
        expected, v = m.sim_frame(bank, header, i)
        np.testing.assert_array_equal(positions, expected)
        np.testing.assert_array_equal(m.buf(x, "v"), v)
        if i == 2:
            assert positions[112, 1] < 0
    print("Verified free drape and animated pins at", fps, "fps", flush=True)
    if fps == 30:
        node.setInput(1, collider)
hou.setFrame(1003)


def reject(reason):
    try:
        node.cook(force=True)
    except hou.OperationFailed:
        pass
    assert reason in str(node.errors()), node.errors()


node.parm("density").set(0.3)
reject("settings changed")
node.parm("density").set(0.2)
collider.parm("ty").deleteAllKeyframes()
collider.parm("ty").set(-1.0)
reject("Collider changed")
collider.parm("ty").setExpression("-0.7 + 0.001*($FF-1001)")
node.cook(force=True)
assert not node.errors()
old = bank.attribValue("checksum")
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    worker = path / "cancel_probe.py"
    worker.write_text(
        "import time\nfrom pathlib import Path\n"
        "Path('started').touch()\ntime.sleep(1.5)\nPath('orphan').touch()\n",
        encoding="ascii",
    )

    class Cancelled(Exception):
        pass

    class Interrupt:
        def updateLongProgress(self, *args):
            if (path / "started").exists():
                raise Cancelled()

    previous = node.evalParm("worker")
    node.parm("worker").set(worker.as_posix())
    try:
        m.sim_process(node, Interrupt())
    except Cancelled:
        pass
    else:
        raise AssertionError("Worker did not cancel")
    finally:
        node.parm("worker").set(previous)
    time.sleep(1.75)
    assert not (path / "orphan").exists()
    assert old == node.parm("clip").evalAsGeometry().attribValue("checksum")
    print("Cancelled worker stopped, previous cache preserved")
grid.parm("rows").setExpression("15+($FF>=1002)")
try:
    m.sim_bake(node)
except hou.NodeError as exc:
    assert "topology changed" in str(exc)
else:
    raise AssertionError("Topology change accepted")
assert old == node.parm("clip").evalAsGeometry().attribValue("checksum")
grid.parm("rows").deleteAllKeyframes()
grid.parm("rows").set(15)
m.sim_verify(node)
corrupt = hou.Geometry()
corrupt.merge(bank)
corrupt.setPointFloatAttribValuesFromString("vel2", np.zeros_like(data["P"]))
node.parm("clip").set(corrupt)
reject("Damaged simulation sample")
node.parm("clear").pressButton()
assert not node.parm("clip").evalAsGeometry().findGlobalAttrib("manifest")
print("Stale inputs, cache damage, failed bake and reset passed")
