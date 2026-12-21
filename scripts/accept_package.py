"""Exercise a package in fresh Houdini processes with isolated preferences."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import hou

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.runtime.contract import verify_bundle, file_hash


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "output", type=Path, help="Unused output directory for this run"
    )
    parser.add_argument("--gpu-python", type=Path, required=True)
    parser.add_argument("--nedo", type=Path, required=True)
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    if hou.isUIAvailable() or hou.applicationVersion()[0] != 22:
        raise RuntimeError("Run in Houdini 22 hython")
    hython = (
        Path(hou.getenv("HFS"))
        / "bin"
        / ("hython.exe" if os.name == "nt" else "hython")
    )
    project = verify_bundle(ROOT)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("AI_CLOTH_", "HOUDINI_"))
        and k not in ("PYTHONOPTIMIZE", "WARP_CACHE_PATH", "TRITON_CACHE_DIR")
        and k
        not in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "VIRTUAL_ENV", "HSITE")
    }
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    prefs = output / "prefs/houdini22.0"
    prefs.mkdir(parents=True)
    env.update(
        HOUDINI_USER_PREF_DIR=prefs.as_posix(),
        HOUDINI_NO_ENV_FILE="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUTF8="1",
        PYTHONIOENCODING="utf-8",
    )
    dest = output / "relocated package"
    for name in [*project["files"], "manifest.json"]:
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    verify_bundle(dest)
    report = dict(
        package=project["version"],
        houdini=hou.applicationVersionString(),
        passed=False,
        steps=[],
    )
    record = output / "acceptance.json"

    def execute(tag, script, *arguments, expected=None):
        print(tag, flush=True)
        start = time.monotonic()
        proc = subprocess.run(
            [str(hython), str(script), *map(str, arguments)],
            cwd=output,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=1200,
        )
        log = proc.stdout.decode("utf8", "replace")
        (output / (tag + ".log")).write_text(log, encoding="utf8")
        ok = (
            proc.returncode == 0
            if expected is None
            else proc.returncode != 0 and expected in log
        )
        report["steps"].append(
            dict(name=tag, passed=ok, seconds=round(time.monotonic() - start, 2))
        )
        record.write_text(json.dumps(report, indent=2), encoding="utf8")
        if not ok:
            raise RuntimeError(f"{tag} failed. See {tag}.log\n{log[-1400:]}")

    manage = ROOT / "scripts/manage_package.py"
    check = ROOT / "tests/check_package_session.py"
    create = ROOT / "scripts/create_cloth_examples.py"
    execute("clean", check, "absent")
    execute("install_viewer", manage, "install", "--viewer")
    execute("discover", check, "discover")
    execute("missing_dependencies", manage, "check", expected="Viewer only")
    for case in ("two", "four"):
        hip = f"view_{case}.hip"
        execute("generate_" + case, create, hip, "--case", case)
        execute("play_" + case, check, "viewer", hip)
    config = [
        "install",
        "--replace",
        "--gpu-python",
        args.gpu_python.resolve(),
        "--nedo",
        args.nedo.resolve(),
        "--cache",
        (args.cache or output / "cache").resolve(),
    ]
    current = prefs / "packages/ai_cloth.json"
    for flag, value, error in (
        ("--gpu-python", "missing.exe", "--gpu-python"),
        ("--nedo", "incomplete", "2026-12-05.pt"),
        ("--cache", "acceptance.json", "--cache"),
    ):
        before = file_hash(current)
        bad = config.copy()
        bad[bad.index(flag) + 1] = output / value
        execute("reject_" + flag[2:], manage, *bad, expected=error)
        if file_hash(current) != before:
            raise RuntimeError("Failed installation altered last configuration")
    execute("contact", manage, *config, "--smoke")
    execute("bake", create, "original.hip", "--gpu")
    execute("failed_bakes", check, "faults", "original.hip")
    manage = dest / "scripts/manage_package.py"
    check = dest / "tests/check_package_session.py"
    execute("redirect", manage, *config)
    execute("reload", check, "reopen", "original.hip")
    execute("reload_folds", check, "reopen", "view_four.hip")
    execute("swap", check, "swap", "original.hip", "--output", "swapped.hip")
    execute("reopen", check, "reopen", "swapped.hip")
    export = [
        dest / "scripts/verify_delivery.py",
        "swapped.hip",
        "/obj/JOINT_CLOTH/FINAL_REVIEW",
        "samples",
        "--no-fasteners",
    ]
    execute("export", *export, "--write")
    execute("readback", *export)
    execute("rollback", manage, "rollback")
    execute("restored", check, "reopen", "original.hip")
    execute("uninstall", manage, "uninstall")
    execute("disabled", check, "absent")
    report["passed"] = True
    record.write_text(json.dumps(report, indent=2), encoding="utf8")
    print(record, flush=True)


if __name__ == "__main__":
    main()
