"""Create a new M3 shot with editable fabric, manual finishing and independent inspection."""

import argparse
import json
from pathlib import Path

import hou
from build_material_example import ROOT, network


def build(materials, review, destination):
    if hou.isUIAvailable() or destination.exists():
        raise RuntimeError("Use headless hython and an unused HIP path")
    destination.parent.mkdir(parents=True, exist_ok=True)
    hou.hipFile.setName(destination.as_posix())
    for library in (materials, review):
        for d in hou.hda.definitionsInFile(library.as_posix()):
            d.copyToHDAFile("Embedded")
    hou.hda.installFile("Embedded")
    parent = network(scoped=True)
    solver = parent.node("SOLVE")
    repair = parent.node("REPAIR")
    repair.setParms(dict(target_garment="coat", lock_inner=2, steps=2))
    manual = parent.createNode("xform", "MANUAL_EDIT")
    manual.setInput(0, parent.node("OUT_CLOTH"))
    manual.setPosition(hou.Vector2(0, -4.2))
    check = parent.createNode(
        "aic::cloth_inspect_bilingual::0.2", "FINAL_REVIEW", exact_type_name=True
    )
    check.setPosition(hou.Vector2(0, -5.8))
    check.setInput(0, manual)
    check.setInput(1, solver, 1)
    check.setInput(2, solver)
    check.setParms(dict(first=1, last=12, steps=4, stage="final"))
    check.setColor(hou.Color((0.18, 0.44, 0.7)))
    note = parent.createStickyNote()
    note.setBounds(hou.BoundingRect(-8.5, -6.7, -2, -3.3))
    note.setTextSize(0.19)
    note.setText(
        "REPAIR  仅外套 / Coat only\nMANUAL_EDIT  手工修形 / Manual edit\nFINAL_REVIEW  扫描范围 → 核验交付采样\nScan Range → Verify Delivery Samples"
    )
    hou.setFrame(1)
    repair.hdaModule().contact_bake(repair)
    module = solver.hdaModule()
    module.sim_verify(solver)
    metrics = module.sim_header(
        solver, solver.parm("clip").evalAsGeometry(), module.sim_settings(solver)
    )["report"]
    print(
        json.dumps(
            {
                k: metrics[k]
                for k in (
                    "device",
                    "steps",
                    "frames",
                    "seconds",
                    "peak_mib",
                    "stretched_checks",
                )
            }
        ),
        flush=True,
    )
    check.hdaModule().review_scan(check)
    report = check.hdaModule().review_summary(check)
    assert not report["missing"] and report["checked"] == 45
    print("Residual samples", report["issues"])
    check.setDisplayFlag(True)
    check.setRenderFlag(True)
    check.setCurrent(True, clear_all_selected=True)
    hou.hipFile.save(destination.as_posix())
    print(destination)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "materials",
        type=Path,
        nargs="?",
        default=ROOT / "build/node-houdini_Materials_M2.hda",
    )
    p.add_argument(
        "review", type=Path, nargs="?", default=ROOT / "build/node-houdini_Review_M3.hda"
    )
    p.add_argument(
        "destination",
        type=Path,
        nargs="?",
        default=ROOT / "build/node-houdini_Review_M3.hip",
    )
    args = p.parse_args()
    build(args.materials.resolve(), args.review.resolve(), args.destination.resolve())
