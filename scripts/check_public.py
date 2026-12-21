"""Check index contents including forced additions, without displaying matched secrets."""

import hashlib
import re
import subprocess
from pathlib import PurePosixPath

ROOT_FILES = {
    ".gitignore",
    ".gitattributes",
    ".githooks/pre-commit",
    "README.md",
    "AGENTS.md",
    "THIRD_PARTY_NOTICES.md",
    "requirements.txt",
    "integrations/houdini_mcp/SETUP.md",
    "src/ai_cloth/houdini/index.vfl",
}
PREFIXES = (
    "src/ai_cloth/",
    "scripts/",
    "tests/",
    "integrations/houdini_mcp/extensions/",
)
SENSITIVE = re.compile(
    rb"(?i)(?:[a-z]:[\\/](?:users|python\d+|dcc_test)[\\/]|/(?:home|users)/[\w.-]+/|github_pat_[a-z0-9_]{20,}|gh[pousr]_[a-z0-9]{30,}|sk-[a-z0-9_-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|https?://[^/\s]+:[^/\s]+@)"
)


# Binary assets must match the exact libraries reviewed after hotl extraction.
PUBLIC_HDA = {
    "hda/node-houdini_Bilingual.hda": "3e79745987ec67ba2f2a4e6dbef9cb70ad2bb3f9ab9412f646c68613ffd5e7cc",
    "hda/node-houdini_Bilingual_0_3.hda": "84cf3c965fecb6cf6745f01dba529307fb0a8463a5e43e9a2ba71c552225472d",
    "hda/node-houdini_Collider_0_1.hda": "782cf5d70af55a5a162f05e767eddf25711028449d8f6a6f25224d3bb9487739",
    "hda/node-houdini_Contact_Repair_Bilingual_0_1.hda": "38e1e8e07cacf53769c72fe88b180e6a183f2ae1d890bee18ed9ffd48fd44552",
    "hda/node-houdini_Contours_0_8.hda": "6ca69835ad1d43ca16d56a5ccf1d7df518e84310dabe420e6233720dc874123e",
    "hda/node-houdini_Deform_0_1.hda": "91cb26b0e547678ee35d5d0cd61d681702ee555b405f86c41725cdda12af8df8",
    "hda/node-houdini_Deform_0_2.hda": "ea0b99dc9453f8c0560b103d7c6c0916b7829a0c2c0de196a8b85557b13541f2",
    "hda/node-houdini_Fit_VOP.hda": "c6ae3d50b010ba95642eb535cd151ed9aa6a17bebfd32f193547a2049835aa61",
    "hda/node-houdini_Folds_0_7.hda": "6a7c14f8e674abc1b7e0818303cfd2f5dd469dd5dbdd81562aeabe0f578c7827",
    "hda/node-houdini_Garments_M1.hda": "9b4abb7be55b6ab9d3f066e4aaeb5ac087938c1fb19eddd9952f98d3a05f6e52",
    "hda/node-houdini_Inspect_0_1.hda": "61c8496987ce2d872131320796c669f9560a4ff901821ec78b180a950eeac1f4",
    "hda/node-houdini_Layers_0_5.hda": "2e1a207f44aa9ebd2f541f055fbcf9b3a751a6197f10ff9946cd170976ea859d",
    "hda/node-houdini_Live_0_4.hda": "4404aa55d9847f543f9be9c2b4643e88fcdfad68cb994d653215ddd0f9810668",
    "hda/node-houdini_Materials_M2.hda": "ec193752bbabcf98464be1e5b6c0bb19494dd7fc9bcbcaacd0449e0cabf751e5",
    "hda/node-houdini_NeDO_Examples_0_1.hda": "3c930d8ef2755a35c436ad3927f071f84475b0e5fc83e7e945ad6474a8b6f189",
    "hda/node-houdini_Prepare_0_1.hda": "e456de798de4e8b36f20fd5263aa7c9ffb6ad98314a56c4c6b94bd3d1a7fe113",
    "hda/node-houdini_Repair_v1_1_2.hda": "cfdb3c12f846dca6a7a9c4c7c4eb799e40fcf4419cd2f3fa5581a2ed3dc83c2e",
    "hda/node-houdini_Review_M3.hda": "56a08d740cd0d14f4a6ba4159ee44d86a99caedb93b92a9a8529e4766f77189d",
    "hda/node-houdini_Solver_0_2.hda": "e0c4f58cefd3d0dacaec6c3caba5f740a0668061f147b34a0e09f56ea791c230",
    "hda/node-houdini_Transfer_0_6.hda": "fec118b571ddaf992ccb3d90466833502fb69be8738a941439427a495b64348c",
    "hda/package/node-houdini.hda": "5531ce190c14cb98392d29c06e1deddcf2969fc4f3f3a3fe001415191ff9c1aa",
}


def allowed(path):
    name = PurePosixPath(path)
    if re.search(r"(?i)prd|pdr|\.env|__pycache__", path):
        return False
    return path in PUBLIC_HDA or path in ROOT_FILES or (
        path.startswith(PREFIXES) and name.suffix == ".py"
    )


def git(*args):
    return subprocess.check_output(["git", *args])


def main():
    rejected = []
    entries = git("ls-files", "--stage", "-z").split(b"\0")[:-1]
    for item in entries:
        meta, raw = item.split(b"\t", 1)
        mode, oid, stage = meta.split()
        path = raw.decode()
        if mode not in (b"100644", b"100755") or stage != b"0" or not allowed(path):
            rejected.append(path)
            continue
        data = git("cat-file", "blob", oid.decode())
        if path in PUBLIC_HDA:
            if hashlib.sha256(data).hexdigest() != PUBLIC_HDA[path]:
                rejected.append(path)
        elif len(data) > 1024 * 1024 or b"\0" in data or SENSITIVE.search(data):
            rejected.append(path)
    if rejected:
        raise SystemExit("Review blocked files: " + ", ".join(rejected))
    print(f"Public index check passed ({len(entries)} files)")


if __name__ == "__main__":
    main()
