"""Independently check the specified output surface in the external CPU process."""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.inspection.review import review


def progress(i, n):
    print("AIC_PROGRESS", i, n, 0, flush=True)


if __name__ == "__main__":
    keys = (
        "P",
        "faces",
        "body",
        "body_faces",
        "times",
        "prim",
        "collider_prim",
        "layers",
    )
    with np.load(sys.argv[1], allow_pickle=False) as data:
        rows = review(*(data[k] for k in keys), progress)
    np.savez(sys.argv[2], report=json.dumps(rows, allow_nan=False))
