"""Create a self-contained Windows x64 local analysis distribution without private data."""

import argparse
import hashlib
import io
import json
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker.local_model import ModelManager, sha256, verified

WHEEL_KIT_SHA256 = "4405095b37d6fb7194eb95c3116e193efcf392864477e8df21bb7f9504ff46c7"
ARCHIVE_NAME = "procurement-tracker-local-analysis-win64.zip"
PREFIX = "ProcurementTracker-LocalAnalysis"
EXTENSIONS = {
    ".py",
    ".mjs",
    ".cjs",
    ".js",
    ".css",
    ".html",
    ".md",
    ".txt",
    ".json",
    ".png",
    ".pdf",
    ".xlsx",
    ".csv",
    ".ps1",
    ".cmd",
    ".yml",
}


def put(archive, name, data, compression=zipfile.ZIP_DEFLATED):
    info = zipfile.ZipInfo(PREFIX + "/" + name, date_time=(2026, 12, 18, 0, 0, 0))
    info.external_attr = 0o644 << 16
    archive.writestr(info, data, compress_type=compression)


def core_files():
    files = {}
    for name in (
        "app.py",
        "VERSION",
        "Start.cmd",
        "LICENSE",
        "README.md",
        "CHANGELOG.md",
        "THIRD-PARTY.md",
        "requirements.txt",
        "requirements-verify.txt",
        "CONTRACT.md",
        "ROADMAP.md",
        "AGENTS.md",
        ".gitignore",
        ".gitattributes",
        ".githooks/pre-push",
        "docs/version.svg",
    ):
        path = ROOT / name
        if path.is_file():
            files[name] = path.read_bytes()
    for directory in (
        "tracker",
        "web",
        "tools",
        "config",
        "skills",
        "docs",
        "samples",
        "licenses",
        "tests",
    ):
        for path in (ROOT / directory).rglob("*"):
            if (
                path.is_file()
                and (directory == "licenses" or path.suffix.lower() in EXTENSIONS)
                and "__pycache__" not in path.parts
            ):
                files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    return files


def _install_wheels(files):
    kit = ROOT / "releases/procurement-tracker-win64-py312-wheels.zip"
    if sha256(kit) != WHEEL_KIT_SHA256:
        raise ValueError("The Python wheel kit failed its pinned hash.")
    with zipfile.ZipFile(kit) as bundle:
        manifest = dict(
            line.split("  ", 1)[::-1]
            for line in bundle.read("WHEEL-SHA256SUMS.txt").decode().splitlines()
            if line.strip()
        )
        for wheel_name in (n for n in bundle.namelist() if n.endswith(".whl")):
            raw = bundle.read(wheel_name)
            if hashlib.sha256(raw).hexdigest() != manifest[wheel_name]:
                raise ValueError("An offline Python wheel failed verification.")
            with zipfile.ZipFile(io.BytesIO(raw)) as wheel:
                for name in wheel.namelist():
                    if name.endswith("/"):
                        continue
                    # These seven wheels contain only library and metadata files.
                    if (
                        name.startswith("/")
                        or ".." in Path(name).parts
                        or ".data/" in name
                    ):
                        raise ValueError("Unsupported wheel layout: " + name)
                    files[".runtime/python/Lib/site-packages/" + name] = wheel.read(
                        name
                    )


def generated_files():
    """Launcher and installation notes are part of the source-bound payload."""
    files = {}
    files["Start Offline.cmd"] = (
        b"""@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\nset "PROCUREMENT_ANALYSIS_CACHE=%~dp0.local-analysis-cache"\r\nset "PROCUREMENT_TESSERACT=%~dp0.runtime\\ocr\\tesseract.exe"\r\nset "TESSDATA_PREFIX=%~dp0.runtime\\ocr"\r\n".runtime\\python\\python.exe" tools\\package_analysis.py --verify-installation\r\nif errorlevel 1 goto failed\r\nif not exist "%SystemRoot%\\System32\\msvcp140.dll" start /wait "" ".runtime\\prerequisites\\vc_redist.x64.exe" /install /passive /norestart\r\nif not exist "%SystemRoot%\\System32\\msvcp140.dll" goto failed\r\n".runtime\\python\\python.exe" tools\\model_setup.py install --existing "%~dp0analysis-assets"\r\nif errorlevel 1 goto failed\r\n".runtime\\python\\python.exe" app.py %*\r\nexit /b %errorlevel%\r\n:failed\r\necho The local installation did not finish. Read the message above and retry.\r\npause\r\nexit /b 1\r\n"""
    )
    files["OFFLINE-INSTALL.md"] = (
        "# Local analysis package\n\nExtract this entire folder to a writable location and open **Start Offline.cmd**. "
        "The package contains the application, CPython, Python libraries, local OCR and English data, "
        "Qwen3-VL-2B-Instruct language weights, its vision projector and the pinned CPU runtime. "
        "The first launch verifies the files and copies model assets into .local-analysis-cache. "
        "If the Microsoft C++ x64 runtime is absent, the included signed Microsoft installer runs offline; Windows may request administrator credentials. "
        "It does not fetch any installation files. Projects use the local project directory printed by the application.\n\n"
        "Use Settings to start and stop inference or remove its cache. Removing a project uses a separate confirmed control. "
        "Keep this installer folder to rebuild the cache offline. The included Python runtime supports Windows x64 only. "
        "All component notices are in licenses/. See docs/LOCAL-MODEL.md for supported scope and measurements.\n"
    ).encode()
    return files


def build(cache, output=None):
    manager = ModelManager(cache)
    if not manager._check_installed():
        raise ValueError("Install the model bundle before packaging.")
    extras = manager.manifest["offlineExtras"]
    for artifact in extras:
        path = manager.directory / "artifacts" / artifact["filename"]
        if not verified(path, artifact):
            manager._download(artifact)
    files = core_files()
    python_artifact = next(a for a in extras if a["role"] == "python")
    with zipfile.ZipFile(
        manager.directory / "artifacts" / python_artifact["filename"]
    ) as embedded:
        for name in embedded.namelist():
            files[".runtime/python/" + name] = embedded.read(name)
    files[".runtime/python/python312._pth"] = (
        b"python312.zip\n.\nLib/site-packages\n..\\..\\\nimport site\n"
    )
    _install_wheels(files)
    for artifact in extras:
        if artifact["role"] in ("ocr", "language-data"):
            files[".runtime/ocr/" + artifact["filename"]] = (
                manager.directory / "artifacts" / artifact["filename"]
            ).read_bytes()
            files["analysis-assets/artifacts/" + artifact["filename"]] = files[
                ".runtime/ocr/" + artifact["filename"]
            ]
        if artifact["role"] == "vc-prerequisite":
            files[".runtime/prerequisites/" + artifact["filename"]] = (
                manager.directory / "artifacts" / artifact["filename"]
            ).read_bytes()
    files.update(generated_files())
    destination = Path(output).resolve() if output is not None else ROOT / "releases" / ARCHIVE_NAME
    pending = destination.with_suffix(".zip.part")
    destination.parent.mkdir(parents=True, exist_ok=True)
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    try:
        with zipfile.ZipFile(pending, "w", allowZip64=True) as archive:
            for name, data in sorted(files.items()):
                put(archive, name, data)
            for artifact in manager.manifest["artifacts"]:
                name = "analysis-assets/artifacts/" + artifact["filename"]
                path = manager.directory / "artifacts" / artifact["filename"]
                archive.write(
                    path, PREFIX + "/" + name, compress_type=zipfile.ZIP_STORED
                )
                hashes[name] = artifact["sha256"]
            put(
                archive,
                "INSTALL-SHA256SUMS.txt",
                "".join(
                    f"{digest}  {name}\n" for name, digest in sorted(hashes.items())
                ).encode(),
            )
        os.replace(pending, destination)
    finally:
        pending.unlink(missing_ok=True)
    checksum = sha256(destination)
    destination.with_suffix(".sha256.txt").write_text(
        checksum + "  " + destination.name + "\n", encoding="ascii"
    )
    return {
        "path": str(destination),
        "bytes": destination.stat().st_size,
        "sha256": checksum,
    }


def verify_installation(directory=ROOT):
    directory = Path(directory).resolve()
    manifest = directory / "INSTALL-SHA256SUMS.txt"
    if not manifest.is_file():
        raise ValueError("Run this check inside the extracted offline installation.")
    for line in manifest.read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        target = (directory / name).resolve()
        if (
            not target.is_relative_to(directory)
            or not target.is_file()
            or sha256(target) != digest
        ):
            raise ValueError(
                "The offline installation contains a missing or changed file: " + name
            )
    print(
        "Offline application, runtime, OCR, language and vision assets verified.",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", default=str(ROOT / ".local-model"))
    parser.add_argument("--verify-installation", action="store_true")
    parser.add_argument("--output", type=Path, help="Candidate ZIP path; does not publish")
    args = parser.parse_args()
    if args.verify_installation:
        verify_installation()
    else:
        print(json.dumps(build(args.cache, args.output), indent=2))


if __name__ == "__main__":
    main()
