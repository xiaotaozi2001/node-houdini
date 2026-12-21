"""Reuse the topology of each upstream simulation during playback."""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import hou
import numpy as np

if TYPE_CHECKING:
    # The HDA builder embeds these modules in the same PythonModule.
    from ai_cloth.examples.catalog import CASES  # noqa: TC004
    from ai_cloth.examples.rollout import check_pair, read_rollout, sample_pair  # noqa: TC004


def example_path(node, reference=False):
    key = node.evalParm("example")
    if key not in CASES:
        raise hou.NodeError("Select a supported NeDO example.")
    if reference or node.evalParm("view") == 1:
        return key, Path(node.evalParm("reference")).resolve() / key
    parent = Path(node.evalParm("directory")).resolve()
    run = json.loads(node.evalParm("runs")).get(key)
    if not run:
        return key, parent / key
    if not re.fullmatch("[a-f0-9]{32}", run):
        raise hou.NodeError("Invalid revision. Select Use Baseline Cache.")
    return key, parent / "runs" / key / run


def example_mesh(data, report):
    surface, body = data["positions"][0], data["body_positions"][0]
    n = len(surface)
    g = hou.Geometry()
    points = g.createPoints(np.vstack((surface, body)).tolist())
    # Volume examples include interior points that belong to no boundary face.
    g.createPointGroup("nedo_surface").add(points[:n])
    g.createPointGroup("nedo_body").add(points[n:])
    for name, faces, offset in (
        ("nedo_surface", data["faces"], 0),
        ("nedo_body", data["body_faces"], n),
    ):
        group = g.createPrimGroup(name)
        if len(faces):
            group.add(g.createPolygons((faces[:, [0, 2, 1]] + offset).tolist()))
    components = data["component_id"].astype("i")
    ids = np.concatenate((components, np.full(len(body), -1, dtype="i")))
    g.addAttrib(hou.attribType.Point, "component_id", 0)
    g.setPointIntAttribValuesFromString("component_id", ids)
    palette = np.array(
        [
            [0.04, 0.57, 0.55],
            [0.15, 0.31, 0.72],
            [0.98, 0.4, 0.17],
            [0.77, 0.18, 0.38],
            [0.99, 0.7, 0.17],
            [0.42, 0.23, 0.61],
        ],
        "f",
    )
    colors = palette[ids % len(palette)]
    colors[n:] = [0.48, 0.53, 0.62]
    if report["case"] == "sphere":
        colors[n:][body[:, 1] <= 0] = [0.1, 0.13, 0.19]
    if report["case"] == "kick":
        colors[n:][body[:, 1] < -0.75] = [0.1, 0.13, 0.19]
    if report["case"] in ("rumba", "kick"):
        # Tint adjacent sewn panels without obscuring the dress silhouette.
        base = palette[1 if report["case"] == "rumba" else 2]
        colors[:n] = base * (0.76 + 0.06 * (components % 5))[:, None]
    if "face_component_id" in data:
        g.addAttrib(hou.attribType.Prim, "Cd", (1.0, 1.0, 1.0))
        groups = data["face_component_id"].astype("i")
        g.setPrimFloatAttribValuesFromString("Cd", palette[groups % len(palette)])
    else:
        g.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
        g.setPointFloatAttribValuesFromString("Cd", colors)
    for key in (
        "case",
        "points",
        "steps",
        "samples",
        "fps",
        "duration",
        "stretched_checks",
        "edge_max",
        "edge_time",
    ):
        name = "nedo_" + key
        value = report[key]
        g.addAttrib(hou.attribType.Global, name, value)
        g.setGlobalAttribValue(name, value)
    if report["depth_mm"] is not None:
        for key in ("depth_mm", "depth_time"):
            name = "nedo_" + key
            g.addAttrib(hou.attribType.Global, name, 0.0)
            g.setGlobalAttribValue(name, float(report[key]))
    for key, default in (
        ("nedo_time", 0.0),
        ("nedo_step", 0.0),
        ("nedo_interpolated", 0),
    ):
        g.addAttrib(hou.attribType.Global, key, default)
    return g


@lru_cache(maxsize=2)
def cached_example(path, case, signature):
    data, report = read_rollout(path, case)
    return data, report, example_mesh(data, report)


def example_data(node, reference=False):
    case, path = example_path(node, reference)
    try:
        files = [
            (path / f).stat() for f in ("rollout.npz", "result.json", "metrics.jsonl")
        ]
        return cached_example(
            path, case, tuple((f.st_size, f.st_mtime_ns) for f in files)
        )
    except (OSError, ValueError, KeyError) as exc:
        if node.hdaModule().example_chinese(node):
            raise hou.NodeError(
                f"无法读取 {case}。请检查所选缓存目录 {path}。\n{exc}"
            ) from exc
        raise hou.NodeError(
            f"Cannot read {case} at {path}. Check the selected cache root. {exc}"
        ) from exc


def example_difference(g, data, other, interpolate, scale):
    try:
        check_pair(data, other)
    except ValueError as exc:
        raise hou.NodeError(str(exc)) from exc
    n = data["positions"].shape[1]
    distances = (
        np.concatenate(
            [
                np.linalg.norm(interpolate(data[k]) - interpolate(other[k]), axis=1)
                for k in ("positions", "body_positions")
            ]
        )
        * 1000.0
    )
    g.addAttrib(hou.attribType.Point, "nedo_delta_mm", 0.0)
    g.setPointFloatAttribValuesFromString("nedo_delta_mm", distances)
    for name, value in (
        ("nedo_rms_mm", np.sqrt(np.mean(distances[:n] ** 2))),
        ("nedo_max_mm", distances[:n].max()),
    ):
        g.addAttrib(hou.attribType.Global, name, 0.0)
        g.setGlobalAttribValue(name, float(value))
    if g.findPrimAttrib("Cd"):
        g.renamePrimAttrib("Cd", "nedo_component_Cd")
    if not g.findPointAttrib("Cd"):
        g.addAttrib(hou.attribType.Point, "Cd", (1.0, 1.0, 1.0))
    colors = np.empty((len(distances), 3), dtype=np.float32)
    colors[n:] = (0.48, 0.53, 0.62)
    ramp = [
        (0.025, 0.07, 0.34),
        (0.04, 0.72, 0.82),
        (1.0, 0.78, 0.09),
        (1.0, 0.045, 0.02),
    ]
    for channel, levels in enumerate(zip(*ramp)):
        colors[:n, channel] = np.interp(
            distances[:n] / scale, [0, 0.33, 0.66, 1], levels
        )
    g.setPointFloatAttribValuesFromString("Cd", colors)


def example_play(sop):
    node = sop.parent()
    data, _, mesh = example_data(node)
    t = (hou.frame() - node.evalParm("first")) / hou.fps()
    a, b, u = sample_pair(data["times"], t)
    g = sop.geometry()
    g.merge(mesh)

    def interpolate(arr):
        if a == b:
            return arr[a]
        return (1.0 - u) * arr[a] + u * arr[b]

    if a or b:
        g.setPointFloatAttribValuesFromString(
            "P",
            np.vstack(
                [interpolate(data[key]) for key in ("positions", "body_positions")]
            ),
        )
    g.setGlobalAttribValue("nedo_time", float(interpolate(data["times"])))
    g.setGlobalAttribValue("nedo_step", float(interpolate(data["saved_steps"])))
    g.setGlobalAttribValue("nedo_interpolated", int(a != b))
    if node.evalParm("view") == 2:
        other, _, _ = example_data(node, reference=True)
        example_difference(g, data, other, interpolate, node.evalParm("distance"))
