"""Headless Solver 0.3 integration checks with synthetic inputs and a fake GPU result."""

import json
import sys
from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
lib = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else root / "build/node-houdini_Bilingual_0_3.hda"
)
hou.hda.installFile(lib.resolve().as_posix())
hou.setFps(30)
hou.setFrame(1)
obj = hou.node("/obj").createNode("geo")
node = obj.createNode("aic::cloth_solver_bilingual::0.3", exact_type_name=True)
assert node.type().maxNumInputs() == 4 and node.type().maxNumOutputs() == 2
node.setParms(
    {"first": 1, "last": 3, "db": 1, "attach_ke": 1000, "require_rest": 1, "alt": 1}
)
grid = obj.createNode("grid")
grid.setParms({"rows": 3, "cols": 3, "sizex": 0.2, "sizey": 0.2})
cloth = obj.createNode("attribwrangle")
cloth.setInput(0, grid)
node.setInput(0, cloth)
box = obj.createNode("box")
box.parm("ty").set(-0.75)
node.setInput(1, box)
m = node.hdaModule()
s = m.sim_settings(node)


def reject(text, action):
    try:
        action()
    except hou.NodeError as exc:
        assert text in str(exc), exc
    else:
        raise AssertionError(text)


def sample():
    return m.sim_sample(node, s, None)


reject("Missing rest", sample)
cloth.parm("snippet").set("v@rest=@P;")
reject("attach point group", sample)
snippet = "v@rest=@P; i@group_attach = @ptnum == 1;"
cloth.parm("snippet").set(snippet)
reject("input 4", sample)
other = obj.createNode("xform")
other.setInput(0, box)
other.parm("tx").set(0.1)
node.setInput(3, other)
reject("same order", sample)
other.parm("tx").set(0)
data, sources = sample()
assert data["attach_ids"].tolist() == [1]
np.testing.assert_array_equal(data["body_faces"], data["collision_faces"])
report = {
    "device": "synthetic",
    "frames": 3,
    "steps": 2 * s["substeps"],
    "alignment": m.aligned_options(s),
    "options": m.solver_options(s),
}
result = {key: np.repeat(data[key][None], 3, axis=0) for key in ("P", "v")}
result["P"][1:, :, 1] -= 0.01


def store():
    result["log"] = json.dumps(report)
    with hou.InterruptableOperation("Test") as op:
        m.sim_store(node, s, sources, data, result, None, op)


reject("Invalid deformable body", store)
result["body"] = np.repeat(data["body"][:1], 3, axis=0)
result["body"][1:, :, 0] += 0.05
store()
bank = node.parm("clip").evalAsGeometry()
header = m.sim_header(node, bank, s)
for i in range(3):
    for body, key in ((False, "P"), (True, "body")):
        positions, _ = m.sim_frame(bank, header, i, body)
        np.testing.assert_array_equal(positions, result[key][i])
    m.sim_validate_frame(node, header, i)
for i, key in enumerate(("P", "body")):
    out = obj.createNode("null")
    out.setInput(0, node, i)
    geo = out.geometryAtFrame(1.5)
    assert geo and geo.attribValue("sim_interpolated") == 1
    np.testing.assert_allclose(m.buf(geo), result[key][:2].mean(axis=0), atol=1e-6)
report["stretched_checks"] = 1
reject("Previous cache retained", store)
assert node.parm("clip").evalAsGeometry().attribValue("checksum") == bank.attribValue(
    "checksum"
)
cloth.parm("snippet").set(snippet.replace("== 1", "== 2"))
reject("Attachment or collision", lambda: m.sim_validate_frame(node, header, 1))
node.parm("rings").set(s["rings"] + 1)
reject("settings changed", lambda: m.sim_header(node, bank, m.sim_settings(node)))
print(
    "Solver 0.3 attachment, collision topology, joint playback and stale cache checks passed"
)
