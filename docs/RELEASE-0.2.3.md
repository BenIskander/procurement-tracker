# v0.2.3 installation and verification

This patch packages the CI/CD audit safeguards without changing procurement
calculations, document comparison, the plan-reading skill, model/runtime versions
or project format 2. The Windows venv test-server lock race was already fixed in
v0.2.2. This release includes its regression test and the subsequent shared
validation, artifact provenance, pre-push and publication checks.

## Downloads and installation

The [v0.2.3 release](https://github.com/BenIskander/procurement-tracker/releases/tag/v0.2.3)
provides the source application ZIP, complete Windows x64 offline analysis ZIP,
unchanged CPython 3.12 dependency wheel kit and `SHA256SUMS-0.2.3.txt`. Compare
each ZIP with `Get-FileHash -Algorithm SHA256` and the published manifest before
extracting. All application assets and notices are included locally. Historical
release ZIPs and hash manifests are preserved.

For an installation with Python, follow [Windows offline installation](WINDOWS-OFFLINE.md)
or the README. The source edition works before model installation. For a complete
offline installation, extract the full analysis ZIP to a short writable path and
open **Start Offline.cmd**. It verifies the distribution, uses embedded Python,
installs the included local model/OCR assets and starts the application. A
missing Microsoft C++ runtime can require administrator credentials for its
included signed offline installer. No account or subscription is required.
Very deep Windows extraction paths can exceed the host's path-length limit.

## Upgrade from v0.2.2

1. Export a project backup from v0.2.2, note the project data directory printed in
   its console and stop the old application with Ctrl+C.
2. Extract v0.2.3 into a separate folder. Keep the previous application and backup.
3. Start the new edition with the same project directory using
   `python app.py --data-dir "PATH"` for the source edition or `& '.\Start Offline.cmd' --data-dir "PATH"` in PowerShell for the complete offline edition. Replace `PATH` with the directory from step 1. Alternatively use the new application's confirmed
   backup restore control, which creates a separate project copy.
4. Inspect item notes, milestones, attachments, decisions and source citations
   before continuing project work. Only one server can own a data directory.

Original imports, PDFs and attachments remain embedded in each project file.
Model caches and browser view preferences are separate from project backups.
Keep the previous installer if you need to rebuild its model cache offline.

## Release verification contract

The source and complete offline candidates are checked against every current
packaged source byte. Validation rejects stale payloads, unexpected/duplicate
files and raw ZIP paths that Windows would normalize. The offline manifest also
covers every runtime, OCR, language and vision component, checked against pinned
upstream artifacts. The unchanged dependency kit retains its original SHA-256.

The full gate runs the existing Python unit/HTTP tests, JavaScript tests, three
browser workflows, legacy application/migration checks, local OCR, source
highlights and outbound-denied document processing. Each extracted candidate
starts its actual application and reopens original source files, Excel and PDF
exports. The complete offline edition uses its embedded interpreter and real
image-input model path. A fresh dependency installation and actual published
v0.2.2 project exercise both in-place upgrade and confirmed backup restore, with
complete persisted data equality and byte-for-byte source preservation.

An independent verifier checks the candidate packages and installation behavior.
See the [published results and checksum manifest](https://github.com/BenIskander/procurement-tracker/releases/tag/v0.2.3) and [release pull request](https://github.com/BenIskander/procurement-tracker/pull/4) for the tested changes.
Private evidence, temporary projects, model caches and raw logs stay outside the
published payloads. [Reproduction commands and release gates](../AGENTS.md)

Process-level privacy checks block Python nonlocal DNS/TCP/UDP/URL operations and
give native children a dead HTTP proxy. A successful run establishes that stated
boundary. Stronger native socket isolation requires the separate Windows
`--firewall` gate with an Administrator process; the release evidence must say
whether that boundary was actually tested. Model suggestions and procurement
timing remain separate from authorized product acceptance and order release.
