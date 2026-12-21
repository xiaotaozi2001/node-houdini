"""Create the synthetic, editable two-garment scene in an independent hython."""

import argparse
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
LAST = 9


def network(*, portable=False):
    if hou.isUIAvailable():
        raise RuntimeError("Use headless hython")
    hou.setFps(25)
    hou.playbar.setFrameRange(1, LAST)
    hou.playbar.setPlaybackRange(1, LAST)
    hou.setFrame(1)
    q = hou.node("/obj").createNode("geo", "JOINT_CLOTH")

    def sop(kind, name, x, y, *sources, **params):
        if portable:
            if kind == "aic::cloth_solver_bilingual::0.6":
                kind = "aic::cloth_solver_bilingual::0.8"
            else:
                kind = kind.replace("aic::", "aic_pkg::").replace(
                    "contact_repair_bilingual::0.4", "contact_repair_bilingual::0.5"
                )
        n = q.createNode(
            kind, name, exact_type_name=kind.startswith(("aic::", "aic_pkg::"))
        )
        n.setPosition(hou.Vector2(x, y))
        for i, src in enumerate(sources):
            if isinstance(src, tuple):
                n.setInput(i, *src)
            else:
                n.setInput(i, src)
        n.setParms(params)
        return n

    def garment(key, x, level, mesh, *seams, **settings):
        c = sop(
            "aic::cloth_constraints_bilingual::0.1",
            key + "_CONSTRAINTS",
            x,
            6,
            mesh,
            *seams,
            garment=key.lower(),
            layer=level,
            **settings,
        )
        p = sop("aic::cloth_pack_bilingual::0.1", key + "_PACK", x, 4, c, (c, 1))
        for n in (mesh, c, p):
            n.setColor(hou.Color((0.1, 0.46, 0.55) if level else (0.78, 0.36, 0.09)))
        return p

    outer = sop(
        "grid", "OUTER_MESH", -5, 12, sizex=0.29, sizey=0.25, rows=11, cols=13, ty=0.048
    )
    alternate = sop(
        "grid",
        "REPLACEMENT",
        -2,
        12,
        sizex=0.31,
        sizey=0.26,
        rows=13,
        cols=15,
        ty=0.051,
    )
    switch = sop("switch", "SWAP_OUTER", -4, 10.5, outer, alternate)
    edit = sop(
        "attribwrangle",
        "PIN_PAINT",
        -4,
        9,
        switch,
        snippet="""
i@local_id = @ptnum;
v@rest = @P;
f@hold = @P.z < -0.11 ? 1.0 : (@P.z < -0.085 ? 0.45 : 0.0);
v@uv = set(@P.x+0.5, @P.z+0.5, 0);
@P.x += 0.001 * (@Frame-1);
""",
    )
    manual = sop("xform", "MANUAL_EDIT", -4, 7.6, edit)
    manual.bypass(True)
    a = garment("OUTER", -4, 1, manual, pin_mask="hold", pin_threshold=0.6)
    left = sop(
        "grid",
        "LEFT",
        0,
        12,
        sizex=0.125,
        sizey=0.2,
        rows=9,
        cols=6,
        tx=-0.065,
        ty=0.022,
    )
    right = sop("xform", "RIGHT", 2.5, 11, left, tx=0.13)
    panels = sop("merge", "PANELS", 0, 10, left, right)
    inner = sop(
        "attribwrangle",
        "ATTACH_PAINT",
        0,
        8.5,
        panels,
        snippet="""
i@local_id = @ptnum;
f@anchor = @P.z < -0.09 && abs(@P.x) > 0.065;
i@group_hem = @P.z > 0.09;
""",
    )
    empty = sop("null", "EMPTY", 4, 10)
    lines = sop(
        "attribwrangle",
        "LOCAL_SEAMS",
        4,
        8,
        empty,
        inner,
        snippet="""
for (int i=0; i<9; ++i) {
    int line = addprim(0, "polyline");
    int a = 6*i+5, b = 54+6*i;
    int ends[] = array(a, b);
    if (i==4) append(ends, b+6);
    foreach (int id; ends) {
        vector pos = point(1, "P", id);
        int pt = addpoint(0, pos);
        setpointattrib(0, "cloth_id", pt, id);
        addvertex(0, line, pt);
    }
    setprimattrib(0, "stitch_ratio", line, i==4 ? 0.12 : 0.0);
}
""",
    )
    lines.parm("class").set("detail")
    if portable:
        inner.parm("snippet").set(
            inner.evalParm("snippet") + "\nv@uv=set(@P.x+0.5,@P.z+0.5,0);"
        )
    b = garment("INNER", 0, 0, inner, lines, attach_mask="anchor")
    merge = sop("merge", "GARMENTS", -2, 2, a, b)
    unpack = sop("aic::cloth_unpack_bilingual::0.1", "UNPACK", -2, 0, merge)
    box = sop("box", "COLLIDER", 4, 2, sizex=0.36, sizey=0.12, sizez=0.32, ty=-0.06)
    body = sop("xform", "BODY_MOTION", 4, 0, box)
    body.parm("tx").setExpression("0.0005*($FF-1)")
    s = sop(
        "aic::cloth_solver_bilingual::0.6",
        "SOLVE",
        -2,
        -2,
        unpack,
        body,
        (unpack, 1),
        first=1,
        last=LAST,
        substeps=16,
        iterations=18,
        attach_ke=1000.0,
        layer_colors=1,
        metrics_every=1,
    )
    r = sop(
        "aic::cloth_contact_repair_bilingual::0.4",
        "CHECK_AND_REPAIR",
        -2,
        -4,
        s,
        (s, 1),
        first=1,
        last=LAST,
    )
    out = sop("null", "OUT_CLOTH", -2, -6, r)
    for n in (unpack, s, r, out):
        n.setColor(hou.Color((0.16, 0.53, 0.37)))
    out.setDisplayFlag(True)
    out.setRenderFlag(True)
    r.setCurrent(True, clear_all_selected=True)
    for x, y, text in [
        (
            -12,
            8,
            "外层 / Outer\nSWAP_OUTER 换网格\nPIN_PAINT 绘制固定遮罩\n保留手工节点 MANUAL_EDIT\nSwitch meshes or adjust the pin threshold.",
        ),
        (
            7,
            7,
            "内层 / Inner\nATTACH_PAINT 选择人体附着点\nLOCAL_SEAMS 生成局部缝线\nInspect stitch direction on Constraints output 2.",
        ),
        (
            -11,
            -4,
            "联合解算 / Joint bake\nUNPACK 分别接 SOLVE 的 1、3 口\n改完点击 CHECK_AND_REPAIR 的烘焙修复\nBake Repair updates both caches as needed.\n25 fps   •   1–9   •   m   •   Y up",
        ),
    ]:
        note = q.createStickyNote()
        note.setBounds(hou.BoundingRect(x, y, x + 6.2, y + 3.5))
        note.setTextSize(0.19)
        note.setText(text)
    return q


def build(library, destination, gpu):
    if hou.isUIAvailable() or destination.exists():
        raise RuntimeError("Use headless hython and an unused HIP path")
    destination.parent.mkdir(parents=True, exist_ok=True)
    hou.hipFile.setName(destination.as_posix())
    for definition in hou.hda.definitionsInFile(library.as_posix()):
        definition.copyToHDAFile("Embedded")
    hou.hda.installFile("Embedded")
    q = network()
    solver, repair = q.node("SOLVE"), q.node("CHECK_AND_REPAIR")
    solver.hdaModule().check_model(solver, False)
    if gpu:
        repair.hdaModule().contact_bake(repair)
    for frame in (1, 4.5, LAST):
        g = repair.geometryAtFrame(frame)
        assert g and g.attribValue("sim_ready") == int(gpu), repair.errors()
    hou.hipFile.save(destination.as_posix())
    print(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "hda", type=Path, nargs="?", default=ROOT / "build/node-houdini_Garments_M1.hda"
    )
    parser.add_argument(
        "hip", type=Path, nargs="?", default=ROOT / "build/node-houdini_Garments_M1.hip"
    )
    parser.add_argument("--gpu", action="store_true")
    args = parser.parse_args()
    build(args.hda.resolve(), args.hip.resolve(), args.gpu)
