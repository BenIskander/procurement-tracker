"""Publication must reject stale, partial, failed and mismatched evidence."""
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from ci_release import REQUIRED_CHECKS, verify_assets, verify_receipt, verify_runs, verify_dependency_kit
from verify_patch_upgrade import PREVIOUS_VERSION, PREVIOUS_SHA256, UPGRADE_CHECK
import ci_release
from ci_validate import digest, inspect_artifact, require_clean_source


class ReleaseGateTests(unittest.TestCase):
    def test_stable_asset_manifest_and_predecessor_evidence_are_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "VERSION").write_text("1.2.3\n")
            paths = [root / name for name in ("source.zip", "offline.zip", ci_release.WHEEL_KIT)]
            for path in paths:
                path.write_bytes(path.name.encode())
            records = [{"sha256": digest(path), "bytes": path.stat().st_size, "kind": kind, "sourceFingerprint": "source"}
                       for path, kind in zip(paths, ("source", "offline"))]
            data = self.receipt() | {"artifacts": records, "upgradeFrom": {"version": PREVIOUS_VERSION, "sha256": PREVIOUS_SHA256}}
            data["checks"].append({"name": UPGRADE_CHECK, "result": "passed"})
            manifest = root / "SHA256SUMS-1.2.3.txt"
            valid = "".join(digest(path) + "  " + path.name + "\n" for path in paths)
            def inspect(path, _root):
                return ("source" if path.name == "source.zip" else "offline", "candidate/")
            with patch.object(ci_release, "inspect_artifact", side_effect=inspect), patch.object(ci_release, "verify_dependency_kit"):
                manifest.write_text(valid)
                self.assertEqual([a["kind"] for a in verify_assets(paths, data, root, manifest)],
                                 ["source", "offline", "dependencies", "checksums"])
                for text in (valid + valid.splitlines()[0] + "\n", "\n".join(valid.splitlines()[:-1]) + "\n",
                             valid + "0" * 64 + "  extra.zip\n", valid.replace(digest(paths[0]), "0" * 64)):
                    with self.subTest(text=text), self.assertRaises(ValueError):
                        manifest.write_text(text)
                        verify_assets(paths, data, root, manifest)
                manifest.write_text(valid)
                for invalid in (data | {"upgradeFrom": None}, data | {"upgradeFrom": {"version": PREVIOUS_VERSION, "sha256": "old"}},
                                data | {"checks": self.receipt()["checks"]}):
                    with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "predecessor"):
                        verify_assets(paths, invalid, root, manifest)
                with self.assertRaisesRegex(ValueError, "unique"):
                    verify_assets([*paths, paths[0]], data, root, manifest)
                with self.assertRaisesRegex(ValueError, "stable release requires"):
                    verify_assets(paths[:1], data, root, manifest)
                with self.assertRaisesRegex(ValueError, "At least one"):
                    verify_assets(paths[-1:], data, root)

    def test_dependency_kit_pin_internal_manifest_and_requirements(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "requirements.txt").write_text("fictional==1.0\n")
            kit = root / ci_release.WHEEL_KIT
            wheel = b"fictional wheel contents"
            checksum = hashlib.sha256(wheel).hexdigest()
            def write(recorded):
                with zipfile.ZipFile(kit, "w") as archive:
                    archive.writestr("wheels/fictional-1.0-py3-none-any.whl", wheel)
                    archive.writestr("WHEEL-SHA256SUMS.txt", recorded + "  wheels/fictional-1.0-py3-none-any.whl\n")
                    archive.writestr("requirements-win64-py312.txt", "fictional==1.0 --hash=sha256:" + checksum + "\n")
            write(checksum)
            with patch.object(ci_release, "WHEEL_KIT_SHA256", digest(kit)):
                verify_dependency_kit(kit, root)
                kit.write_bytes(kit.read_bytes() + b"changed")
                with self.assertRaisesRegex(ValueError, "immutable"):
                    verify_dependency_kit(kit, root)
            write("0" * 64)
            with patch.object(ci_release, "WHEEL_KIT_SHA256", digest(kit)), self.assertRaisesRegex(ValueError, "wheel failed"):
                verify_dependency_kit(kit, root)
            write(checksum)
            (root / "requirements.txt").write_text("fictional==2.0\n")
            with patch.object(ci_release, "WHEEL_KIT_SHA256", digest(kit)), self.assertRaisesRegex(ValueError, "current requirements"):
                verify_dependency_kit(kit, root)

    def test_push_requires_clean_committed_source(self):
        with patch("ci_validate.clean_tree", return_value=False), self.assertRaisesRegex(ValueError, "Commit"):
            require_clean_source()
        with patch("ci_validate.clean_tree", return_value=True):
            require_clean_source()

    def receipt(self):
        return {"schema": 1, "profile": "full", "revision": "head", "tree": "tree", "sourceFingerprint": "source",
                "checks": [{"name": name, "result": "passed"} for name in REQUIRED_CHECKS]}

    def test_full_exact_revision_receipt(self):
        verify_receipt(self.receipt(), "head", "tree", "source")
        for invalid in (None, [], {}, ""):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                verify_receipt(invalid, "head", "tree", "source")
        for change in ({"profile": "quick"}, {"revision": "old"}, {"tree": "old"},
                       {"sourceFingerprint": "old"}, {"checks": []}, {"schema": 0}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                verify_receipt(self.receipt() | change, "head", "tree", "source")
        data = self.receipt()
        data["checks"][0]["result"] = "failed"
        with self.assertRaises(ValueError):
            verify_receipt(data, "head", "tree", "source")

    def test_hosted_workflow_must_pass_for_exact_commit(self):
        good = {"databaseId": 1, "headSha": "head", "event": "push", "status": "completed", "conclusion": "success", "url": "https://example.invalid/run/1"}
        self.assertEqual(verify_runs([good], "head"), good)
        for runs in ([], [good | {"headSha": "old"}], [good | {"status": "in_progress"}],
                     [good | {"conclusion": "failure"}], [good, good | {"databaseId": 2, "conclusion": "failure"}]):
            with self.subTest(runs=runs), self.assertRaises(ValueError):
                verify_runs(runs, "head")

    def test_candidate_source_and_validated_digest_are_both_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "VERSION").write_text("1.2.3\n")
            candidate = root / "candidate.zip"
            expected = {"VERSION": b"1.2.3\n", "app.py": b"current application"}
            def write(payload):
                with zipfile.ZipFile(candidate, "w") as archive:
                    for name, data in payload.items():
                        archive.writestr("candidate/" + name, data)
            write(expected)
            with patch("ci_validate.expected_payload", return_value=expected):
                self.assertEqual(inspect_artifact(candidate, root), ("source", "candidate/"))
                data = self.receipt() | {"artifacts": [{"sha256": digest(candidate), "bytes": candidate.stat().st_size,
                        "kind": "source", "sourceFingerprint": "source"}]}
                self.assertEqual(len(verify_assets([candidate], data, root)), 1)
                write(expected | {"app.py": b"old application"})
                # An arbitrary recorded ZIP hash must not bless an old build.
                stale = copy.deepcopy(data)
                stale["artifacts"][0].update(sha256=digest(candidate), bytes=candidate.stat().st_size)
                with self.assertRaisesRegex(ValueError, "stale or missing source"):
                    verify_assets([candidate], stale, root)
                with self.assertRaisesRegex(ValueError, "has not passed"):
                    verify_assets([candidate], data, root)
                with self.assertRaises(ValueError):
                    verify_assets([], data, root)

    def test_unsafe_archive_paths_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "VERSION").write_text("1.2.3\n")
            candidate = root / "bad.zip"
            with zipfile.ZipFile(candidate, "w") as archive:
                archive.writestr("candidate/../app.py", b"unsafe")
            with self.assertRaisesRegex(ValueError, "invalid root or member path"):
                inspect_artifact(candidate, root)

    def test_original_zip_names_are_checked_before_windows_normalization(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "VERSION").write_text("1.2.3\n")
            candidate = root / "candidate.zip"
            expected = {"VERSION": b"1.2.3\n", "app.py": b"application"}
            with zipfile.ZipFile(candidate, "w") as archive:
                for name, content in expected.items():
                    archive.writestr("candidate/" + name, content)
                archive.writestr("candidate/assets/", b"")
            original = candidate.read_bytes()
            replacements = (
                (b"candidate/", b"candidate\\"),
                (b"candidate/", b"c:ndidate/"),
                (b"candidate/", b"/andidate/"),
                (b"candidate/", b"candid/../"),
                (b"candidate/", b"candida/./"),
                (b"candidate/", b"candid//e/"),
                (b"candidate/VERSION", b"candidate/VERSIO\0"),
                (b"candidate/assets/", b"candidate\\assets/"),
                (b"candidate/assets/", b"candidate/asset\0/"),
            )
            with patch("ci_validate.expected_payload", return_value=expected):
                self.assertEqual(inspect_artifact(candidate, root), ("source", "candidate/"))
                for before, after in replacements:
                    with self.subTest(raw_name=after):
                        self.assertEqual(len(before), len(after))
                        # Editing real header bytes preserves raw names that
                        # ZipInfo construction would normalize or truncate.
                        candidate.write_bytes(original.replace(before, after))
                        with zipfile.ZipFile(candidate) as archive:
                            self.assertTrue(any(after.decode() in entry.orig_filename for entry in archive.infolist()))
                        with self.assertRaisesRegex(ValueError, "invalid root or member path"):
                            inspect_artifact(candidate, root)

    def test_extra_private_file_and_duplicate_member_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "VERSION").write_text("1.2.3\n")
            candidate = root / "bad.zip"
            expected = {"VERSION": b"1.2.3\n", "app.py": b"application"}
            for extra in ("fictional-private-project.pdf", "app.py"):
                with self.subTest(extra=extra), zipfile.ZipFile(candidate, "w") as archive:
                    for name, content in expected.items():
                        archive.writestr("candidate/" + name, content)
                    if extra == "app.py":
                        with self.assertWarns(UserWarning):
                            archive.writestr("candidate/" + extra, b"fictional private fixture")
                    else:
                        archive.writestr("candidate/" + extra, b"fictional private fixture")
                with patch("ci_validate.expected_payload", return_value=expected), self.assertRaises(ValueError):
                    inspect_artifact(candidate, root)

    def test_offline_launcher_and_runtime_remain_source_bound_after_rehash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "VERSION").write_text("1.2.3\n")
            candidate = root / "offline.zip"
            expected = {"VERSION": b"1.2.3\n", "app.py": b"current app", "Start Offline.cmd": b"reviewed launcher",
                        "OFFLINE-INSTALL.md": b"reviewed installation notes"}
            runtime = {".runtime/python/python.exe": b"fictional runtime fixture"}
            pinned = {name: hashlib.sha256(raw).hexdigest() for name, raw in runtime.items()}
            def write(payload):
                with zipfile.ZipFile(candidate, "w") as archive:
                    for name, raw in payload.items():
                        archive.writestr("offline/" + name, raw)
                    manifest = "".join(hashlib.sha256(raw).hexdigest() + "  " + name + "\n" for name, raw in payload.items())
                    archive.writestr("offline/INSTALL-SHA256SUMS.txt", manifest)
            with patch("ci_validate.expected_payload", return_value=expected), patch("ci_validate.offline_payload_hashes", return_value=pinned):
                write(expected | runtime)
                self.assertEqual(inspect_artifact(candidate, root), ("offline", "offline/"))
                for changed in ({"Start Offline.cmd": b"altered launcher"}, {"OFFLINE-INSTALL.md": b"altered notes"},
                                {".runtime/python/fictional-private.pdf": b"unintended document"},
                                {".runtime/python/python.exe": b"altered runtime"}):
                    with self.subTest(changed=changed), self.assertRaises(ValueError):
                        write(expected | runtime | changed)
                        inspect_artifact(candidate, root)

    def test_cli_dry_run_has_no_publication_and_publish_uses_verified_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "VERSION").write_text("1.2.3\n")
            notes = root / "notes.md"
            notes.write_text("Fictional release gate test.\n")
            receipt = root / "receipt.json"
            data = self.receipt()
            receipt.write_text(json.dumps(data))
            asset = root / "candidate.zip"
            asset.write_bytes(b"fictional candidate")
            assets = [{"path": str(asset), "sha256": digest(asset), "kind": "source"}]
            hosted = {"databaseId": 1, "headSha": "head", "event": "push", "status": "completed", "conclusion": "success", "url": "https://example.invalid/run/1"}
            def git_value(*args):
                return {("branch", "--show-current"): "main", ("rev-parse", "HEAD"): "head", ("rev-parse", "HEAD^{tree}"): "tree"}[args]
            for publish in (False, True):
                argv = ["ci_release.py", "--gh", "fictional-gh", "--receipt", str(receipt), "--asset", str(asset),
                        "--checksums", str(root / "SHA256SUMS-1.2.3.txt"), "--guest-evidence", str(root / "guest.json")]
                if publish:
                    argv.extend(["--publish", "--notes-file", str(notes)])
                with self.subTest(publish=publish), patch.object(ci_release, "ROOT", root), patch.object(ci_release, "clean_tree", return_value=True), \
                     patch.object(ci_release, "git", side_effect=git_value), patch.object(ci_release, "source_fingerprint", return_value="source"), \
                     patch.object(ci_release, "verify_assets", return_value=assets), \
                     patch.object(ci_release, "verify_guest_evidence", return_value={"sha256": "guest"}), \
                     patch.object(ci_release, "gh_json", side_effect=[[hosted], {"object": {"sha": "head"}}, [], []]), \
                     patch.object(ci_release.subprocess, "run") as mutation, patch.object(sys, "argv", argv), patch("sys.stdout", new_callable=io.StringIO) as output:
                    ci_release.main()
                    result = json.loads(output.getvalue())
                    self.assertEqual(result["mode"], "publish" if publish else "dry run")
                    if publish:
                        command = mutation.call_args.args[0]
                        self.assertEqual(command[:4], ["fictional-gh", "release", "create", "v1.2.3"])
                        self.assertIn(str(asset), command)
                        self.assertIn("head", command)
                    else:
                        mutation.assert_not_called()


if __name__ == "__main__":
    unittest.main()
