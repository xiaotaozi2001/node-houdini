"""Manage a single owned Houdini Package and retain the previous configuration."""

import json
from pathlib import Path
import subprocess
import tempfile

from .contract import (
    PACKAGE_CONFIG_VERSIONS,
    PACKAGE_VERSION,
    verify_bundle,
    verify_nedo,
    worker_environment,
    worker_failure,
)


FILENAME = "ai_cloth.json"
MARKER = "AI_CLOTH_PACKAGE_VERSION"


def package_data(root, *, gpu=None, nedo=None, cache=None, cpu=None):
    def location(path):
        value = Path(path).resolve().as_posix()
        if any(c in value for c in ("$", ";", "\n", "\r")):
            raise ValueError(
                "Choose a path without Houdini expressions or path separators"
            )
        return value

    viewer = root / "viewer_only"
    if bool(gpu) != bool(nedo):
        raise ValueError("Specify --gpu-python and --nedo together.")
    settings = {
        MARKER: PACKAGE_VERSION,
        "AI_CLOTH_ROOT": location(root),
        "AI_CLOTH_MODE": "solve" if gpu else "viewer",
        "AI_CLOTH_GPU_PYTHON": location(gpu or viewer / "python.exe"),
        "AI_CLOTH_NEDO": location(nedo or viewer / "nedo"),
        "AI_CLOTH_PYTHON": location(cpu or viewer / "cpu.exe"),
        "AI_CLOTH_CACHE": location(
            cache or Path.home() / ".ai_cloth" / "cache" / PACKAGE_VERSION
        ),
    }
    return {
        "env": [{k: v} for k, v in settings.items()],
        "hpath": location(root / "houdini"),
    }


def settings_for_package(data):
    if not isinstance(data, dict) or set(data) != {"env", "hpath"}:
        raise ValueError(
            "Unmanaged package. Keep the existing file and choose another package directory."
        )
    if not isinstance(data["env"], list):
        raise ValueError("Invalid package environment")
    settings = {}
    for item in data["env"]:
        if not isinstance(item, dict) or len(item) != 1:
            raise ValueError("Unexpected package entry")
        settings.update(item)
    keys = {
        MARKER,
        "AI_CLOTH_ROOT",
        "AI_CLOTH_MODE",
        "AI_CLOTH_GPU_PYTHON",
        "AI_CLOTH_PYTHON",
        "AI_CLOTH_CACHE",
        "AI_CLOTH_NEDO",
    }
    if (
        set(settings) != keys
        or not all(isinstance(v, str) for v in settings.values())
        or len(data["env"]) != len(keys)
        or settings[MARKER] not in PACKAGE_CONFIG_VERSIONS
        or settings["AI_CLOTH_MODE"] not in ("solve", "viewer")
        or data["hpath"] != settings["AI_CLOTH_ROOT"] + "/houdini"
    ):
        raise ValueError("Unmanaged or incompatible ai_cloth.json. No changes made.")
    return settings


def load_package(path):
    if path.is_symlink():
        raise ValueError("Refusing to replace a package symlink")
    data = json.loads(path.read_text(encoding="utf8"))
    settings_for_package(data)
    return data


def write_package(path, data, *, replace=False):
    settings_for_package(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Refusing to replace a package symlink")
    if path.exists():
        old = load_package(path)
        if old == data:
            return
        if not replace:
            raise ValueError(
                "Already configured. Use --replace to save the old settings and change paths."
            )
    else:
        old = None
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".aic-") as work:
        temp = Path(work) / "new.tmp"
        temp.write_text(payload, encoding="utf8")
        if path.exists():
            if old is None or load_package(path) != old:
                raise ValueError("Package changed during installation. Retry.")
            if path.with_suffix(".previous").exists():
                load_package(path.with_suffix(".previous"))
            backup = Path(work) / "previous.tmp"
            backup.write_bytes(path.read_bytes())
            backup.replace(path.with_suffix(".previous"))
        temp.replace(path)


def disable_package(path):
    load_package(path)
    saved = path.with_suffix(".disabled")
    if saved.exists():
        load_package(saved)
    path.replace(saved)
    return saved


def check_runtime(root, data, smoke=False):
    settings = settings_for_package(data)
    if (
        settings[MARKER] != PACKAGE_VERSION
        or Path(settings["AI_CLOTH_ROOT"]).resolve() != root.resolve()
    ):
        raise ValueError(
            "Package path changed. Run install --replace from the new folder."
        )
    verify_bundle(root)
    if settings["AI_CLOTH_MODE"] == "viewer":
        raise ValueError(
            "仅查看缓存。Viewer only. Run install --replace --gpu-python ... --nedo ... to bake."
        )
    gpu = Path(settings["AI_CLOTH_GPU_PYTHON"])
    if not gpu.is_file():
        raise ValueError(
            "外部解释器不存在。Set --gpu-python to the GPU environment's python.exe."
        )
    verify_nedo(Path(settings["AI_CLOTH_NEDO"]))
    env = worker_environment(settings["AI_CLOTH_CACHE"])
    env.update(settings)
    cpu = Path(settings["AI_CLOTH_PYTHON"])
    if cpu != root / "viewer_only" / "cpu.exe":
        if not cpu.is_file():
            raise ValueError("Set --cpu-python to the optional CPU Repair environment.")
        cpu_probe = subprocess.run(
            [str(cpu), "-E", "-B", "-c", "import torch,numpy,scipy,igl.copyleft.cgal"],
            env=env,
            capture_output=True,
            timeout=120,
        )
        if cpu_probe.returncode:
            raise ValueError(
                "CPU Repair requires torch, numpy, scipy and libigl. Check --cpu-python."
            )
    with tempfile.TemporaryDirectory(dir=env["TEMP"]) as tmp:
        output = Path(tmp) / "probe.json"
        args = [
            str(gpu),
            "-E",
            "-B",
            "-X",
            "utf8",
            str(root / "scripts/probe_runtime.py"),
            str(output),
        ]
        if smoke:
            args.append("--smoke")
        run = subprocess.run(args, cwd=tmp, capture_output=True, env=env, timeout=600)
        if run.returncode or not output.is_file():
            detail = (run.stderr or run.stdout).decode("utf8", "replace")
            tail = worker_failure(detail, env)[-1200:]
            raise ValueError(
                "后端检查失败。Check --gpu-python, GPU dependencies and cache. " + tail
            )
        report = json.loads(output.read_text(encoding="utf8"))
        if (
            report.get("issues")
            or not report.get("device")
            or (smoke and not report.get("contact_verified"))
        ):
            raise ValueError("Incomplete GPU check")
        return report
