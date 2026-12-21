"""Manage one cancellable external GPU job. No torch imports inside Houdini."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import hou
import numpy as np


def sim_paths(node):
    return tuple(
        Path(node.evalParm(key)).resolve() for key in ("interpreter", "worker")
    )


def nedo_home(worker):
    return Path(
        os.environ.get("AI_CLOTH_NEDO", worker.parent.parent / "third_party/nedo")
    ).resolve()


def stop_sim_worker(proc):
    if proc.poll() is not None:
        return
    if os.name == "nt":
        # A Windows venv launcher can leave the interpreter holding job.log.
        # Limit termination to the job started by this invocation.
        try:
            subprocess.run(
                [
                    os.path.join(os.environ["SystemRoot"], "System32", "taskkill.exe"),
                    "/PID",
                    str(proc.pid),
                    "/T",
                    "/F",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=10,
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
    if proc.poll() is None:
        proc.terminate()
    proc.wait()


def sim_process(node, op, data=None, s=None, profile=None, *, layer_check=False):
    py, worker = sim_paths(node)
    if layer_check:
        worker = worker.with_name("check_layer_start.py")
    installed = getattr(node.hdaModule(), "installed_environment", None)
    env = installed(node) if installed else os.environ.copy()
    if not py.is_file() or not worker.is_file():
        raise hou.NodeError("Set external Python and Worker Script to valid files.")
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "VIRTUAL_ENV"):
        env.pop(key, None)
    env["AI_CLOTH_NEDO"] = str(nedo_home(worker))
    with tempfile.TemporaryDirectory(
        prefix="aic_sim_", dir=env["TEMP"] if installed else None
    ) as tmp:
        request = Path(tmp) / "request.npz"
        out = Path(tmp) / ("probe.json" if data is None else "simulation.npz")
        log = Path(tmp) / "job.log"
        args = [str(py), "-E", "-B", "-u", str(worker), str(request), str(out)]
        if profile is not None:
            args.extend(["--profile", profile])
        elif data is None:
            args.append("--probe")
        else:
            np.savez(request, settings=json.dumps(s), **data)
        start = time.monotonic()
        with log.open("wb") as handle:
            try:
                proc = subprocess.Popen(
                    args,
                    cwd=str(worker.parent),
                    env=env,
                    stdout=handle,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as exc:
                raise hou.NodeError(f"Cannot start external Python: {exc}") from exc
            try:
                done = 0
                total = 1
                note = "Initializing worker"
                with log.open("rb") as stream:
                    while proc.poll() is None:
                        for line in stream:
                            if (
                                line.startswith(b"AIC_PROGRESS ")
                                and len(line.split()) == 4
                            ):
                                _, i, n, peak = line.split()
                                done, total = int(i), int(n)
                                note = (
                                    f"Sample {done}/{total}"
                                    if not int(peak)
                                    else f"Frame {s['first'] + done}/{s['last']} | PyTorch peak {int(peak)} MiB"
                                )
                        op.updateLongProgress(
                            0.25 + 0.68 * done / total,
                            f"{note} | {time.monotonic() - start:.1f} s",
                        )
                        time.sleep(0.15)
            finally:
                stop_sim_worker(proc)
        if proc.returncode:
            detail = log.read_text(encoding="utf8", errors="replace")[-1500:]
            if installed:
                detail = node.hdaModule().worker_failure(detail, env)
            raise hou.NodeError(f"Worker exited with code {proc.returncode}. {detail}")
        try:
            if data is None:
                return json.loads(out.read_text(encoding="utf8"))
            with np.load(out, allow_pickle=False) as archive:
                return {k: archive[k] for k in archive.files}
        except (ValueError, OSError, EOFError) as exc:
            raise hou.NodeError("Missing or unreadable simulation output.") from exc
