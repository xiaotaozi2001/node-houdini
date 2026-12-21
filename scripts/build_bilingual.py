"""Package the seven SOPs with independent Chinese and English parameter layouts."""

import importlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from ai_cloth.ui.language import bilingual_layout

GARMENT = "原始服装 / Original Garment"
BODY = "碰撞体 / Body"
CLOTH = "布料 / Cloth"
SURFACE = "解算网格 / Simulation Surface"
ASSETS = {
    "examples": ("NeDO GPU Examples · 案例", [], ["组合预览 / Preview", SURFACE, BODY]),
    "prepare": (
        "Prepare · 布料预处理",
        [GARMENT, "工作网格（可选） / Working Mesh (Optional)"],
        [SURFACE, GARMENT],
    ),
    "collider": (
        "Collider · 碰撞体",
        ["动画碰撞体 / Animated Body"],
        ["碰撞表面 / Collision Surface", "原始碰撞体 / Original Body"],
    ),
    "solver": (
        "Solver · NeDO GPU 解算",
        [
            CLOTH,
            "碰撞体（可选） / Body (Optional)",
            "缝合线（可选） / Stitches (Optional)",
        ],
        [CLOTH, BODY],
    ),
    "inspect": ("Inspect · 接触检查", [CLOTH, BODY], ["检查结果 / Inspection"]),
    "hda": ("Repair · 局部修复", [CLOTH, BODY], ["修复结果 / Repaired Cloth"]),
    "deform": (
        "Deform · 变形传递",
        [
            GARMENT,
            "解算或静止代理 / Solved or Rest Proxy",
            "动画代理（可选） / Animated Proxy (Optional)",
        ],
        ["变形服装 / Deformed Garment"],
    ),
}


def localize(source, library, title, inputs, outputs, *, target_version=None):
    (base,) = hou.hda.definitionsInFile(source.as_posix())
    namespace, name, version = base.nodeTypeName().split("::")
    name = f"{namespace}::{name}_bilingual::{target_version or version}"
    base.copyToHDAFile(library.as_posix(), name, "node-houdini | " + title)
    hou.hda.installFile(library.as_posix())
    definition = next(
        d
        for d in hou.hda.definitionsInFile(library.as_posix())
        if d.nodeTypeName() == name
    )
    bilingual_layout(definition, inputs, outputs)
    python = definition.sections()["PythonModule"]
    language = ROOT / "src/ai_cloth/houdini/language.py"
    python.setContents(python.contents() + "\n\n" + language.read_text(encoding="utf8"))
    definition.addSection(
        "OnCreated", "kwargs['node'].hdaModule().apply_language(kwargs['node'])"
    )
    definition.setExtraFileOption("OnCreated/IsPython", True)
    hou.hda.uninstallFile(library.as_posix())


def build(path, *, aligned=False):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Run in headless hython with a fresh HDA path")
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        library = Path(temp) / "bilingual.hda"
        for part, spec in ASSETS.items():
            file = Path(temp) / (part + ".hda")
            existing = set(hou.node("/obj").children())
            builder = importlib.import_module("build_" + part)
            if aligned and part == "solver":
                builder.build(file, aligned=True)
                title, inputs, outputs = spec
                spec = (
                    title + " 0.3",
                    [*inputs, "替代碰撞面 / Alternate Collision Faces"],
                    outputs,
                )
            else:
                builder.build(file)
            localize(file, library, *spec)
            for obj in set(hou.node("/obj").children()) - existing:
                obj.destroy()
            hou.hda.uninstallFile(file.as_posix())
        library.rename(path)
    print(path)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?")
    parser.add_argument("--aligned", action="store_true")
    args = parser.parse_args()
    default = "node-houdini_Bilingual_0_3.hda" if args.aligned else "node-houdini_Bilingual.hda"
    build(
        args.path.resolve() if args.path else ROOT / "build" / default,
        aligned=args.aligned,
    )
