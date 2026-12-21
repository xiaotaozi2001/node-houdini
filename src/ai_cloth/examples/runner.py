"""Invoke the unmodified, CUDA-only upstream CLI. No solver fallbacks."""

import hashlib
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path


def launch_example(
    python, root, case, required, checkpoint_hash, destination, progress=None
):
    python, root, destination = (Path(p).resolve() for p in (python, root, destination))
    if destination.exists():
        raise FileExistsError(f"Choose a fresh run directory: {destination}")
    config = root / "examples/configs" / (case + ".yaml")
    weights = root / "checkpoints/2026-12-05.pt"
    script = root / "infer.py"
    for path in (
        python,
        script,
        config,
        weights,
        *(root.parent / "nedo-examples" / f for f in required),
    ):
        if not path.is_file():
            raise FileNotFoundError(f"Missing NeDO dependency: {path}")
    if hashlib.sha256(weights.read_bytes()).hexdigest() != checkpoint_hash:
        raise ValueError("NeDO checkpoint checksum mismatch")
    env = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "VIRTUAL_ENV"):
        env.pop(key, None)
    command = [
        str(python),
        "-E",
        "-B",
        "-u",
        str(script),
        "--config",
        str(config),
        "--weights",
        str(weights),
        "--output",
        str(destination),
    ]
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nedo_run_") as temp:
        path = Path(temp) / "infer.log"
        with path.open("wb") as log:
            process = subprocess.Popen(
                command,
                cwd=root,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                step = 0
                with path.open("rb") as reader:
                    while process.poll() is None:
                        if progress:
                            for line in reader:
                                if line.startswith(b"{"):
                                    try:
                                        step = int(json.loads(line).get("step", step))
                                    except (ValueError, AttributeError):
                                        pass
                            progress(step)
                        time.sleep(0.2)
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
        if process.returncode:
            detail = path.read_text(encoding="utf8", errors="replace")[-1400:]
            raise RuntimeError(
                f"NeDO GPU exited with code {process.returncode}. {detail}"
            )
    result = json.loads((destination / "result.json").read_text(encoding="utf8"))
    if (
        result.get("case") != case
        or result.get("status") != "complete"
        or result.get("steps") != result.get("total_steps")
        or not result.get("steps")
    ):
        raise RuntimeError(f"{case}: incomplete NeDO rollout")
    return result
