"""Build a new HIP from source garment/body inputs and bake using the custom Solver."""

import argparse
import os
import sys
from pathlib import Path

import hou
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.alignment.options import CLOTH_PRESETS
from ai_cloth.houdini.case_geometry import inputs


def display(parent, node):
    merge = parent.createNode("merge", "PREVIEW")
    merge.setPosition(hou.Vector2(0, -2))
    for i, label in enumerate(("OUT_CLOTH", "OUT_BODY")):
        out = parent.createNode("null", label)
        out.setInput(0, node, i)
        out.setPosition(hou.Vector2(4 * i - 2, 0))
        color = parent.createNode("attribwrangle", "COLOR_" + label[4:])
        color.setInput(0, out)
        color.parm("class").set("point")
        color.parm("snippet").set(
            "@Cd = set(0.46,0.52,0.64);"
            if i
            else "vector palette[] = array({0.04,0.62,0.53},{0.14,0.32,0.78},{0.96,0.36,0.16}); @Cd = palette[i@component_id % 3];"
        )
        color.setPosition(hou.Vector2(4 * i - 2, -1))
        merge.setInput(i, color)
    merge.setDisplayFlag(True)
    merge.setRenderFlag(True)
    parent.setDisplayFlag(True)
    node.setCurrent(True, clear_all_selected=True)
    return merge


def build(hip, hda, case, limit=None, bake=True, warn=False):
    if (
        hou.isUIAvailable()
        or hip.exists()
        or not hou.hipFile.isNewFile()
        or hou.node("/obj").children()
    ):
        raise RuntimeError("Use a fresh hython process and a new HIP path")
    upstream = Path(
        os.environ.get("AI_CLOTH_NEDO", ROOT / "third_party/nedo")
    ).resolve()
    source = upstream.parent / "nedo-examples" / case
    hip.parent.mkdir(parents=True, exist_ok=True)
    hou.hipFile.setName(hip.as_posix())
    hou.hda.installFile(hda.as_posix())
    definition = next(
        d
        for d in hou.hda.definitionsInFile(hda.as_posix())
        if d.nodeTypeName()
        in (
            "aic::cloth_solver_bilingual::0.5",
            "aic::cloth_solver_bilingual::0.4",
            "aic::cloth_solver_bilingual::0.3",
        )
    )
    definition.copyToHDAFile("Embedded")
    hou.hda.installFile("Embedded")
    parent = hou.node("/obj").createNode("geo", "AI_CLOTH")
    node = parent.createNode(definition.nodeTypeName(), "SOLVER", exact_type_name=True)
    node.setPosition(hou.Vector2(0, 2))
    node.setColor(hou.Color((0.1, 0.55, 0.47)))
    with (
        np.load(source / "garment.npz", allow_pickle=False) as garment,
        np.load(source / "body.npz", allow_pickle=False) as body,
    ):
        times = body["timestamps"]
        frames = len(times) if limit is None else limit
        if not 2 <= frames <= len(times):
            raise ValueError("Invalid frame count")
        fps = round(1 / (times[1] - times[0]), 6)
        if not np.allclose(
            times[:frames] - times[0], np.arange(frames) / fps, atol=1e-7, rtol=0
        ):
            raise ValueError("This builder requires regularly sampled input animation")
        hou.setFps(fps)
        hou.playbar.setFrameRange(1, frames)
        hou.playbar.setPlaybackRange(1, frames)
        hou.setFrame(1)
        for i, src in enumerate(inputs(parent, source, garment, body, frames)):
            if src is not None:
                node.setInput(i, src)
    node.setParms(
        {
            "profile": node.parm("profile").menuItems().index(case),
            "first": 1,
            "last": frames,
            "warn_stretch": int(warn),
            "interpreter": Path(os.environ["AI_CLOTH_GPU_PYTHON"]).as_posix(),
            "worker": (ROOT / "scripts/simulate_aligned.py").as_posix(),
        }
    )
    m = node.hdaModule()
    m.sim_profile(node)
    preview = display(parent, node)
    if bake:
        m.sim_bake(node)
        m.sim_verify(node)
        for f in [1, frames / 2 + 0.5, frames]:
            if preview.geometryAtFrame(f) is None or preview.errors():
                raise RuntimeError(
                    str([s.errors() for s in parent.children() if s.errors()])
                )
    hou.hipFile.save(hip.as_posix())
    print(hip, flush=True)
    return node


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=[c for c in CLOTH_PRESETS if c != "sphere"])
    parser.add_argument(
        "--hda", type=Path, default=ROOT / "build/node-houdini_Live_0_4.hda"
    )
    parser.add_argument("--hip", type=Path)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--no-bake", action="store_true")
    parser.add_argument("--warn-stretch", action="store_true")
    args = parser.parse_args()
    dest = args.hip or ROOT / "build" / ("node-houdini_Live_" + args.case + ".hip")
    build(
        dest.resolve(),
        args.hda.resolve(),
        args.case,
        args.frames,
        not args.no_bake,
        args.warn_stretch,
    )
