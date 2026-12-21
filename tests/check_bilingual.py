"""Exercise each bilingual HDA with headless Houdini, including HIP persistence."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_examples import fixture

assert not hou.isUIAvailable()
root = Path(__file__).resolve().parents[1]
library = (
    Path(sys.argv[1]) if len(sys.argv) > 1 else root / "build/node-houdini_Bilingual.hda"
)
hou.hda.installFile(library.resolve().as_posix())
obj = hou.node("/obj").createNode("geo", "BILINGUAL")
controls = {
    "cloth_prepare": ("targetsize", "目标边长 (m)", "Target Edge Length (m)"),
    "cloth_collider": ("fill", "封闭边界环", "Fill Boundary Loops"),
    "cloth_deform": ("radius", "捕获半径 (m)", "Capture Radius (m)"),
    "cloth_solver": ("body_mm", "碰撞体接触半径 (mm)", "Body Contact Radius (mm)"),
    "cloth_inspect": ("review", "问题汇总", "Issue Summary"),
    "garment_repair": ("bake", "烘焙修复", "Bake Repair"),
    "nedo_examples": ("example", "NeDO 案例", "NeDO Example"),
}


def switch(node, lang):
    node.parm("language").set(lang)
    node.parm("language").pressButton()


def check_labels(node, lang):
    parm, zh, en = controls[node.name()]
    assert node.parm(parm).parmTemplate().label() == (zh, en)[lang]
    assert node.parm("language").evalAsString() == ("zh", "en")[lang]
    assert node.matchesCurrentDefinition()


def check_all():
    for definition in hou.hda.definitionsInFile(library.resolve().as_posix()):
        name = definition.nodeTypeName().split("::")[1].removesuffix("_bilingual")
        node = obj.createNode(definition.nodeTypeName(), name)
        assert all(" / " in port for port in node.inputLabels() + node.outputLabels())
        check_labels(node, 0)
        original = [p.name() for p in node.parms()]
        if node.parm("clip"):
            geo = hou.Geometry()
            geo.createPoint().setPosition((3, 2, 1))
            node.parm("clip").set(geo)
        for lang in (1, 0, 1):
            switch(node, lang)
            check_labels(node, lang)
            assert [p.name() for p in node.parms()] == original
            if node.parm("clip"):
                assert tuple(
                    node.parm("clip").evalAsGeometry().point(0).position()
                ) == (3, 2, 1)
    assert {n.name() for n in obj.children()} == set(controls)


def check_examples(folder):
    node = obj.node("nedo_examples")
    sibling = obj.createNode(node.type().name())
    assert sibling.evalParm("language") == 0
    fixture(folder / "sphere")
    fixture(folder / "other/sphere", offset=0.125)
    node.setParms(
        {
            "directory": folder.as_posix(),
            "reference": (folder / "other").as_posix(),
            "example": "sphere",
            "view": 2,
            "first": 1001,
        }
    )
    node.parm("runs").set('{"ballet":"0123456789abcdef0123456789abcdef"}')
    node.parm("distance").setExpression("100 * 0.25", hou.exprLanguage.Hscript)
    node.parm("fit").pressButton()
    before = node.geometryAtFrame(1002).pointFloatAttribValues("P")
    for lang in (0, 1):
        switch(node, lang)
        assert (
            node.parm("example").menuLabels()[6]
            == ("球体 · 五层布料", "Sphere | Five Sheets")[lang]
        )
        assert node.evalParm("example") == "sphere" and node.evalParm("view") == 2
        assert node.evalParm("first") == 1001
        assert (
            node.evalParm("distance") == 25
            and node.parm("distance").expression() == "100 * 0.25"
        )
        assert "ballet" in node.evalParm("runs")
        assert node.parm("distance").parmTemplate().conditionals()
        g = node.geometryAtFrame(1002)
        np.testing.assert_array_equal(g.pointFloatAttribValues("P"), before)
        assert g.attribValue("nedo_rms_mm") == 125
        report = node.hdaModule().example_verify(node)
        assert report["samples"] == 4 and sibling.evalParm("language") == 0
        assert sibling.parm("example").parmTemplate().label() == "NeDO 案例"
    assert not (folder / "runs").exists()
    path = folder / "ui.hip"
    hou.hipFile.save(path.as_posix())
    hou.hipFile.load(path.as_posix(), suppress_save_prompt=True)
    for name in controls:
        check_labels(hou.node("/obj/BILINGUAL/" + name), 1)
    node = hou.node("/obj/BILINGUAL/nedo_examples")
    switch(node, 0)
    check_labels(node, 0)
    assert node.geometryAtFrame(1002).attribValue("nedo_rms_mm") == 125


check_all()
with TemporaryDirectory() as temp:
    check_examples(Path(temp))
print("All seven bilingual asset interfaces passed.")
