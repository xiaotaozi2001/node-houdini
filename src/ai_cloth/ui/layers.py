"""Layer controls for the bilingual solver."""

import hou


def layer_parameters(group):
    mode = hou.MenuParmTemplate(
        "layer_mode",
        "Garment Layers",
        ("auto", "attribute", "groups", "connectivity", "single", "stack"),
        (
            "Auto: Attribute or Connectivity",
            "Layer Attribute",
            "Primitive Groups",
            "Connected Pieces",
            "One Garment",
            "Stack Copies Along Normals",
        ),
        help="Merge garments into input 1. Auto tries the selected attribute, path, name, then connectivity. Separate panels can share a layer.",
    )
    attribute = hou.StringParmTemplate(
        "layer_attribute",
        "Layer Attribute",
        1,
        default_value=("layer",),
        help="Use one integer or string on either points or primitives. Examples: layer, name, path.",
    )
    order = hou.StringParmTemplate(
        "layer_order",
        "Inner to Outer",
        1,
        help="Comma-separated names or IDs, e.g. shirt,coat. Required for groups. Default order is numeric or first appearance.",
    )
    count = hou.IntParmTemplate(
        "layer_count",
        "Number of Copies",
        1,
        default_value=(2,),
        min=2,
        max=10,
        min_is_strict=True,
    )
    gap = hou.FloatParmTemplate(
        "layer_gap",
        "Copy Spacing (mm)",
        1,
        default_value=(8.0,),
        min=0.01,
        max=30,
        min_is_strict=True,
        help="Use a single clean garment with outward winding. Check for intersections before baking.",
    )
    colors = hou.ToggleParmTemplate("layer_colors", "Color by Layer")
    allow_self = hou.ToggleParmTemplate(
        "allow_initial_self",
        "Allow Initial Self-Intersections Within a Layer",
        default_value=False,
        help="Simulate the input mesh as is. Existing folds may stay intersecting. Body and between-layer intersections still block the first frame.",
    )
    hide = hou.parmCondType.HideWhen
    attribute.setConditional(hide, "{ layer_mode != auto layer_mode != attribute }")
    order.setConditional(
        hide, "{ layer_mode == single } { layer_mode == stack } { layer_mode == auto }"
    )
    for item in (count, gap):
        item.setConditional(hide, "{ layer_mode != stack }")
    for item in (mode, attribute, order, count, gap, colors, allow_self):
        group.insertBefore("checkmodel", item)
    check = hou.ButtonParmTemplate("checklayers", "Check Initial Intersections")
    check.setScriptCallbackLanguage(hou.scriptLanguage.Python)
    check.setScriptCallback(
        "kwargs['node'].hdaModule().check_layer_start(kwargs['node'])"
    )
    group.insertAfter("checkmodel", check)
