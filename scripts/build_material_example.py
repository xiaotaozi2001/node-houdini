"""Build an editable, synthetic shirt, coat, pants and scarf for the M2 controls."""

import argparse
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
GARMENTS = (
    # Name, material, density, bending, colour, top and hem heights, radii, rows, columns.
    (
        "pants",
        "twill",
        0.32,
        0.003,
        (0.12, 0.22, 0.31),
        0.319,
        0.012,
        0.046,
        0.057,
        16,
        16,
    ),
    (
        "shirt",
        "poplin",
        0.14,
        0.00045,
        (0.87, 0.82, 0.68),
        0.52,
        0.285,
        0.115,
        0.082,
        13,
        32,
    ),
    (
        "coat",
        "canvas",
        0.43,
        0.005,
        (0.04, 0.39, 0.39),
        0.52,
        0.22,
        0.119,
        0.086,
        16,
        32,
    ),
    (
        "scarf",
        "knit",
        0.18,
        0.0007,
        (0.92, 0.36, 0.09),
        0.573,
        0.466,
        0.135,
        0.102,
        8,
        32,
    ),
)


def panel_mesh(name, y0, y1, rx, rz, rows, cols):
    # Editable SOP source. Indices are generated independently on each garment.
    return f"""
int rows={rows}, cols={cols};
int legs={2 if name == "pants" else 1};
int open_front={int(name == "coat")};
int scarf={int(name == "scarf")};
for (int part=0; part<legs; part++) {{
    int first=part*rows*cols;
    for (int j=0; j<rows; j++) {{
        float v=float(j)/(rows-1);
        for (int i=0; i<cols; i++) {{
            float u=float(i)/(cols-open_front);
            float a=open_front ? lerp(0.41, 2*M_PI-0.41, u) : 2*M_PI*u;
            float y=lerp({y0}, {y1}, v);
            // Fit both garments to the same waist height despite different hem lengths.
            float waist=clamp((0.52-y)/0.235, 0.0, 1.0);
            float taper = legs==2 ? 1-0.26*v : 1-0.055*sin(M_PI*waist);
            if (scarf) taper=0.77+0.23*smooth(0.0,0.44,v);
            if (scarf) y-=v*0.024*cos(a+0.45);
            vector pos=set({rx}*taper*sin(a), y, {rz}*taper*cos(a));
            if (legs==2) pos.x+=part ? 0.052 : -0.052;
            int p=addpoint(0,pos);
            setpointattrib(0,"local_id",p,p);
            setpointattrib(0,"uv",p,set(u,v,0.0));
            setpointgroup(0,"pin",p,j==0);
        }}
    }}
    for (int j=0; j<rows-1; j++) {{
        for (int i=0; i<cols-open_front; i++) {{
            int p=first+j*cols+i;
            int q=first+j*cols+((i+1)%cols);
            int f=addprim(0,"poly",p,q,q+cols,p+cols);
            setprimattrib(0,"path",f,"/outfit/{name}");
        }}
    }}
}}
"""


def network(*, scoped=False, portable=False):
    if hou.isUIAvailable():
        raise RuntimeError("Use headless hython")
    hou.setFps(25)
    hou.playbar.setFrameRange(1, 12)
    hou.playbar.setPlaybackRange(1, 12)
    hou.setFrame(1)
    parent = hou.node("/obj").createNode("geo", "MATERIALS")

    def sop(kind, name, x, y, *sources, **params):
        if portable and not kind.startswith("aic::cloth_solver"):
            kind = kind.replace("aic::", "aic_pkg::")
        n = parent.createNode(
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

    packs = []
    for layer, (name, fabric, density, bending, color, *sizes) in enumerate(GARMENTS):
        x = 4.0 * layer - 6
        start = sop("null", "START_" + name, x, 14)
        mesh = sop(
            "attribwrangle",
            "CUT_" + name,
            x,
            12.6,
            start,
            snippet=panel_mesh(name, *sizes),
        )
        mesh.parm("class").set("detail")
        shade = sop("color", "COLOR_" + name, x, 11.2, mesh)
        shade.parmTuple("color").set(color)
        move = sop("xform", "DRIVE_" + name, x, 9.8, shade)
        move.parm("tx").setExpression("0.012*sin(15*($FF-1))")
        c = sop(
            "aic::cloth_constraints_bilingual::0.2",
            "FABRIC_" + name,
            x,
            8.4,
            move,
            garment=name,
            layer=layer,
            material_id=fabric,
            override_density=1,
            density=density,
            override_edge_ke=1,
            edge_ke=bending,
        )
        p = sop("aic::cloth_pack_bilingual::0.2", "PACK_" + name, x, 7, c, (c, 1))
        for n in (c, p):
            n.setColor(hou.Color(color))
        packs.append(p)
    merge = sop("merge", "ALL_GARMENTS", -1, 5.5, *packs)
    select = sop("switch", "PREVIEW_PIECE", 0, 4, merge, *packs)
    u = sop("aic::cloth_unpack_bilingual::0.2", "UNPACK", 0, 2.5, select)
    torso = sop(
        "sphere",
        "TORSO",
        6,
        4,
        type="poly",
        freq=6,
        radx=0.087,
        rady=0.114,
        radz=0.057,
        ty=0.439,
    )
    body = sop("xform", "MOVE_BODY", 6, 2.5, torso)
    body.parm("tx").setExpression("0.012*sin(15*($FF-1))")
    s = sop(
        "aic::cloth_solver_bilingual::0.8"
        if portable
        else "aic::cloth_solver_bilingual::0.7",
        "SOLVE",
        0,
        0.6,
        u,
        body,
        (u, 1),
        first=1,
        last=12,
        substeps=16,
        iterations=18,
        metrics_every=1,
        cloth_mm=4.8,
        query_mm=14,
        layer_colors=0,
    )
    repair_version = "0.7" if portable else ("0.5" if scoped else "0.4")
    r = sop(
        f"aic::cloth_contact_repair_bilingual::{repair_version}",
        "REPAIR",
        0,
        -1.1,
        s,
        (s, 1),
        first=1,
        last=12,
    )
    out = sop("null", "OUT_CLOTH", 0, -2.8, r)
    for n in (select, s, r, out):
        n.setColor(hou.Color((0.15, 0.54, 0.44)))
    out.setDisplayFlag(True)
    out.setRenderFlag(True)
    r.setCurrent(True, clear_all_selected=True)
    for y, text in [
        (
            2,
            "单件预览 / PREVIEW_PIECE\n0  全部 All       1  裤子 Pants\n2  衬衫 Shirt      3  外套 Coat\n4  围巾 Scarf\n切回 0 后联合烘焙。Return to 0 to bake all.",
        ),
        (
            -2.8,
            "逐件材质 / FABRIC_*\n面密度 Density  ·  弯曲 Bending\n拉伸、面积、摩擦由 SOLVE 统一设置。\nStretch, area and friction are global.\n修改后点击 REPAIR 的烘焙修复 / Bake Repair.",
        ),
    ]:
        note = parent.createStickyNote()
        note.setBounds(hou.BoundingRect(-8.5, y, -2.0, y + 3.3))
        note.setTextSize(0.19)
        note.setText(text)
    return parent


def build(library, destination, gpu):
    if hou.isUIAvailable() or destination.exists():
        raise RuntimeError("Use headless hython and an unused HIP path")
    destination.parent.mkdir(parents=True, exist_ok=True)
    hou.hipFile.setName(destination.as_posix())
    for definition in hou.hda.definitionsInFile(library.as_posix()):
        definition.copyToHDAFile("Embedded")
    hou.hda.installFile("Embedded")
    parent = network()
    solver, repair = parent.node("SOLVE"), parent.node("REPAIR")
    solver.hdaModule().check_model(solver, False)
    if gpu:
        repair.hdaModule().contact_bake(repair)
        solver.hdaModule().sim_verify(solver)
    for frame in (1, 4.5, 12):
        g = repair.geometryAtFrame(frame)
        assert g and g.attribValue("sim_ready") == int(gpu), repair.errors()
    hou.hipFile.save(destination.as_posix())
    print(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "hda", type=Path, nargs="?", default=ROOT / "build/node-houdini_Materials_M2.hda"
    )
    parser.add_argument(
        "hip", type=Path, nargs="?", default=ROOT / "build/node-houdini_Materials_M2.hip"
    )
    parser.add_argument("--gpu", action="store_true")
    args = parser.parse_args()
    build(args.hda.resolve(), args.hip.resolve(), args.gpu)
