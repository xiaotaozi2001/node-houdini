"""Configure node-houdini for Houdini 22 without modifying system environment variables."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.runtime.contract import verify_bundle
from ai_cloth.runtime.installation import (
    FILENAME,
    MARKER,
    check_runtime,
    disable_package,
    load_package,
    package_data,
    settings_for_package,
    write_package,
)


def default_packages():
    try:
        import hou
    except ImportError as exc:
        raise ValueError("Use Houdini 22 hython or pass --packages PATH.") from exc
    if hou.applicationVersion()[0] != 22 or hou.isUIAvailable():
        raise ValueError("Use Houdini 22 hython in a separate terminal")
    return Path(hou.homeHoudiniDirectory()) / "packages"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "action", choices=("install", "check", "rollback", "uninstall", "verify")
    )
    p.add_argument(
        "--packages", type=Path, help="Override the Houdini 22 packages directory"
    )
    p.add_argument(
        "--viewer", action="store_true", help="Install only for cached playback"
    )
    p.add_argument("--gpu-python", type=Path)
    p.add_argument("--cpu-python", type=Path)
    p.add_argument("--nedo", type=Path)
    p.add_argument("--cache", type=Path)
    p.add_argument("--replace", action="store_true")
    p.add_argument(
        "--smoke", action="store_true", help="Verify four real NeDO contact steps"
    )
    args = p.parse_args()
    if args.action == "verify":
        manifest = verify_bundle(ROOT)
        print("Package files verified", manifest["version"], len(manifest["files"]))
        return
    path = (args.packages or default_packages()).resolve() / FILENAME
    if args.action == "uninstall":
        print("Disabled. Restart Houdini.", disable_package(path))
        return
    if args.action == "rollback":
        previous = path.with_suffix(".previous" if path.exists() else ".disabled")
        data = load_package(previous)
        settings = settings_for_package(data)
        verify_bundle(Path(settings["AI_CLOTH_ROOT"]), version=settings[MARKER])
        write_package(path, data, replace=True)
        print("Restored. Restart Houdini.", path)
        return
    if args.action == "install":
        if args.viewer and any(
            (args.gpu_python, args.cpu_python, args.nedo, args.smoke)
        ):
            p.error("--viewer cannot be combined with compute options.")
        if not args.viewer and not (args.gpu_python and args.nedo):
            p.error("Choose --viewer or specify --gpu-python and --nedo.")
        data = package_data(
            ROOT,
            gpu=args.gpu_python,
            cpu=args.cpu_python,
            nedo=args.nedo,
            cache=args.cache,
        )
    else:
        data = load_package(path)
    if args.viewer and args.action == "install":
        verify_bundle(ROOT)
        print(
            "Viewer only. Baking disabled until you configure --gpu-python and --nedo."
        )
    else:
        print(
            json.dumps(
                check_runtime(ROOT, data, args.smoke), indent=2, ensure_ascii=False
            )
        )
    if args.action == "install":
        write_package(path, data, replace=args.replace)
        print("Installed. Restart Houdini.", path)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"node-houdini | {exc}")
