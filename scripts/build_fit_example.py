"""Standalone native example with no production mesh, external scripts or solver."""

import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]


def build(library, destination):
    if hou.isUIAvailable() or destination.exists():
        raise RuntimeError("Use headless hython and an unused HIP path")
    (definition,) = hou.hda.definitionsInFile(library.as_posix())
    definition.copyToHDAFile("Embedded")
    hou.hda.installFile("Embedded")
    obj = hou.node("/obj").createNode("geo", "FIT_VOP_DEMO")

    def node(kind, name, x, y, *inputs, **params):
        n = obj.createNode(kind, name, exact_type_name=kind.startswith("aic::"))
        n.setPosition(hou.Vector2(x, y))
        for i, source in enumerate(inputs):
            n.setInput(i, source)
        n.setParms(params)
        return n

    def label(n, text, rgb):
        n.setColor(hou.Color(rgb))
        n.setComment(text)
        n.setGenericFlag(hou.nodeFlag.DisplayComment, True)

    cloth = node(
        "grid",
        "REPLACE_CLOTH",
        -3,
        6,
        rows=55,
        cols=55,
        sizex=0.42,
        sizey=0.42,
        ty=0.135,
    )
    body = node(
        "sphere",
        "REPLACE_COLLIDER",
        3,
        6,
        type="poly",
        freq=10,
        radx=0.17,
        rady=0.16,
        radz=0.17,
    )
    label(cloth, "衣服 / Garment", (0.11, 0.44, 0.56))
    label(body, "碰撞体 / Collider", (0.4, 0.4, 0.47))
    fit = node(
        "aic::cloth_fit_vop::0.1",
        "FIT_VOP",
        0,
        3.6,
        cloth,
        body,
        gap_mm=8.0,
        limit_mm=45.0,
    )
    label(fit, "双击查看 FIT_BY_SURFACE", (0.16, 0.58, 0.42))
    result = node("null", "OUT_FITTED", 0, 1.9, fit)
    label(result, "贴合后的衣服 / Output", (0.16, 0.58, 0.42))
    collider = node("color", "BODY_COLOR", 5, 2, body)
    collider.parmTuple("color").set((0.24, 0.28, 0.36))
    branches = []
    for source, word, x, color in [
        (cloth, "BEFORE", -4, (0.84, 0.27, 0.07)),
        (result, "AFTER", 2, (0.02, 0.56, 0.47)),
    ]:
        paint = node("color", word + "_COLOR", x, 0, source)
        paint.parmTuple("color").set(color)
        pair = node("merge", word + "_PAIR", x, -1.3, paint, collider)
        branch = node(
            "xform", word, x, -2.6, pair, tx=-0.26 if word == "BEFORE" else 0.26
        )
        branches.append(branch)
    preview = node("merge", "COMPARE", -1, -4, *branches)
    label(preview, "左为输入，右为贴合 / Before and after", (0.23, 0.41, 0.55))
    preview.setDisplayFlag(True)
    preview.setRenderFlag(True)
    obj.setDisplayFlag(True)
    fit.setCurrent(True, clear_all_selected=True)
    note = obj.createStickyNote()
    note.setBounds(hou.BoundingRect(-12, 2, -5, 6))
    note.setTextSize(0.22)
    note.setText(
        "换模型 / Custom input\n\n第一口接衣服，第二口接法线朝外的碰撞面。\n调节 FIT_VOP，以毫米控制间距和位移上限。\n输出取 OUT_FITTED，COMPARE 只做对照。\n\nConnect polygon cloth and an outward collider.\nUse OUT_FITTED for geometry in its original space."
    )
    assert preview.geometry() and fit.geometry().boundingBox().maxvec()[1] > 0.16
    # Stock viewport color nodes may themselves contain a SideFX wrangle.
    for n in (*obj.children(), *fit.allSubChildren()):
        assert n.type().name() not in ("python", "attribwrangle", "stash"), n.path()
    for n in obj.allSubChildren():
        assert n.type().name() not in ("python", "stash"), n.path()
    hou.hipFile.save(destination.as_posix())
    hou.hipFile.load(destination.as_posix(), ignore_load_warnings=True)
    fit = hou.node("/obj/FIT_VOP_DEMO/FIT_VOP")
    assert fit.type().definition().libraryFilePath() == "Embedded"
    assert fit.geometry().pointCount() == 55 * 55 and not fit.errors()
    print("Reopened standalone fit example", destination)


if __name__ == "__main__":
    library = (
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else ROOT / "build/node-houdini_Fit_VOP.hda"
    )
    destination = (
        Path(sys.argv[2]).resolve()
        if len(sys.argv) > 2
        else ROOT / "build/node-houdini_Fit_Demo.hip"
    )
    build(library, destination)
