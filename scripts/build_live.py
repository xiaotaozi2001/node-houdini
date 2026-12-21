"""Build isolated, bilingual Solver and Contact Repair types for editable inputs."""

from pathlib import Path
from tempfile import TemporaryDirectory

import hou
from build_bilingual import BODY, CLOTH, ROOT, localize
from build_inspect import build_indexed
from build_solver import build as build_solver

from ai_cloth.ui.contact_parameters import parameters


def build(path, *, layered=False, assembly=False, materials=False):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython and a new library path")
    if materials and not assembly or assembly and not layered:
        raise ValueError("Material assets require the layered garment assembly")
    if materials:
        title, version = "Solver · 多材质联合解算 0.7", "0.7"
    elif assembly:
        title, version = "Solver · 联合解算 0.6", "0.6"
    elif layered:
        title, version = "Solver · 自有模型多层解算 0.5", None
    else:
        title, version = "Solver · NeDO GPU 解算 0.4", None
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        library = Path(temp) / "live.hda"
        solver = Path(temp) / "solver.hda"
        repair = Path(temp) / "contact.hda"
        existing = set(hou.node("/obj").children())
        build_solver(
            solver, aligned=True, live=True, layered=layered, materials=materials
        )
        localize(
            solver,
            library,
            title,
            [
                CLOTH,
                BODY,
                "缝合线 / Stitches",
                "替代碰撞面 / Alternate Collision Faces",
            ],
            [CLOTH, BODY],
            target_version=version,
        )
        build_indexed(
            repair,
            "contact_cache",
            "contact_playback",
            "aic::cloth_contact_repair::0.3"
            if layered
            else "aic::cloth_contact_repair::0.2",
            "node-houdini Contact Repair",
            lambda: parameters(live=True, layered=layered),
            extra=("live_contact", "layer_data") if layered else ("live_contact",),
        )
        localize(
            repair,
            library,
            "Contact Repair · 联合接触修复 0.4"
            if assembly
            else "Contact Repair · 多层接触修复 0.3"
            if layered
            else "Contact Repair · 接触修复 0.2",
            [CLOTH, BODY],
            ["修复结果 / Repaired Cloth"],
            target_version="0.4" if assembly else None,
        )
        for obj in set(hou.node("/obj").children()) - existing:
            obj.destroy()
        for file in (solver, repair):
            hou.hda.uninstallFile(file.as_posix())
        library.rename(path)
    print(path)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--layers", action="store_true")
    parser.add_argument("output", nargs="?", type=Path)
    args = parser.parse_args()
    default = "node-houdini_Layers_0_5.hda" if args.layers else "node-houdini_Live_0_4.hda"
    build((args.output or ROOT / "build" / default).resolve(), layered=args.layers)
