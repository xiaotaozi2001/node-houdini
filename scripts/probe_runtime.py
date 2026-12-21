"""Run inside the configured external interpreter. Emit a machine-readable report."""

import argparse
import importlib
import importlib.metadata
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from ai_cloth.runtime.contract import verify_nedo
from ai_cloth.solver.backend import checkout, describe


def probe(smoke=False):
    if sys.version_info < (3, 12):
        raise RuntimeError("Use --gpu-python with Python 3.12 or later.")
    upstream = checkout()
    verify_nedo(upstream)
    report = describe(upstream)
    if report["issues"]:
        raise RuntimeError(" | ".join(report["issues"]))
    versions = {}
    for module, distribution in [
        ("torch", "torch"),
        ("triton", "triton-windows" if sys.platform == "win32" else "triton"),
        ("warp", "warp-lang"),
        ("numpy", "numpy"),
        ("scipy", "scipy"),
        ("yaml", "PyYAML"),
        ("trimesh", "trimesh"),
        ("igl.copyleft.cgal", "libigl"),
    ]:
        library = importlib.import_module(module)
        versions[distribution] = importlib.metadata.version(distribution)
        if module == "igl.copyleft.cgal":
            for method in ("intersect_other", "remesh_self_intersections"):
                if not callable(getattr(library, method, None)):
                    raise RuntimeError(
                        "Install libigl with igl.copyleft.cgal." + method
                    )
    report["packages"] = versions
    if smoke:
        import torch
        from simulate import probe as contact_probe

        sys.path.insert(0, str(upstream))
        torch.cuda.reset_peak_memory_stats()
        start = time.monotonic()
        report.update(contact_probe(upstream))
        torch.cuda.synchronize()
        report["seconds"] = round(time.monotonic() - start, 3)
        report["peak_mib"] = torch.cuda.max_memory_allocated() // 2**20
        if not report["contact_verified"]:
            raise RuntimeError("Contact test failed")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result", type=Path)
    parser.add_argument("--smoke", action="store_true")
    options = parser.parse_args()
    result = probe(options.smoke)
    with options.result.open("x", encoding="utf8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
