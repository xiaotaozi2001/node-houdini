"""Build the independent GPU Solver HDA in a clean Houdini process."""

import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.ui.alignment import aligned_parameters
from ai_cloth.ui.ports import label_ports
from ai_cloth.ui.solver import solver_parameters


def build(
    path, *, aligned=False, live=False, layered=False, materials=False, installed=False
):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython and an unused HDA path")
    path.parent.mkdir(parents=True, exist_ok=True)
    package = ROOT / "src/ai_cloth"
    h = package / "houdini"
    modules = [package / "solver/settings.py", package / "solver/stitches.py"] + [
        h / f"{k}.py"
        for k in (
            "geometry",
            "timeline",
            "sim_stitches",
            "integrity",
            "sim_inputs",
            "sim_process",
            "sim_cache",
            "sim_controller",
        )
    ]
    if aligned:
        modules.extend(
            [
                package / "alignment/options.py",
                package / "alignment/seams.py",
                h / "sim_alignment.py",
            ]
        )
    if live:
        if not aligned:
            raise ValueError("Live inputs require the aligned solver")
        modules.append(h / "live_solver.py")
    if layered:
        if not live:
            raise ValueError("Garment layers require live inputs")
        modules.extend(
            [
                package / "core/garments.py",
                package / "core/fabrics.py",
                package / "layers/layout.py",
                h / "layer_data.py",
                h / "sim_garments.py",
                h / "garment_layers.py",
                h / "layer_check.py",
            ]
        )
    if installed:
        if not materials or not layered:
            raise ValueError("The installed Solver requires layered material inputs")
        modules.extend([package / "runtime/contract.py", h / "installed.py"])
    code = "\n\n".join(p.read_text(encoding="utf8") for p in modules)
    if layered:
        schemas = (
            "(GARMENT_SCHEMA, FABRIC_SCHEMA)" if materials else "(GARMENT_SCHEMA,)"
        )
        code += f"\nSUPPORTED_SCHEMAS = {schemas}\n"
    compile(code, "SolverModule", "exec")
    parent = hou.node("/obj").createNode("geo")
    sub = parent.createNode("subnet")
    cloth, body = sub.indirectInputs()[:2]
    if layered:

        def polygons(src, key):
            convert = sub.createNode("python", "POLYGONS_" + key)
            convert.setInput(0, src)
            convert.parm("python").set(
                "n = hou.pwd()\nn.parent().hdaModule().unpack_soups(n.geometry())"
            )
            return convert

        cloth, body = polygons(cloth, "CLOTH"), polygons(body, "BODY")
        index = sub.createNode("attribwrangle", "SOURCE_FACES")
        index.setInput(0, cloth)
        index.parm("class").set("primitive")
        index.parm("snippet").set((h / "index.vfl").read_text(encoding="utf8"))
        cloth = sub.createNode("python", "PREPARE_LAYERS")
        cloth.setInput(0, index)
        cloth.parm("python").set(
            "n = hou.pwd()\nn.parent().hdaModule().prepare_layers(n.parent(), n.geometry())"
        )
    player = sub.createNode("python", "READ_SIMULATION")
    player.setInput(0, cloth)
    # Mark playback dirty when the optional animated collision input changes.
    player.setInput(1, body)
    player.setInput(2, sub.indirectInputs()[2])
    player.parm("python").set((h / "sim_playback.py").read_text(encoding="utf8"))
    second = body
    if aligned:
        alt = sub.indirectInputs()[3]
        player.setInput(3, alt)
        index = sub.createNode("attribwrangle", "INDEX_ALT")
        index.setInput(0, alt)
        index.parm("class").set("primitive")
        index.parm("snippet").set((h / "index.vfl").read_text(encoding="utf8"))
        second = sub.createNode("python", "READ_COUPLED_BODY")
        for i, source in enumerate([body, cloth, sub.indirectInputs()[2], alt]):
            second.setInput(i, source)
        second.parm("python").set((h / "sim_playback.py").read_text(encoding="utf8"))
    for port, (src, name) in enumerate([(cloth, "CLOTH"), (body, "BODY")]):
        ix = sub.createNode("attribwrangle", "INDEX_" + name)
        ix.setInput(0, src)
        ix.parm("class").set("primitive")
        ix.parm("snippet").set((h / "index.vfl").read_text(encoding="utf8"))
        out = sub.createNode("output", "OUT_" + name)
        out.parm("outputidx").set(port)
        out.setInput(0, second if port else player)
    sub.layoutChildren()
    player.setDisplayFlag(True)
    player.setRenderFlag(True)
    asset = sub.createDigitalAsset(
        name=("aic::cloth_solver::0.5" if layered else "aic::cloth_solver::0.4")
        if live
        else ("aic::cloth_solver::0.3" if aligned else "aic::cloth_solver::0.2"),
        description="node-houdini Solver | NeDO GPU",
        min_num_inputs=1,
        max_num_inputs=4 if aligned else 3,
        hda_file_name=path.as_posix(),
    )
    definition = asset.type().definition()
    definition.setMaxNumOutputs(2)
    definition.setParmTemplateGroup(
        aligned_parameters(live=live, layered=layered, materials=materials)
        if aligned
        else solver_parameters()
    )
    if aligned:
        label_ports(
            definition,
            ["Cloth", "Animated Body", "Stitches", "Alternate Collision Faces"],
            ["Cloth", "Body"],
        )
        definition.addSection(
            "Help",
            """= node-houdini Solver =

Apply YAML Parameters loads settings from the selected NeDO example without
loading any example geometry or changing the scene frame rate.
Input 1 takes rest, v, component_id, pin and attach. Paint an attach point
group for nearest-triangle binding. Optionally provide attach_tri (int3),
attach_bary and attach_offset (float3). Never attach and pin the same point.
Input 2 takes a closed collider. Use input 3 for seams. Input 4 can change
collision faces while retaining input 2 point order. With Deformable Body,
output 2 shows the solved body. Check sim_stretched_checks after a bake.

选择预设并应用参数。输入 1 为衣服，输入 2 为闭合碰撞体，输入 3 为缝合线。
用 attach 点组指定附着点，人体附着刚度大于零时自动绑定到最近三角面。
输入 4 可提供另一套闭合碰撞面。可变形碰撞体解算后请使用输出 2 复查。
""",
        )
    if layered:
        help_section = definition.sections()["Help"]
        help_section.setContents(
            help_section.contents().replace("Apply YAML Parameters", "Apply Preset")
            + """
== Custom garments / 自有模型 ==

Merge all garments into input 1. Auto reads a layer attribute, path, name or connected
pieces. Panels in one garment can share a layer. Choose Layer Attribute or Primitive
Groups to set an explicit order. Check Initial Intersections before baking.

衣服合并后接入输入 1。每层可包括多个衣片，使用相同的整数或字符串 layer。
自动模式依次读取指定属性、path、name、连通块。层序不会改变实际穿着位置。
复制叠层使用面方向。烘焙前检查首帧穿插。人体和修复节点可省略。
"""
        )
    definition.addSection("PythonModule", code)
    definition.setExtraFileOption("PythonModule/IsPython", True)
    assert asset.parm("clip") and callable(asset.hdaModule().sim_bake)
    print(path)


if __name__ == "__main__":
    build(
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else ROOT / "build/node-houdini_Solver_0_2.hda"
    )
