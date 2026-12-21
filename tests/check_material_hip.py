"""Reopen a baked M2 example, then compare isolated and joint contact energy in memory."""

import argparse
import json
from pathlib import Path

import hou

assert not hou.isUIAvailable()
default = Path(__file__).resolve().parents[1] / "build/node-houdini_Materials_M2.hip"
parser = argparse.ArgumentParser()
parser.add_argument("hip", type=Path, nargs="?", default=default)
parser.add_argument("--gpu", action="store_true")
parser.add_argument("--report", type=Path)
args = parser.parse_args()
if args.report and (args.report.exists() or not args.gpu):
    raise ValueError("Use --gpu and an unused report path")

hou.hipFile.load(args.hip.resolve().as_posix(), ignore_load_warnings=True)
q = hou.node("/obj/MATERIALS")
s, r = q.node("SOLVE"), q.node("REPAIR")
m = s.hdaModule()
switch = q.node("PREVIEW_PIECE").parm("input")
names = ("pants", "shirt", "coat", "scarf")
assert hou.fps() == 25 and switch.eval() == 0
assert all(
    n.type().definition().libraryFilePath() == "Embedded"
    for n in q.children()
    if n.type().name().startswith("aic::")
)
assert not any(n.type().name() == "stash" for n in q.allSubChildren())


def header():
    return m.sim_header(s, s.parm("clip").evalAsGeometry(), m.sim_settings(s))


def summary():
    report = header()["report"]
    energy = [row["energy"]["cloth_contact"] for row in report["metrics"]]
    assert len(energy) == 11 and report["steps"] == 176
    assert not report["stretched_checks"]
    return {"report": report, "cloth_contact": energy}


def frame(t, ready):
    g = r.geometryAtFrame(t)
    assert g and g.attribValue("sim_ready") == int(ready), (
        s.errors(),
        r.errors(),
        s.warnings(),
    )
    assert g.attribValue("contact_checked") == int(ready and t == int(t))
    return g


def residuals():
    rows = r.hdaModule().contact_header(r, r.parm("clip").evalAsGeometry())["rows"]
    assert len(rows) == 12
    return {
        phase: {
            key: sum(row[phase][key] > 0 for row in rows)
            for key in ("inside", "body", "between", "self_pairs")
        }
        for phase in ("before", "after")
    }


joint = summary()
joint["residuals"] = residuals()
readback = joint["report"]["fabrics"]
assert [item["request"]["garment_id"] for item in readback] == list(names)
assert min(joint["cloth_contact"]) > 0
print(
    "Joint cloth contact",
    min(joint["cloth_contact"]),
    max(joint["cloth_contact"]),
    joint["residuals"],
)
for t in (12, 1, 4.5, 6.25, 11, 8, 5, 3, 7, 9, 10, 4, 6, 2):
    g = frame(t, True)
    assert json.loads(g.attribValue("sim_fabrics")) == readback
    assert set(g.primStringAttribValues("path")) == {
        "/outfit/" + name for name in names
    }
    if t == int(t):
        assert not any(
            g.attribValue(k)
            for k in (
                "contact_inside",
                "contact_body_pairs",
                "contact_layer_pairs",
                "contact_self_pairs",
            )
        )
coat = q.node("FABRIC_coat")
original = coat.evalParm("density")
coat.parm("density").set(0.3)
frame(2, False)
coat.parm("density").set(original)
frame(2, True)
for i, name in enumerate(names, 1):
    switch.set(i)
    preview = frame(4, False)
    assert set(preview.primStringAttribValues("garment_id")) == {name}
    assert preview.pointCount() == readback[i - 1]["request"]["points"]
switch.set(0)
frame(4, True)
print("Embedded materials, random playback, single previews and cache recovery passed")

if args.gpu:
    m.sim_verify(s)
    results = {"joint": joint}
    for i, name in enumerate(names, 1):
        switch.set(i)
        r.hdaModule().contact_bake(r)
        single = summary()
        single["residuals"] = residuals()
        assert len(single["report"]["fabrics"]) == 1
        assert single["report"]["fabrics"][0]["request"] == readback[i - 1]["request"]
        assert max(single["cloth_contact"]) == 0, single["cloth_contact"]
        results[name] = single
        print(
            name,
            "isolated cloth contact",
            max(single["cloth_contact"]),
            single["residuals"],
            flush=True,
        )
    if args.report:
        args.report.write_text(
            json.dumps(results, indent=2, allow_nan=False), encoding="utf8"
        )
    print("All four isolated controls passed. Original HIP was never written.")
