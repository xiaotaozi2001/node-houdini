"""Stable case names for the pinned standalone NeDO release."""

CASES = {
    "two-layers": "Two Layers | Stairs",
    "basketball": "Basketball",
    "breakdancing": "Breakdancing",
    "ballet": "Ballet",
    "rumba": "Rumba | Stitched Dress",
    "kick": "Kick | Layered Dress",
    "sphere": "Sphere | Five Sheets",
    "jump": "Jump",
    "franka": "Franka | Folding",
    "twist": "Twist",
    "squishy-ball": "Soft Ball",
    "teapot-flat": "Teapot | Flat",
    "teapot-random": "Teapot | Random",
    "beam-mass-ratio": "Beam | Mass Ratio",
    "beam-stiffness-ratio": "Beam | Stiffness Ratio",
}


def sequence_files(case):
    if case not in CASES:
        raise ValueError(f"Unknown NeDO example: {case}")
    if case in ("sphere", "beam-mass-ratio", "beam-stiffness-ratio"):
        return ()
    if case.startswith("teapot-"):
        return ("teapot/pot.npz",)
    if case == "squishy-ball":
        return ("squishy-ball/ball_e10.npz",)
    return (case + "/garment.npz", case + "/body.npz")
