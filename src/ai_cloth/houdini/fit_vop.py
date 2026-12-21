"""Build a native Attribute VOP. The resulting geometry cooks without Python."""

import hou


def prepare(parent, source):
    """Forget transient source indices and triangulate after all topology edits."""
    clean = parent.createNode("attribdelete", "CLEAR_OLD_INDICES")
    clean.setInput(0, source)
    clean.parm("primdel").set("__aic_a __aic_b __aic_c __aic_d")
    divide = parent.createNode("divide", "TRIANGULATE_AFTER_EDITS")
    divide.setInput(0, clean)
    divide.setParms({"usemaxsides": 1, "numsides": 3})
    overlap = parent.createNode("clean", "CLEAN_OVERLAPS")
    overlap.setInput(0, divide)
    overlap.setParms(
        {"fixoverlap": 1, "deleteoverlap": 1, "deldegengeo": 0, "delunusedpts": 1}
    )
    switch = parent.createNode("switch", "OPTIONAL_CLEANUP")
    switch.setInput(0, divide)
    switch.setInput(1, overlap)
    switch.parm("input").setExpression('ch("../overlap")')
    return switch


def fit_network(parent, cloth, body):
    cloth = prepare(parent, cloth)
    normal = parent.createNode("normal", "OUTWARD_NORMALS")
    normal.setInput(0, body)
    normal.setParms({"type": 0, "overridenormal": 1})
    normal.parm("reverse").setExpression('ch("../reverse")')
    sop = parent.createNode("attribvop", "FIT_BY_SURFACE")
    sop.setInput(0, cloth)
    sop.setInput(1, normal)
    sop.parm("bindgroup").setExpression('chs("../group")')
    build_graph(sop)
    for key in ("gap_mm", "lift_mm", "limit_mm"):
        sop.parm(key).setExpression(f'ch("../{key}") * 0.001')
    return sop


def build_graph(sop):
    g, out = sop.node("geometryvopglobal1"), sop.node("geometryvopoutput1")
    g.setPosition(hou.Vector2(-14, 4))
    out.setPosition(hou.Vector2(20, 4))
    point = (g, g.outputNames().index("P"))
    collider = (g, g.outputNames().index("OpInput2"))

    def vop(kind, name, x, y, *inputs, **values):
        v = sop.createNode(kind, name)
        v.setPosition(hou.Vector2(x, y))
        v.setParms(values)
        for i, src in enumerate(inputs):
            if src is not None:
                if isinstance(src, tuple):
                    v.setInput(i, *src)
                else:
                    v.setInput(i, src)
        return v

    def control(key, label, x, y):
        n = vop("parameter", key.upper(), x, y, parmname=key, parmlabel=label)
        n.setColor(hou.Color((0.13, 0.55, 0.42)))
        return n

    hit = vop("xyzdist", "CLOSEST_TRIANGLE", -11, 1, collider, None, point)
    position = vop(
        "primuv", "SURFACE_P", -8, 2, collider, None, (hit, 1), (hit, 2), attrib="P"
    )
    smooth = vop(
        "primuv", "SURFACE_N", -8, -1, collider, None, (hit, 1), (hit, 2), attrib="N"
    )
    direction = vop("normalize", "OUTWARD", -5, -1, smooth)
    delta = vop("subtract", "FROM_SURFACE", -5, 3, point, position)
    distance = vop("dot", "SIGNED_GAP", -2, 2, delta, direction)
    gap = control("gap_mm", "Clearance (m)", -2, 5)
    need = vop("subtract", "MISSING_GAP", 1, 3, gap, distance)
    lift = control("lift_mm", "Minimum lift (m)", 1, 0)
    push = vop("max", "AT_LEAST_LIFT", 4, 2, need, lift)
    limit = control("limit_mm", "Maximum push (m)", 4, 5)
    bounded = vop("min", "LIMIT_PUSH", 7, 3, push, limit)
    offset = vop("multiply", "PUSH_VECTOR", 11, 1, direction, bounded)
    result = vop("add", "FITTED_POSITION", 15, 4, point, offset)
    out.setInput(0, result)
