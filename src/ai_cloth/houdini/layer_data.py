"""Layer metadata shared by the Solver and Contact Repair cache validators."""

import numpy as np


def layer_display_names(names):
    """Shorten unique Alembic leaf names for dialogs, keeping stored IDs intact."""
    leaves = [name.rsplit("/", 1)[-1] for name in names]
    if all(leaves) and len(set(leaves)) == len(names):
        return leaves
    return names


def layer_values(geo):
    if not geo.findPointAttrib("cloth_layer"):
        return np.empty(0, "i")
    return np.frombuffer(geo.pointIntAttribValuesAsString("cloth_layer"), dtype="i")


def layer_signature(geo):
    names = (
        geo.attribValue("cloth_layer_names")
        if geo.findGlobalAttrib("cloth_layer_names")
        else ""
    )
    if geo.findGlobalAttrib("aic_garments"):
        names += geo.attribValue("aic_garments")
        if geo.findGlobalAttrib("sim_version"):
            # Invalidate the whole repair even at frames shared by two bakes.
            names += geo.attribValue("sim_version")
    return fingerprint(
        layer_values(geo), np.frombuffer(names.encode("utf8"), dtype="u1")
    )
