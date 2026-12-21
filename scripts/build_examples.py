"""Build the independent upstream GPU examples SOP in headless Houdini."""

import sys
from pathlib import Path

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.solver.backend import WEIGHT_HASH
from ai_cloth.ui.examples import parameters
from ai_cloth.ui.ports import label_ports


def build(path):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use headless hython with a fresh HDA path")
    path.parent.mkdir(parents=True, exist_ok=True)
    base = ROOT / "src/ai_cloth"
    sources = [
        "examples/catalog",
        "examples/rollout",
        "examples/runner",
        "ui/example_text",
        "houdini/example_cache",
        "houdini/example_controller",
    ]
    code = f"WEIGHT_HASH = {WEIGHT_HASH!r}\n" + "\n\n".join(
        (base / (src + ".py")).read_text(encoding="utf8") for src in sources
    )
    compile(code, "NeDOExamples", "exec")
    sub = hou.node("/obj").createNode("geo").createNode("subnet")
    reader = sub.createNode("python", "READ_NEDO")
    reader.parm("python").set("hou.pwd().parent().hdaModule().example_play(hou.pwd())")
    for index, label in enumerate(["preview", "surface", "body"]):
        source = reader
        if index:
            source = sub.createNode("blast", "ISOLATE_" + label.upper())
            source.setInput(0, reader)
            source.setParms(
                {"grouptype": "points", "group": "nedo_" + label, "negate": 1}
            )
        out = sub.createNode("output", "OUT_" + label.upper())
        out.parm("outputidx").set(index)
        out.setInput(0, source)
    reader.setDisplayFlag(True)
    reader.setRenderFlag(True)
    sub.layoutChildren()
    asset = sub.createDigitalAsset(
        name="aic::nedo_examples::0.1",
        description="node-houdini | NeDO GPU Examples",
        min_num_inputs=0,
        max_num_inputs=0,
        hda_file_name=path.as_posix(),
    )
    definition = asset.type().definition()
    definition.setMaxNumOutputs(3)
    definition.setParmTemplateGroup(parameters())
    label_ports(definition, [], ["Preview", "Simulation Surface", "Body"])
    definition.addSection("PythonModule", code)
    definition.setExtraFileOption("PythonModule/IsPython", True)
    definition.addSection(
        "Help",
        """= NeDO GPU Examples =

双语版可在顶部的“语言 / Language”中选择简体中文或 English。
选择案例后，点击“匹配场景帧率与范围”，再播放时间轴。该操作会设置场景帧率和播放范围。
“检查解算缓存”显示采样日志。“跳转到最大拉伸”和“跳转到最大穿入深度”可定位峰值。
“点位差”比较两次解算的同名点。深蓝表示零，红色表示达到设定阈值，灰色是碰撞体。
只有“运行 NeDO GPU 解算”会开始求解。请先设置 GPU Python 解释器和 NeDO 源码目录。
重新解算会保留基准结果，点击“切回基准缓存”即可恢复。

Choose an official YAML scene. The cache root contains one folder per case.
Only Run NeDO GPU starts the upstream solver. Set GPU Python and NeDO Checkout
before running. Sample data belongs in nedo-examples next to the checkout.
A new run preserves existing outputs. Use Baseline Cache restores the first run.

Match Scene FPS and Range changes the current scene timeline. Playback uses
the recorded times and interpolates between samples. Select Check Rollout to
validate the cache and view sampled metrics. These are not continuous checks.
The peak buttons go to the largest recorded edge ratio or positive body depth.
A check between saved samples shows an interpolated mesh, marked by the
nedo_interpolated detail attribute. Interior mass points are kept on output 2.

Comparison Run reads the same example in Comparison Cache Root. Point Difference
colors active simulation points by distance to that run. Dark blue means zero,
red means at least Red at (mm). Inspect nedo_delta_mm on points and nedo_rms_mm
and nedo_max_mm on detail. These distances do not measure penetration.
""",
    )
    print(path)


if __name__ == "__main__":
    build(
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else ROOT / "build/node-houdini_NeDO_Examples_0_1.hda"
    )
