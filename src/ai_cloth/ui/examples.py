"""Controls for the independent, upstream GPU example player."""

import hou

from ai_cloth.examples.catalog import CASES


def parameters():
    g = hou.ParmTemplateGroup()
    g.append(
        hou.StringParmTemplate(
            "example",
            "NeDO Example",
            1,
            default_value=("two-layers",),
            menu_items=tuple(CASES),
            menu_labels=tuple(CASES.values()),
            help="Select one of the original YAML scenes. Playback uses the saved GPU samples.",
        )
    )
    g.append(
        hou.MenuParmTemplate(
            "view",
            "Playback",
            ("active", "reference", "difference"),
            menu_labels=("Active Run", "Comparison Run", "Point Difference (mm)"),
            help="Difference shows the active mesh. Dark blue is zero, red is at or above the selected distance. Body remains grey.",
        )
    )
    scale = hou.FloatParmTemplate(
        "distance",
        "Red at (mm)",
        1,
        default_value=(50.0,),
        min=0.01,
        max=200.0,
        min_is_strict=True,
    )
    scale.setConditional(hou.parmCondType.DisableWhen, "{ view != difference }")
    g.append(scale)
    g.append(hou.IntParmTemplate("first", "Start Frame", 1, default_value=(1,)))
    for key, title in [
        ("fit", "Match Scene FPS and Range"),
        ("verify", "Check Rollout"),
        ("edge", "Jump to Peak Stretch"),
        ("depth", "Jump to Peak Body Depth"),
        ("bake", "Run NeDO GPU"),
        ("reset", "Use Baseline Cache"),
    ]:
        btn = hou.ButtonParmTemplate(key, title)
        btn.setScriptCallbackLanguage(hou.scriptLanguage.Python)
        btn.setScriptCallback(
            f"kwargs['node'].hdaModule().example_{key}(kwargs['node'])"
        )
        g.append(btn)
    for name, label, default, kind in [
        (
            "directory",
            "Example Cache Root",
            "$HIP/NeDO_Official",
            hou.fileType.Directory,
        ),
        (
            "reference",
            "Comparison Cache Root",
            "$HIP/NeDO_GPU_Repeat",
            hou.fileType.Directory,
        ),
        ("interpreter", "GPU Python", "$AI_CLOTH_GPU_PYTHON", hou.fileType.Any),
        (
            "upstream",
            "NeDO Checkout",
            "$AI_CLOTH_ROOT/third_party/nedo",
            hou.fileType.Directory,
        ),
    ]:
        g.append(
            hou.StringParmTemplate(
                name,
                label,
                1,
                default_value=(default,),
                string_type=hou.stringParmType.FileReference,
                file_type=kind,
            )
        )
    runs = hou.StringParmTemplate("runs", "Active Run IDs", 1, default_value=("{}",))
    runs.hide(True)
    g.append(runs)
    return g
