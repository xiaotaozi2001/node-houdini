"""Synthetic filesystem checks for the installer. No Houdini or CUDA required."""

import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ai_cloth.runtime.contract import (
    PACKAGE_VERSION,
    file_hash,
    verify_bundle,
    verify_nedo,
    worker_environment,
    worker_failure,
)
from unittest.mock import patch
from ai_cloth.runtime.installation import (
    FILENAME,
    MARKER,
    disable_package,
    load_package,
    package_data,
    write_package,
)


class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.work = TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root = Path(self.work.name)
        self.file = self.root / "prefs" / FILENAME
        self.viewer = package_data(self.root / "first")
        self.next = package_data(
            self.root / "new folder",
            gpu=self.root / "python.exe",
            nedo=self.root / "NeDO",
        )

    def test_atomic_replace_and_restore(self):
        write_package(self.file, self.viewer)
        with self.assertRaises(ValueError):
            write_package(self.file, self.next)
        self.assertEqual(load_package(self.file), self.viewer)
        write_package(self.file, self.next, replace=True)
        prev = self.file.with_suffix(".previous")
        self.assertEqual(load_package(prev), self.viewer)
        write_package(self.file, load_package(prev), replace=True)
        self.assertEqual(load_package(self.file), self.viewer)
        self.assertEqual(load_package(prev), self.next)
        disabled = disable_package(self.file)
        self.assertFalse(self.file.exists())
        self.assertEqual(load_package(disabled), self.viewer)

    def test_keep_foreign_files(self):
        self.file.parent.mkdir()
        self.file.write_text('{"env":[]}', encoding="utf8")
        for action in (
            lambda: write_package(self.file, self.viewer, replace=True),
            lambda: disable_package(self.file),
        ):
            with self.assertRaises(ValueError):
                action()
            self.assertEqual(json.loads(self.file.read_text()), {"env": []})

    def test_upgrade_preserves_supported_configuration_only(self):
        self.viewer["env"][0][MARKER] = "0.4.0"
        write_package(self.file, self.viewer)
        write_package(self.file, self.next, replace=True)
        self.assertEqual(load_package(self.file.with_suffix(".previous")), self.viewer)
        self.viewer["env"][0][MARKER] = "9.9.9"
        with self.assertRaisesRegex(ValueError, "incompatible"):
            write_package(self.file, self.viewer, replace=True)
        self.assertEqual(load_package(self.file), self.next)

    def test_backup_is_not_owned(self):
        write_package(self.file, self.viewer)
        self.file.with_suffix(".previous").write_text("{}", encoding="utf8")
        with self.assertRaises(ValueError):
            write_package(self.file, self.next, replace=True)
        self.assertEqual(load_package(self.file), self.viewer)

    def test_unusable_cache(self):
        path = self.root / "not_a_directory"
        path.write_bytes(b"other data")
        with self.assertRaisesRegex(ValueError, "--cache"):
            worker_environment(path)
        self.assertEqual(path.read_bytes(), b"other data")

    def test_worker_cache_is_private(self):
        old = os.environ.get("TEMP")
        env = worker_environment(self.root / "work")
        self.assertEqual(old, os.environ.get("TEMP"))
        for key in ("TEMP", "TRITON_CACHE_DIR", "WARP_CACHE_PATH"):
            self.assertTrue(Path(env[key]).is_dir())
            self.assertEqual(Path(env[key]).parent, self.root / "work")

    def test_warp_filename_error_has_cache_recovery_step(self):
        message = "CUDA kernel build failed with error code 18446744073709551615"
        env = {"WARP_CACHE_PATH": "缓存/warp"}
        with patch("ai_cloth.runtime.contract.os.name", "nt"):
            hint = worker_failure(message, env)
            self.assertIn(message, hint)
            self.assertIn("--cache", hint)
            self.assertEqual(worker_failure("No GPU", env), "No GPU")
            env["WARP_CACHE_PATH"] = "cache with spaces/warp"
            self.assertEqual(worker_failure(message, env), message)

    def test_config_requires_complete_pair(self):
        with self.assertRaisesRegex(ValueError, "--nedo"):
            package_data(self.root, gpu=self.root / "python.exe")

    def test_missing_scene_script_stops_before_loading_upstream(self):
        model = self.root / "checkpoints/2026-12-05.pt"
        model.parent.mkdir()
        model.write_bytes(b"synthetic")
        with patch("ai_cloth.runtime.contract.NEDO_SHA256", file_hash(model)):
            with self.assertRaisesRegex(ValueError, "examples/scenes.py"):
                verify_nedo(self.root)

    def test_missing_and_damaged_worker(self):
        paths = [
            "scripts/" + k + ".py"
            for k in (
                "probe_runtime",
                "simulate_aligned",
                "repair_contacts",
                "check_layer_start",
                "review_contacts",
            )
        ]
        paths.append("src/ai_cloth/runtime/contract.py")
        for key in paths:
            p = self.root / key
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"# example")
        manifest = {
            "version": PACKAGE_VERSION,
            "files": {k: file_hash(self.root / k) for k in paths},
        }
        (self.root / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
        self.assertEqual(verify_bundle(self.root), manifest)
        with self.assertRaises(ValueError):
            verify_bundle(self.root, version="0.4.0")
        manifest["version"] = "0.4.0"
        (self.root / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
        self.assertEqual(verify_bundle(self.root, version="0.4.0"), manifest)
        with self.assertRaises(ValueError):
            verify_bundle(self.root)
        manifest["version"] = PACKAGE_VERSION
        (self.root / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")
        (self.root / paths[1]).write_bytes(b"# changed")
        with self.assertRaisesRegex(ValueError, "simulate_aligned"):
            verify_bundle(self.root, workers_only=True)
        (self.root / paths[0]).rename(self.root / "disabled")
        with self.assertRaisesRegex(ValueError, "probe_runtime"):
            verify_bundle(self.root)
