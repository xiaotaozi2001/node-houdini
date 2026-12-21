"""Additional Solver 0.3 parameters. All parameter IDs remain language independent."""

import hou

from ai_cloth.alignment.options import CLOTH_PRESETS
from ai_cloth.examples.catalog import CASES
from ai_cloth.ui.layers import layer_parameters
from ai_cloth.ui.solver import solver_parameters


def aligned_parameters(*, live=False, layered=False, materials=False):
    group = solver_parameters()
    if materials:
        for key, label in (
            ("density", "Default Density (kg/m²)"),
            ("edge_ke", "Default Bending Stiffness"),
            ("tri_ke", "Global Stretch Stiffness"),
            ("tri_ka", "Global Area Stiffness"),
            ("friction", "Global Body Friction"),
            ("cloth_friction", "Global Cloth Friction"),
        ):
            field = group.find(key)
            field.setLabel(label)
            group.replace(key, field)
    if live:
        group.insertBefore(
            "probe",
            hou.ToggleParmTemplate(
                "livepreview", "Preview Changed Inputs", default_value=True
            ),
        )
        button = hou.ButtonParmTemplate("checkmodel", "Check Replacement Model")
        button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        button.setScriptCallback(
            "kwargs['node'].hdaModule().check_model(kwargs['node'])"
        )
        group.insertBefore("probe", button)
    worker = group.find("worker")
    worker.setDefaultValue(("$AI_CLOTH_ROOT/scripts/simulate_aligned.py",))
    group.replace("worker", worker)
    if layered:
        layer_parameters(group)
    preset = hou.MenuParmTemplate(
        "profile",
        "NeDO Preset",
        (("custom",) if layered else ()) + CLOTH_PRESETS,
        (("Custom Geometry",) if layered else ())
        + tuple(CASES[k] for k in CLOTH_PRESETS),
        help="Applies parameters only. Connect your own input geometry. The menu alone never changes the solve.",
    )
    button = hou.ButtonParmTemplate(
        "applyprofile", "Apply Preset" if layered else "Apply YAML Parameters"
    )
    button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
    button.setScriptCallback("kwargs['node'].hdaModule().sim_profile(kwargs['node'])")
    group.insertBefore("probe", preset)
    group.insertBefore("probe", button)

    def num(key, title, default, limit):
        return hou.FloatParmTemplate(
            key,
            title,
            1,
            default_value=(default,),
            min=0.0,
            min_is_strict=True,
            max=limit,
        )

    def integer(key, title, default, limit):
        return hou.IntParmTemplate(
            key,
            title,
            1,
            default_value=(default,),
            min=0,
            min_is_strict=True,
            max=limit,
        )

    constraints = [
        hou.ToggleParmTemplate(
            "require_rest",
            "Require Rest Attribute",
            help="Read rest from input 1. When disabled, missing rest falls back to P.",
        ),
        hou.ToggleParmTemplate(
            "panels",
            "Align Sewn Rest Panels",
            help="Rigidly fit each rest panel to its initial position. Requires input 3.",
        ),
        hou.ToggleParmTemplate("repeat_seams", "Keep Repeated Stitches"),
        num("attach_ke", "Attachment Stiffness", 0.0, 2000.0),
        hou.ToggleParmTemplate(
            "alt",
            "Use Collision Faces from Input 4",
            help="Input 4 must keep every point of input 2 in the same order at the first frame.",
        ),
        hou.ToggleParmTemplate(
            "db",
            "Deformable Body",
            help="Output 2 carries the solved body. Off passes the incoming animation through.",
        ),
        num("target_ke", "Body Target Stiffness", 100.0, 1000.0),
        num("membrane_ke", "Body Membrane Stiffness", 800.0, 2000.0),
        hou.MenuParmTemplate(
            "regularization",
            "Body Regularization",
            ("membrane", "laplacian", "none"),
            ("Membrane", "Laplacian", "None"),
        ),
        num("query_scale", "Body Query Scale", 1.2, 4.0),
    ]
    for item in constraints[6:]:
        item.setConditional(hou.parmCondType.DisableWhen, "{ db == 0 }")
    group.insertBefore(
        "runtime",
        hou.FolderParmTemplate("binding", "Bindings", parm_templates=constraints),
    )
    diagnostics = [
        integer("rings", "Filter Rings", 2, 8),
        integer("check_steps", "Check Every N Steps", 0, 120),
        hou.IntParmTemplate(
            "rowreserve",
            "Grid Row Reserve",
            2,
            default_value=(0, 0),
            min=0,
            min_is_strict=True,
            max=2048,
        ),
        hou.IntParmTemplate(
            "pairreserve",
            "Graph Pair Reserve",
            2,
            default_value=(0, 0),
            min=0,
            min_is_strict=True,
            max=1048576,
        ),
        hou.ToggleParmTemplate(
            "warn_stretch",
            "Report Stretch Above 4x Without Stopping",
            help="For diagnostic runs only. Numerical failure and contact overflow still stop the solve.",
        ),
    ]
    group.insertBefore(
        "runtime",
        hou.FolderParmTemplate("checks", "Advanced", parm_templates=diagnostics),
    )
    period = group.find("metrics_every")
    period.setConditional(hou.parmCondType.DisableWhen, "{ check_steps > 0 }")
    group.replace("metrics_every", period)
    return group
