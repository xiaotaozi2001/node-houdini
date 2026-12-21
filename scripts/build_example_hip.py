"""Create a portable example player with an embedded SOP and external caches."""

import argparse
import os
import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.examples.catalog import CASES


def hip_relative(path, hip):
    try:
        relative = os.path.relpath(path.resolve(), hip.parent)
    except ValueError:
        return path.resolve().as_posix()
    return "$HIP/" + Path(relative).as_posix()


def build(hip, hda, cache, case):
    if (
        hou.isUIAvailable()
        or hip.exists()
        or not hou.hipFile.isNewFile()
        or hou.node("/obj").children()
    ):
        raise RuntimeError("Run in fresh hython and choose a new HIP file")
    hip.parent.mkdir(parents=True, exist_ok=True)
    hou.hipFile.setName(hip.as_posix())
    hou.hda.installFile(hda.as_posix())
    definition = next(
        d
        for d in hou.hda.definitionsInFile(hda.as_posix())
        if d.nodeTypeName()
        in ("aic::nedo_examples::0.1", "aic::nedo_examples_bilingual::0.1")
    )
    example_type = definition.nodeTypeName()
    definition.copyToHDAFile("Embedded")
    hou.hda.installFile("Embedded")
    obj = hou.node("/obj").createNode("geo", "NEDO_GPU")
    node = obj.createNode(example_type, "NEDO_EXAMPLES", exact_type_name=True)
    node.setColor(hou.Color((0.1, 0.55, 0.47)))
    node.setParms(
        {
            "example": case,
            "directory": hip_relative(cache, hip),
            "reference": hip_relative(cache.parent / "NeDO_GPU_Repeat", hip),
            "upstream": hip_relative(
                Path(os.environ.get("AI_CLOTH_NEDO", ROOT / "third_party/nedo")), hip
            ),
        }
    )
    if os.environ.get("AI_CLOTH_GPU_PYTHON"):
        node.parm("interpreter").set(Path(os.environ["AI_CLOTH_GPU_PYTHON"]).as_posix())
    for i, name in enumerate(("PREVIEW", "OUT_SURFACE", "OUT_BODY")):
        out = obj.createNode("null", name)
        out.setInput(0, node, i)
        out.setPosition(hou.Vector2((i * 3 - 3, -2)))
        out.setColor(
            hou.Color(((0.26, 0.48, 0.66), (0.1, 0.65, 0.54), (0.51, 0.51, 0.56))[i])
        )
        if not i:
            out.setDisplayFlag(True)
            out.setRenderFlag(True)
    obj.setDisplayFlag(True)
    node.setCurrent(True, clear_all_selected=True)
    if (cache / case / "result.json").is_file():
        node.hdaModule().example_fit(node)
        if obj.displayNode().geometry() is None or node.errors():
            raise RuntimeError(str(node.node("READ_NEDO").errors()))
    hou.hipFile.save(hip.as_posix())
    print(hip)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hip", type=Path)
    parser.add_argument("--hda", type=Path)
    parser.add_argument(
        "--bilingual",
        action="store_true",
        help="Use the Chinese/English library and a separate HIP file",
    )
    parser.add_argument("--cache", type=Path, default=ROOT / "build/NeDO_Official")
    parser.add_argument("--case", choices=CASES, default="two-layers")
    args = parser.parse_args()
    name = (
        "node-houdini_NeDO_GPU_Bilingual.hip" if args.bilingual else "node-houdini_NeDO_GPU.hip"
    )
    library = (
        "node-houdini_Bilingual.hda" if args.bilingual else "node-houdini_NeDO_Examples_0_1.hda"
    )
    hip = args.hip or ROOT / "build" / name
    hda = args.hda or ROOT / "build" / library
    build(hip.resolve(), hda.resolve(), args.cache.resolve(), args.case)
