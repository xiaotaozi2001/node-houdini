"""Run NeDO inside one isolated process so Houdini can cancel the entire job."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.solver.backend import checkout, describe
from ai_cloth.solver.reference import validate_run


def probe(root):
    import infer
    import yaml

    with tempfile.TemporaryDirectory(prefix="nedo_contact_") as tmp:
        plan = yaml.safe_load(
            (root / "examples/configs/sphere.yaml").read_text(encoding="utf8")
        )
        plan.update(
            base_config=str(root / "config.yaml"),
            steps=4,
            save_stride=1,
            check_stride=1,
        )
        plan["scene"].update(resolution=15, layers=1, side=0.2, height=0.001)
        config = Path(tmp) / "smoke.yaml"
        config.write_text(yaml.safe_dump(plan), encoding="ascii")
        output = Path(tmp) / "result"
        infer.run_rollout(config, root / "checkpoints/2026-12-05.pt", output)
        return validate_run(output, False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    root = checkout()
    status = describe(root)
    if status["issues"]:
        raise RuntimeError("; ".join(status["issues"]))
    sys.path.insert(0, str(root))
    if args.probe:
        status.update(probe(root))
        args.output.write_text(json.dumps(status), encoding="utf8")
        return
    from ai_cloth.solver.simulation import simulate

    def progress(i, total, peak):
        print(f"AIC_PROGRESS {i} {total} {peak}", flush=True)

    with np.load(args.input, allow_pickle=False) as archive:
        data = {k: archive[k] for k in archive.files}
    settings = json.loads(data.pop("settings").item())
    result = simulate(root, data, settings, progress)
    np.savez(args.output, **result)


if __name__ == "__main__":
    main()
