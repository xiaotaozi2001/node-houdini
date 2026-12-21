"""Versioned embedded position and velocity samples for node-houdini Solver."""

import hashlib
import json
from functools import lru_cache

import hou
import numpy as np

SIM_FORMAT = 1


@lru_cache(maxsize=256)
def _file_digest(path, modified, size):
    return hashlib.sha256(path.read_bytes()).digest()


def _version_digest(path):
    stamp = path.stat()
    return _file_digest(path, stamp.st_mtime_ns, stamp.st_size)


def sim_identity(node):
    py, worker = sim_paths(node)
    root = worker.parent.parent / "src" / "ai_cloth"
    up = nedo_home(worker)
    model = up / "checkpoints/2026-12-05.pt"
    if not worker.is_file() or not model.is_file() or not py.is_file():
        return None
    paths = [worker, up / "infer.py", up / "config.yaml", root / "solver/simulation.py"]
    if node.parm("profile"):
        paths.extend(sorted((root / "alignment").glob("*.py")))
    for folder in (root / "solver", root / "core", root / "collision", up / "nedo"):
        paths.extend(sorted(folder.rglob("*.py")))
    h = hashlib.sha256()
    if node.parm("layer_mode"):
        h.update(
            node.type().definition().sections()["PythonModule"].contents().encode()
        )
    for path in paths:
        if not path.is_file():
            return None
        h.update(path.name.encode())
        h.update(_version_digest(path))
    return dict(
        code=h.hexdigest(),
        model=_version_digest(model).hex(),
        runtime=hashlib.sha256(str(py).encode()).hexdigest(),
    )


def sim_frame(bank, header, i, body=False):
    try:
        x, v = buf(bank, f"pos{i}"), buf(bank, f"vel{i}")
    except (hou.Error, ValueError) as exc:
        raise hou.NodeError("Missing simulation sample") from exc
    if fingerprint(x, v) != header["samples"][i]:
        raise hou.NodeError(
            f"Damaged simulation sample {i + header['settings']['first']}"
        )
    split = header.get("cloth_points")
    if split is not None:
        return (x[split:], v[split:]) if body else (x[:split], v[:split])
    return x, v


def sim_header(node, bank, s):
    if not bank or not bank.findGlobalAttrib("manifest"):
        raise hou.NodeError("No simulation. Use Bake Simulation.")
    text = bank.attribValue("manifest")
    if not bank.findGlobalAttrib("checksum") or hashlib.sha256(
        text.encode()
    ).hexdigest() != bank.attribValue("checksum"):
        raise hou.NodeError("Damaged simulation manifest")
    header = json.loads(text)
    if header["version"] != SIM_FORMAT or s != header["settings"]:
        raise hou.NodeError("Simulation settings changed. Bake Simulation again.")
    if "garments" in header["sources"]:
        identity = sim_identity(node)
        if identity is not None and identity != header["identity"]:
            raise hou.NodeError("解算环境已变化。Simulation backend changed. Rebake.")
    return header


def sim_store(node, s, src, data, result, identity, op):
    n = frame_count(s)
    shape = (n, *data["P"].shape)
    for key in ("P", "v"):
        a = result.get(key)
        if (
            not isinstance(a, np.ndarray)
            or a.dtype != np.float32
            or a.shape != shape
            or not np.isfinite(a).all()
            or not np.array_equal(a[0], data[key])
        ):
            raise hou.NodeError("Invalid GPU output: " + key)
    report = json.loads(str(result["log"]))
    if "fabrics" in src:
        try:
            validate_readback(src["fabrics"], report.get("fabrics"))
        except (KeyError, TypeError, ValueError) as exc:
            raise hou.NodeError(
                f"材质校验失败。Fabric verification failed. {exc}"
            ) from exc
    if "rings" in s:
        if report.get("alignment") != node.hdaModule().aligned_options(s):
            raise hou.NodeError("Worker profile differs from Houdini settings.")
        if report.get("stretched_checks", 0) and not s["warn_stretch"]:
            raise hou.NodeError("Excessive stretch. Previous cache retained.")
    if (
        report["frames"] != n
        or report["steps"] != (n - 1) * s["substeps"]
        or report["options"] != solver_options(s)
    ):
        raise hou.NodeError("Worker settings or step count do not match the bake.")
    if data["pin"].any():
        error = result["P"][:, data["pin"]] - data["targets"]
        if np.linalg.norm(error, axis=-1).max() > 1e-4:
            raise hou.NodeError("Pin drift exceeds 0.1 mm")
    header = dict(
        version=SIM_FORMAT,
        settings=s,
        sources=src,
        identity=identity,
        report=report,
        samples=[],
    )
    bank = hou.Geometry()
    coupled = s.get("db", False)
    initial_points = data["P"]
    if coupled:
        body = result.get("body")
        if (
            not isinstance(body, np.ndarray)
            or body.shape != (n, *data["body"].shape[1:])
            or body.dtype != np.float32
            or not np.isfinite(body).all()
            or not np.array_equal(body[0], data["body"][0])
        ):
            raise hou.NodeError("Invalid deformable body output")
        header["cloth_points"] = len(initial_points)
        initial_points = np.vstack((initial_points, body[0]))
    bank.createPoints(initial_points.tolist())
    for i in range(n):
        x, v = [np.ascontiguousarray(result[key][i]) for key in ("P", "v")]
        if coupled:
            prev = max(0, i - 1)
            x = np.vstack((x, body[i]))
            v = np.vstack((v, (body[i] - body[prev]) * s["fps"]))
        header["samples"].append(fingerprint(x, v))
        for key, arr in [(f"pos{i}", x), (f"vel{i}", v)]:
            bank.addAttrib(hou.attribType.Point, key, (0.0, 0.0, 0.0))
            bank.setPointFloatAttribValuesFromString(key, arr)
        sim_frame(bank, header, i)
        op.updateProgress(0.93 + 0.06 * (i + 1) / n)
    text = json.dumps(header, allow_nan=False)
    for key, value in (
        ("manifest", text),
        ("checksum", hashlib.sha256(text.encode()).hexdigest()),
    ):
        bank.addAttrib(hou.attribType.Global, key, "")
        bank.setGlobalAttribValue(key, value)
    # The only write to the node's clip in the entire bake.
    node.parm("clip").set(bank)
    return report


def sim_validate_frame(node, header, i):
    s = header["settings"]
    src = header["sources"]
    if node.parm("layer_mode"):
        start = node.node("INDEX_CLOTH").geometryAtFrame(s["first"])
        if "garments" in src or start.findGlobalAttrib("aic_garments"):
            check_garment_frame(
                start,
                src.get("garments", []),
                s["first"],
                topology(start, s["first"], 1),
            )
        if src.get("layers") != layer_signature(start):
            raise hou.NodeError("分层已改变，请重新烘焙。Layer layout changed. Rebake.")
    if "rings" in s:
        module = node.hdaModule()
        if (
            module.constraint_hash(node, module.constraint_data(node, s))
            != src["constraints"]
        ):
            raise hou.NodeError("Attachment or collision topology changed. Rebake.")
    if fingerprint(*seam_data(node, s["first"])) != src["seams"]:
        raise hou.NodeError("Stitches changed. Rebake.")
    data, ids = initial(node, s)
    if sim_start_hash(data, ids) != src["start"]:
        raise hou.NodeError("Initial cloth, pins, rest or velocity changed. Rebake.")
    frame = s["first"] + i
    geo, _top, positions = moving_sample(
        node.node("INDEX_CLOTH"),
        frame,
        1,
        ids,
        len(data["P"]),
        garments=src.get("garments"),
    )
    if "layers" in src and layer_signature(geo) != src["layers"]:
        raise hou.NodeError(f"Layer membership changed at frame {frame}. Rebake.")
    if (
        not np.array_equal(sim_pins(geo), data["pin"])
        or fingerprint(positions[data["pin"]]) != src["targets"][i]
    ):
        raise hou.NodeError(f"Pins changed at frame {frame}. Rebake.")
    if connected(node, 1) != bool(src["body"]):
        raise hou.NodeError("Collider connection changed. Rebake.")
    if src["body"]:
        _, body_top, points = moving_sample(node.node("INDEX_BODY"), frame, 2)
        j = i * s["substeps"] if s["native"] else i
        if (
            fingerprint(body_top) != src["body_top"]
            or fingerprint(points) != src["body"][j]
        ):
            raise hou.NodeError(f"Collider changed at frame {frame}. Rebake.")
