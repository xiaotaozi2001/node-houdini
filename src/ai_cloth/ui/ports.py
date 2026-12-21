"""Build-time connector labels shared by node-houdini assets."""

import json


def label_ports(definition, inputs, outputs):
    """Houdini stores connector labels in the asset dialog, outside its parm group."""
    dialog = definition.sections()["DialogScript"]
    body, end, tail = dialog.contents().rpartition("}")
    if not end:
        raise ValueError("Incomplete asset dialog")
    lines = [
        line
        for line in body.splitlines()
        if not line.lstrip().startswith(("inputlabel", "outputlabel"))
    ]
    for direction, labels in (("input", inputs), ("output", outputs)):
        for port, label in enumerate(labels, 1):
            title = json.dumps(label, ensure_ascii=False)
            lines.append(f"    {direction}label {port} {title}")
    dialog.setContents("\n".join(lines) + "\n" + end + tail)
