"""Build an editable native SOP network before pin, rest and layer assignment."""

from ai_cloth.ui.working_mesh import add_controls


def create_working_mesh(source, name="AUTO_PROXY"):
    """Return a separate branch. The source and its existing wires stay intact."""
    subnet = source.parent().createNode("subnet", name)
    subnet.setInput(0, source)
    add_controls(subnet)

    def add(kind, label, upstream, **settings):
        sop = subnet.createNode(kind, label)
        sop.setInput(0, upstream)
        sop.setParms(settings)
        return sop

    def prune(mesh, suffix, threshold):
        pieces = add(
            "connectivity",
            "PIECES" + suffix,
            mesh,
            connecttype=1,
            attribname="__work_piece",
        )
        areas = add(
            "measure::2.0",
            "AREA" + suffix,
            pieces,
            grouptype="prims",
            measure="area",
            integrationdomain="piece",
            pieceattrib="__work_piece",
            attribname="__work_area",
        )
        filtered = add(
            "blast",
            "PRUNE" + suffix,
            areas,
            grouptype="prims",
            group=f'@__work_area<`ch("../{threshold}")`',
        )
        # A small replacement garment must not disappear at a previous scale's threshold.
        keep = add("switch", "KEEP_NONEMPTY" + suffix, mesh)
        keep.setInput(1, filtered)
        keep.parm("input").setExpression(f'nprims("../{filtered.name()}")>0')
        return keep

    direct = add("null", "SOURCE", subnet.indirectInputs()[0])
    repair = add("polydoctor", "SEPARATE", direct, intersect=2)
    mesh = add(
        "remesh::2.0",
        "PROXY",
        prune(repair, "", "min_area"),
        iterations=5,
        boundarydeviation=0.002,
        smoothing=0.12,
    )
    mesh.parm("targetsize").setExpression('ch("../edge_size")')
    checked = add("polydoctor", "CHECK_REMESH", mesh, intersect=2, nonmanifoldpt=2)
    clean = add(
        "clean",
        "CLEAN",
        prune(checked, "_FINAL", "fragment_area"),
        deldegengeo=0,
        delunusedpts=1,
        removeunusedgrp=0,
    )
    output = add(
        "attribdelete",
        "CLEAR",
        clean,
        primdel="valid_poly repaired_poly __work_piece __work_area",
        ptdel="valid_pt modified_pt",
    )
    switch = add("switch", "USE_IF_NEEDED", direct)
    switch.setInput(1, output)
    switch.parm("input").setExpression(
        'if(ch("../surface_mode")==0, '
        'nprims("../SOURCE")!=nprims("../SEPARATE") || npoints("../SOURCE")!=npoints("../SEPARATE"), '
        'ch("../surface_mode")==2)'
    )
    # Fully overlapping shells can cause PolyDoctor to remove every face.
    # Keep the original visible and let Solver report the invalid input.
    safe = add("switch", "KEEP_GARMENT", direct)
    safe.setInput(1, switch)
    safe.parm("input").setExpression('nprims("../USE_IF_NEEDED")>0')
    add("output", "OUT", safe)
    safe.setDisplayFlag(True)
    safe.setRenderFlag(True)
    subnet.layoutChildren()
    return subnet
