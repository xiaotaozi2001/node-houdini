"""Build a portable SOP with an inspectable native VOP network."""

import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.houdini.fit_vop import fit_network
from ai_cloth.ui.fit import parameters
from ai_cloth.ui.ports import label_ports


def build(path):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython and an unused library path")
    path.parent.mkdir(parents=True, exist_ok=True)
    sub = hou.node("/obj").createNode("geo").createNode("subnet")
    sub.setParmTemplateGroup(parameters())
    result = fit_network(sub, *sub.indirectInputs()[:2])
    output = sub.createNode("output", "OUT_FITTED")
    output.setInput(0, result)
    result.setDisplayFlag(True)
    result.setRenderFlag(True)
    sub.layoutChildren()
    asset = sub.createDigitalAsset(
        name="aic::cloth_fit_vop::0.1",
        description="node-houdini | Fit VOP · 服装贴合",
        min_num_inputs=2,
        max_num_inputs=2,
        hda_file_name=path.as_posix(),
    )
    definition = asset.type().definition()
    definition.setParmTemplateGroup(parameters())
    label_ports(
        definition,
        ["手工处理后的衣服 / Edited cloth", "朝外碰撞面 / Collider"],
        ["已贴合三角网格 / Fitted triangles"],
    )
    definition.addSection(
        "Help",
        """= node-houdini Fit VOP =

接入手工处理后的衣服和法线朝外的碰撞体。单位为米，参数以毫米显示。
进入 FIT_BY_SURFACE 可查看所有计算节点。最小外扩和最小间距修正取较大位移，
再受位移上限限制。留空点组会处理全部点。请在本节点之后设置 rest 和固定点。
本节点仅做初始位置调整，无法消除所有自交或替代布料解算。

Connect the edited polygon garment and an outward-facing collider.
Controls are in mm for meter-scale scenes. Inside FIT_BY_SURFACE the signed
gap uses the closest surface point and its interpolated normal. The larger
of minimum lift and clearance correction is capped by maximum push.
Set rest after fitting. Check intersections before simulation.
""",
    )
    print(path)


if __name__ == "__main__":
    build(
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else ROOT / "build/node-houdini_Fit_VOP.hda"
    )
