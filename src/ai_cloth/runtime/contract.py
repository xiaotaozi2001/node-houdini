"""Dependency checks shared by the installer and the embedded portable Solver."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

PACKAGE_VERSION = "0.4.1"
PACKAGE_CONFIG_VERSIONS = ("0.4.0", PACKAGE_VERSION)
NEDO_REVISION = "7fdfb8c074c44d8257089f992e37cb431ed58933"
NEDO_TREE = "4df89a17426a70f6bf54c9772a959a1af9728ad35a992755fd5e2c996312108c"
NEDO_MODEL = "checkpoints/2026-12-05.pt"
NEDO_SHA256 = "2be06733c735120e89ad008b1a79e216290a3026db9b83d5cb6389e06b3c498f"


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def nedo_tree(root):
    paths = [
        root / name
        for name in (
            "infer.py",
            "config.yaml",
            "examples/scenes.py",
            "examples/__init__.py",
        )
    ]
    paths.extend((root / "examples/configs").glob("*.yaml"))
    paths.extend((root / "nedo").rglob("*.py"))
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda p: p.relative_to(root).as_posix()):
        data = path.read_bytes().replace(b"\r\n", b"\n")
        digest.update(
            path.relative_to(root).as_posix().encode()
            + b"\0"
            + hashlib.sha256(data).digest()
        )
    return digest.hexdigest()


def verify_nedo(root):
    model = root / NEDO_MODEL
    if not model.is_file() or file_hash(model) != NEDO_SHA256:
        raise ValueError(f"权重缺失或不匹配。Restore {NEDO_MODEL} under --nedo.")
    for name in (
        "examples/scenes.py",
        "examples/__init__.py",
        "examples/configs/sphere.yaml",
        "infer.py",
        "config.yaml",
    ):
        if not (root / name).is_file():
            raise ValueError(f"缺少上游文件。Restore {name} in the --nedo folder.")
    try:
        matches = nedo_tree(root) == NEDO_TREE
    except OSError:
        matches = False
    if not matches:
        raise ValueError(f"上游文件不匹配。Set --nedo to NeDO {NEDO_REVISION}.")


def verify_bundle(root, *, workers_only=False, version=PACKAGE_VERSION):
    root = Path(root).resolve()
    path = root / "manifest.json"
    if not path.is_file():
        raise ValueError(
            "缺少安装清单。Install the extracted node-houdini package, check AI_CLOTH_ROOT."
        )
    manifest = json.loads(path.read_text(encoding="utf8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        raise ValueError("Invalid node-houdini manifest")
    files = manifest.get("files", {})
    required = (
        "scripts/simulate_aligned.py",
        "scripts/check_layer_start.py",
        "scripts/repair_contacts.py",
        "scripts/review_contacts.py",
        "scripts/probe_runtime.py",
        "src/ai_cloth/runtime/contract.py",
    )
    if (
        version not in PACKAGE_CONFIG_VERSIONS
        or manifest.get("version") != version
        or not all(k in files for k in required)
    ):
        raise ValueError(f"安装清单版本或内容不符。Reinstall node-houdini {version}.")
    for name, expected in files.items():
        relative = Path(name)
        if relative.anchor or ".." in relative.parts or relative.as_posix() != name:
            raise ValueError("Expected a relative package file path")
        if workers_only and not name.startswith(("scripts/", "src/")):
            continue
        item = (root / name).resolve()
        if (
            not item.is_relative_to(root)
            or not item.is_file()
            or file_hash(item) != expected
        ):
            raise ValueError(
                f"文件缺失或已改动。Re-extract node-houdini {version} to recover {name}."
            )
    return manifest


def worker_failure(detail, env):
    """Keep the original error and add a recovery step for Warp's Windows file I/O."""
    if (
        os.name == "nt"
        and not env.get("WARP_CACHE_PATH", "").isascii()
        and (
            "CUDA kernel build failed" in detail
            or "Warp error: Failed to open file" in detail
        )
    ):
        return detail + (
            "\nWarp 可能无法写入含非 ASCII 字符的编译缓存。"
            "请用 install --replace 指定全路径仅含英文字符、数字或 ASCII 标点的可写缓存目录。"
            " Retry with an ASCII-only --cache path and --smoke. Restart Houdini."
        )
    return detail


def worker_environment(cache):
    """Only change the child environment. Never redirect Houdini's global temp directory."""
    if not cache:
        raise ValueError("未指定缓存目录。Set --cache to a writable directory.")
    base = Path(cache).resolve()
    env = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "VIRTUAL_ENV"):
        env.pop(key, None)
    for name, key in (
        ("jobs", "TEMP"),
        ("warp", "WARP_CACHE_PATH"),
        ("triton", "TRITON_CACHE_DIR"),
    ):
        path = base / name
        try:
            path.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryFile(dir=path) as check:
                check.write(b"node-houdini")
        except OSError as exc:
            raise ValueError(
                f"缓存不可写。Choose a writable --cache directory for {path}."
            ) from exc
        env[key] = str(path)
    env["TMP"] = env["TMPDIR"] = env["TEMP"]
    return env
