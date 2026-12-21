"""Build a native Point Deform wrapper with two-input rest capture."""

import argparse
import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.ui.deform import parameters
from ai_cloth.ui.ports import label_ports


def build(path, *, animation_mask=False):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython and an unused HDA path")
    path.parent.mkdir(parents=True, exist_ok=True)
    base = ROOT / "src/ai_cloth/houdini"
    code = "\n\n".join(
        (base / (key + ".py")).read_text(encoding="utf8")
        for key in ("geometry", "proxy", "deform")
    )
    compile(code, "DeformModule", "exec")
    sub = hou.node("/obj").createNode("geo").createNode("subnet")
    interface = parameters(animation_mask=animation_mask)
    sub.setParmTemplateGroup(interface)
    original, lattice, animated = sub.indirectInputs()[:3]

    def stage(kind, name, *inputs):
        n = sub.createNode(kind, name)
        for i, src in enumerate(inputs):
            n.setInput(i, src)
        return n

    garment = stage("timeshift", "ORIGINAL_REST", original)
    rest = stage("timeshift", "LATTICE_REST", lattice)
    for hold in (rest, garment):
        hold.parm("frame").setExpression('ch("../restframe")')
    live = stage("switch", "ANIMATED_LATTICE", lattice, animated)
    live.parm("input").setExpression('strlen(opinputpath("..",2)) > 0')
    check = stage("python", "CHECK_LATTICE", live)
    for i, (name, source) in enumerate(
        [("INDEX_REST", rest), ("INDEX_LIVE", live)], start=1
    ):
        ix = stage("attribwrangle", name, source)
        ix.parm("class").set("primitive")
        ix.parm("snippet").set((base / "index.vfl").read_text(encoding="utf8"))
        check.setInput(i, ix)
    check.parm("python").set("hou.pwd().parent().hdaModule().check_lattice(hou.pwd())")
    deform = stage("pointdeform", "TRANSFER", garment, rest, check)
    for key in ("radius", "minpt", "maxpt", "rigidprojection"):
        deform.parm(key).setExpression(f'ch("../{key}")')
    deform.parm("pieceattrib").setExpression('chs("../pieceattrib")')
    output = deform
    if animation_mask:
        mask = stage("python", "PRESERVE_ANIMATION", deform)
        for i, (name, source) in enumerate(
            [("INDEX_ORIGINAL_REST", garment), ("INDEX_ORIGINAL_LIVE", original)],
            start=1,
        ):
            ix = stage("attribwrangle", name, source)
            ix.parm("class").set("primitive")
            ix.parm("snippet").set((base / "index.vfl").read_text(encoding="utf8"))
            mask.setInput(i, ix)
        mask.parm("python").set(
            "hou.pwd().parent().hdaModule().preserve_animation(hou.pwd())"
        )
        output = stage("switch", "OPTIONAL_ANIMATION", deform, mask)
        output.parm("input").setExpression('strlen(chs("../animmask")) > 0')
    output.setDisplayFlag(True)
    output.setRenderFlag(True)
    sub.layoutChildren()
    asset = sub.createDigitalAsset(
        name="aic::cloth_deform::0.2" if animation_mask else "aic::cloth_deform::0.1",
        description="node-houdini Deform | Animation Mask"
        if animation_mask
        else "node-houdini Deform | Transfer",
        min_num_inputs=2,
        max_num_inputs=3,
        hda_file_name=path.as_posix(),
    )
    definition = asset.type().definition()
    definition.setParmTemplateGroup(interface)
    label_ports(
        definition,
        ["Original Garment", "Solved or Rest Proxy", "Animated Proxy (Optional)"],
        ["Deformed Garment"],
    )
    definition.addSection("PythonModule", code)
    definition.setExtraFileOption("PythonModule/IsPython", True)
    definition.addSection(
        "Help",
        """= node-houdini Deform =

Connect the original garment to input 1 and the solved proxy to input 2.
The node freezes both at Rest Frame and transfers animated motion from
input 2. Connect a separate animated proxy to input 3 to use input 2
only as the rest lattice, following the native Point Deform input order.

Use Mean Rest Edge Length sets a starting radius from the rest lattice.
Inspect layered pieces and borders after transfer. Smaller radii can
reduce cross-panel influence while introducing new local distortion.
"""
        + (
            """
Animation Weight reads a float point attribute on the original at Rest Frame.
Leave blank for full transfer. Use stable triangle or quad connectivity on
input 1 with weights from 0 (proxy) to 1 (current input 1 position).
Remove protected regions from the solver mesh separately. This option only
changes positions after transfer. Recompute normals and velocities downstream.
"""
            if animation_mask
            else ""
        ),
    )
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--animation-mask", action="store_true")
    args = parser.parse_args()
    version = "0_2" if args.animation_mask else "0_1"
    path = args.output or ROOT / f"build/node-houdini_Deform_{version}.hda"
    build(path.resolve(), animation_mask=args.animation_mask)
