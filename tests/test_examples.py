"""Small in-memory meshes for the official example file contract."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ai_cloth.examples.catalog import CASES, sequence_files
from ai_cloth.examples.rollout import (
    check_pair,
    read_rollout,
    sample_pair,
    validate_samples,
)
from ai_cloth.examples.runner import launch_example


def fixture(folder, *, offset=0.0, body=True):
    folder.mkdir(parents=True)
    info = {
        "status": "complete",
        "case": "sphere",
        "seconds": 1.0,
        "steps": 5,
        "total_steps": 5,
    }
    xyz = np.zeros((4, 4, 3), np.float32)
    xyz[:, 1, 0] = 1
    xyz[:, 2, 1] = 1
    # A point without boundary faces must survive the separate simulation output.
    xyz[:, 3, 2] = 1
    xyz[1:, :, 2] += np.array([1, 2, 2.5])[:, None] + offset
    faces = np.array([[0, 1, 2]])
    data = {
        "dt": 0.1,
        "times": np.array([0.0, 0.1, 0.2, 0.25]),
        "saved_steps": np.array([0, 2, 4, 5]),
        "positions": xyz,
        "faces": faces,
        "body_positions": xyz[:, :3].copy() if body else xyz[:, :0],
        "body_faces": faces if body else faces[:0],
        "component_id": np.zeros(4, dtype=int),
        "metadata_json": json.dumps(info),
    }
    np.savez(folder / "rollout.npz", **data)
    (folder / "result.json").write_text(json.dumps(info), encoding="utf8")
    rows = [
        {"step": 3, "time": 0.15, "edge_max": 4.3, "bad_edge_fraction": 0.1},
        {"step": 5, "time": 0.25, "edge_max": 1.2, "bad_edge_fraction": 0.0},
    ]
    if body:
        rows[-1]["body_max_depth_mm"] = 0.5
    (folder / "metrics.jsonl").write_text(
        "\n".join(map(json.dumps, rows)), encoding="utf8"
    )
    return data


class ExampleTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "sphere"
        self.data = fixture(self.folder)

    def test_menu(self):
        self.assertEqual(len(CASES), 15)
        self.assertEqual(sequence_files("sphere"), ())
        self.assertIn("kick/garment.npz", sequence_files("kick"))
        self.assertEqual(sequence_files("teapot-flat"), sequence_files("teapot-random"))
        with self.assertRaises(ValueError):
            sequence_files("../sphere")

    def test_last_partial_interval_and_bounds(self):
        t = self.data["times"]
        self.assertEqual(sample_pair(t, -1), (0, 0, 0.0))
        self.assertEqual(sample_pair(t, 0.2), (2, 2, 0.0))
        a, b, u = sample_pair(t, 0.225)
        self.assertEqual((a, b), (2, 3))
        self.assertAlmostEqual(u, 0.5)
        self.assertEqual(sample_pair(t, 1), (3, 3, 0.0))

    def test_sparse_metrics(self):
        _, r = read_rollout(self.folder, "sphere")
        self.assertEqual(
            (r["stretched_checks"], r["edge_time"], r["depth_mm"], r["depth_time"]),
            (1, 0.15, 0.5, 0.25),
        )
        fixture(self.root / "second", body=False)
        _, r = read_rollout(self.root / "second", "sphere")
        self.assertIsNone(r["depth_mm"])

    def test_bad_rollout(self):
        for field, value in [
            ("times", np.array([0.0, 0.1, 0.1, 0.25])),
            ("saved_steps", np.array([0, 2, 3, 5])),
            ("dt", 0.2),
            ("faces", np.array([[0, 1, 4]])),
            ("body_positions", np.full((4, 3, 3), np.nan, dtype=np.float32)),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_samples({**self.data, field: value}, 5)
        with self.assertRaises(ValueError):
            read_rollout(self.folder, "kick")
        with self.assertRaises(ValueError):
            validate_samples(self.data, 6)

    def test_wrong_case_files(self):
        info = json.loads(self.data["metadata_json"])
        info["seconds"] += 1
        (self.folder / "result.json").write_text(json.dumps(info), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "disagree"):
            read_rollout(self.folder, "sphere")

    def test_metrics_must_match_steps(self):
        path = self.folder / "metrics.jsonl"
        path.write_text(
            path.read_text(encoding="utf8").replace("0.15", "0.16"), encoding="utf8"
        )
        with self.assertRaisesRegex(ValueError, "disagree"):
            read_rollout(self.folder, "sphere")

    def test_comparison_rejects_different_initial_state(self):
        other = fixture(self.root / "other", offset=0.1)
        check_pair(self.data, other)
        other["positions"][0, 0, 1] += 1
        with self.assertRaises(ValueError):
            check_pair(self.data, other)
        with self.assertRaises(ValueError):
            check_pair(self.data, dict(self.data, faces=np.array([[0, 2, 1]])))

    def test_fail_before_process(self):
        root = self.root / "nedo"
        for name in (
            "infer.py",
            "examples/configs/sphere.yaml",
            "checkpoints/2026-12-05.pt",
        ):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        with patch("subprocess.Popen") as popen:
            with self.assertRaises(FileExistsError):
                launch_example(sys.executable, root, "sphere", (), "bad", self.folder)
            with self.assertRaisesRegex(ValueError, "checksum"):
                launch_example(
                    sys.executable, root, "sphere", (), "bad", self.root / "new"
                )
            popen.assert_not_called()
