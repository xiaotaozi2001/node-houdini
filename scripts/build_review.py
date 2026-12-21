"""Build standalone bilingual scoped repair and final inspection definitions."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
from build_bilingual import BODY, CLOTH, ROOT, localize
from build_inspect import build_indexed
from ai_cloth.ui.contact_parameters import parameters as contact_parameters
from ai_cloth.ui.review_parameters import parameters as review_parameters


def build(path, *, transfer=False, folds=False, contours=False):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython with a new library path")
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as temp:
        library = Path(temp) / "review.hda"
        existing = set(hou.node("/obj").children())
        repair = Path(temp) / "repair.hda"
        inspect = Path(temp) / "inspect.hda"
        folds = folds or contours
        transfer = transfer or folds
        if contours:
            version, title = "0.8", "相交线修复"
        elif folds:
            version, title = "0.7", "层内返修"
        elif transfer:
            version, title = "0.6", "回传修形"
        else:
            version, title = "0.5", "指定衣物返修"
        build_indexed(
            repair,
            "contact_cache",
            "contact_playback",
            f"aic::cloth_contact_repair::{version}",
            "node-houdini Contact Repair",
            lambda: contact_parameters(
                live=True,
                layered=True,
                scoped=True,
                transfer=transfer,
                folds=folds,
                contours=contours,
            ),
            extra=("live_contact", "layer_data", "review_layout", "contact_scope"),
        )
        localize(
            repair,
            library,
            f"Contact Repair · {title} {version}",
            [CLOTH, BODY],
            ["修复结果 / Repaired Cloth"],
        )
        if not transfer:
            build_indexed(
                inspect,
                "review_cache",
                "review_playback",
                "aic::cloth_inspect::0.2",
                "node-houdini Inspect",
                review_parameters,
                extra=("layer_data", "review_layout", "review_report"),
                reference=True,
            )
            localize(
                inspect,
                library,
                "Inspect · 成片复查 0.2",
                [CLOTH, BODY, "同拓扑对照（可选） / Reference (Optional)"],
                ["复查结果 / Inspection"],
            )
        for obj in set(hou.node("/obj").children()) - existing:
            obj.destroy()
        for path_in in [repair] if transfer else [repair, inspect]:
            hou.hda.uninstallFile(path_in.as_posix())
        library.rename(path)
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path, nargs="?")
    version = parser.add_mutually_exclusive_group()
    version.add_argument(
        "--transfer", action="store_true", help="Only build Contact Repair 0.6"
    )
    version.add_argument(
        "--folds", action="store_true", help="Only build Contact Repair 0.7"
    )
    version.add_argument(
        "--contours", action="store_true", help="Only build Contact Repair 0.8"
    )
    args = parser.parse_args()
    name = "node-houdini_Transfer_0_6.hda" if args.transfer else "node-houdini_Review_M3.hda"
    if args.folds:
        name = "node-houdini_Folds_0_7.hda"
    if args.contours:
        name = "node-houdini_Contours_0_8.hda"
    build(
        (args.path or ROOT / "build" / name).resolve(),
        transfer=args.transfer,
        folds=args.folds,
        contours=args.contours,
    )
