"""M2 controls with two identical clamped panels in a single NeDO solve."""

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
import numpy as np

assert not hou.isUIAvailable()
parser = argparse.ArgumentParser()
parser.add_argument("library", type=Path)
parser.add_argument("--gpu", action="store_true")
parser.add_argument("--report", type=Path)
args = parser.parse_args()
if args.report and (args.report.exists() or not args.gpu):
    raise ValueError("Use --gpu and an unused report path")

hou.hda.installFile(args.library.resolve().as_posix())
hou.setFps(25)
hou.setFrame(1)
parent = hou.node("/obj").createNode("geo", "MATERIAL_CONTROLS")
merge = parent.createNode("merge")
constraints, inputs, packs = [], [], []
for i, name in enumerate(("left", "right")):
    grid = parent.createNode("grid")
    grid.setParms(
        {"sizex": 0.12, "sizey": 0.2, "tx": (2 * i - 1) * 0.105, "rows": 11, "cols": 7}
    )
    paint = parent.createNode("attribwrangle")
    paint.setInput(0, grid)
    paint.parm("snippet").set("i@local_id=@ptnum; i@group_pin=@P.z < -0.07;")
    inputs.append(paint)
    c = parent.createNode(
        "aic::cloth_constraints_bilingual::0.2", name, exact_type_name=True
    )
    c.setInput(0, paint)
    c.setParms({"garment": name, "layer": 0})
    constraints.append(c)
    p = parent.createNode("aic::cloth_pack_bilingual::0.2", exact_type_name=True)
    p.setInput(0, c)
    p.setInput(1, c, 1)
    packs.append(p)
    merge.setInput(i, p)

u = parent.createNode("aic::cloth_unpack_bilingual::0.2", exact_type_name=True)
u.setInput(0, merge)
s = parent.createNode("aic::cloth_solver_bilingual::0.7", exact_type_name=True)
s.setInput(0, u)
s.setInput(2, u, 1)
s.setParms(
    {"first": 1, "last": 9, "metrics_every": 1, "substeps": 16, "iterations": 18}
)
m = s.hdaModule()
left, right = constraints


def sample():
    return m.sim_sample(s, m.sim_settings(s), None)


def reject(*words):
    try:
        sample()
    except hou.NodeError as exc:
        assert all(w in str(exc) for w in words), str(exc)
        return
    raise AssertionError(words)


def fabric(c, density=None, bending=None):
    c.setParms(
        {
            "override_density": int(density is not None),
            "override_edge_ke": int(bending is not None),
        }
    )
    if density is not None:
        c.parm("density").set(density)
    if bending is not None:
        c.parm("edge_ke").set(bending)


def ready(value):
    g = s.geometryAtFrame(4)
    assert g and g.attribValue("sim_ready") == int(value), (s.errors(), s.warnings())


ready(False)
assert len(sample()[1]["fabrics"]) == 2
fabric(right, density=0.6, bending=0)
for c in constraints:
    c.parm("material_id").set("same")
reject("right", "material_id")
for c in constraints:
    c.parm("material_id").set("")
right.parm("edge_ke").setExpression("0.01*($F>=5)")
reject("Frame 5", "right", "Fabric changed")
right.parm("edge_ke").deleteAllKeyframes()
right.parm("edge_ke").set(0)
assert sample()[1]["fabrics"][1]["fabric"]["edge_ke"] == 0
for n in (right, s):
    for language in (1, 0):
        n.parm("language").set(language)
        n.parm("language").pressButton()
        assert abs(right.evalParm("density") - 0.6) < 1e-6
        assert sample()[1]["fabrics"][1]["fabric"]["edge_ke"] == 0
merge.setInput(0, packs[1])
merge.setInput(1, packs[0])
assert sample()[1]["fabrics"][0]["garment_id"] == "right"
u.setInput(0, packs[0])
assert len(sample()[1]["fabrics"]) == 1
u.setInput(0, merge)
merge.setInput(0, packs[0])
merge.setInput(1, packs[1])
fabric(right)
m.check_model(s, False)
print(
    "M2 material preview, override, conflict, single piece, reorder and animation checks passed"
)
if not args.gpu:
    sys.exit(0)

runs = {}
clips = {}


def run(key):
    ready(key == "repeat")
    m.sim_bake(s)
    m.sim_verify(s)
    ready(True)
    bank = s.parm("clip").evalAsGeometry()
    header = m.sim_header(s, bank, m.sim_settings(s))
    report = header["report"]
    assert report["fabrics"] == json.loads(
        s.geometryAtFrame(4).attribValue("sim_fabrics")
    )
    pos = np.stack([m.sim_frame(bank, header, i)[0] for i in range(9)]).reshape(
        9, 2, 77, 3
    )
    clips[key] = pos.copy()
    metrics = []
    for i, item in enumerate(report["fabrics"]):
        row = item["request"]
        assert row["garment_id"] == ("left", "right")[i]
        assert abs(item["area_m2"] - 0.024) < 1e-7
        assert abs(item["mass_kg"] - 0.024 * row["fabric"]["density"]) < 1e-7
        # 60 diagonals, 54 horizontal and 50 vertical interior edges.
        length = (60 * np.sqrt(2) + 54 + 50) * 0.02
        assert item["hinges"] == 164 and abs(item["hinge_length_m"] - length) < 1e-6
        assert abs(item["bending_weight"] - length * row["fabric"]["edge_ke"]) < 1e-7
        metrics.append(
            {**item, "tip_y_mm": (pos[:, i, -7:, 1].mean(axis=1) * 1000).tolist()}
        )
    runs[key] = {
        k: report[k]
        for k in (
            "device",
            "torch",
            "cuda",
            "steps",
            "seconds",
            "peak_mib",
            "stretched_checks",
            "reordered",
            "metrics",
        )
    }
    runs[key]["garments"] = metrics
    print(
        key,
        [(r["mass_kg"], r["bending_weight"], r["tip_y_mm"][-1]) for r in metrics],
        flush=True,
    )
    if args.report:
        args.report.write_text(
            json.dumps(runs, indent=2, allow_nan=False), encoding="utf8"
        )


run("baseline")
# A second explicit bake of unchanged inputs measures ordinary GPU variability.
fabric(right, density=0.6)
ready(False)
fabric(right)
ready(True)
run("repeat")
for key, field, value in (("mass", "density", 0.65), ("bend", "bending", 0.012)):
    for i, side in enumerate(("right", "left")):
        for c in constraints:
            fabric(c)
        fabric((right, left)[i], **{field: value})
        run(key + "_" + side)

for paint in inputs:
    paint.parm("snippet").set("i@local_id=@ptnum;")
fabric(left, density=0.4, bending=0.002)
fabric(right, density=0.15, bending=0.0004)
run("unpinned")
assert runs["unpinned"]["reordered"]


def rms(key):
    delta = clips[key] - clips["baseline"]
    return (
        np.sqrt(np.mean(np.sum(delta.astype(float) ** 2, axis=3), axis=(0, 2))) * 1000
    )


noise = rms("repeat")
print("RMS mm repeat", noise)
for key in ("mass", "bend"):
    for i, side in enumerate(("left", "right")):
        delta = rms(key + "_" + side)
        print(key, side, "RMS mm", delta)
        assert delta[i] > max(0.05, 5 * noise[i], 5 * delta[1 - i]), (delta, noise)
        runs[key + "_" + side]["rms_mm"] = delta.tolist()
runs["repeat"]["rms_mm"] = noise.tolist()
# Keep CGAL in the worker interpreter. These controls have no body.
with TemporaryDirectory() as folder:
    archive = Path(folder) / "samples.npz"
    np.savez(
        archive,
        faces=sample()[0]["faces"],
        P=np.stack(list(clips.values())).reshape(-1, 154, 3),
    )
    check = """
import json, sys
import numpy as np
from igl.copyleft.cgal import remesh_self_intersections
with np.load(sys.argv[1], allow_pickle=False) as data:
    f = data["faces"].astype(np.int64)
    print(json.dumps([len(remesh_self_intersections(p.astype(float), f, detect_only=True)[2])
                      for p in data["P"]]))
"""
    counts = json.loads(
        subprocess.check_output(
            [str(m.sim_paths(s)[0]), "-E", "-c", check, str(archive)],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    )
    assert len(counts) == 9 * len(runs)
    for i, row in enumerate(runs.values()):
        row["self_pairs"] = counts[9 * i : 9 * (i + 1)]
    print("Panel intersection counts", counts)
if args.report:
    args.report.write_text(json.dumps(runs, indent=2, allow_nan=False), encoding="utf8")
print("M2 GPU density, bending, transfer and unpinned ordering passed")
