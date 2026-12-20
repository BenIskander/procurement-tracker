"""Check tested release candidates and exact-revision hosted CI before publication.

Default operation is a dry run. Publication requires --publish and never replaces
an existing release, asset or tag.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from ci_validate import ROOT, RECEIPT, clean_tree, digest, git, inspect_artifact, source_fingerprint

REPOSITORY = "BenIskander/procurement-tracker"
REQUIRED_CHECKS = {
    "Python syntax", "excerpt proposals", "unit and independent HTTP tests",
    "released application and migration checks", "procurement browser workflow",
    "plan-reading browser workflow", "outbound-denied processing", "v0.1.0 browser compatibility",
}


def verify_receipt(data, revision, tree, fingerprint):
    if not isinstance(data, dict) or data.get("schema") != 1 or data.get("profile") != "full":
        raise ValueError("Publication requires a successful full validation receipt.")
    if (data.get("revision"), data.get("tree"), data.get("sourceFingerprint")) != (revision, tree, fingerprint):
        raise ValueError("Validation is stale. Run full validation against this clean committed revision.")
    checks = data.get("checks", [])
    if not isinstance(checks, list) or any(not isinstance(c, dict) for c in checks):
        raise ValueError("The receipt has invalid check evidence.")
    if not REQUIRED_CHECKS.issubset({c.get("name") for c in checks}) or any(c.get("result") != "passed" for c in checks):
        raise ValueError("The receipt is missing successful applicable tests.")


def verify_runs(runs, revision):
    matching = [r for r in runs if r.get("headSha") == revision and r.get("event") in ("push", "pull_request", "workflow_dispatch")]
    if not matching:
        raise ValueError("No hosted Procurement Tracker checks run exists for this exact commit.")
    latest = max(matching, key=lambda r: r["databaseId"])
    if latest.get("status") != "completed" or latest.get("conclusion") != "success":
        raise ValueError("The latest applicable hosted workflow has not passed: " + latest.get("url", "unknown run"))
    return latest


def verify_assets(paths, data, root=ROOT):
    records = {record["sha256"]: record for record in data.get("artifacts", [])}
    if not paths:
        raise ValueError("Specify at least one tested candidate with --asset.")
    checked = []
    for raw in paths:
        path = Path(raw).resolve()
        if not path.is_file() or path.suffix.lower() != ".zip":
            raise ValueError("Release assets must be candidate ZIPs validated with --artifact.")
        checksum = digest(path)
        record = records.get(checksum)
        if not record or record.get("sourceFingerprint") != data["sourceFingerprint"] or record.get("bytes") != path.stat().st_size:
            raise ValueError("Candidate has not passed installed-artifact validation: " + path.name)
        kind, _ = inspect_artifact(path, root)
        if record.get("kind") != kind:
            raise ValueError("Candidate type differs from its validation receipt.")
        checked.append({"path": str(path), "sha256": checksum, "kind": kind})
    return checked


def gh_json(executable, *args):
    result = subprocess.run([executable, *args], cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8")
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--asset", action="append", required=True)
    parser.add_argument("--receipt", type=Path, default=RECEIPT)
    parser.add_argument("--tag")
    parser.add_argument("--title")
    parser.add_argument("--notes-file", type=Path)
    parser.add_argument("--gh", default=os.environ.get("GH") or shutil.which("gh"))
    args = parser.parse_args()
    try:
        if not args.gh:
            raise ValueError("Set GH or use --gh with the authenticated GitHub CLI executable.")
        if not clean_tree() or git("branch", "--show-current") != "main":
            raise ValueError("Publish from a clean main branch after merging the verified pull request.")
        revision, tree, fingerprint = git("rev-parse", "HEAD"), git("rev-parse", "HEAD^{tree}"), source_fingerprint()
        data = json.loads(args.receipt.read_text(encoding="utf-8"))
        verify_receipt(data, revision, tree, fingerprint)
        assets = verify_assets(args.asset, data, ROOT)
        version = (ROOT / "VERSION").read_text().strip()
        tag = args.tag or "v" + version
        if tag != "v" + version:
            raise ValueError("The release tag must match the candidate VERSION.")
        runs = gh_json(args.gh, "run", "list", "--repo", REPOSITORY, "--workflow", "checks.yml", "--commit", revision,
                       "--limit", "100", "--json", "databaseId,headSha,status,conclusion,event,url")
        hosted = verify_runs(runs, revision)
        main = gh_json(args.gh, "api", f"repos/{REPOSITORY}/git/ref/heads/main")
        if main["object"]["sha"] != revision:
            raise ValueError("Remote main differs from the tested local revision. Fetch and reconcile before release.")
        releases = gh_json(args.gh, "release", "list", "--repo", REPOSITORY, "--limit", "1000", "--json", "tagName")
        if any(release["tagName"] == tag for release in releases):
            raise ValueError("This release already exists. Use a new version and preserve published artifacts.")
        tags = gh_json(args.gh, "api", f"repos/{REPOSITORY}/git/matching-refs/tags/{tag}")
        if any(entry["ref"] == "refs/tags/" + tag for entry in tags):
            raise ValueError("This tag already exists. Use a new version and preserve repository history.")
        result = {"mode": "publish" if args.publish else "dry run", "revision": revision,
                  "tag": tag, "hostedChecks": hosted["url"], "assets": assets}
        print(json.dumps(result, indent=2), flush=True)
        if args.publish:
            if not args.notes_file or not args.notes_file.is_file():
                raise ValueError("Publication requires the reviewed release notes via --notes-file.")
            if not clean_tree() or git("rev-parse", "HEAD") != revision or source_fingerprint() != fingerprint:
                raise ValueError("Source changed while preparing publication. Validate the completed revision again.")
            if any(digest(asset["path"]) != asset["sha256"] for asset in assets):
                raise ValueError("A candidate changed while preparing publication. Validate it again.")
            command = [args.gh, "release", "create", tag, *[a["path"] for a in assets], "--repo", REPOSITORY,
                       "--target", revision, "--title", args.title or "Procurement Tracker " + version,
                       "--notes-file", str(args.notes_file.resolve())]
            subprocess.run(command, cwd=ROOT, check=True)
    except (ValueError, OSError, KeyError, json.JSONDecodeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Release gate failed: {exc}\n")


if __name__ == "__main__":
    main()
