"""Run with Houdini 22 hython on synthetic files only."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_examples import fixture

assert not hou.isUIAvailable()
default = Path(__file__).resolve().parents[1] / "build/node-houdini_NeDO_Examples_0_1.hda"
asset = Path(sys.argv[1]) if len(sys.argv) > 1 else default
hou.hda.installFile(asset.resolve().as_posix())
obj = hou.node("/obj").createNode("geo")
node = obj.createNode("aic::nedo_examples::0.1")
preview, surface, body = [obj.createNode("null") for _ in range(3)]
for i, out in enumerate((preview, surface, body)):
    out.setInput(0, node, i)


def points(sop, frame):
    g = sop.geometryAtFrame(frame)
    assert g is not None, node.node("READ_NEDO").errors()
    return np.frombuffer(
        g.pointFloatAttribValuesAsString("P"), dtype=np.float32
    ).reshape(-1, 3)


with TemporaryDirectory() as temp:
    root = Path(temp)
    original = fixture(root / "sphere")
    other = fixture(root / "comparison/sphere", offset=0.125)
    node.setParms(
        {
            "example": "sphere",
            "first": 1001,
            "directory": root.as_posix(),
            "reference": (root / "comparison").as_posix(),
        }
    )
    node.parm("fit").pressButton()
    assert hou.fps() == 10 and list(hou.playbar.frameRange()) == [1001, 1004]
    np.testing.assert_array_equal(points(surface, 1002), original["positions"][1])
    np.testing.assert_array_equal(points(body, 1002), original["body_positions"][1])
    np.testing.assert_array_equal(points(surface, 1004), original["positions"][-1])
    assert preview.geometryAtFrame(1003.25).attribValue("nedo_interpolated") == 1
    assert points(surface, 1003.25)[0, 2] == 2.25
    node.parm("edge").pressButton()
    assert hou.frame() == 1002.5
    node.parm("depth").pressButton()
    assert hou.frame() == 1003.5
    node.parm("view").set(1)
    np.testing.assert_array_equal(points(surface, 1002), other["positions"][1])
    node.parm("view").set(2)
    assert preview.geometryAtFrame(1002).attribValue("nedo_rms_mm") == 125
    assert preview.geometryAtFrame(1001).attribValue("nedo_max_mm") == 0
    node.parm("reset").pressButton()
    assert node.evalParm("view") == 0
    assert not (root / "runs").exists()
    assert preview.geometryAtFrame(1002).findPointAttrib("nedo_delta_mm") is None
    assert not node.errors()
print("NeDO example player and comparison checks passed")
