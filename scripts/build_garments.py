"""Build versioned garment HDAs without touching existing files."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
from build_bilingual import ROOT, localize
from build_live import build as build_live

from ai_cloth.ui.garments import GARMENT_PORTS, garment_parameters


def build_part(path, kind, *, materials=False):
    package = ROOT / "src/ai_cloth"
    h = package / "houdini"
    files = [
        package / "core/garments.py",
        package / "core/fabrics.py",
        h / "geometry.py",
        h / "integrity.py",
        h / "garment_io.py",
    ]
    if kind == "constraints":
        files.extend([package / "layers/layout.py", h / "garment_constraints.py"])
    else:
        files.append(h / "garment_pack.py")
    code = "\n\n".join(p.read_text(encoding="utf8") for p in files)
    code += (
        "\nASSET_SCHEMA = "
        + ("FABRIC_SCHEMA" if materials else "GARMENT_SCHEMA")
        + "\n"
    )
    compile(code, "GarmentModule", "exec")
    parent = hou.node("/obj").createNode("geo")
    sub = parent.createNode("subnet")
    title, inputs, outputs = GARMENT_PORTS[kind]
    mesh = sub.indirectInputs()[0]
    if kind == "constraints":
        index = sub.createNode("attribwrangle", "INDEX")
        index.setInput(0, mesh)
        index.parm("class").set("primitive")
        index.parm("snippet").set((h / "index.vfl").read_text(encoding="utf8"))
        mesh = index
    main = sub.createNode("python", kind.upper())
    main.setInput(0, mesh)
    if len(inputs) == 2:
        main.setInput(1, sub.indirectInputs()[1])
    function = {
        "constraints": "constrain",
        "pack": "pack_garment",
        "unpack": "unpack_garments",
    }[kind]
    main.parm("python").set(
        f"n = hou.pwd()\nm = n.parent().hdaModule()\nm.cook_garment(n, m.{function})"
    )
    for i in range(len(outputs)):
        source = main
        if i:
            source = sub.createNode("python", "STITCH_LINES")
            source.setInput(0, main)
            source.parm("python").set(
                f"n = hou.pwd()\nn.parent().hdaModule().draw_lines(n, {kind == 'constraints'})"
            )
        out = sub.createNode("output", f"OUT_{i}")
        out.parm("outputidx").set(i)
        out.setInput(0, source)
    sub.layoutChildren()
    main.setDisplayFlag(True)
    main.setRenderFlag(True)
    asset = sub.createDigitalAsset(
        name=f"aic::cloth_{kind}::0.1",
        description="node-houdini | " + title,
        hda_file_name=path.as_posix(),
        min_num_inputs=1,
        max_num_inputs=len(inputs),
    )
    definition = asset.type().definition()
    definition.setMaxNumOutputs(len(outputs))
    definition.setParmTemplateGroup(garment_parameters(kind, materials=materials))
    definition.addSection("PythonModule", code)
    definition.setExtraFileOption("PythonModule/IsPython", True)
    fabric_note = (
        "每件可覆盖面密度和弯曲刚度。拉伸、面积和摩擦共用全局值。\n"
        "Override density and bending per garment. Stretch, area and friction remain global."
        if materials
        else "各件共用解算器材质。Use one shared Solver material."
    )
    definition.addSection(
        "Help",
        f"""= node-houdini {kind.title()} =

{", ".join(inputs)} → {", ".join(outputs)}

每件衣服单独设 ID。两路输出接 Pack，再 Merge → Unpack，接 Solver 的第 1、3 口。
有附着时连接人体并设置正附着刚度。遮罩只控制开关。
{fabric_note}
缝线用开放线点属性 cloth_id 引用 local_id，三点线另设面属性 stitch_ratio。

Use a unique ID per garment. Wire both Constraints outputs
to Pack. Merge packages and send Unpack outputs to Solver inputs 1 and 3.
For attachment, connect the body and set positive attachment stiffness.
Use local_id or id on cloth points. With temporary IDs, review seam endpoints
and bind topology again after mesh edits. Masks are binary selectors.
""",
    )
    return parent


def build(path, *, materials=False):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython and a new library path")
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        library = Path(temp) / "joint.hda"
        build_live(library, layered=True, assembly=True, materials=materials)
        for kind, ports in GARMENT_PORTS.items():
            source = Path(temp) / (kind + ".hda")
            parent = build_part(source, kind, materials=materials)
            if materials:
                title, inputs, outputs = ports
                localize(
                    source,
                    library,
                    title + " 0.2",
                    inputs,
                    outputs,
                    target_version="0.2",
                )
            else:
                localize(source, library, *ports)
            parent.destroy()
            hou.hda.uninstallFile(source.as_posix())
        library.rename(path)
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--materials", action="store_true")
    parser.add_argument("output", type=Path, nargs="?")
    args = parser.parse_args()
    name = "node-houdini_Materials_M2.hda" if args.materials else "node-houdini_Garments_M1.hda"
    build((args.output or ROOT / "build" / name).resolve(), materials=args.materials)
