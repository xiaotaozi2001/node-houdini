"""Promoted controls for the native garment fit network."""

import hou


def parameters():
    ui = hou.ParmTemplateGroup()
    ui.append(
        hou.StringParmTemplate(
            "group",
            "处理点组 / Points",
            1,
            help="留空处理全部点。Leave empty for all points.",
        )
    )
    for key, label, value, hi in [
        ("gap_mm", "最小间距 / Clearance (mm)", 4.0, 30.0),
        ("lift_mm", "最小外扩 / Minimum lift (mm)", 0.0, 30.0),
        ("limit_mm", "位移上限 / Maximum push (mm)", 25.0, 60.0),
    ]:
        ui.append(
            hou.FloatParmTemplate(
                key,
                label,
                1,
                default_value=(value,),
                min=0.0,
                max=hi,
                min_is_strict=True,
            )
        )
    ui.append(hou.ToggleParmTemplate("reverse", "翻转碰撞法线 / Reverse normals"))
    ui.append(
        hou.ToggleParmTemplate(
            "overlap",
            "清理重叠面 / Remove overlapping faces",
            help="移除重复面的两侧和未使用的点，可能改变点号。Removes both overlapping faces and unused points. May renumber points.",
        )
    )
    return ui
