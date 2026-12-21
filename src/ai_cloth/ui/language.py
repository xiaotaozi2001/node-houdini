"""Create both interface layouts at build time. Only the selected layout is displayed."""

import hou

from ai_cloth.ui.ports import label_ports
from ai_cloth.ui.translations import ZH


def chinese(template):
    if template.label():
        template.setLabel(ZH[template.label()])
    if template.help():
        template.setHelp(ZH[template.help()])
    tags = template.tags()
    if tags.get("script_action_help"):
        tags["script_action_help"] = ZH[tags["script_action_help"]]
        template.setTags(tags)
    if isinstance(template, hou.FolderParmTemplate):
        template.setParmTemplates([chinese(item) for item in template.parmTemplates()])
    elif (
        isinstance(template, (hou.StringParmTemplate, hou.MenuParmTemplate))
        and template.menuLabels()
    ):
        template.setMenuLabels([ZH[text] for text in template.menuLabels()])
    return template


def bilingual_layout(definition, inputs, outputs):
    fixed = hou.ParmTemplateGroup()
    language = hou.MenuParmTemplate(
        "language", "语言 / Language", ("zh", "en"), ("简体中文", "English")
    )
    language.setScriptCallbackLanguage(hou.scriptLanguage.Python)
    language.setScriptCallback(
        "kwargs['node'].hdaModule().apply_language(kwargs['node'])"
    )
    fixed.append(language)
    en = hou.ParmTemplateGroup()
    zh = hou.ParmTemplateGroup()
    for item in definition.parmTemplateGroup().entries():
        if item.isHidden():
            # In particular, the geometry and revision caches are never replaced.
            fixed.append(item)
        else:
            en.append(item)
            zh.append(chinese(item))
    definition.addSection("Interface_en", en.asDialogScript())
    definition.addSection("Interface_zh", zh.asDialogScript())
    definition.setParmTemplateGroup(fixed)
    label_ports(definition, inputs, outputs)
