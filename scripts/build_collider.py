"""Build a standalone Houdini SOP for initial collider clearance and recovery."""

import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.ui.collider import parameters
from ai_cloth.ui.ports import label_ports


def choose(sub, name, plain, changed, condition):
    switch = sub.createNode("switch", name)
    switch.setInput(0, plain)
    switch.setInput(1, changed)
    switch.parm("input").setExpression(condition, hou.exprLanguage.Hscript)
    return switch


def build(path):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython and an unused HDA path")
    path.parent.mkdir(parents=True, exist_ok=True)
    base = ROOT / "src/ai_cloth"
    code = "\n\n".join(
        (base / (key + ".py")).read_text(encoding="utf8")
        for key in ("core/mesh", "houdini/geometry", "houdini/collider")
    )
    compile(code, "ColliderModule", "exec")
    sub = hou.node("/obj").createNode("geo").createNode("subnet")
    sub.setParmTemplateGroup(parameters())
    source = sub.createNode("null", "SOURCE")
    source.setInput(0, sub.indirectInputs()[0])
    current = source
    for slot in ("1", "2"):
        soft = sub.createNode("softxform", "SOFT_" + slot)
        soft.setInput(0, current)
        soft.parm("group").setExpression(f'chs("../group{slot}")')
        soft.parm("rad").setExpression(f'ch("../radius{slot}")')
        for axis in "xyz":
            soft.parm("t" + axis).setExpression(
                f'ch("../shift{slot}{axis}") * (1 - smooth($FF, ch("../start"), ch("../release")))'
            )
        current = choose(
            sub,
            "USE_" + slot,
            current,
            soft,
            f'strlen(chs("../group{slot}")) > 0 && $FF < ch("../release")',
        )
    fill = sub.createNode("polyfill", "CAP_BOUNDARIES")
    fill.setInput(0, current)
    fill.parm("fillmode").set("trifan")
    fill.parm("smoothtoggle").set(0)
    fill.parm("group").setExpression('chs("../boundary")')
    current = choose(sub, "USE_CAPS", current, fill, 'ch("../fill")')
    ix = sub.createNode("attribwrangle", "INDEX_BODY")
    ix.setInput(0, current)
    ix.parm("class").set("primitive")
    ix.parm("snippet").set((base / "houdini/index.vfl").read_text(encoding="utf8"))
    check = sub.createNode("python", "CHECK_COLLIDER")
    check.setInput(0, current)
    check.setInput(1, ix)
    check.setInput(2, source)
    check.parm("python").set("hou.pwd().parent().hdaModule().check_collider(hou.pwd())")
    for port, (key, src) in enumerate([("COLLIDER", check), ("ORIGINAL", source)]):
        out = sub.createNode("output", "OUT_" + key)
        out.parm("outputidx").set(port)
        out.setInput(0, src)
    check.setDisplayFlag(True)
    check.setRenderFlag(True)
    sub.layoutChildren()
    asset = sub.createDigitalAsset(
        name="aic::cloth_collider::0.1",
        description="node-houdini Collider | Settle",
        min_num_inputs=1,
        max_num_inputs=1,
        hda_file_name=path.as_posix(),
    )
    definition = asset.type().definition()
    definition.setMaxNumOutputs(2)
    definition.setParmTemplateGroup(parameters())
    label_ports(definition, ["Animated Body"], ["Collision Surface", "Original Body"])
    definition.addSection("PythonModule", code)
    definition.setExtraFileOption("PythonModule/IsPython", True)
    definition.addSection(
        "Help",
        """= node-houdini Collider =

Connect the collision mesh in metres. Choose points in either group and
offset them locally with Soft Transform. Empty groups are skipped.
Both offsets hold through the first specified frame and ease to zero by
the restore frame. The underlying animation continues throughout.

Output 1 supplies the collision mesh. Optional triangle fans close simple
open boundaries. Inspect their shape and check for intersections separately.
Output 2 always supplies the original input at the current frame.

Use separate shoulder point groups to create clearance for initial draping.
Verify the initial frame with Inspect before solving.
""",
    )
    print(path)


if __name__ == "__main__":
    build(
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else ROOT / "build/node-houdini_Collider_0_1.hda"
    )
