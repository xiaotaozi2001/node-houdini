"""Spare controls for an editable working surface on one garment."""

import hou


def add_controls(node):
    group = node.parmTemplateGroup()
    group.append(
        hou.MenuParmTemplate(
            "surface_mode",
            "解算网格 / Simulation Surface",
            ("auto", "source", "proxy"),
            ("自动 / Auto", "原网格直通 / Source", "重建代理 / Rebuild Proxy"),
            help="自动模式仅在 PolyDoctor 改变点数或面数时重建。"
            " Auto rebuilds only when PolyDoctor changes the point or face count.",
        )
    )
    for name, label, default, maximum in (
        ("edge_size", "目标边长 (m) / Edge Length", 0.012, 0.05),
        ("min_area", "移除小片 (m²) / Minimum Piece Area", 0.0, 0.1),
        ("fragment_area", "清理碎片 (m²) / Final Minimum Area", 0.0, 0.01),
    ):
        group.append(
            hou.FloatParmTemplate(
                name,
                label,
                1,
                default_value=(default,),
                min=0.0001 if name == "edge_size" else 0.0,
                min_is_strict=True,
                max=maximum,
            )
        )
    node.setParmTemplateGroup(group)
