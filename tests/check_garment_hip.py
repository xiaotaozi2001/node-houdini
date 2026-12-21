"""Reopen the embedded synthetic example in a fresh headless Houdini process."""

import argparse
from pathlib import Path

import hou

assert not hou.isUIAvailable()
default = Path(__file__).resolve().parents[1] / "build/node-houdini_Garments_M1.hip"
parser = argparse.ArgumentParser()
parser.add_argument("hip", type=Path, nargs="?", default=default)
parser.add_argument(
    "--verify",
    action="store_true",
    help="Also verify the installed GPU environment and inputs",
)
args = parser.parse_args()
hou.hipFile.load(args.hip.resolve().as_posix(), ignore_load_warnings=True)
q = hou.node("/obj/JOINT_CLOTH")
s, r = q.node("SOLVE"), q.node("CHECK_AND_REPAIR")
assert hou.fps() == 25 and q.node("MANUAL_EDIT").isBypassed()
assets = {
    n.type().name(): n.type().definition().libraryFilePath()
    for n in q.children()
    if n.type().name().startswith("aic::")
}
assert len(assets) == 5 and set(assets.values()) == {"Embedded"}, assets
if args.verify:
    s.hdaModule().sim_verify(s)

for frame in (9, 1, 4.5, 3, 6.25, 7, 5, 4, 2, 6, 8):
    geo = r.geometryAtFrame(frame)
    assert geo and geo.attribValue("sim_ready"), (
        s.errors(),
        r.errors(),
        s.warnings(),
        r.warnings(),
    )
    checked = geo.attribValue("contact_checked")
    assert checked == int(frame == int(frame))
    if checked:
        counts = [
            geo.attribValue(k)
            for k in (
                "contact_body_pairs",
                "contact_self_pairs",
                "contact_layer_pairs",
                "contact_inside",
            )
        ]
        assert not any(counts), (frame, counts)
switch = q.node("SWAP_OUTER").parm("input")
switch.set(1)
preview = r.geometryAtFrame(3)
assert preview.pointCount() == 303 and not preview.attribValue("sim_ready")
assert not preview.attribValue("contact_checked")
switch.set(0)
assert r.geometryAtFrame(3).attribValue("contact_checked")
assert q.node("MANUAL_EDIT").isBypassed()
print("Embedded M1 example, random playback, swap and restore passed")
