# CI/CD audit

The complete logs for [checks #2](https://github.com/BenIskander/procurement-tracker/actions/runs/50241621224)
and [checks #3](https://github.com/BenIskander/procurement-tracker/actions/runs/50241655939)
were retrieved and inspected. Both ran commit `8c09f36736d226075c687e0612dbb300025c6531`
on `feat/construction-workspace`. Private local copies remain under ignored
`.verify/ci-audit/raw`.

## Cause and existing correction

Dependency verification and installation succeeded. Both runs failed in the
unit/HTTP test step during temporary project cleanup, with `PermissionError:
[WinError 32]` deleting `.writer.lock`. Run #2 had one teardown error and run #3
had six. The application assertions did not establish the failure.

The historical tests force-terminated a Windows venv `python.exe` redirector and
waited for that launcher. This did not guarantee that its native interpreter had
finished shutdown and released the project lock. Independent reproduction with
the historical app produced the same immediate WinError 32. The observations
establish a process lifetime/file-release race, rather than proving a persistent
orphan process.

Current main already contains the functional correction: test servers exit on
stdin EOF through `tools/test_server.py`, allowing the application to close its
project lease, while hosted tests use setup-python's native interpreter.
Independent verification exercised the current wrapper eight times in a
Windows venv, four with the historical application and four with current source.
All exited successfully and allowed immediate lock removal without retries.
The audit adds a permanent three-launch venv regression test for this contract.

## Prevention

- One full validator now supplies local, pre-push and hosted checks, including
  every existing unit, independent HTTP, release migration, browser, citation and
  outbound-denied processing workflow. No test is disabled to obtain a pass.
- Validation uses a private source snapshot. Screenshot-generating browser tests
  cannot silently change committed documentation during the push gate.
- Repository-local pre-push validation requires clean committed source. A full
  receipt records exact revision, source content, test interpreter and checks.
  Quick or stale evidence cannot authorize publication.
- Candidate ZIPs must contain the tested source and no extra or duplicate files.
  Extracted application behavior, original import bytes, Excel/PDF exports and
  source pages are reopened. Full offline candidates verify pinned runtime/model
  inputs and exercise installed image-input inference locally.
- Publication requires clean matching local/remote main, exact-SHA successful
  hosted checks and tested candidate hashes. Dry run is the default. Existing
  release tags and assets are preserved.
- Official checkout/setup actions use reviewed immutable Node 24 action commits.
  The old Node 20 deprecation annotations were maintenance warnings, not the
  cause of the historical lock failures.

The reproducible commands, hook installation and additional model/firewall
release checks are in [AGENTS.md](../AGENTS.md). Raw logs and local validation
receipts are intentionally excluded from public artifacts.

## Published artifact inspection

Independent inspection matched both published v0.2.2 ZIP sizes and SHA-256 values
to GitHub release metadata and reopened both ZIPs successfully. The complete
offline installation manifest verified its application, Python, OCR and
language/vision assets. Its embedded interpreter reported Python 3.12.10.
Both extracted editions preserved original spreadsheet bytes, exported the
eight-item register as a nine-row workbook, generated readable meeting/review
PDFs and rendered the cited specification page with matching image pixels.

A deeply nested verification destination exceeded the Windows 260-character
path limit. Extraction succeeded from a shorter ignored directory. Keep full
offline installations in a short path; support for deeply nested paths is not
established by this audit.

The installed full offline image-input and HTTP privacy workflow completed in
33.272 seconds. Native text recovered 24 of 27 manually registered requirements;
local OCR recovered all 27 with no incorrect findings and 27 valid citations.
The actual Qwen vision path recovered the fictional 208 V image control in
7.943 seconds, with roughly 3.04 GB peak runtime memory. Source highlights,
checked comparisons and generated PDFs passed. All four Python DNS/TCP/UDP/URL
negative controls were blocked and no unexpected Python nonlocal operation was
observed. Native children used the harness's dead HTTP proxy. This run did not
enable Windows firewall rules and does not establish arbitrary native socket
isolation.
