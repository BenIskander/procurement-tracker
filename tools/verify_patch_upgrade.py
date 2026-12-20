"""Verify a real published v0.2.2 project through both v0.2.3 installations."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_VERSION = "0.2.2"
# Immutable published source asset, recorded in releases/SHA256SUMS-0.2.2.txt.
PREVIOUS_SHA256 = "5a5c0fa6b1bcbedb937d38ba569d700b8b5c579a0f38cdb15baf8d48ffc58094"
PREVIOUS_OFFLINE_SHA256 = "02dc821c94eceebf09fd1e1a71008980efcf39b4e39041373f914812eec4cc36"
UPGRADE_CHECK = "v0.2.2 upgrade preservation"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))


def verify(previous, source, offline, output):
    from ci_validate import digest, inspect_artifact
    from ci_release import verify_dependency_kit
    from independent_test import ReleaseClient, pdf_pages
    from openpyxl import load_workbook
    if digest(previous) != PREVIOUS_SHA256:
        raise ValueError("Upgrade testing requires the actual pinned published v0.2.2 source ZIP.")
    candidates = [(Path(source), *inspect_artifact(source)), (Path(offline), *inspect_artifact(offline))]
    if [entry[1] for entry in candidates] != ["source", "offline"]:
        raise ValueError("Provide the current source and full offline candidates.")
    kit = ROOT / "releases/procurement-tracker-win64-py312-wheels.zip"
    verify_dependency_kit(kit)
    results = []

    def client(root, directory, interpreter):
        # Reuse the independently tested HTTP client with the chosen installed
        # interpreter. No source/application code is modified by this harness.
        from unittest.mock import patch
        with patch.object(sys, "executable", str(interpreter)):
            return ReleaseClient(root, directory)

    def files(c, backup):
        rows = [*backup["imports"], *backup["documents"], *backup.get("attachments", [])]
        for row in rows:
            assert c.get("file", id=row["id"]) == base64.b64decode(row["data"]), row["filename"]
        return len(rows)

    with tempfile.TemporaryDirectory(prefix="u-", dir=ROOT / ".verify") as temporary:
        workspace = Path(temporary)
        os.environ["PROCUREMENT_ANALYSIS_CACHE"] = str(workspace / "unused-model-cache")
        with zipfile.ZipFile(previous) as archive:
            archive.extractall(workspace / "previous")
        old_root = workspace / "previous" / ("procurement-tracker-" + PREVIOUS_VERSION)
        assert (old_root / "VERSION").read_text().strip() == PREVIOUS_VERSION
        with zipfile.ZipFile(kit) as archive:
            archive.extractall(workspace / "wheelhouse")
        subprocess.run([sys.executable, "-m", "venv", str(workspace / "clean-env")], check=True)
        python = workspace / "clean-env/Scripts/python.exe"
        pip = [str(python), "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
        subprocess.run([*pip, "install", "--no-index", "--no-cache-dir", "--only-binary=:all:", "--require-hashes",
                        "--find-links", str(workspace / "wheelhouse/wheels"), "-r",
                        str(workspace / "wheelhouse/requirements-win64-py312.txt")], check=True)
        subprocess.run([*pip, "check"], check=True)
        old = client(old_root, workspace / "old-data", python)
        try:
            assert old.get("state")["release"] == PREVIOUS_VERSION
            item = old.project["items"][0]
            old.op("item-save", item={"id": item["id"], "notes": "Fictional Cedar Pier upgrade witness note; retain before ordering."})
            old.op("attachment-add", itemId=item["id"], filename="fictional-upgrade-witness.txt",
                   data=base64.b64encode(b"Cedar Pier fictional attachment 023").decode("ascii"))
            old.op("decision-add", itemId=item["id"], decision="Reviewed", reviewer="Fictional release verifier",
                   explanation="Retain the documented discrepancy and reviewer record during upgrade.", date="2026-12-20",
                   citation=old.project["decisions"][0]["citation"])
            baseline = old.get(type="backup")
            count = files(old, baseline)
        finally:
            old.close()
        protected = ("items", "imports", "documents", "attachments", "requirements", "characteristics", "decisions", "settings")
        for archive_path, kind, prefix in candidates:
            installation = workspace / ("o" if kind == "offline" else "s")
            with zipfile.ZipFile(archive_path) as archive:
                archive.extractall(installation)
            app_root = installation / prefix.rstrip("/")
            interpreter = app_root / ".runtime/python/python.exe" if kind == "offline" else python
            data = workspace / (kind + "-data")
            shutil.copytree(workspace / "old-data", data)
            current = client(app_root, data, interpreter)
            try:
                assert current.get("state")["release"] == (ROOT / "VERSION").read_text().strip()
                assert current.get(type="backup") == baseline, "In-place opening changed persisted project data."
                assert files(current, baseline) == count
                page = next(row for row in baseline["documents"] if row["filename"] == "23-73-00.pdf")
                assert current.get("page", id=page["id"], page=2).startswith(b"\x89PNG")
                current.op("restore", backup=baseline, confirm=True)
                restored = current.get(type="backup")
                assert restored["id"] != baseline["id"]
                for key in protected:
                    assert restored[key] == baseline[key], key
                assert files(current, restored) == count
                book = load_workbook(io.BytesIO(current.get(type="xlsx")))
                try:
                    assert book["Procurement log"].max_row == 9
                finally:
                    book.close()
                assert pdf_pages(current.get(type="meeting"))
                assert pdf_pages(current.get(type="review", item=baseline["items"][0]["id"]))
                results.append({"kind": kind, "sha256": digest(archive_path), "inPlaceProjectUnchanged": True,
                                "backupRestorePreservedCollections": list(protected), "sourceFilesVerified": count,
                                "sourcePage": 2, "xlsxRows": 9, "meetingAndReviewPdf": "passed"})
            finally:
                current.close()
    result = {"previousVersion": PREVIOUS_VERSION, "previousSha256": PREVIOUS_SHA256,
              "currentVersion": (ROOT / "VERSION").read_text().strip(), "cleanSourceVenvOfflineInstall": True,
              "fictionalOnly": True, "editions": results}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--offline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    verify(args.previous, args.source, args.offline, args.output)
