"""Bind garment properties to NeDO's reordered vertex and hinge tensors."""

import json
from dataclasses import replace

import numpy as np

from ..core.fabrics import material_owners, validate_readback


def build_fabric_model(builder, cfg, data, permutation, restore):
    """Build a single collision model. Unit coefficients expose area and rest length."""
    import torch

    table = json.loads(data["fabrics"].item())
    ownership = material_owners(table, len(data["P"]), data["faces"])
    unit = replace(cfg.material, density=1.0, edge_ke=1.0)
    model = builder.build(unit, cfg.physics, filter_rings=cfg.solver.filter_rings)
    owner = torch.as_tensor(ownership, device=model.rest.device)
    if permutation is not None:
        owner = owner[permutation]
    hinges = model.bending_indices
    hinge_owner = owner[hinges[:, 0]]
    if torch.any(owner[hinges] != hinge_owner[:, None]):
        raise ValueError("A bending hinge crosses garment boundaries")
    density = model.rest.new_tensor([row["fabric"]["density"] for row in table])
    bending = model.rest.new_tensor([row["fabric"]["edge_ke"] for row in table])
    model = replace(
        model,
        material=cfg.material,
        vertex_mass=(model.vertex_mass * density[owner]).contiguous(),
        bending_weight=(model.bending_weight * bending[hinge_owner]).contiguous(),
    )
    # Calculate independent expected values from geometry in double precision.
    # Check each point and hinge, not only totals that could hide a bad permutation.
    rest = model.rest.detach().cpu().numpy().astype(float)
    faces = model.faces.cpu().numpy()
    a, b, c = rest[faces].transpose(1, 0, 2)
    areas = np.linalg.norm(np.cross(b - a, c - a), axis=1) * 0.5
    vertex_area = np.bincount(
        faces.ravel(), np.repeat(areas / 3, 3), minlength=len(rest)
    )
    start, end = hinges[:, 2:].cpu().numpy().T
    lengths = np.linalg.norm(rest[start] - rest[end], axis=1)
    owners = owner.cpu().numpy()
    # Playback uses the inverse permutation. It must recover the source garment of every point.
    original_order = owners if restore is None else owners[restore.cpu().numpy()]
    if not np.array_equal(original_order, ownership):
        raise ValueError("NeDO vertex order differs from garment ownership")
    joints = hinge_owner.cpu().numpy()
    masses = model.vertex_mass.detach().cpu().numpy().astype(float)
    weights = model.bending_weight.detach().cpu().numpy().astype(float)
    if not np.allclose(
        masses, vertex_area * density.cpu().numpy()[owners], rtol=1e-5, atol=0
    ) or not np.allclose(
        weights, lengths * bending.cpu().numpy()[joints], rtol=1e-5, atol=0
    ):
        raise ValueError("NeDO vertex mass or hinge weight failed rest geometry checks")

    def sums(values, labels):
        return np.bincount(labels, weights=values, minlength=len(table)).tolist()

    areas = sums(vertex_area, owners)
    mass = sums(masses, owners)
    length = sums(lengths, joints)
    weight = sums(weights, joints)
    counts = np.bincount(joints, minlength=len(table)).tolist()
    results = [
        {
            "request": row,
            "area_m2": areas[i],
            "mass_kg": mass[i],
            "hinges": counts[i],
            "hinge_length_m": length[i],
            "bending_weight": weight[i],
        }
        for i, row in enumerate(table)
    ]
    validate_readback(table, results)
    return model, results
