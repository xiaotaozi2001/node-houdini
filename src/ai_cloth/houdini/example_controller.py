"""User-initiated commands. Cooking the SOP never launches a simulation."""

import json
import math
import time
import uuid
from pathlib import Path

import hou


def example_chinese(node):
    language = node.parm("language")
    return language is not None and language.evalAsString() == "zh"


def example_fit(node):
    _, report, _ = node.hdaModule().example_data(node)
    start = node.evalParm("first")
    fps = report["fps"]
    end = start + math.ceil(report["duration"] * fps - 1e-6)
    hou.setFps(fps)
    hou.playbar.setFrameRange(start, end)
    hou.playbar.setPlaybackRange(start, end)
    hou.setFrame(start)


def example_verify(node):
    module = node.hdaModule()
    module.cached_example.cache_clear()
    _, report, _ = module.example_data(node)
    title, details = module.report_text(
        report, module.example_path(node)[1], example_chinese(node)
    )
    print(title, details)
    if hou.isUIAvailable():
        hou.ui.displayMessage(title, details=details, details_expanded=True)
    return report


def example_edge(node):
    _, report, _ = node.hdaModule().example_data(node)
    hou.setFrame(node.evalParm("first") + report["edge_time"] * hou.fps())


def example_depth(node):
    _, report, _ = node.hdaModule().example_data(node)
    if not report["depth_mm"]:
        zh = example_chinese(node)
        if report["depth_mm"] is None:
            message = (
                "此案例未记录碰撞体穿入深度。"
                if zh
                else "No body depth metric for this example."
            )
        else:
            message = (
                "已采样的检查时刻未检出正穿入深度。"
                if zh
                else "No positive body depth in the sampled checks."
            )
        if hou.isUIAvailable():
            hou.ui.displayMessage(message)
        else:
            print(message)
        return
    hou.setFrame(node.evalParm("first") + report["depth_time"] * hou.fps())


def example_reset(node):
    key = node.evalParm("example")
    node.hdaModule().sequence_files(key)
    runs = json.loads(node.evalParm("runs"))
    node.hdaModule().read_rollout(Path(node.evalParm("directory")) / key, key)
    runs.pop(key, None)
    node.parm("runs").set(json.dumps(runs))
    node.parm("view").set(0)


def example_bake(node):
    m = node.hdaModule()
    key = node.evalParm("example")
    required = m.sequence_files(key)
    directory = Path(node.evalParm("directory")).resolve()
    root = Path(node.evalParm("upstream")).resolve()
    python = Path(node.evalParm("interpreter")).resolve()
    revision = uuid.uuid4().hex
    baseline = directory / key
    target = directory / "runs" / key / revision
    started = time.monotonic()
    zh = example_chinese(node)
    operation = f"正在解算 {key}" if zh else f"Running {key}"
    try:
        with hou.InterruptableOperation(
            "NeDO GPU", operation, open_interrupt_dialog=True
        ) as op:

            def update(step):
                label = f"第 {step} 步" if zh else f"Step {step}"
                op.updateLongProgress(
                    -1, f"{key} | {label} | {time.monotonic() - started:.1f} s"
                )

            m.launch_example(python, root, key, required, m.WEIGHT_HASH, target, update)
            _, report = m.read_rollout(target, key)
            if not baseline.exists():
                target.rename(baseline)
                target = baseline
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        prefix = "NeDO GPU 解算失败。请检查运行环境和案例数据。\n" if zh else ""
        raise hou.NodeError(prefix + str(exc)) from exc
    if (
        key != node.evalParm("example")
        or directory != Path(node.evalParm("directory")).resolve()
    ):
        raise hou.NodeError(
            f"案例或目录已更改，解算结果保存在 {target}"
            if zh
            else f"Selection changed. Completed run retained at {target}"
        )
    runs = json.loads(node.evalParm("runs"))
    if target == baseline:
        runs.pop(key, None)
    else:
        runs[key] = revision
    node.parm("runs").set(json.dumps(runs))
    node.parm("view").set(0)
    m.cached_example.cache_clear()
    node.node("READ_NEDO").cook(force=True)
    print(
        f"{key} | {report['steps']} NeDO GPU steps in {report['seconds']:.2f} s | {target}"
    )
