"""Per-node language callback embedded in the bilingual asset library."""

import hou


def apply_language(node):
    # Definition parameters cannot be relabeled per instance in Houdini.
    # Replace only our spare templates. Their channel names and types are identical.
    definition = node.type().definition()
    token = node.parm("language").evalAsString()
    layout = hou.ParmTemplateGroup()
    layout.setToDialogScript(definition.sections()["Interface_" + token].contents())
    current = node.parmTemplateGroup()
    for item in layout.entries():
        if current.find(item.name()) is None:
            current.append(item)
        else:
            current.replace(item.name(), item)
    node.setParmTemplateGroup(current)
