# Procurement Tracker development and release checks

Keep this repository separate from Plan Review and other applications. Preserve
procurement calculations, review evidence, project formats and public history.
Use fictional projects only. Keep project data, logs, model caches, extracted
installations and validation receipts in ignored directories.

## Required environment

- Windows x64, native CPython 3.12 and Node.js 24. Set `PYTHON` to the actual
  interpreter executable when a WindowsApps shim or venv redirector is on PATH.
- Install the exact `requirements.txt` versions from the hash-locked published
  `procurement-tracker-win64-py312-wheels.zip`. Run `pip check` afterward. Its
  SHA-256 and the two legacy source ZIP hashes are in `releases/SHA256SUMS.txt`.
- Place the original `procurement-tracker-0.1.0.zip`,
  `procurement-tracker-0.2.0.zip` and wheel kit in ignored `releases/`. Download
  them from their existing v0.1.0/v0.2.0 GitHub releases. Never rebuild or replace
  these historical test fixtures. The validator verifies all three hashes.
- Install Playwright **1.56.1** and its Chromium browser in an external or ignored
  tools directory. Set `PLAYWRIGHT_MODULE` to its `node_modules/playwright` path.
- Set `PROCUREMENT_TESSERACT` and `TESSDATA_PREFIX` to the verified local English
  OCR binary/data described in `config/model-manifest.json`. Full checks require
  OCR rather than accepting a skipped scanned-sheet test.

The hosted workflow installs these inputs using pinned hashes. Downloads are
installation activity. Fictional document processing remains local.

## Before committing and pushing

1. Read the existing branch, status, remotes and open pull requests. Use a focused
   branch and preserve unrelated work. Review the complete staged diff.
2. During implementation, run `& $env:PYTHON tools/ci_validate.py --profile quick`
   for syntax and excerpt tests, and the relevant focused tests. Quick checks
   never authorize a push or release.
3. Run `& $env:PYTHON tools/ci_validate.py --profile full`. This runs every Python
   unit/HTTP test, legacy installation/migration checks, all three browser
   workflows, source highlight checks and the Python outbound-denied processing
   workflow. Tests run in an ignored source snapshot so generated screenshots do
   not silently change the reviewed working tree. Inspect errors and fix causes.
4. Commit the completed changes. Run the full command on the clean committed
   revision. A successful run writes ignored `.verify/ci-validation.json`, tied
   to HEAD, its tree, exact source content, interpreter and executed checks.
5. Install repository-local hooks using `git config --local core.hooksPath
   .githooks`. The pre-push hook runs full validation with `--ensure`: it rejects
   uncommitted changes and only reuses a matching full receipt. Do not bypass it
   with `--no-verify` or an empty hooks path.
6. Push normally and inspect the actual GitHub Actions result. Open a pull
   request for review. Do not describe pending, skipped or failed checks as
   passing. Preserve failed historical runs as diagnostic evidence.

## Building and publishing releases

Building candidates is separate from publishing. Never overwrite historical
published source ZIPs or their manifests. Use private candidate output paths:

```powershell
& $env:PYTHON tools/package_releases.py --output .verify/candidates
& $env:PYTHON tools/package_analysis.py --cache .local-model --output .verify/candidates/procurement-tracker-local-analysis-win64.zip
```

After merging, use clean `main`, a new `VERSION` and reviewed release notes.
Run full validation with both application ZIPs and the actual pinned previous
stable source archive. Reuse the unchanged wheel kit byte for byte. For v0.2.3:

```powershell
& $env:PYTHON tools/ci_validate.py --profile full --artifact .verify/release-v0.2.3/procurement-tracker-0.2.3.zip --artifact .verify/release-v0.2.3/procurement-tracker-local-analysis-win64.zip --upgrade-from releases/procurement-tracker-0.2.2.zip
& $env:PYTHON tools/ci_release.py --asset .verify/release-v0.2.3/procurement-tracker-0.2.3.zip --asset .verify/release-v0.2.3/procurement-tracker-local-analysis-win64.zip --asset .verify/release-v0.2.3/procurement-tracker-win64-py312-wheels.zip --checksums .verify/release-v0.2.3/SHA256SUMS-0.2.3.txt --guest-evidence PATH-TO-INDEPENDENT-GUEST-ACCEPTANCE.json --gh PATH-TO-GH
```

The first command reopens the real extracted application, Excel and PDF exports
and source citation. It compares every packaged source entry to the tested
repository and rejects extra/duplicate files. Full offline candidates additionally
verify the exact pinned runtime, OCR and language/vision components, install with
their embedded interpreter and run actual image-input inference and report
generation under the existing outbound-denial harness. Set
`PROCUREMENT_RELEASE_CACHE` when the build cache is outside `.local-model`.
The upgrade check installs the immutable wheel kit into a fresh venv, creates a
fictional project with the actual published v0.2.2 application and opens its
unchanged persisted data with both new editions. It also checks confirmed backup
restore, original files, notes, attachments, milestones, reviewer decisions,
citations and independently reopened Excel/PDF exports. The full receipt records
the verified predecessor hash and successful upgrade check.

The release command defaults to a dry run. Add `--publish --notes-file FILE` only
after reviewing its exact commit, successful hosted workflow and assets. The
gate requires the exact clean local/remote main SHA, a matching full receipt,
tested artifact hashes and successful latest applicable hosted checks. It refuses
existing tags/releases. Use this wrapper for publication, rather than direct
`gh release create`, uploads, tag pushes or API calls that bypass its checks.
The stable release accepts exactly three ZIPs: installed/tested source and full
offline applications, and the immutable pinned dependency kit. `--checksums`
must name the versioned SHA-256 manifest covering exactly those assets. The kit's
outer pin, internal wheel hashes and requirement lock are verified. Duplicate
asset basenames, extra/missing checksum entries and missing upgrade evidence
block publication. Never pass the wheel kit as an executable `--artifact`.
Stable publication also requires independent, hashed fresh Windows 11 guest
evidence for source/full installation, actual v0.2.2 upgrade, reports/citations,
preserved model/prior files and preboot network isolation with native negative
controls and successful loopback inference. `tools/ci_guest.py` defines the
required outcomes and case/configuration evidence schema. Evidence binds both
current application ZIP hashes, version, source fingerprint and a committed tree
identical to the publication tree. A merge commit with unchanged source is
permitted. Failed, missing, stale or changed guest evidence blocks publication;
acceptance files remain ignored and are not uploaded as application assets.

For model/runtime/OCR changes, also run the complete manually referenced model
benchmark and Windows `--firewall` privacy gate from `docs/LOCAL-MODEL.md`.
Inspect source highlights visually and independently reopen exported Excel/PDF
reports. The routine CI denial harness does not claim native firewall coverage.
Record actual results and limits in the release notes. Authorized reviewer
acceptance of products remains separate from automated findings and procurement
release decisions.
