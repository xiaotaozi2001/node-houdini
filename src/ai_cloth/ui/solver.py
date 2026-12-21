"""Parameter layout and callbacks for the GPU Solver SOP."""

import hou
from ai_cloth.solver.settings import SIM_FLOATS, SIM_INTS


def solver_parameters():
    group = hou.ParmTemplateGroup()

    def action(name, title):
        button = hou.ButtonParmTemplate(name, title)
        button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        button.setScriptCallback(
            f"kwargs['node'].hdaModule().sim_{name}(kwargs['node'])"
        )
        return button

    for key, title in [
        ("probe", "Check Backend"),
        ("bake", "Bake Simulation"),
        ("verify", "Verify Simulation"),
        ("clear", "Clear Simulation"),
    ]:
        group.append(action(key, title))

    def folder(name, title, items):
        group.append(hou.FolderParmTemplate(name, title, parm_templates=items))

    def number(key, title):
        default, lo, hi = (SIM_INTS if key in SIM_INTS else SIM_FLOATS)[key]
        kind = hou.IntParmTemplate if key in SIM_INTS else hou.FloatParmTemplate
        # Keep normal material settings reachable with the slider. Typed values
        # can still use the full range validated by the solver.
        slider_hi = min(hi, default * 5)
        return kind(
            key,
            title,
            1,
            default_value=(default,),
            min=lo,
            max=slider_hi,
            min_is_strict=True,
        )

    folder(
        "timing",
        "Simulation",
        [
            hou.IntParmTemplate("first", "First Frame", 1, default_value=(1,)),
            hou.IntParmTemplate("last", "Last Frame", 1, default_value=(25,)),
            number("substeps", "Substeps per Frame"),
            number("iterations", "Iterations per Substep"),
            number("gravity", "Gravity (-Y, m/s²)"),
            hou.ToggleParmTemplate(
                "native",
                "Sample Collider at Every Substep",
                help="Off interpolates adjacent frame poses. Pin targets always interpolate at substeps.",
            ),
            number("metrics_every", "Measure Every (frames)"),
        ],
    )
    folder(
        "material",
        "Fabric",
        [
            number(key, title)
            for key, title in [
                ("stitch_stiffness", "Stitch Stiffness"),
                ("density", "Areal Density (kg/m²)"),
                ("tri_ke", "Stretch Stiffness"),
                ("tri_ka", "Area Stiffness"),
                ("edge_ke", "Bending Stiffness"),
                ("friction", "Body Friction"),
                ("cloth_friction", "Cloth Friction"),
            ]
        ],
    )
    folder(
        "collision",
        "Collisions",
        [
            hou.MenuParmTemplate(
                "backend", "Broad Phase", ("counting", "grid"), ("Counting", "Grid")
            ),
            hou.ToggleParmTemplate("dat", "Enable DAT", default_value=True),
            number("body_mm", "Body Contact Radius (mm)"),
            number("cloth_mm", "Cloth Contact Radius (mm)"),
            number("query_mm", "Query Radius (mm)"),
            number("body_stiffness", "Body Contact Stiffness"),
            number("cloth_stiffness", "Cloth Contact Stiffness"),
        ],
    )
    folder(
        "runtime",
        "Runtime",
        [
            hou.StringParmTemplate(
                k,
                title,
                1,
                default_value=(value,),
                string_type=hou.stringParmType.FileReference,
            )
            for k, title, value in [
                ("interpreter", "GPU Python", "$AI_CLOTH_GPU_PYTHON"),
                ("worker", "Worker Script", "$AI_CLOTH_ROOT/scripts/simulate.py"),
            ]
        ],
    )
    clip = hou.DataParmTemplate("clip", "Embedded Simulation", 1)
    clip.hide(True)
    group.append(clip)
    return group
