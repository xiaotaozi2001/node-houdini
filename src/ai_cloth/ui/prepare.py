"""Controls for the original garment and the simulation surface."""

import hou


def parameters():
    group = hou.ParmTemplateGroup()
    group.append(
        hou.ToggleParmTemplate(
            "freeze",
            "Freeze Simulation Surface",
            default_value=True,
            help="Sample the working mesh at Rest Frame. Output 2 always follows input 1.",
        )
    )
    frame = hou.IntParmTemplate("restframe", "Rest Frame", 1, default_value=(1,))
    frame.setConditional(hou.parmCondType.DisableWhen, "{ freeze == 0 }")
    group.append(frame)
    for i in range(1, 4):
        # Each selection must use the numbering after all preceding cuts.
        picker = f"kwargs['node'].hdaModule().select_cut(kwargs, 'STAGE_{i - 1}')"
        group.append(
            hou.StringParmTemplate(
                f"remove{i}",
                f"Remove Faces {i}",
                1,
                tags={
                    "script_action": picker,
                    "script_action_help": "Select primitives on the current cut surface.",
                    "script_action_icon": "BUTTONS_reselect",
                },
                help=(
                    "Optional Blast primitive group or pattern. Uses the result of "
                    "the preceding cut. Leave blank to skip."
                ),
            )
        )
    group.append(
        hou.ToggleParmTemplate(
            "remesh",
            "Remesh Simulation Surface",
            default_value=True,
            help="Disable to preserve the cleaned mesh connectivity and point order.",
        )
    )
    size = hou.FloatParmTemplate(
        "targetsize",
        "Target Edge Length (m)",
        1,
        default_value=(0.01,),
        min=0.0,
        max=0.1,
        min_is_strict=True,
        help="Uniform sizing for Remesh. Changing this invalidates downstream point selections.",
    )
    size.setConditional(hou.parmCondType.DisableWhen, "{ remesh == 0 }")
    group.append(size)
    return group
