"""Run the same checks locally and in CI, retaining revision-bound release evidence."""
import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
RECEIPT = ROOT / ".verify" / "ci-validation.json"
LEGACY_ARCHIVES = (
    "procurement-tracker-0.1.0.zip",
    "procurement-tracker-0.2.0.zip",
    "procurement-tracker-win64-py312-wheels.zip",
)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(*args, root=ROOT):
    result = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return result.stdout.strip()


def source_files(root=ROOT):
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root, check=True, capture_output=True,
    )
    return sorted(set(p.decode("utf-8") for p in result.stdout.split(b"\0") if p))


def source_fingerprint(root=ROOT):
    hashed = hashlib.sha256()
    for name in source_files(root):
        path = root / name
        hashed.update(name.encode("utf-8") + b"\0")
        hashed.update(path.read_bytes() if path.is_file() else b"<deleted>")
        hashed.update(b"\0")
    return hashed.hexdigest()


def clean_tree(root=ROOT):
    return not git("status", "--porcelain", "--untracked-files=all", root=root)


def require_clean_source(root=ROOT):
    if not clean_tree(root):
        raise ValueError("Commit the completed changes before validating a push or publication.")


def run(name, command, root, env, checks):
    print(f"Checking {name}", flush=True)
    subprocess.run(command, cwd=root, env=env, check=True)
    checks.append({"name": name, "result": "passed"})


def check_dependencies(root=ROOT):
    for line in (root / "requirements.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        name, expected = line.split("==", 1)
        actual = importlib.metadata.version(name)
        if actual != expected:
            raise ValueError(f"{name} requires {expected}, found {actual}. Use the verified offline wheel kit.")
    from tracker import review
    if not review._ocr_paths()[0]:
        raise ValueError("Full validation requires local English OCR. Configure PROCUREMENT_TESSERACT and TESSDATA_PREFIX.")


def copy_snapshot(destination, files, root=ROOT):
    for name in files:
        source = root / name
        if source.is_file():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    manifest = {}
    for line in (root / "releases" / "SHA256SUMS.txt").read_text(encoding="ascii").splitlines():
        checksum, name = line.split("  ", 1)
        manifest[name] = checksum
    for name in LEGACY_ARCHIVES:
        source = root / "releases" / name
        if not source.is_file():
            raise ValueError(f"Missing releases/{name}. Fetch the pinned published fixtures described in AGENTS.md.")
        if digest(source) != manifest.get(name):
            raise ValueError(f"Released fixture hash differs for {name}.")
        target = destination / "releases" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def load_builder(name, root=ROOT):
    spec = importlib.util.spec_from_file_location(name, root / "tools" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def expected_payload(kind, root=ROOT):
    if kind == "offline":
        builder = load_builder("package_analysis", root)
        return builder.core_files() | builder.generated_files()
    builder = load_builder("package_releases", root)
    result = builder.inputs(2)
    result["VERSION"] = (root / "VERSION").read_text(encoding="utf-8").strip().encode() + b"\n"
    result["CHANGELOG.md"] = (root / "CHANGELOG.md").read_bytes()
    result["releases/SHA256SUMS.txt"] = (root / "releases/SHA256SUMS.txt").read_bytes()
    return result


def offline_payload_hashes(root=ROOT):
    """Derive the exact installed runtime payload from independently pinned inputs."""
    manifest = json.loads((root / "config/model-manifest.json").read_text(encoding="utf-8"))
    extras = manifest["offlineExtras"]
    python = next(a for a in extras if a["role"] == "python")
    cache = Path(os.environ.get("PROCUREMENT_RELEASE_CACHE", str(root / ".local-model")))
    archive_path = cache / "artifacts" / python["filename"]
    if not archive_path.is_file() or digest(archive_path) != python["sha256"]:
        raise ValueError("Offline candidate verification requires the pinned Python ZIP in PROCUREMENT_RELEASE_CACHE/artifacts.")
    result = {}
    with zipfile.ZipFile(archive_path) as archive:
        for name in archive.namelist():
            if not name.endswith("/"):
                with archive.open(name) as stream:
                    result[".runtime/python/" + name] = hashlib.file_digest(stream, "sha256").hexdigest()
    result[".runtime/python/python312._pth"] = hashlib.sha256(
        b"python312.zip\n.\nLib/site-packages\n..\\..\\\nimport site\n").hexdigest()
    wheel_files = {}
    load_builder("package_analysis", root)._install_wheels(wheel_files)
    result.update({name: hashlib.sha256(data).hexdigest() for name, data in wheel_files.items()})
    for part in extras:
        if part["role"] in ("ocr", "language-data"):
            result[".runtime/ocr/" + part["filename"]] = part["sha256"]
            result["analysis-assets/artifacts/" + part["filename"]] = part["sha256"]
        elif part["role"] == "vc-prerequisite":
            result[".runtime/prerequisites/" + part["filename"]] = part["sha256"]
    for part in manifest["artifacts"]:
        result["analysis-assets/artifacts/" + part["filename"]] = part["sha256"]
    return result


def inspect_artifact(path, root=ROOT):
    """Reject stale packages even if their ZIP hash was recorded by a previous run."""
    path = Path(path).resolve()
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    with zipfile.ZipFile(path) as archive:
        members = archive.infolist()
        for member in members:
            # Windows ZipInfo normalizes backslashes and truncates NULs in
            # filename. Validate the original central-directory name first.
            raw = member.orig_filename
            canonical = raw[:-1] if raw.endswith("/") else raw
            parsed = PurePosixPath(canonical)
            if (not canonical or raw != member.filename or "\0" in raw or "\\" in raw or ":" in raw
                    or parsed.is_absolute() or ".." in parsed.parts or parsed.as_posix() != canonical):
                raise ValueError("The candidate archive has an invalid root or member path.")
        names = [member.filename for member in members]
        if len(names) != len(set(names)):
            raise ValueError("The candidate contains duplicate ZIP members.")
        roots = {PurePosixPath(name).parts[0] for name in names}
        if len(roots) != 1:
            raise ValueError("The candidate archive has an invalid root or member path.")
        prefix = next(iter(roots)) + "/"
        if archive.read(prefix + "VERSION").decode("utf-8").strip() != version:
            raise ValueError("The candidate VERSION differs from the validated repository.")
        kind = "offline" if prefix + "INSTALL-SHA256SUMS.txt" in names else "source"
        payload = expected_payload(kind, root)
        regular_names = {name for name in names if not name.endswith("/")}
        if kind == "source" and regular_names != {prefix + name for name in payload}:
            raise ValueError("The source candidate contains unexpected or missing files.")
        for name, expected in payload.items():
            member = prefix + name
            if member not in names or archive.read(member) != expected:
                raise ValueError(f"The candidate contains stale or missing source: {name}")
        if archive.testzip():
            raise ValueError("The candidate ZIP failed its CRC check.")
        if kind == "offline":
            manifest_names = set()
            for line in archive.read(prefix + "INSTALL-SHA256SUMS.txt").decode("utf-8").splitlines():
                checksum, member = line.split("  ", 1)
                if member in manifest_names or len(checksum) != 64:
                    raise ValueError("The offline installation manifest has invalid or duplicate entries.")
                manifest_names.add(member)
                with archive.open(prefix + member) as stream:
                    actual = hashlib.file_digest(stream, "sha256").hexdigest()
                if actual != checksum:
                    raise ValueError(f"The offline installation hash differs for {member}.")
            if regular_names != {prefix + name for name in manifest_names} | {prefix + "INSTALL-SHA256SUMS.txt"}:
                raise ValueError("The offline candidate contains files outside its installation manifest.")
            known_assets = offline_payload_hashes(root)
            if manifest_names != payload.keys() | known_assets.keys():
                raise ValueError("The offline candidate contains unexpected or missing installation files.")
            for member, checksum in known_assets.items():
                with archive.open(prefix + member) as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
                        raise ValueError("A bundled runtime/analysis artifact differs from its pinned source: " + member)
        return kind, prefix


def validate_artifact(path, checks, env, root=ROOT):
    path = Path(path).resolve()
    kind, prefix = inspect_artifact(path, root)
    with tempfile.TemporaryDirectory(prefix="artifact-", dir=root / ".verify") as temporary:
        target = Path(temporary)
        with zipfile.ZipFile(path) as archive:
            archive.extractall(target)
        application = target / prefix.rstrip("/")
        interpreter = application / ".runtime" / "python" / "python.exe" if kind == "offline" else Path(sys.executable)
        if not interpreter.is_file():
            raise ValueError("The candidate is missing its required Python interpreter.")
        run("candidate installation and exports", [str(interpreter), "tools/ci_artifact_smoke.py", "--kind", kind],
            application, env, checks)
    return {"path": str(path), "name": path.name, "sha256": digest(path), "bytes": path.stat().st_size,
            "kind": kind, "sourceFingerprint": source_fingerprint(root)}


def validate(profile, artifacts, receipt=RECEIPT, upgrade_from=None):
    checks = []
    started = time.monotonic()
    before = source_fingerprint()
    revision = git("rev-parse", "HEAD")
    receipt = Path(receipt).resolve()
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.unlink(missing_ok=True)
    files = source_files()
    env = dict(os.environ, PYTHON=str(Path(sys.executable).resolve()), PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    node = shutil.which("node")
    if not node:
        raise ValueError("Node.js 24 is required for JavaScript and browser validation.")
    node_version = subprocess.check_output([node, "--version"], text=True).strip()
    if not node_version.startswith("v24."):
        raise ValueError("Use Node.js 24 for the shared local and hosted checks.")
    for name in files:
        if name.endswith(".py") and (ROOT / name).is_file():
            compile((ROOT / name).read_bytes(), name, "exec")
    checks.append({"name": "Python syntax", "result": "passed"})
    for name in files:
        if Path(name).suffix in (".js", ".mjs", ".cjs") and (ROOT / name).is_file():
            run("JavaScript syntax " + name, [node, "--check", name], ROOT, env, checks)
    run("excerpt proposals", [node, "--test", "tests/proposals.test.mjs"], ROOT, env, checks)
    if profile == "full":
        check_dependencies()
        playwright = env.get("PLAYWRIGHT_MODULE", "playwright")
        package = str(Path(playwright) / "package.json") if Path(playwright).is_absolute() else playwright + "/package.json"
        browser_version = subprocess.check_output(
            [node, "-e", "process.stdout.write(require(process.argv[1]).version)", package], cwd=ROOT, text=True).strip()
        if browser_version != "1.56.1":
            raise ValueError("Use Playwright 1.56.1 for the shared local and hosted browser checks.")
        run("installed dependency consistency", [sys.executable, "-m", "pip", "check"], ROOT, env, checks)
        with tempfile.TemporaryDirectory(prefix="ci-validation-", dir=ROOT / ".verify") as temporary:
            snapshot = Path(temporary)
            copy_snapshot(snapshot, files)
            test_env = dict(env, PROCUREMENT_ANALYSIS_CACHE=str(snapshot / ".analysis-cache"))
            steps = (
                ("unit and independent HTTP tests", [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "*test*.py", "-v"]),
                ("released application and migration checks", [sys.executable, "tests/independent_release.py"]),
                ("procurement browser workflow", [node, "tools/verify_ui.cjs"]),
                ("plan-reading browser workflow", [node, "tools/verify_plan_ui.cjs"]),
                ("outbound-denied processing", [sys.executable, "tools/verify_plan_privacy.py", "--output", str(snapshot / ".verify/privacy.json")]),
                ("v0.1.0 browser compatibility", [node, "tools/verify_tracking.cjs"]),
            )
            for name, command in steps:
                run(name, command, snapshot, test_env, checks)
    verified = [validate_artifact(path, checks, env) for path in artifacts]
    predecessor = None
    if upgrade_from:
        from verify_patch_upgrade import PREVIOUS_VERSION, PREVIOUS_SHA256, UPGRADE_CHECK
        if profile != "full" or digest(upgrade_from) != PREVIOUS_SHA256:
            raise ValueError("Upgrade evidence requires full validation and the pinned published predecessor.")
        by_kind = {artifact["kind"]: artifact["path"] for artifact in verified}
        if not {"source", "offline"}.issubset(by_kind):
            raise ValueError("Upgrade validation requires both source and full offline artifacts.")
        run(UPGRADE_CHECK, [sys.executable, "tools/verify_patch_upgrade.py", "--previous", str(Path(upgrade_from).resolve()),
            "--source", by_kind["source"], "--offline", by_kind["offline"], "--output", str(receipt.parent / "upgrade.json")], ROOT, env, checks)
        predecessor = {"version": PREVIOUS_VERSION, "sha256": PREVIOUS_SHA256}
    if source_fingerprint() != before:
        raise ValueError("Repository files changed during validation. Rerun against the completed changes.")
    result = {"schema": 1, "profile": profile, "revision": revision, "tree": git("rev-parse", "HEAD^{tree}"),
              "sourceFingerprint": before, "checkedAt": datetime.now(timezone.utc).isoformat(),
              "python": sys.version, "interpreter": str(Path(sys.executable).resolve()), "checks": checks,
              "node": node_version, "playwrightModule": env.get("PLAYWRIGHT_MODULE", "playwright"),
              "playwrightVersion": browser_version if profile == "full" else None,
              "artifacts": verified, "upgradeFrom": predecessor, "seconds": round(time.monotonic() - started, 3)}
    if profile == "full" and clean_tree():
        pending = receipt.with_suffix(".tmp")
        pending.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        os.replace(pending, receipt)
        print("Full validation passed and wrote " + str(receipt), flush=True)
    else:
        print("Validation passed. A publication receipt requires full validation of a clean committed tree.", flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("quick", "full"), default="full")
    parser.add_argument("--artifact", action="append", default=[], help="Validate a newly built candidate, including source identity and real installed behavior")
    parser.add_argument("--receipt", default=str(RECEIPT))
    parser.add_argument("--upgrade-from", type=Path, help="Run persisted-data and backup upgrade checks from the actual pinned previous stable release")
    parser.add_argument("--ensure", action="store_true", help="Require clean committed source; reuse only its matching successful full receipt")
    args = parser.parse_args()
    try:
        if args.ensure:
            require_clean_source()
            if args.profile != "full":
                raise ValueError("A push requires full validation.")
            if Path(args.receipt).is_file() and not args.artifact and not args.upgrade_from:
                from ci_release import verify_receipt
                try:
                    data = json.loads(Path(args.receipt).read_text(encoding="utf-8"))
                    verify_receipt(data, git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}"), source_fingerprint())
                    if data.get("python") != sys.version or data.get("interpreter") != str(Path(sys.executable).resolve()):
                        raise ValueError("The validation interpreter changed.")
                except (ValueError, KeyError):
                    pass
                else:
                    print("Full validation already passed for this exact clean committed revision.")
                    return
        validate(args.profile, args.artifact, args.receipt, args.upgrade_from)
        if args.ensure and not Path(args.receipt).is_file():
            raise ValueError("The push has no clean committed full validation receipt.")
    except (ValueError, OSError, subprocess.CalledProcessError, importlib.metadata.PackageNotFoundError) as exc:
        parser.exit(1, f"Validation failed: {exc}\n")


if __name__ == "__main__":
    main()
