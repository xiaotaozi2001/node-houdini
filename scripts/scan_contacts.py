"""CPU worker for node-houdini Inspect."""

import json, sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.inspection.scan import scan


def progress(i, n):
    print("AIC_PROGRESS", i, n, 0, flush=True)


if __name__ == "__main__":
    with np.load(sys.argv[1], allow_pickle=False) as data:
        values, rows = scan(
            *(data[k] for k in ("P", "faces", "body", "body_faces", "times")), progress
        )
    np.savez(sys.argv[2], values=values, report=json.dumps(rows, allow_nan=False))
