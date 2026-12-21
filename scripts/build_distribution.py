"""Assemble only the versioned runtime, selected definitions and synthetic clip banks."""

import argparse
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import hou
from build_bilingual import ROOT, BODY, CLOTH, localize
from build_solver import build as build_solver
from check_public import SENSITIVE
from create_cloth_examples import setup, bake
from ai_cloth.runtime.contract import (
    PACKAGE_VERSION,
    NEDO_REVISION,
    NEDO_SHA256,
    NEDO_TREE,
    verify_bundle,
    file_hash,
    verify_nedo,
)
from ai_cloth.runtime.installation import (
    package_data,
    settings_for_package,
    check_runtime,
)

LIBRARY = "houdini/otls/node-houdini.hda"
SAMPLES = {
    f"examples/{case}/{kind}.bgeo.sc"
    for case in ("two", "four")
    for kind in ("solver", "repair", "review")
}
SCRIPTS = (
    "simulate.py",
    "simulate_aligned.py",
    "solve.py",
    "check_layer_start.py",
    "repair_contacts.py",
    "review_contacts.py",
    "verify_delivery.py",
    "probe_runtime.py",
    "manage_package.py",
    "build_material_example.py",
    "build_garment_example.py",
    "create_cloth_examples.py",
    "accept_package.py",
)
MODULES = (
    "alignment",
    "runtime",
    "core",
    "collision",
    "solver",
    "layers",
    "inspection",
    "repair",
)


def copy_runtime(destination):
    files = [ROOT / "scripts" / script for script in SCRIPTS]
    files.append(ROOT / "tests/check_package_session.py")
    package = ROOT / "src/ai_cloth"
    files.extend(
        [
            package / "__init__.py",
            package / "houdini/delivery.py",
            ROOT / "THIRD_PARTY_NOTICES.md",
            ROOT / "requirements.txt",
        ]
    )
    for folder in MODULES:
        files.extend((package / folder).glob("*.py"))
    for item in files:
        if item.is_symlink() or not item.resolve().is_relative_to(ROOT):
            raise ValueError("Invalid source " + item.name)
        path = destination / item.relative_to(ROOT)
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(item, path)
    text = (ROOT / "README.md").read_text(encoding="utf8")
    start = text.index("## Houdini 22 安装包")
    end = text.index("\n## ", start + 4)
    (destination / "START_HERE.md").write_text(
        "# node-houdini " + PACKAGE_VERSION + "\n\n" + text[start:end] + "\n",
        encoding="utf8",
    )


def collect_assets(source, output):
    # Houdini prioritizes an installed library over an embedded type of the same name.
    # Preserve all existing shot definitions, even when their source matches ours.
    editions = {
        "Bilingual_0_3": (
            "cloth_prepare_bilingual::0.1",
            "cloth_collider_bilingual::0.1",
            "cloth_deform_bilingual::0.1",
            "garment_repair_bilingual::1.1.2",
        ),
        "Fit_VOP": ("cloth_fit_vop::0.1",),
        "Garments_M1": (
            "cloth_constraints_bilingual::0.1",
            "cloth_pack_bilingual::0.1",
            "cloth_unpack_bilingual::0.1",
        ),
        "Materials_M2": (
            "cloth_constraints_bilingual::0.2",
            "cloth_pack_bilingual::0.2",
            "cloth_unpack_bilingual::0.2",
        ),
        "Review_M3": (
            "cloth_contact_repair_bilingual::0.5",
            "cloth_inspect_bilingual::0.2",
        ),
        "Transfer_0_6": ("cloth_contact_repair_bilingual::0.6",),
        "Folds_0_7": ("cloth_contact_repair_bilingual::0.7",),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    records = {}
    for edition, selected in editions.items():
        path = source / ("node-houdini_" + edition + ".hda")
        available = {
            d.nodeTypeName(): d for d in hou.hda.definitionsInFile(path.as_posix())
        }
        for token in selected:
            original = available["aic::" + token]
            key = "aic_pkg::" + token
            original.copyToHDAFile(
                output.as_posix(), key, original.description() + " [Package]"
            )
            records[key] = {
                "source": path.name,
                "source_type": original.nodeTypeName(),
                "source_sha256": file_hash(path),
            }
    with TemporaryDirectory(dir=output.parent) as tmp:
        base = Path(tmp) / "solver.hda"
        previous = set(hou.node("/obj").children())
        build_solver(
            base, aligned=True, live=True, layered=True, materials=True, installed=True
        )
        localize(
            base,
            output,
            "Solver · 安装版联合解算 0.8",
            [
                CLOTH,
                BODY,
                "缝合线 / Stitches",
                "替代碰撞面 / Alternate Collision Faces",
            ],
            [CLOTH, BODY],
            target_version="0.8",
        )
        for obj in set(hou.node("/obj").children()) - previous:
            obj.destroy()
        hou.hda.uninstallFile(base.as_posix())
    records["aic::cloth_solver_bilingual::0.8"] = {
        "source": "build_solver.py",
        "source_sha256": file_hash(ROOT / "scripts/build_solver.py"),
    }
    definitions = hou.hda.definitionsInFile(output.as_posix())
    if len(definitions) != len(records) or {
        d.nodeTypeName() for d in definitions
    } != set(records):
        raise ValueError("Unexpected definitions in library")
    for d in definitions:
        records[d.nodeTypeName()]["title"] = d.description()
    return records


def catalog(folder):
    items = {}
    for path in sorted(folder.rglob("*")):
        if path.is_file() and path != folder / "manifest.json":
            key = path.relative_to(folder).as_posix()
            if (
                path.is_symlink()
                or (
                    key != LIBRARY
                    and key not in SAMPLES
                    and path.suffix not in (".py", ".txt", ".md")
                )
                or SENSITIVE.search(path.read_bytes())
            ):
                raise ValueError("Unexpected file or local path in " + key)
            items[key] = file_hash(path)
    return items


def write_manifest(folder, assets, backend=None):
    data = {
        "version": PACKAGE_VERSION,
        "houdini": hou.applicationVersionString(),
        "assets": assets,
        "nedo": {
            "revision": NEDO_REVISION,
            "runtime_sha256": NEDO_TREE,
            "checkpoint_sha256": NEDO_SHA256,
        },
        "files": catalog(folder),
    }
    if backend:
        if not SAMPLES.issubset(data["files"]) or LIBRARY not in data["files"]:
            raise ValueError("Missing synthetic samples or HDA in package")
        data["tested"] = {
            k: backend[k]
            for k in (
                "system",
                "version",
                "device",
                "torch",
                "torch_cuda",
                "packages",
                "contact_verified",
                "steps",
                "points",
                "seconds",
                "peak_mib",
            )
        }
    (folder / "manifest.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf8"
    )
    verify_bundle(folder)
    return data


def build(folder, source, cache):
    archive = folder.with_name(folder.name + ".zip")
    if (
        hou.isUIAvailable()
        or hou.applicationVersion()[0] != 22
        or archive.exists()
        or folder.exists()
    ):
        raise RuntimeError(
            "Use Houdini 22 headless hython with unused directory and ZIP names"
        )
    nedo = Path(os.environ.get("AI_CLOTH_NEDO", ROOT / "third_party/nedo")).resolve()
    verify_nedo(nedo)
    python = Path(os.environ["AI_CLOTH_GPU_PYTHON"]).resolve()
    folder.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder.parent) as work:
        staging = Path(work) / folder.name
        staging.mkdir()
        copy_runtime(staging)
        library = staging / LIBRARY
        # Every HDA append may create an intermediate Houdini backup. Build
        # outside the payload, then copy only the verified final library.
        compiled = Path(work) / "compiled/node-houdini.hda"
        assets = collect_assets(source, compiled)
        library.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(compiled, library)
        write_manifest(staging, assets)
        settings = package_data(staging, gpu=python, nedo=nedo, cache=cache)
        backend = check_runtime(staging, settings, smoke=True)
        print(
            "Contact smoke",
            backend["steps"],
            backend["seconds"],
            backend["peak_mib"],
            flush=True,
        )
        for key, value in settings_for_package(settings).items():
            os.environ[key] = value
            hou.putenv(key, value)
        hou.hda.installFile(library.as_posix())
        try:
            for case in ("two", "four"):
                q, *nodes = setup(case)
                bake(*nodes)
                target = staging / "examples" / case
                target.mkdir(parents=True)
                for name, node in zip(("solver", "repair", "review"), nodes):
                    bank = node.parm("clip").evalAsGeometry()
                    bank.saveToFile((target / (name + ".bgeo.sc")).as_posix())
                q.destroy()
        finally:
            hou.hda.uninstallFile(library.as_posix())
        data = write_manifest(staging, assets, backend)
        bundle = Path(work) / archive.name
        with ZipFile(bundle, "x", compression=ZIP_DEFLATED) as z:
            for key in [*data["files"], "manifest.json"]:
                z.write(staging / key, folder.name + "/" + key)
        if folder.exists() or archive.exists():
            raise FileExistsError("Choose an unused package output")
        staging.rename(folder)
        bundle.rename(archive)
    print(archive.name, file_hash(archive), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        default=ROOT / "build" / ("node-houdini_" + PACKAGE_VERSION),
    )
    parser.add_argument("--assets", type=Path, default=ROOT / "build")
    parser.add_argument("--cache", type=Path, default=ROOT / "build" / "runtime_cache")
    args = parser.parse_args()
    build(args.folder.resolve(), args.assets.resolve(), args.cache.resolve())
