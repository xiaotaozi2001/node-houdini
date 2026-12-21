"""Editable SOP inputs for upstream NeDO files and replacement geometry."""

from pathlib import Path

import hou


def inlet(parent, name, source, x):
    port = parent.createNode("null", "IN_" + name)
    port.setPosition(hou.Vector2(x, 4.5))
    port.setInput(0, source)
    port.setColor(hou.Color((0.08, 0.55, 0.45)))
    port.setComment("替换此处上游 / Connect your SOP here")
    port.setGenericFlag(hou.nodeFlag.DisplayComment, True)
    return port


def inputs(parent, folder, garment, body, frames):
    code = Path(__file__).with_name("case_source.py").read_text(encoding="utf-8")

    def source(role, name, file, x):
        n = parent.createNode("python", "READ_" + name)
        n.setPosition(hou.Vector2(x, 6.5))
        layout = n.parmTemplateGroup()
        layout.insertBefore(
            "python",
            hou.StringParmTemplate(
                "source", "NeDO NPZ", 1, string_type=hou.stringParmType.FileReference
            ),
        )
        part = hou.StringParmTemplate("part", "Part", 1, default_value=(role,))
        part.hide(True)
        layout.append(part)
        layout.append(
            hou.IntParmTemplate("samples", "Samples", 1, default_value=(frames,))
        )
        reload_button = hou.ButtonParmTemplate("reloadsource", "Reload Source")
        reload_button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        reload_button.setScriptCallback("kwargs['node'].cook(force=True)")
        layout.insertBefore("python", reload_button)
        n.setParmTemplateGroup(layout)
        n.parm("source").set((folder / file).as_posix())
        n.parm("python").set(code)
        return inlet(parent, name, n, x)

    return (
        source("cloth", "CLOTH", "garment.npz", -5),
        source("body", "BODY", "body.npz", -1.5),
        source("seams", "STITCHES", "garment.npz", 2)
        if "stitch_indices" in garment
        else None,
        source("alternate", "COLLISION", "body.npz", 5.5)
        if "body_triangles_without_hands" in body
        else None,
    )
