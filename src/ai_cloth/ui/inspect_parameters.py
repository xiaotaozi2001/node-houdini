"""Inspector controls only."""

import hou


def parameters():
    group = hou.ParmTemplateGroup()
    for name, title, default in [
        ("first", "First Frame", 1),
        ("last", "Last Frame", 25),
        ("steps", "Samples per Frame", 4),
    ]:
        group.append(hou.IntParmTemplate(name, title, 1, default_value=(default,)))
    group.append(hou.StringParmTemplate("extra", "Extra Offsets", 1))
    for name, title, action in [
        ("scan", "Scan Range", "inspect_scan(kwargs['node'])"),
        ("prev", "Previous Issue", "inspect_jump(kwargs['node'],-1)"),
        ("next", "Next Issue", "inspect_jump(kwargs['node'],1)"),
        ("review", "Issue Summary", "inspect_summary(kwargs['node'])"),
    ]:
        button = hou.ButtonParmTemplate(name, title)
        button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        button.setScriptCallback("kwargs['node'].hdaModule()." + action)
        group.append(button)
    group.append(
        hou.ToggleParmTemplate(
            "heat",
            "Show Contact Colors",
            default_value=True,
            help="Red: body intersection or inside. Purple: self-intersection. Amber: near contact. Teal: clear.",
        )
    )
    group.append(
        hou.FloatParmTemplate(
            "near",
            "Near Contact (mm)",
            1,
            default_value=(3.0,),
            min=0,
            max=20,
            min_is_strict=True,
        )
    )
    for k, title, value in [
        ("interpreter", "CPU Python", "$AI_CLOTH_PYTHON"),
        ("worker", "Worker Script", "$AI_CLOTH_ROOT/scripts/scan_contacts.py"),
    ]:
        group.append(
            hou.StringParmTemplate(
                k,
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
