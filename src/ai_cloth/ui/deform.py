"""Artist controls for the original and simulation mesh transfer."""

import hou


def parameters(*, animation_mask=False):
    group = hou.ParmTemplateGroup()
    group.append(hou.IntParmTemplate("restframe", "Rest Frame", 1, default_value=(1,)))
    if animation_mask:
        group.append(
            hou.StringParmTemplate(
                "animmask",
                "保留动画权重 / Animation Weight",
                1,
                help=(
                    "Optional float point attribute on the rest garment. "
                    "0 uses the proxy, 1 follows the current original exactly. "
                    "Remove non-simulated faces upstream of the solver."
                ),
            )
        )
    group.append(
        hou.FloatParmTemplate(
            "radius",
            "Capture Radius (m)",
            1,
            default_value=(0.01,),
            min=0,
            max=0.1,
            min_is_strict=True,
        )
    )
    measure = hou.ButtonParmTemplate("measure", "Use Mean Rest Edge Length")
    measure.setScriptCallbackLanguage(hou.scriptLanguage.Python)
    measure.setScriptCallback(
        "kwargs['node'].hdaModule().measure_radius(kwargs['node'])"
    )
    group.append(measure)
    for name, label, default in (
        ("minpt", "Minimum Points", 1),
        ("maxpt", "Maximum Points", 100),
    ):
        group.append(
            hou.IntParmTemplate(
                name,
                label,
                1,
                default_value=(default,),
                min=1,
                max=128,
                min_is_strict=True,
            )
        )
    group.append(
        hou.StringParmTemplate(
            "pieceattrib",
            "Piece Attribute",
            1,
            help="Optional attribute shared by the garment and lattice for separate panels.",
        )
    )
    group.append(
        hou.ToggleParmTemplate(
            "rigidprojection", "Rigid Projection", default_value=True
        )
    )
    return group
