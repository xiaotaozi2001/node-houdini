"""Runtime validation for the packaged Solver. No work is triggered by playback."""

import os
from pathlib import Path

import hou


def installed_environment(node):
    py, worker = sim_paths(node)
    root = os.environ.get("AI_CLOTH_ROOT")
    if not root or not py.is_file():
        raise hou.NodeError(
            "未配置外部解释器。Run manage_package.py install with --gpu-python and --nedo, then restart Houdini."
        )
    if worker != (Path(root) / "scripts/simulate_aligned.py").resolve():
        raise hou.NodeError(
            "运行脚本位置不符。Restore Worker Script to $AI_CLOTH_ROOT/scripts/simulate_aligned.py."
        )
    try:
        verify_bundle(root, workers_only=True)
        verify_nedo(nedo_home(worker))
        return worker_environment(os.environ.get("AI_CLOTH_CACHE"))
    except (OSError, ValueError) as exc:
        raise hou.NodeError(str(exc)) from exc
