"""Parameter interface and callback bindings for the local contact SOP."""

import hou


def parameters(
    *,
    live=False,
    layered=False,
    scoped=False,
    transfer=False,
    folds=False,
    contours=False,
):
    g = hou.ParmTemplateGroup()
    if live:
        g.append(
            hou.ToggleParmTemplate(
                "livepreview", "Preview Changed Inputs", default_value=True
            )
        )
        g.append(
            hou.ToggleParmTemplate(
                "auto_solver",
                "Rebake Stale Solver on Bake Repair",
                default_value=True,
                help="Only updates a directly connected solver on Bake Repair. Reuses matching simulations.",
            )
        )
        button = hou.ButtonParmTemplate("rebuild", "Rebake Solver and Repair")
        button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        button.setScriptCallback(
            "kwargs['node'].hdaModule().contact_rebuild(kwargs['node'])"
        )
        g.append(button)
    for key, title, value in [
        ("first", "First Frame", 1),
        ("last", "Last Frame", 25),
        ("steps", "Samples per Frame", 1),
    ]:
        g.append(hou.IntParmTemplate(key, title, 1, default_value=(value,)))
    for key, title, value, hi in [
        ("offset_mm", "Contact Offset (mm)", 0.55, 5),
        ("limit_mm", "Movement Limit (mm)", 12.0, 100),
    ]:
        g.append(
            hou.FloatParmTemplate(
                key,
                title,
                1,
                default_value=(value,),
                min=0.001,
                max=hi,
                min_is_strict=True,
            )
        )
    g.append(
        hou.IntParmTemplate(
            "passes",
            "Projection Passes",
            1,
            default_value=(9,),
            min=1,
            max=30,
            min_is_strict=True,
            max_is_strict=True,
        )
    )
    g.append(
        hou.StringParmTemplate(
            "weight",
            "Optional Point Mask",
            1,
            help="Movement mask in [0,1]. The pin and attach point groups are always locked.",
        )
    )
    g.append(
        hou.ToggleParmTemplate(
            "layers", "Separate Layers Using First Sample", default_value=True
        )
    )
    if layered:
        g.append(
            hou.IntParmTemplate(
                "lock_inner",
                "Protect Inner Layers",
                1,
                min=0,
                min_is_strict=True,
                max=8,
                help="Keep the first N layers fixed during repair only. Requires cloth_layer from Solver.",
            )
        )
    if scoped:
        g.append(
            hou.StringParmTemplate(
                "target_garment",
                "Repair Garment",
                1,
                help="One exact garment_id, string layer or path. Blank allows all garments.",
            )
        )
        previous = hou.DataParmTemplate("previous", "Previous Repair", 1)
        previous.hide(True)
        g.append(previous)
        button = hou.ButtonParmTemplate("rollback", "Restore Previous Repair")
        button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        button.setScriptCallback(
            "kwargs['node'].hdaModule().contact_rollback(kwargs['node'])"
        )
        g.append(button)
    if transfer:
        g.append(
            hou.FloatParmTemplate(
                "patch_mm",
                "Transfer Patch Radius (mm)",
                1,
                default_value=(0.0,),
                min=0,
                max=500,
                min_is_strict=True,
                max_is_strict=True,
                help="Zero uses standard repair. For post-deform patches select one garment, use the first sample and turn off Relax Local Folds. Influence fades to zero by 5/3 of the radius. Movement Limit still applies.",
            )
        )
    g.append(hou.ToggleParmTemplate("relax", "Relax Local Folds", default_value=True))
    if folds:
        g.append(
            hou.FloatParmTemplate(
                "fold_mm",
                "Within-Layer Adjustment (mm)",
                1,
                default_value=(0.0,),
                min=0,
                min_is_strict=True,
                max=5,
                help="Zero disables local fold adjustment. The total movement limit and point mask still apply.",
            )
        )
        g.append(
            hou.ToggleParmTemplate(
                "panels",
                "Separate Detached Panels",
                default_value=False,
                help="Allow smaller disconnected pieces of the selected garment to move. Pieces containing protected points are skipped.",
            )
        )
        g.append(
            hou.ToggleParmTemplate(
                "stabilize",
                "Smooth Repair Motion",
                default_value=False,
                help="Filter primary corrections using both adjacent samples, then recheck contacts. Endpoints keep their primary correction before fold adjustment.",
            )
        )
    if contours:
        for name, label, maximum, hint in (
            (
                "contour_mm",
                "Intersection Curve Adjustment (mm)",
                100,
                "Zero disables the extra pass. Select one garment. Limits additional motion while keeping Movement Limit relative to the input. Smooth Repair Motion also filters corrections away from the curves.",
            ),
            (
                "shell_mm",
                "Opposing Surface Search (mm)",
                50,
                "Optional first-sample search radius for opposing sides of a connected garment. Use with Intersection Curve Adjustment. Zero skips the search.",
            ),
        ):
            g.append(
                hou.FloatParmTemplate(
                    name,
                    label,
                    1,
                    default_value=(0.0,),
                    min=0,
                    max=maximum,
                    min_is_strict=True,
                    max_is_strict=True,
                    help=hint,
                )
            )
    for name, label, action in [
        ("bake", "Bake Repair", "contact_bake(kwargs['node'])"),
        ("prev", "Previous Issue", "contact_jump(kwargs['node'],-1)"),
        ("next", "Next Issue", "contact_jump(kwargs['node'],1)"),
        ("review", "Issue Summary", "contact_summary(kwargs['node'])"),
    ]:
        button = hou.ButtonParmTemplate(name, label)
        button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        button.setScriptCallback("kwargs['node'].hdaModule()." + action)
        g.append(button)
    g.append(
        hou.MenuParmTemplate(
            "view",
            "Contact Display",
            ("result", "input", "heat", "issues"),
            (
                "Repaired Positions",
                "Input Positions",
                "Movement Map",
                "Residual Contacts",
            ),
        )
    )
    for name, title, default in [
        ("interpreter", "GPU Python", "$AI_CLOTH_GPU_PYTHON"),
        ("worker", "Worker Script", "$AI_CLOTH_ROOT/scripts/repair_contacts.py"),
    ]:
        g.append(
            hou.StringParmTemplate(
                name,
                title,
                1,
                default_value=(default,),
                string_type=hou.stringParmType.FileReference,
            )
        )
    bank = hou.DataParmTemplate("clip", "Contact Cache", 1)
    bank.hide(True)
    g.append(bank)
    return g
