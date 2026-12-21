"""Parameters for the collision proxy and two local soft transforms."""

import hou


def parameters():
    group = hou.ParmTemplateGroup()
    group.append(
        hou.ToggleParmTemplate(
            "fill",
            "Fill Boundary Loops",
            default_value=False,
            help="Add triangle fans to simple open loops. Inspect the caps before baking.",
        )
    )
    boundary = hou.StringParmTemplate(
        "boundary",
        "Boundary Edge Group",
        1,
        help="Optional edge group for PolyFill. Empty fills every boundary when enabled.",
    )
    boundary.setConditional(hou.parmCondType.DisableWhen, "{ fill == 0 }")
    group.append(boundary)
    group.append(
        hou.ToggleParmTemplate(
            "strict",
            "Require Closed Collider",
            default_value=True,
            help="Check triangle or quad faces, nonzero area and paired directed edges. Does not check self-intersections.",
        )
    )
    for name, label, value in (
        ("start", "Hold Until Frame", 1),
        ("release", "Restore at Frame", 14),
    ):
        group.append(
            hou.FloatParmTemplate(
                name, label, 1, default_value=(value,), min=1, max=120
            )
        )
    for slot in ("1", "2"):
        group.append(hou.SeparatorParmTemplate("sep" + slot))
        points = hou.StringParmTemplate(
            "group" + slot,
            "Point Group " + slot,
            1,
            help="Select points or enter a point group on input 1. Leave empty to skip this transform.",
        )
        points.setTags(
            {
                "script_action": "import soputils\nkwargs['geometrytype'] = (hou.geometryType.Points,)\nkwargs['inputindex'] = 0\nsoputils.selectGroupParm(kwargs)",
                "script_action_icon": "BUTTONS_reselect",
                "script_action_help": "Select points on the original collider.",
            }
        )
        group.append(points)
        group.append(
            hou.FloatParmTemplate(
                "shift" + slot,
                "Initial Offset (m)",
                3,
                default_value=(0.0, 0.0, 0.0),
                min=-0.1,
                max=0.1,
                naming_scheme=hou.parmNamingScheme.XYZW,
            )
        )
        group.append(
            hou.FloatParmTemplate(
                "radius" + slot,
                "Soft Radius (m)",
                1,
                default_value=(0.1,),
                min=0,
                max=0.5,
                min_is_strict=True,
            )
        )
    return group
