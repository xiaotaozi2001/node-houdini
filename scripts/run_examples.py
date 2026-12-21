"""Populate a fresh cache root from selected official NeDO GPU configs."""

import argparse
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ai_cloth.examples.catalog import CASES, sequence_files
from ai_cloth.examples.rollout import read_rollout
from ai_cloth.examples.runner import launch_example
from ai_cloth.solver.backend import WEIGHT_HASH, checkout


def run(case, folder, verify):
    target = folder / case
    if verify:
        _, report = read_rollout(target, case)
    else:
        if target.exists():
            raise FileExistsError(f"Choose a fresh destination for {case}: {target}")
        staging = folder / "runs" / case / uuid4().hex
        launch_example(
            sys.executable, checkout(), case, sequence_files(case), WEIGHT_HASH, staging
        )
        _, report = read_rollout(staging, case)
        staging.rename(target)
    print(
        f"{case} | {report['steps']} steps | {report['samples']} samples | "
        f"{report['seconds']:.2f} s | peak edge ratio {report['edge_max']:.3f}",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument(
        "--all", action="store_true", help="Include all official cases"
    )
    selection.add_argument("--cases", nargs="+", choices=CASES)
    parser.add_argument("--output", type=Path, default=ROOT / "build/NeDO_Official")
    parser.add_argument(
        "--verify", action="store_true", help="Only read and validate existing outputs"
    )
    args = parser.parse_args()
    cases = list(CASES) if args.all else list(dict.fromkeys(args.cases))
    folder = args.output.resolve()
    if not args.verify:
        existing = [key for key in cases if (folder / key).exists()]
        if existing:
            parser.error(
                f"Existing cases: {', '.join(existing)}. Choose a different --output or use --verify."
            )
    for key in cases:
        print("Checking" if args.verify else "Running", key, flush=True)
        run(key, folder, args.verify)


if __name__ == "__main__":
    main()
