"""Package Contact Repair as a separate bilingual SOP for existing Solver HIPs."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import hou
from build_bilingual import BODY, CLOTH, ROOT, localize
from build_inspect import build_indexed

from ai_cloth.ui.contact_parameters import parameters


def build(path):
    if hou.isUIAvailable() or path.exists():
        raise RuntimeError("Use a new path in headless hython")
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as folder:
        base = Path(folder) / "base.hda"
        library = Path(folder) / "contact.hda"
        asset = build_indexed(
            base,
            "contact_cache",
            "contact_playback",
            "aic::cloth_contact_repair::0.1",
            "node-houdini Contact Repair",
            parameters,
        )
        localize(
            base,
            library,
            "Contact Repair · 接触修复",
            [CLOTH, BODY],
            ["修复结果 / Repaired Cloth"],
        )
        asset.parent().destroy()
        hou.hda.uninstallFile(base.as_posix())
        library.rename(path)
    print(path)


if __name__ == "__main__":
    build(
        Path(sys.argv[1]).resolve()
        if len(sys.argv) > 1
        else ROOT / "build/node-houdini_Contact_Repair_Bilingual_0_1.hda"
    )
