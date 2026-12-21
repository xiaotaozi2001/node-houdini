"""Reopen the synthetic GPU shot and verify manual edit invalidation in memory."""

import argparse
import json
from pathlib import Path

import hou
import numpy as np

assert not hou.isUIAvailable()
parser = argparse.ArgumentParser()
parser.add_argument(
    "hip",
    type=Path,
    nargs="?",
    default=Path(__file__).resolve().parents[1] / "build/node-houdini_Review_M3.hip",
)
args = parser.parse_args()
hou.hipFile.load(args.hip.resolve().as_posix(), suppress_save_prompt=True)
q = hou.node("/obj/MATERIALS")
solver, repair, manual, review = [
    q.node(k) for k in ("SOLVE", "REPAIR", "MANUAL_EDIT", "FINAL_REVIEW")
]
assert hou.fps() == 25
assert all(
    n.type().definition().libraryFilePath() == "Embedded"
    for n in (solver, repair, review)
)
r = review.hdaModule()
assert (
    repair.evalParm("target_garment") == "coat" and repair.evalParm("lock_inner") == 2
)
assert manual.inputs()[0] == q.node("OUT_CLOTH")
solver.hdaModule().sim_verify(solver)
for t in (10, 2.5, 6.25, 2, 11.75, 1, 12, 1.125):
    hou.setFrame(t)
    g = review.geometry()
    raw = solver.geometry()
    assert g and g.attribValue("sim_ready") == 1, review.errors()
    assert np.array_equal(r.buf(g), r.buf(manual.geometry()))
    assert g.primStringAttribValues("path") == raw.primStringAttribValues("path")
    assert g.pointFloatAttribValuesAsString("uv") == raw.pointFloatAttribValuesAsString(
        "uv"
    )
    checked = t != 1.125
    assert g.attribValue("contact_checked") == int(checked)
    assert g.attribValue("review_state") == ("clear" if checked else "missing")
    if checked:
        meta = json.loads(g.attribValue("review_evidence"))["sample"]["meta"]
        assert meta["source"] == ("frame" if t == int(t) else "frame_interpolation")
        assert meta["repair_state"] == (
            "checked" if t * 2 == int(t * 2) else "interpolated"
        )
        assert meta["max_mm"] == 0
hou.setFrame(4)
before = solver.parm("clip").evalAsGeometry().attribValue("checksum")
manual.parm("tx").set(0.001)
assert review.geometry().attribValue("review_state") == "stale"
manual.parm("tx").set(0)
assert review.geometry().attribValue("review_state") == "clear"
repair.parm("limit_mm").set(10)
assert review.geometry().attribValue("review_state") == "stale"
repair.parm("limit_mm").set(12)
assert review.geometry().attribValue("review_state") == "clear"
assert solver.parm("clip").evalAsGeometry().attribValue("checksum") == before
print("Embedded GPU shot, sample provenance and manual edits verified")
