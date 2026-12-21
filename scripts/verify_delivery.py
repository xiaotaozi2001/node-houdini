"""Write or recheck one lossless BGEO sequence from a verified final Inspect node."""

import argparse
import sys
from pathlib import Path

import hou

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.houdini.delivery import verify_sequence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hip", type=Path)
    parser.add_argument("node")
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--write", action="store_true", help="Write to a new folder and read back"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--fastener-group",
        action="append",
        help="Primitive group, repeat for each accessory",
    )
    group.add_argument("--no-fasteners", action="store_true")
    args = parser.parse_args()
    if hou.isUIAvailable():
        raise RuntimeError("Run in a separate hython process")
    folder = args.folder.resolve()
    hou.hipFile.load(args.hip.resolve().as_posix(), suppress_save_prompt=True)
    node = hou.node(args.node)
    if not node:
        raise RuntimeError("Unknown Inspect node")
    result = verify_sequence(node, folder, args.fastener_group or [], write=args.write)
    times = result["times"]
    print(
        f"Verified {len(times)} samples from {times[0]} to {times[-1]} at {result['fps']} fps"
    )
