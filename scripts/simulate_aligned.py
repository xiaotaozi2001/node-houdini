"""Standalone NeDO 0.3 worker and YAML reader. Never imports hou."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from ai_cloth.alignment.profiles import read_profile
from ai_cloth.solver.backend import checkout, describe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--profile")
    args = parser.parse_args()
    root = checkout()
    if args.profile:
        args.output.write_text(
            json.dumps(read_profile(root, args.profile)), encoding="utf8"
        )
        return
    status = describe(root)
    if status["issues"]:
        raise RuntimeError("; ".join(status["issues"]))
    sys.path.insert(0, str(root))
    if args.probe:
        from simulate import probe

        status.update(probe(root))
        args.output.write_text(json.dumps(status), encoding="utf8")
        return
    from ai_cloth.alignment.simulation import simulate

    with np.load(args.request, allow_pickle=False) as z:
        data = {key: z[key] for key in z.files}
    s = json.loads(data.pop("settings").item())

    def progress(i, total, peak):
        print(f"AIC_PROGRESS {i} {total} {peak}", flush=True)

    np.savez(args.output, **simulate(root, data, s, progress))


if __name__ == "__main__":
    main()
