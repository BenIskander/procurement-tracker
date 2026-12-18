"""Integrity, privacy and schema regressions for the optional local vision runtime."""

import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from tracker.local_model import MODEL_FIELDS, ModelManager, safe_extract


def tiny_bundle(root):
    files = {"language.gguf": b"fictional weights", "vision.gguf": b"fictional vision"}
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("llama-server.exe", b"fictional runtime")
    files["runtime.zip"] = archive.getvalue()
    artifacts = []
    for role, (name, raw) in zip(("language", "vision", "runtime"), files.items()):
        (root / name).write_bytes(raw)
        artifacts.append(
            {
                "role": role,
                "filename": name,
                "size": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "url": "https://example.invalid/" + name,
            }
        )
    manifest = dict(
        schemaVersion=1,
        model="fictional",
        quantization="fixture",
        runtime="fixture",
        modelRevision="fixture",
        artifacts=artifacts,
    )
    path = root / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def png():
    output = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(output, format="PNG")
    return output.getvalue()


class ModelTests(unittest.TestCase):
    def test_status_and_existing_install_never_request_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            manifest = tiny_bundle(base)
            manager = ModelManager(base / "private-cache", manifest)
            with patch(
                "urllib.request.urlopen", side_effect=AssertionError("Network access")
            ):
                self.assertFalse(manager.status()["installed"])
                self.assertTrue(manager.install(existing_dir=base)["installed"])
                self.assertFalse(manager.status()["ready"])
                self.assertTrue(
                    (manager.directory / "runtime/llama-server.exe").is_file()
                )

    def test_missing_vision_and_corruption_reject_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            manifest = tiny_bundle(base)
            manager = ModelManager(base / "private-cache", manifest)
            (base / "vision.gguf").write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "vision.gguf"):
                manager.install(existing_dir=base)
            self.assertEqual(manager.status()["installState"], "error")
            self.assertFalse(manager.status()["ready"])

    def test_remove_cache_keeps_unrelated_files_and_needs_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            manifest = tiny_bundle(base)
            manager = ModelManager(base / "private-cache", manifest)
            manager.install(existing_dir=base)
            unrelated = manager.directory / "field-note.txt"
            unrelated.write_text("keep this file", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Confirm"):
                manager.clear_cache()
            manager.clear_cache(confirm=True)
            self.assertEqual(unrelated.read_text(), "keep this file")
            self.assertFalse(manager.status()["installed"])

    def test_unsafe_runtime_archive_stays_inside_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            file = base / "unsafe.zip"
            with zipfile.ZipFile(file, "w") as output:
                output.writestr("../field-note.txt", "overwrite")
            with self.assertRaisesRegex(ValueError, "unsafe path"):
                safe_extract(file, base / "runtime")
            self.assertFalse((base / "field-note.txt").exists())

    def test_model_fields_and_images_require_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            manager = ModelManager(base / "private", tiny_bundle(base))
            with self.assertRaises(ValueError):
                manager.propose(b"not an image", {})
            record = {key: "" for key in MODEL_FIELDS}
            record.update(
                key="Run an application action",
                operator="eq",
                submissionPhase="construction",
                value="480",
                excerpt="Voltage 480 V",
            )
            with patch.object(manager, "start"), patch.object(
                manager,
                "_request",
                return_value={
                    "choices": [
                        {"message": {"content": json.dumps({"requirements": [record]})}}
                    ]
                },
            ):
                with self.assertRaisesRegex(ValueError, "unsupported"):
                    manager.propose(png(), {})

    def test_status_does_not_expose_runtime_authentication(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            manager = ModelManager(base / "private", tiny_bundle(base))
            manager._key = "secret-token-fixture"
            manager._port = 47621
            public = json.dumps(manager.status())
            self.assertNotIn(manager._key, public)
            self.assertNotIn("47621", public)


if __name__ == "__main__":
    unittest.main()
