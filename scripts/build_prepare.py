"""Build node-houdini Prepare as a standalone two-output SOP."""

import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.ui.ports import label_ports
from ai_cloth.ui.prepare import parameters


def build(path):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython and an unused HDA path")
    path.parent.mkdir(parents=True, exist_ok=True)
    package = ROOT / "src/ai_cloth"
    modules = [
        "core/mesh.py",
        "houdini/geometry.py",
        "houdini/proxy.py",
        "houdini/prepare.py",
    ]
    code = "\n\n".join((package / key).read_text(encoding="utf8") for key in modules)
    compile(code, "PrepareModule", "exec")

    sub = hou.node("/obj").createNode("geo").createNode("subnet")
    sub.setParmTemplateGroup(parameters())
    original, external = sub.indirectInputs()[:2]

    def stage(kind, name, *inputs):
        node = sub.createNode(kind, name)
        for port, source in enumerate(inputs):
            node.setInput(port, source)
        return node

    work = stage("switch", "WORKING_MESH", original, external)
    work.parm("input").setExpression('strlen(opinputpath("..", 1)) > 0')
    rest = stage("timeshift", "REST_FRAME", work)
    rest.parm("frame").setExpression('ch("../restframe")')
    first = stage("switch", "STAGE_0", work, rest)
    first.parm("input").setExpression('ch("../freeze")')

    stages = [first]
    for i in range(1, 4):
        prior = stages[-1]
        cut = stage("blast", f"CUT_{i}", prior)
        cut.parm("grouptype").set("prims")
        cut.parm("group").setExpression(f'chs("../remove{i}")')
        # Blast with an empty group would delete the entire mesh.
        selected = stage("switch", f"STAGE_{i}", prior, cut)
        selected.parm("input").setExpression(f'strlen(chs("../remove{i}")) > 0')
        stages.append(selected)

    clean = stage("python", "CHECK_CUTS", stages[-1], *stages[:-1])
    clean.parm("python").set("hou.pwd().parent().hdaModule().check_cleanup(hou.pwd())")
    remesh = stage("remesh::2.0", "UNIFORM_MESH", clean)
    remesh.parm("targetsize").setExpression('ch("../targetsize")')
    proxy = stage("switch", "CHOOSE_MESH", clean, remesh)
    proxy.parm("input").setExpression('ch("../remesh")')
    index = stage("attribwrangle", "INDEX_PROXY", proxy)
    index.parm("class").set("primitive")
    index.parm("snippet").set(
        (package / "houdini/index.vfl").read_text(encoding="utf8")
    )
    result = stage("python", "REPORT", proxy, index, first, clean)
    result.parm("python").set("hou.pwd().parent().hdaModule().report_proxy(hou.pwd())")
    for i, (name, source) in enumerate(
        [("OUT_PROXY", result), ("OUT_ORIGINAL", original)]
    ):
        stage("output", name, source).parm("outputidx").set(i)
    sub.layoutChildren()
    result.setDisplayFlag(True)
    result.setRenderFlag(True)
    asset = sub.createDigitalAsset(
        name="aic::cloth_prepare::0.1",
        description="node-houdini Prepare | Simulation Mesh",
        min_num_inputs=1,
        max_num_inputs=2,
        hda_file_name=path.as_posix(),
    )
    definition = asset.type().definition()
    definition.setMaxNumOutputs(2)
    definition.setParmTemplateGroup(parameters())
    label_ports(
        definition,
        ["Original Garment", "Working Mesh (Optional)"],
        ["Simulation Surface", "Original Garment"],
    )
    definition.addSection("PythonModule", code)
    definition.setExtraFileOption("PythonModule/IsPython", True)
    definition.addSection(
        "Help",
        """= node-houdini Prepare =

Input 1 supplies the original garment. An optional mesh on input 2 replaces
the working surface only. Apply cleanup selections in order, from the
current stage. Paint constraints after Prepare, once the topology is final.

Output 1 is the simulation mesh. Its prep_* detail attributes count faces,
boundary and non-manifold edges and report edge lengths in scene units.
Output 2 preserves input 1 at the current frame, including its attributes.

For Point Deform, freeze output 2 at the simulation start. Connect the
simulation surface at rest and the solved surface to its other two inputs.
Use the mean edge length as a starting capture radius, then inspect the result.
""",
    )
    print(path)


if __name__ == "__main__":
    build(
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else ROOT / "build/node-houdini_Prepare_0_1.hda"
    )
