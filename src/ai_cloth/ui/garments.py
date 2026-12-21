"""Bilingual garment SOP connector names and parameters."""

import hou

from ai_cloth.solver.settings import SIM_FLOATS

GARMENT_PORTS = {
    "constraints": (
        "Constraints · 衣物约束",
        ["工作网格 / Working Mesh", "局部缝线（可选） / Local Stitches (Optional)"],
        ["约束网格 / Constrained Cloth", "局部缝线 / Local Stitches"],
    ),
    "pack": (
        "Pack · 衣物打包",
        ["约束网格 / Constrained Cloth", "局部缝线 / Local Stitches"],
        ["衣物包 / Packed Garment"],
    ),
    "unpack": (
        "Unpack · 衣物解包",
        ["合并衣物包 / Merged Garments"],
        ["联合布料 / Joint Cloth", "全局缝线 / Solver Stitches"],
    ),
}


def garment_parameters(kind, *, materials=False):
    group = hou.ParmTemplateGroup()

    def action(key, label):
        button = hou.ButtonParmTemplate(key, label)
        button.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        button.setScriptCallback(f"kwargs['node'].hdaModule().{key}(kwargs['node'])")
        group.append(button)

    def text(key, label, value=""):
        group.append(hou.StringParmTemplate(key, label, 1, default_value=(value,)))

    if kind != "constraints":
        action("show_packages", "Inspect Garments")
        return group

    text("garment", "Garment ID", "garment")
    group.append(hou.IntParmTemplate("layer", "Layer (Inner to Outer)", 1))
    if materials:
        text("material_id", "Material ID (Blank Uses Garment ID)")
        for key, label, toggle in (
            ("density", "Areal Density (kg/m²)", "Override Density"),
            ("edge_ke", "Bending Stiffness", "Override Bending"),
        ):
            control = "override_" + key
            group.append(
                hou.ToggleParmTemplate(
                    control,
                    toggle,
                    help="Off uses Solver defaults. Stretch, area and friction are global.",
                )
            )
            default, low, high = SIM_FLOATS[key]
            number = hou.FloatParmTemplate(
                key,
                label,
                1,
                default_value=(default,),
                min=low,
                min_is_strict=True,
                max=min(default * 10, high),
            )
            number.setConditional(
                hou.parmCondType.DisableWhen, "{ " + control + " == 0 }"
            )
            group.append(number)
    else:
        text("material_id", "Material ID (Global Fabric)", "shared")
    for key, label in (("pin", "Pin"), ("attach", "Attach")):
        text(key + "_group", label + " Group")
        text(key + "_mask", label + " Mask")
        group.append(
            hou.FloatParmTemplate(
                key + "_threshold",
                label + " Above (On/Off)",
                1,
                default_value=(0.1,),
                help="Adds points above the threshold to the group. Weights do not scale stiffness.",
            )
        )
    group.append(hou.ToggleParmTemplate("paint_seams", "Pair Painted Points by ID"))
    text("side_a", "Stitch A Mask", "stitch_A")
    text("side_b", "Stitch B Mask", "stitch_B")
    text("pair_attr", "Integer Pair ID", "pair_id")
    group.append(
        hou.FloatParmTemplate(
            "seam_threshold", "Stitch Above (On/Off)", 1, default_value=(0.1,)
        )
    )
    action("bind_topology", "Bind Topology for Temporary IDs")
    binding = hou.StringParmTemplate("binding", "Topology Digest", 1)
    binding.hide(True)
    group.append(binding)
    action("show_counts", "Count Constraints")
    return group
