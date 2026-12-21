"""Generate editable synthetic HIPs on the recipient's machine using installed SOPs."""

import argparse
import json
import os
from pathlib import Path
import sys

import hou
from build_garment_example import network as pair
from build_material_example import network as outfit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.runtime.contract import verify_bundle


def setup(which):
    if hou.isUIAvailable():
        raise RuntimeError("Run in a separate Houdini 22 hython process")
    two = which == "two"
    q = pair(portable=True) if two else outfit(scoped=True, portable=True)
    solver = q.node("SOLVE")
    repair = q.node("CHECK_AND_REPAIR" if two else "REPAIR")
    raw = q.node("OUT_CLOTH")
    if two:
        tag = q.createNode("attribwrangle", "EXPORT_PATHS")
        tag.setInput(0, raw)
        tag.setParms(
            {"class": "primitive", "snippet": 's@path="/outfit/"+s@garment_id;'}
        )
        tag.setPosition(raw.position() + hou.Vector2(0, -1.4))
        raw = tag
    else:
        repair.setParms(
            dict(
                target_garment="coat",
                lock_inner=2,
                steps=2,
                relax=0,
                fold_mm=1.0,
                stabilize=1,
            )
        )
    finish = q.createNode("xform", "FINAL_EDIT")
    finish.setInput(0, raw)
    finish.setPosition(raw.position() + hou.Vector2(0, -1.4))
    check = q.createNode(
        "aic_pkg::cloth_inspect_bilingual::0.2", "FINAL_REVIEW", exact_type_name=True
    )
    check.setPosition(finish.position() + hou.Vector2(0, -1.5))
    check.setInput(0, finish)
    check.setInput(1, solver, 1)
    check.setInput(2, solver)
    check.setParms(
        dict(first=1, last=9 if two else 12, steps=1 if two else 4, stage="final")
    )
    check.setColor(hou.Color((0.2, 0.42, 0.65)))
    check.setDisplayFlag(True)
    check.setRenderFlag(True)
    repair.setCurrent(True, clear_all_selected=True)
    return q, solver, repair, check


def bake(solver, repair, check):
    repair.hdaModule().contact_bake(repair)
    solver.hdaModule().sim_verify(solver)
    check.hdaModule().review_scan(check)
    result = check.hdaModule().review_summary(check)
    if not result["passed"]:
        raise RuntimeError(
            f"Review failed: {len(result['missing'])} missing, {len(result['issues'])} affected"
        )
    metrics = json.loads(solver.parm("clip").evalAsGeometry().attribValue("manifest"))[
        "report"
    ]
    print(
        json.dumps(
            {
                k: metrics[k]
                for k in (
                    "device",
                    "frames",
                    "steps",
                    "seconds",
                    "peak_mib",
                    "stretched_checks",
                )
            }
        ),
        flush=True,
    )


def restore(folder, nodes):
    for key, node in zip(("solver", "repair", "review"), nodes):
        bank = hou.Geometry()
        bank.loadFromFile((folder / (key + ".bgeo.sc")).as_posix())
        node.parm("clip").set(bank)
    out = nodes[-1]
    for t in (out.evalParm("last"), 1, 4):
        g = out.geometryAtFrame(t)
        if (
            not g
            or not g.attribValue("sim_ready")
            or g.attribValue("review_state") != "clear"
        ):
            raise RuntimeError(
                "缓存与后端不同。Use --gpu to rebake or install --viewer for offline playback."
            )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    p.add_argument("--case", choices=("two", "four"), default="two")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument(
        "--gpu",
        action="store_true",
        help="Bake and check instead of reading the included cache",
    )
    mode.add_argument(
        "--template", action="store_true", help="Create a network without a cache"
    )
    args = p.parse_args()
    out = args.output.resolve()
    if hou.isUIAvailable() or out.suffix.lower() != ".hip" or out.exists():
        raise RuntimeError("Use headless hython and a new .hip path")
    if Path(
        os.environ.get("AI_CLOTH_ROOT", "")
    ).resolve() != ROOT or not os.environ.get("AI_CLOTH_PACKAGE_VERSION"):
        raise RuntimeError("Install from this folder and restart Houdini 22 hython.")
    verify_bundle(ROOT)
    out.parent.mkdir(parents=True, exist_ok=True)
    hou.hipFile.setName(out.as_posix())
    q, *nodes = setup(args.case)
    if args.gpu:
        bake(*nodes)
    elif not args.template:
        restore(ROOT / "examples" / args.case, nodes)
    hou.setFrame(1)
    hou.hipFile.save(out.as_posix())
    print(out, q.path())


if __name__ == "__main__":
    main()
