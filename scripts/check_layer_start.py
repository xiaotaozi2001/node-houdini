"""Run first-frame intersection checks without starting a simulation."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.layers.inspection import layer_intersections


def check(source, output):
    with np.load(source, allow_pickle=False) as data:
        result = layer_intersections(
            data["P"], data["faces"], data["layers"], data["body"], data["body_faces"]
        )
    np.savez(output, **result)


if __name__ == "__main__":
    check(*sys.argv[1:])
