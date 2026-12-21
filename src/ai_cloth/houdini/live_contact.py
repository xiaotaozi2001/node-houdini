"""Rebuild both caches for a directly connected solver, in dependency order."""

import json

import hou


def contact_rebuild(node):
    contact_update(node, force=True)


_repairing = set()


def contact_update(node, *, force=False):
    key = node.sessionId()
    if key in _repairing:
        raise hou.NodeError("正在修复。Repair already running.")
    _repairing.add(key)
    try:
        return _contact_update(node, force=force)
    finally:
        _repairing.discard(key)


def _contact_update(node, *, force=False):
    """Retry once, and only if the upstream solver returned a preview."""
    baking_solver = False
    try:
        if not force:
            try:
                if node.parm("lock_inner"):
                    _verify_joint_source(node)
                return _bake_contacts(node)
            except _PendingSimulation:
                if not node.parm("auto_solver") or not node.evalParm("auto_solver"):
                    raise
        solver = _connected_solver(node)
        m = solver.hdaModule()
        if hasattr(m, "check_model"):
            m.check_model(solver, False)
        if hou.isUIAvailable():
            hou.ui.setStatusMessage("正在更新解算和修复 / Updating solver and repair")
        # sim_bake reports its own errors. A failed simulation must never
        # fall through to a second attempt at contact repair.
        baking_solver = True
        m.sim_bake(solver)
        baking_solver = False
        m.sim_verify(solver)
        _bake_contacts(node)
    except hou.OperationInterrupted:
        raise
    except Exception as exc:
        if hou.isUIAvailable() and not baking_solver:
            hou.ui.displayMessage(
                f"{node.path()} | 接触修复失败 / Repair failed\n\n{exc}",
                severity=hou.severityType.Error,
            )
        raise


def _verify_joint_source(node):
    # A short repair range cannot establish that earlier pin/body motion is unchanged.
    try:
        solver = _connected_solver(node)
    except hou.NodeError:
        return
    bank = solver.parm("clip").evalAsGeometry()
    if not bank or not bank.findGlobalAttrib("manifest"):
        return
    if "garments" in json.loads(bank.attribValue("manifest"))["sources"]:
        try:
            solver.hdaModule().sim_verify(solver)
        except hou.NodeError as exc:
            raise _PendingSimulation(f"联合输入已变化。Bake Solver first. {exc}") from exc


def _connected_solver(node):
    links = {c.inputIndex(): c for c in node.inputConnections()}
    if set(links) != {0, 1}:
        raise hou.NodeError("Connect both Solver outputs to Contact Repair.")
    solver = links[0].inputNode()
    if (
        links[1].inputNode() != solver
        or [links[i].outputIndex() for i in (0, 1)] != [0, 1]
        or not solver.type().name().startswith("aic::cloth_solver")
    ):
        raise hou.NodeError(
            "请将同一 Solver 的两个输出依次直连修复的两个输入。Connect both Solver outputs directly in order."
        )
    if node.evalParm("first") < solver.evalParm("first") or node.evalParm(
        "last"
    ) > solver.evalParm("last"):
        raise hou.NodeError(
            "修复帧范围超出解算范围。Repair range must be within the simulation."
        )
    m = solver.hdaModule()
    if node.parm("lock_inner") and not m.connected(solver, 1):
        raise hou.NodeError(
            "接触修复需要闭合人体。仅模拟衣服请在 Solver 点击烘焙解算。"
            "Connect a closed body or bake cloth on Solver alone."
        )
    return solver
