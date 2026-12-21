"""Local clothing identities. Body vertex indices never enter the cloth map."""

from math import isfinite
from typing import NamedTuple

import numpy as np

GARMENT_SCHEMA = 1
FABRIC_SCHEMA = 2


class Stitch(NamedTuple):
    points: tuple
    ratio: float = 0.0


class Garment(NamedTuple):
    name: str
    layer: int
    material: str
    ids: tuple
    components: tuple
    pins: tuple = ()
    attached: tuple = ()
    seams: tuple = ()
    version: int = GARMENT_SCHEMA


class Assembly(NamedTuple):
    keys: tuple
    components: tuple
    pins: tuple
    attached: tuple
    seams: tuple


def assemble_garments(parts, *, schema=GARMENT_SCHEMA):
    """Build an invertible point table in Merge order. Preserve seam orientation."""
    keys, panels, pins, attached, seams = [], [], [], [], []
    names = set()
    material = None
    for part in parts:
        owner = part.name
        where = f"输入 Input 1 / {owner}"
        if schema not in (GARMENT_SCHEMA, FABRIC_SCHEMA) or part.version != schema:
            raise ValueError(f"{where} 未知版本 Unknown schema_version {part.version}")
        if not owner.strip() or owner in names:
            raise ValueError(f"{where} 衣物名为空或重复 Empty or duplicate garment_id")
        names.add(owner)
        if not part.material.strip():
            raise ValueError(f"{where} 材质名为空 Empty material_id")
        if schema == GARMENT_SCHEMA and material not in (None, part.material):
            raise ValueError(
                f"{where} M1 仅支持一种全局材质。Use one global material_id "
                f"({material!r}, {part.material!r})"
            )
        material = part.material
        if not part.ids or len(part.ids) != len(part.components):
            raise ValueError(f"{where} 请检查连通片 Missing points or component_id")
        table = {}
        for local, panel in zip(part.ids, part.components):
            if type(local) is not int or local < 0 or local in table:
                raise ValueError(
                    f"{where} 无效或重复点 Invalid or duplicate local_id {local}"
                )
            if type(panel) is not int or panel < 0:
                raise ValueError(f"{where} 无效连通片 Bad component_id at {local}")
            table[local] = len(keys)
            keys.append((owner, local))
            panels.append((owner, panel))
        conflict = set(part.pins).intersection(part.attached)
        if conflict:
            raise ValueError(
                f"{where} 点 Point {min(conflict)} 同时固定和附着 pin + attach"
            )
        for group, target in ((part.pins, pins), (part.attached, attached)):
            for local in group:
                if local not in table:
                    raise ValueError(f"{where} 无效约束点 Missing target {local}")
                target.append(table[local])
        for i, (points, ratio) in enumerate(part.seams):
            line = f"输入 Input 2 / {owner} 缝线 Stitch {i}"
            if len(points) not in (2, 3) or len(set(points)) != len(points):
                raise ValueError(
                    f"{line} 请检查端点 Invalid or repeated endpoints {points}"
                )
            if (
                not isfinite(ratio)
                or not 0 <= ratio <= 1
                or (len(points) == 2 and ratio)
            ):
                raise ValueError(f"{line} 比例越界 Invalid stitch_ratio {ratio}")
            for local in points:
                if type(local) is not int or local not in table:
                    raise ValueError(f"{line} 未绑定点 Unbound cloth_id {local}")
            seams.append(Stitch(tuple(table[j] for j in points), ratio))
    if not keys:
        raise ValueError("输入 Input 1 请接衣物包 Connect at least one garment")
    ranks = {key: i for i, key in enumerate(sorted(set(panels)))}
    return Assembly(
        tuple(keys),
        tuple(ranks[k] for k in panels),
        tuple(pins),
        tuple(attached),
        tuple(seams),
    )


def changed_garment(before, after):
    """Ordered manifests detect reordering even with identical topology and poses."""
    for i, item in enumerate(before):
        if i >= len(after) or after[i] != item:
            return item["garment_id"]
    if len(after) > len(before):
        return after[len(before)]["garment_id"]
    return None


def check_panels(x, faces, components, key="P"):
    """Check both halves of each quad using the solver's diagonal."""
    bad = np.flatnonzero(~np.isfinite(x).all(axis=1))
    if len(bad):
        raise ValueError(f"输入 Input 1 无效点 Invalid {key} point {bad[0]}")
    if (faces[:, :3] < 0).any() or faces.max() >= len(x):
        raise ValueError("输入 Input 1 无效面 Invalid vertex index")
    used = np.zeros(len(x), bool)
    used[faces[faces >= 0]] = True
    if not used.all():
        raise ValueError(f"输入 Input 1 孤立点 Unused point {np.flatnonzero(~used)[0]}")
    for subset, corners in (
        (np.arange(len(faces)), [0, 1, 2]),
        (np.flatnonzero(faces[:, 3] >= 0), [0, 2, 3]),
    ):
        tri = faces[subset][:, corners]
        a, b, c = x[tri].astype(float).transpose(1, 0, 2)
        bad = np.flatnonzero(np.linalg.norm(np.cross(b - a, c - a), axis=1) <= 1e-12)
        if len(bad):
            raise ValueError(
                f"输入 Input 1 退化面 Degenerate {key} face {subset[bad[0]]}"
            )
        bad = np.flatnonzero((components[tri] != components[tri[:, :1]]).any(axis=1))
        if len(bad):
            raise ValueError(
                f"输入 Input 1 面跨连通片 Check component_id face {subset[bad[0]]}"
            )


def painted_pairs(left, right, pair_ids, ids):
    """Pair only explicit one-to-one labels. Painting order carries no identity."""
    pairs = {}
    for side, mask in enumerate((left, right)):
        for i in np.flatnonzero(mask):
            label = pair_ids[i]
            row = pairs.setdefault(label, [None, None])
            if label < 0 or row[side] is not None or left[i] and right[i]:
                raise ValueError(
                    f"输入 Input 1 配对歧义 Ambiguous stitch pair {label} at {ids[i]}"
                )
            row[side] = ids[i]
    for label, row in pairs.items():
        if None in row:
            raise ValueError(f"输入 Input 1 缺少端点 Missing endpoint for pair {label}")
    return tuple(Stitch(tuple(pairs[label])) for label in sorted(pairs))
