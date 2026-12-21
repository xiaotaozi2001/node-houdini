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
    "hda/AI_Cloth_Bilingual.hda": "1acd64b7997caa248f2228829e55b3b27cb0cf57654476ca5320e8d1c819b4b9",
    "hda/AI_Cloth_Bilingual_0_3.hda": "56bc1065e7a5a4a425d8ea776ac4eab9082544fbb3fc933c9a902ab8e90a94b3",
    "hda/AI_Cloth_Collider_0_1.hda": "904c8efd9f648c4233e681b74ba6cbdb255ea1a1195506034a10716620db0016",
    "hda/AI_Cloth_Contact_Repair_Bilingual_0_1.hda": "2b891d330f29165e252a6df19744825d1a5ece71d5177bf0515d3479dbef63ff",
    "hda/AI_Cloth_Contours_0_8.hda": "4a173635a46ecde8d6911e0fb61cd7fba39fd1f09e9c995bdadd8093a46641dc",
    "hda/AI_Cloth_Deform_0_1.hda": "f0bec2aced7e3b81c765a7e37a65220b72f9f4ca5cbea58e4e4f8047f2075eb9",
    "hda/AI_Cloth_Deform_0_2.hda": "b78aa59c1cd9107fc10a7c7f4cea4f2132ffd51027c36ff647d831cdc64b0857",
    "hda/AI_Cloth_Fit_VOP.hda": "c9c422b8550a90e8d4ad358dfe843a8b1fa23d600cef8eabad192d8d92cf4e61",
    "hda/AI_Cloth_Folds_0_7.hda": "1d4b6ac312d26a8a09c304aa1a2f56d5190372021de15bb6c34dff4d88b92fe4",
    "hda/AI_Cloth_Garments_M1.hda": "4f467b184ed8d96074e420c193b64cb9925576b143fc703aa89f38a153b871dc",
    "hda/AI_Cloth_Inspect_0_1.hda": "844d5307545928458b66945f81ca940de2ef294f8eb2e6f2fa78e46aa110113d",
    "hda/AI_Cloth_Layers_0_5.hda": "39a9a4a51f268baa8ccd6af69d9ad820d2565e12b5db556ca7553ad7e05ba9cd",
    "hda/AI_Cloth_Live_0_4.hda": "4d8ce1604d8b8b7906a741b066bbb012cddf904880429ee47c50c0de651f3991",
    "hda/AI_Cloth_Materials_M2.hda": "d03167f07fad481dcf0695f1564ac4fb467ee471c279b1971cb3cae29ff68c42",
    "hda/AI_Cloth_NeDO_Examples_0_1.hda": "1e13fd3fe68df1f594ecc8a4b18c56a9158b74f2bdd832691c2c4eb2fd024e38",
    "hda/AI_Cloth_Prepare_0_1.hda": "5980f9a66236f4fda4381eff9e4dfac26b812ed2fa87713c7934a500dde81f6a",
    "hda/AI_Cloth_Repair_v1_1_2.hda": "ac5fa07d9387d34de9c73149693aa44f676439936785fb615c3168f06befd7ad",
    "hda/AI_Cloth_Review_M3.hda": "36385bf61593b717a0427c6df431cc421aab50016b7ccabecfc105aa43a83268",
    "hda/AI_Cloth_Solver_0_2.hda": "e0e89c79f96fd24355843111b13e2d63435a3d46f6b71c8383419d16a8101a3b",
    "hda/AI_Cloth_Transfer_0_6.hda": "69ded1e0878cc046c442e9d68e8043b12984497471693b6af39752d0c8d8f017",
    "hda/package/AI_Cloth.hda": "4c221035912f08608b6d842f936915c20e4ed7de9780a851d79cd85495d3547d",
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
