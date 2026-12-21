"""UI for independent shot review. Runtime and geometry live in houdini/."""

import hou


def parameters():
    group = hou.ParmTemplateGroup()
    group.append(
        hou.MenuParmTemplate(
            "stage",
            "Review Stage",
            ("solve", "repair", "deform", "final"),
            ("Solver Output", "Repair Output", "Point Deform", "Final Edits"),
            default_value=3,
        )
    )
    group.append(
        hou.MenuParmTemplate(
            "source",
            "Subframe Source",
            ("auto", "frame_interpolation", "substep"),
            (
                "Detect or Record SOP Sample",
                "Frame Interpolation",
                "Confirmed Substeps",
            ),
            help="Only select Confirmed Substeps for a source with recorded solver substeps.",
        )
    )
    for name, title, value in [
        ("first", "First Frame", 1),
        ("last", "Last Frame", 25),
        ("steps", "Samples per Frame", 4),
    ]:
        group.append(hou.IntParmTemplate(name, title, 1, default_value=(value,)))
    group.append(hou.StringParmTemplate("extra", "Extra Offsets", 1))
    group.append(
        hou.ToggleParmTemplate("heat", "Show Contact Colors", default_value=False)
    )

    def button(name, title, action):
        b = hou.ButtonParmTemplate(name, title)
        b.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        b.setScriptCallback("kwargs['node'].hdaModule()." + action)
        group.append(b)

    button("scan", "Scan Range", "review_scan(kwargs['node'])")
    button("review", "Verify Delivery Samples", "review_summary(kwargs['node'])")
    button("prev", "Previous Issue", "review_jump(kwargs['node'],-1)")
    button("next", "Next Issue", "review_jump(kwargs['node'],1)")
    group.append(hou.StringParmTemplate("note", "Review Note or Exception", 1))
    group.append(
        hou.StringParmTemplate(
            "diagnostic",
            "Diagnostic JSON",
            1,
            string_type=hou.stringParmType.FileReference,
        )
    )
    button("save", "Save Diagnostic Copy", "review_export(kwargs['node'])")
    for key, title, value in [
        ("interpreter", "GPU Python", "$AI_CLOTH_GPU_PYTHON"),
        ("worker", "Worker Script", "$AI_CLOTH_ROOT/scripts/review_contacts.py"),
    ]:
        group.append(
            hou.StringParmTemplate(
                key,
                title,
                1,
                default_value=(value,),
                string_type=hou.stringParmType.FileReference,
            )
        )
    bank = hou.DataParmTemplate("clip", "Inspection", 1)
    bank.hide(True)
    group.append(bank)
    return group
