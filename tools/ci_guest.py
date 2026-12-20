"""Validate independent, source-bound clean Windows 11 release evidence."""
from datetime import datetime
import json
from pathlib import Path, PurePosixPath
import re
from xml.etree import ElementTree

from ci_validate import ROOT, digest, git, source_fingerprint
from verify_patch_upgrade import PREVIOUS_SHA256, PREVIOUS_OFFLINE_SHA256

REQUIRED = {
    "clean-source": ("freshGuest", "sourceDependenciesInstalled", "actualLauncherUsed", "appVersionCorrect", "xlsxReopened", "pdfReportsReopened"),
    "clean-full-offline": ("freshGuest", "packageInstallVerified", "nativeRuntimeUsed", "actualLauncherUsed", "appVersionCorrect", "loopbackReady", "modelReady", "visionControlRecovered"),
    "upgrade-v0.2.2": ("actualPreviousRelease", "previousDigestVerified", "currentVersionCorrect", "inPlaceProjectEqual", "backupRestorePreserved", "sourceBytesPreserved", "notesPreserved", "reviewerDecisionsPreserved"),
    "project-and-reports": ("sourceBytesPreserved", "notesPreserved", "reviewerDecisionsPreserved", "xlsxReopened", "meetingPdfReopened", "reviewPdfReopened", "citationsVerified"),
    "model-and-prior-files-preserved": ("previousModelVerified", "currentModelVerified", "modelHashesPreserved", "modelMtimePreserved", "previousPackagePreserved"),
    "localhost-and-no-document-egress": ("networkDisabledBeforeBoot", "zeroNonlocalAddresses", "nodeNonlocalBlocked", "nativeNonlocalBlocked", "loopbackModelPassed", "documentProcessingPassed", "reportGenerationPassed"),
}


def timestamp(value):
    if not isinstance(value, str):
        raise ValueError("Guest evidence must record dated, timezone-aware results.")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Guest evidence timestamps require a timezone.")
    return parsed


def verify_guest_evidence(path, assets, root=ROOT):
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.get("schema") != 1 or data.get("application") != "BenIskander/procurement-tracker":
        raise ValueError("Use the Procurement Tracker independent guest evidence format.")
    if data.get("reviewer") != "independent-verifier" or data.get("version") != (root / "VERSION").read_text().strip():
        raise ValueError("Independent guest review must cover the current version.")
    if data.get("sourceFingerprint") != source_fingerprint(root):
        raise ValueError("Guest evidence covers different source bytes.")
    commit = data.get("sourceCommit", "")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Guest evidence must record the final tested source commit.")
    if git("rev-parse", commit + "^{tree}", root=root) != git("rev-parse", "HEAD^{tree}", root=root):
        raise ValueError("Guest evidence source commit differs from the current committed tree.")
    reviewed = timestamp(data.get("reviewedAt"))
    expected = {Path(asset["path"]).name: (asset["sha256"], Path(asset["path"]).stat().st_size)
                for asset in assets if asset["kind"] in ("source", "offline")}
    kinds = {Path(asset["path"]).name: asset["kind"] for asset in assets if asset["kind"] in ("source", "offline")}
    records = data.get("artifacts", [])
    if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
        raise ValueError("Guest artifact records are invalid.")
    observed = {record.get("name"): (record.get("sha256"), record.get("bytes")) for record in records}
    if len(expected) != 2 or len(records) != 2 or observed != expected:
        raise ValueError("Guest evidence must cover the exact current source and full offline ZIPs.")
    files = data.get("files", [])
    if not isinstance(files, list) or not files:
        raise ValueError("Guest evidence requires hashed case and sandbox configuration files.")
    checked = {}
    aliases = set()
    configs = {}
    for record in files:
        if not isinstance(record, dict):
            raise ValueError("Guest evidence file records are invalid.")
        name = record.get("path", "")
        if not isinstance(name, str) or not name or any(char in name for char in ("\\", ":", "\0")):
            raise ValueError("Guest evidence has an unsafe file path.")
        parsed = PurePosixPath(name)
        target = (path.parent / name).resolve()
        if parsed.is_absolute() or ".." in parsed.parts or parsed.as_posix() != name or not target.is_relative_to(path.parent):
            raise ValueError("Guest evidence file paths must stay within their evidence directory.")
        if name.casefold() in aliases or not target.is_file() or digest(target) != record.get("sha256"):
            raise ValueError("A guest evidence file is duplicated, missing or changed.")
        aliases.add(name.casefold())
        checked[name] = target
        if target.suffix.lower() == ".wsb":
            config = ElementTree.fromstring(target.read_bytes())
            if config.findtext("Networking", "").strip().lower() != "disable":
                raise ValueError("Guest networking must be disabled in the hashed preboot sandbox configuration.")
            configs[record["sha256"]] = target
    checks = data.get("checks", {})
    if not isinstance(checks, dict) or not REQUIRED.keys() <= checks.keys():
        raise ValueError("Independent guest evidence is missing required release scenarios.")
    for check in checks.values():
        if not isinstance(check, dict) or check.get("status") != "passed":
            raise ValueError("All recorded guest scenarios must pass.")
    for identifier, required in REQUIRED.items():
        references = checks[identifier].get("evidence", [])
        if not isinstance(references, list) or not references or any(not isinstance(name, str) for name in references):
            raise ValueError("Each guest scenario requires substantive hashed case evidence.")
        if len(references) != len(set(references)):
            raise ValueError("Guest case references must be unique.")
        found = set()
        predecessor_found = False
        for name in references:
            if name not in checked or checked[name].suffix.lower() != ".json":
                raise ValueError("A guest case is absent from the verified evidence manifest.")
            case = json.loads(checked[name].read_text(encoding="utf-8-sig"))
            if not isinstance(case, dict) or not isinstance(case.get("guest"), dict) or not isinstance(case.get("outcomes"), dict):
                raise ValueError("Guest cases require boot metadata and substantive outcomes.")
            if (case.get("schema") != 1 or case.get("application") != data["application"]
                    or case.get("version") != data["version"] or case.get("result") != "passed"):
                raise ValueError("Raw guest evidence contradicts the current application, version or result.")
            raw_assets = case.get("artifacts")
            if (not isinstance(raw_assets, list) or not raw_assets
                    or any(not isinstance(entry, dict) for entry in raw_assets)):
                raise ValueError("Raw guest evidence must identify its exercised application ZIPs.")
            raw_names = [entry.get("name") for entry in raw_assets]
            if (any(not isinstance(value, str) for value in raw_names)
                    or len(set(raw_names)) != len(raw_names)
                    or any(expected.get(entry["name"]) != (entry.get("sha256"), entry.get("bytes")) for entry in raw_assets)):
                raise ValueError("Raw guest evidence belongs to different application ZIPs.")
            required_kind = {"clean-source": "source", "clean-full-offline": "offline"}.get(identifier)
            if required_kind and not any(kinds[value] == required_kind for value in raw_names):
                raise ValueError("Raw guest evidence did not exercise the required installation edition.")
            guest = case["guest"]
            if any(not isinstance(guest.get(field), str) or not guest[field].strip()
                   for field in ("sandboxVersion", "instanceId", "configSHA256")):
                raise ValueError("Guest boot identity is incomplete.")
            if not any(22000 <= int(number) < 100000 for number in re.findall(r"\d+", str(guest.get("osBuild", "")))):
                raise ValueError("Clean installation evidence must identify a Windows 11 guest build.")
            if guest.get("networkEnabledAtBoot") is not False or guest["configSHA256"] not in configs:
                raise ValueError("Guest evidence must prove networking disabled before boot.")
            started, finished = timestamp(guest.get("startedAt")), timestamp(guest.get("finishedAt"))
            if finished < started or reviewed < finished:
                raise ValueError("Guest review timestamps are inconsistent.")
            for outcome in required:
                if outcome in case["outcomes"]:
                    if case["outcomes"][outcome] is not True:
                        raise ValueError("A required guest outcome did not pass: " + outcome)
                    found.add(outcome)
            if identifier == "upgrade-v0.2.2" and "previousArchives" in case:
                previous = case["previousArchives"]
                if previous != {"source": {"sha256": PREVIOUS_SHA256}, "offline": {"sha256": PREVIOUS_OFFLINE_SHA256}}:
                    raise ValueError("Guest upgrade evidence must identify both actual published v0.2.2 archives.")
                predecessor_found = True
        if found != set(required) or (identifier == "upgrade-v0.2.2" and not predecessor_found):
            raise ValueError("Guest evidence lacks substantive outcomes for " + identifier)
    return {"path": str(path), "sha256": digest(path), "sourceCommit": commit,
            "sourceFingerprint": data["sourceFingerprint"], "reviewedAt": data["reviewedAt"], "checks": sorted(REQUIRED)}
