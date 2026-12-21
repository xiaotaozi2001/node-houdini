"""Independent hython checks for the generated, synthetic package HIPs."""

import argparse
import json
import os
from pathlib import Path

import hou

assert not hou.isUIAvailable()
if not __debug__:
    raise RuntimeError("Acceptance checks require Python assertions")
parser = argparse.ArgumentParser()
parser.add_argument(
    "operation", choices=("discover", "absent", "viewer", "swap", "reopen", "faults")
)
parser.add_argument("hip", type=Path, nargs="?")
parser.add_argument("--output", type=Path)
args = parser.parse_args()
version = "aic::cloth_solver_bilingual::0.8"
types = hou.sopNodeTypeCategory().nodeTypes()
if args.operation == "absent":
    assert version not in types and not os.environ.get("AI_CLOTH_ROOT")
    print("No package loaded")
    raise SystemExit(0)

root = Path(os.environ["AI_CLOTH_ROOT"])
meta = json.loads((root / "manifest.json").read_text(encoding="utf8"))
for key in meta["assets"]:
    assert key == version or key.startswith("aic_pkg::"), key
    kind = types.get(key)
    assert kind and not kind.hidden(), key
    assert Path(kind.definition().libraryFilePath()).resolve().is_relative_to(root), key
if args.operation == "discover":
    q = hou.node("/obj").createNode("geo")
    for number in ("0.5", "0.6", "0.7"):
        assert "aic_pkg::cloth_contact_repair_bilingual::" + number in meta["assets"]
    for key in meta["assets"]:
        n = q.createNode(key, exact_type_name=True)
        if "_bilingual" in key:
            assert n.parm("language"), key
            for lang in (1, 0):
                n.parm("language").set(lang)
                n.parm("language").pressButton()
    print("Loaded and instantiated", len(meta["assets"]), "SOP types")
    raise SystemExit(0)

hou.hipFile.load(args.hip.resolve().as_posix(), suppress_save_prompt=True)
pair = hou.node("/obj/JOINT_CLOTH")
q = pair or hou.node("/obj/MATERIALS")
solver = q.node("SOLVE")
repair = q.node("CHECK_AND_REPAIR" if pair else "REPAIR")
review = q.node("FINAL_REVIEW")
s = solver.hdaModule()
assert solver.type().name() == version
assert Path(solver.evalParm("worker")).resolve() == root / "scripts/simulate_aligned.py"
assert hou.fps() == 25
if pair:
    assert q.node("MANUAL_EDIT").isBypassed()
    assert repair.type().name() == "aic_pkg::cloth_contact_repair_bilingual::0.5"
else:
    assert repair.type().name() == "aic_pkg::cloth_contact_repair_bilingual::0.7"
    assert repair.evalParm("stabilize") and repair.evalParm("fold_mm") == 1.0


def snapshot():
    return [
        n.parm("clip").evalAsGeometry().attribValue("checksum")
        for n in (solver, repair, review)
    ]


def playback():
    for t in [9, 2, 1, 6, 3, 8, 4] if pair else [12, 1, 4.5, 2.25, 7]:
        hou.setFrame(t)
        g = review.geometry()
        assert (
            g
            and g.attribValue("sim_ready") == 1
            and g.attribValue("review_state") == "clear"
        ), (t, solver.warnings(), repair.warnings(), review.errors(), review.warnings())
        assert g.findPrimAttrib("path") and g.findPointAttrib("uv")
        if not pair:
            state = repair.geometry().attribValue("contact_state")
            on_sample = t * 2 == int(t * 2)
            assert state == ("checked" if on_sample else "interpolated")
            for key in ("initial", "later", "locked"):
                count = repair.geometry().attribValue("contact_" + key + "_pairs")
                assert count == (0 if on_sample else -1)
    print("Reopened", q.name(), g.pointCount(), "points")


playback()
before = snapshot()
if args.operation == "viewer":
    try:
        s.sim_probe(solver)
    except hou.NodeError as exc:
        assert "--gpu-python" in str(exc), str(exc)
    else:
        raise AssertionError("Viewer unexpectedly ran a simulation")
    assert before == snapshot()
elif args.operation == "swap":
    assert pair and args.output and not args.output.exists()
    s.sim_verify(solver)
    q.node("SWAP_OUTER").parm("input").set(1)
    q.node("OUTER_CONSTRAINTS").parm("pin_threshold").set(0.3)
    assert not solver.geometry().attribValue("sim_ready")
    repair.hdaModule().contact_bake(repair)
    s.sim_verify(solver)
    review.hdaModule().review_scan(review)
    report = review.hdaModule().review_summary(review)
    assert report["passed"] and report["checked"] == 9
    assert all(a != b for a, b in zip(before, snapshot()))
    assert q.node("MANUAL_EDIT").isBypassed() and review.geometry().pointCount() == 303
    metrics = json.loads(solver.parm("clip").evalAsGeometry().attribValue("manifest"))[
        "report"
    ]
    print(
        json.dumps(
            {
                k: metrics[k]
                for k in ("seconds", "peak_mib", "frames", "steps", "stretched_checks")
            }
        )
    )
    hou.hipFile.save(args.output.resolve().as_posix())
elif args.operation == "reopen":
    s.sim_verify(solver)
    assert review.hdaModule().review_report(review)["passed"]
elif args.operation == "faults":
    assert pair
    for key, value, expected in (
        ("AI_CLOTH_NEDO", str(root / "absent"), "2026-12-05.pt"),
        ("AI_CLOTH_CACHE", str(root / "manifest.json"), "--cache"),
        ("AI_CLOTH_GPU_PYTHON", str(root / "absent.exe"), "--gpu-python"),
    ):
        old = os.environ[key]
        os.environ[key] = value
        hou.putenv(key, value)
        try:
            s.sim_bake(solver)
        except hou.NodeError as exc:
            assert expected in str(exc), str(exc)
        else:
            raise AssertionError(key + " not rejected")
        finally:
            os.environ[key] = old
            hou.putenv(key, old)
        assert before == snapshot()
        playback()
    print("All failed bake attempts retained the three original cache checksums")
