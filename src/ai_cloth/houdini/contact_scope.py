"""Scoped permissions and one-level, reversible repair history for Contact Repair."""

import hashlib
import json

import hou
import numpy as np


def scope_rest(g):
    return fingerprint(buf(g, "rest")) if g.findPointAttrib("rest") else ""


def scope_layers(g):
    _, _, layers, _ = review_layout(g)
    ids = review_owners(topology(g, hou.frame(), 1), layers, g.pointCount())
    if np.any(ids < 0):
        raise hou.NodeError(
            "Isolated point or shared seam between layers. Split by layer."
        )
    return ids


def scope_mask(g, settings, weights):
    name = settings["target_garment"].strip()
    if not name:
        return
    info, pieces, _, _ = review_layout(g)
    if not info["garment_attribute"] or name not in info["garments"]:
        raise hou.NodeError("Unknown garment. Check garment_id, layer or path: " + name)
    owners = review_owners(topology(g, hou.frame(), 1), pieces, g.pointCount())
    weights[owners != info["garments"].index(name)] = 0


def save_previous(node, bank):
    current = node.parm("clip").evalAsGeometry()
    if current and current.findGlobalAttrib("manifest"):
        if current.attribValue("checksum") == bank.attribValue("checksum"):
            node.parm("clip").set(bank)
            return
        node.parm("previous").set(current)
    node.parm("clip").set(bank)


def contact_rollback(node):
    bank = node.parm("previous").evalAsGeometry()
    if not bank or not bank.findGlobalAttrib("manifest"):
        raise hou.NodeError("没有可回退的修复。No previous repair.")
    text = bank.attribValue("manifest")
    if hashlib.sha256(text.encode()).hexdigest() != bank.attribValue("checksum"):
        raise hou.NodeError("Damaged previous repair")
    h = json.loads(text)
    previous = h["settings"]
    current = contact_settings(node)
    if previous["fps"] != current["fps"] or set(previous) != set(current):
        raise hou.NodeError("Repair schema or FPS changed")
    changes = {k: v for k, v in previous.items() if v != current[k]}
    for key in changes:
        parm = node.parm(key)
        if parm.keyframes() or parm.isLocked() or parm.getReferencedParm() != parm:
            raise hou.NodeError(
                "Preserve animated or linked parameter. Restore manually: " + key
            )
    with hou.InterruptableOperation(
        "Verify previous repair", open_interrupt_dialog=True
    ) as op:
        for i in range(len(h["rows"])):
            contact_sample(node, bank, h, i)
            op.updateProgress((i + 1) / len(h["rows"]))
    with hou.undos.group("Restore previous repair"):
        try:
            node.setParms(changes)
            contact_header(node, bank)
            save_previous(node, bank)
        except Exception:
            node.setParms({k: current[k] for k in changes})
            raise
