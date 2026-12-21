"""Build the standalone Inspect SOP with embedded display and scan callbacks."""

import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.ui.inspect_parameters import parameters


def build(path):
    build_indexed(
        path,
        "inspect_cache",
        "inspect_playback",
        "aic::cloth_inspect::0.1",
        "node-houdini Inspect | Contacts",
        parameters,
    )


def build_indexed(
    path, cache, playback, name, description, interface, extra=(), *, reference=False
):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Run headless hython with an unused output path")
    path.parent.mkdir(parents=True, exist_ok=True)
    base = ROOT / "src/ai_cloth/houdini"
    code = "\n\n".join(
        (base / (m + ".py")).read_text(encoding="utf8")
        for m in ("geometry", "integrity", "timeline", "sim_process", cache, *extra)
    )
    compile(code, "InspectorModule", "exec")
    sub = hou.node("/obj").createNode("geo").createNode("subnet")
    view = sub.createNode("python", "SHOW_CONTACTS")
    view.setInput(0, sub.indirectInputs()[0])
    ports = ("CLOTH", "BODY", "REFERENCE") if reference else ("CLOTH", "BODY")
    for port, key in enumerate(ports):
        ix = sub.createNode("attribwrangle", "INDEX_" + key)
        ix.setInput(0, sub.indirectInputs()[port])
        ix.parm("class").set("primitive")
        ix.parm("snippet").set((base / "index.vfl").read_text(encoding="utf8"))
        view.setInput(port + 1, ix)
    view.parm("python").set((base / (playback + ".py")).read_text(encoding="utf8"))
    view.setDisplayFlag(True)
    view.setRenderFlag(True)
    sub.layoutChildren()
    asset = sub.createDigitalAsset(
        name=name,
        description=description,
        min_num_inputs=2,
        max_num_inputs=len(ports),
        hda_file_name=path.as_posix(),
    )
    definition = asset.type().definition()
    definition.setParmTemplateGroup(interface())
    definition.addSection("PythonModule", code)
    definition.setExtraFileOption("PythonModule/IsPython", True)
    print(path)
    return asset


if __name__ == "__main__":
    build(
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else ROOT / "build/node-houdini_Inspect_0_1.hda"
    )
