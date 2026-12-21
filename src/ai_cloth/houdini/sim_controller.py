"""HDA callbacks for backend check, transactional bake and full verification."""

import json

import hou


def sim_status(message):
    print(message)
    if hou.isUIAvailable():
        hou.ui.setStatusMessage(message)


def sim_probe(node):
    with hou.InterruptableOperation(
        "Checking GPU", "NeDO contact test", open_interrupt_dialog=True
    ) as op:
        result = sim_process(node, op)
    if not result["contact_verified"]:
        raise hou.NodeError("NeDO did not verify contact")
    message = f"{result['device']} | CUDA {result['torch_cuda']} | {result['steps']} contact steps passed"
    sim_status(message)
    if hou.isUIAvailable():
        hou.ui.displayMessage(
            message,
            details=f"{result['python']}\nPyTorch {result['torch']}\nModel SHA256 {result['weights_sha256']}",
        )


_baking = set()


def sim_bake(node):
    key = node.sessionId()
    if key in _baking:
        raise hou.NodeError("正在烘焙。Bake already running.")
    sim_status(f"{node.path()} | 正在检查解算输入 / Checking simulation inputs…")
    _baking.add(key)
    try:
        _sim_bake(node)
    except hou.OperationInterrupted:
        sim_status("已取消烘焙 / Bake cancelled")
        raise
    except Exception as exc:
        # A parameter callback can send uncaught errors only to the console.
        # Keep raising so a chained repair cannot run against a stale clip.
        title = f"{node.path()} | 烘焙失败 / Bake failed"
        detail = str(exc).strip()
        reason = detail.splitlines()[-1] if detail else type(exc).__name__
        sim_status(f"{title} — {reason}")
        if hou.isUIAvailable():
            hou.ui.displayMessage(
                f"{title}\n\n{reason if 'Traceback (' in detail else detail}",
                severity=hou.severityType.Error,
                details=detail if "Traceback (" in detail else "",
            )
        raise
    finally:
        _baking.discard(key)


def _sim_bake(node):
    if hasattr(node.hdaModule(), "installed_environment"):
        node.hdaModule().installed_environment(node)
    s = sim_settings(node)
    identity = sim_identity(node)
    if not identity:
        raise hou.NodeError(
            "Check GPU Python, simulate.py, AI_CLOTH_NEDO and the checkpoint."
        )
    initial_pairs = 0
    if node.parm("layer_mode"):
        hits = node.hdaModule().check_layer_start(
            node, dialog=False, require_clean=True
        )
        initial_pairs = len(hits["same"])
    with hou.InterruptableOperation(
        "Bake Simulation", "Sampling cloth and collider", open_interrupt_dialog=True
    ) as op:
        data, src = sim_sample(node, s, op)
        result = sim_process(node, op, data, s)
        if (
            initial_pairs
            and json.loads(str(result["log"])).get("initial_self_pairs")
            != initial_pairs
        ):
            raise hou.NodeError(
                "Worker and first-frame checks disagree. Check the input mesh."
            )
        if sim_settings(node) != s or sim_identity(node) != identity:
            raise hou.NodeError("Simulation settings or backend changed during bake.")
        if "garments" in src and sim_sample(node, s, None)[1] != src:
            raise hou.NodeError(
                "联合输入已变，请重新烘焙。Garments changed during bake."
            )
        report = sim_store(node, s, src, data, result, identity, op)
    sim_status(
        f"烘焙完成 / Bake complete | NeDO | {report['device']} | {report['frames']} frames | {report['steps']} steps | {report['seconds']} s | PyTorch peak {report['peak_mib']} MiB"
        + (
            f" | 首帧已有层内自交 / Initial self pairs {initial_pairs}"
            if initial_pairs
            else ""
        )
        + (
            f" | WARNING: {report['stretched_checks']} checks above 4x stretch"
            if report.get("stretched_checks")
            else ""
        )
    )


def sim_verify(node):
    s = sim_settings(node)
    bank = node.parm("clip").evalAsGeometry()
    header = sim_header(node, bank, s)
    if sim_identity(node) != header["identity"]:
        raise hou.NodeError("Cannot verify GPU environment, worker or weights")
    with hou.InterruptableOperation(
        "Verify Simulation", open_interrupt_dialog=True
    ) as op:
        _, src = sim_sample(node, s, op)
        if src != header["sources"]:
            raise hou.NodeError("Cloth, pins or collider animation changed. Rebake.")
        for i in range(frame_count(s)):
            sim_frame(bank, header, i)
            op.updateProgress(0.25 + 0.74 * (i + 1) / frame_count(s))
    sim_status(f"Verified inputs and cache for {frame_count(s)} frames.")


def sim_clear(node):
    node.parm("clip").set(hou.Geometry())
    sim_status("Simulation cleared on this node.")
