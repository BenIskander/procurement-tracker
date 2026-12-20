# Procurement Tracker

[![Release v0.2.3](docs/version.svg)](https://github.com/BenIskander/procurement-tracker/releases/tag/v0.2.3)

A local construction procurement register and submittal review desk for superintendents, project managers and procurement coordinators. Work from the register to follow up with suppliers, then open a finding to read its requirement, product evidence and reviewer decision alongside the source page.

**Current release v0.2.3** · Maintained by Ben Iskander · MIT license · [Release notes](https://github.com/BenIskander/procurement-tracker/releases/tag/v0.2.3)

[Source application ZIP](https://github.com/BenIskander/procurement-tracker/releases/download/v0.2.3/procurement-tracker-0.2.3.zip) · [Complete Windows x64 offline analysis ZIP](https://github.com/BenIskander/procurement-tracker/releases/download/v0.2.3/procurement-tracker-local-analysis-win64.zip) · [Windows CPython 3.12 offline dependencies](https://github.com/BenIskander/procurement-tracker/releases/download/v0.2.3/procurement-tracker-win64-py312-wheels.zip) · [SHA-256 checksums](https://github.com/BenIskander/procurement-tracker/releases/download/v0.2.3/SHA256SUMS-0.2.3.txt)

![The Alder Creek procurement register with filters, column controls and written timing statuses](docs/screenshots/workspace/register.png)

## Run the application

For the **complete Windows x64 offline package**, extract the ZIP to a short writable path and run **Start Offline.cmd**. Python, English OCR and the optional vision model are included. See the [offline guide](docs/WINDOWS-OFFLINE.md) for checksums and prerequisites.

For the **source ZIP**, extract it into its own folder. Windows users with a prepared Python environment can double-click **Start.cmd**. It detects a project virtual environment, a compatible installed Python, or the locally installed Codex Python runtime. The launcher opens the register in your browser. The terminal stays open while you work.

For a fresh Windows installation, install Python 3.11 or later, open PowerShell in the extracted folder and run:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\Start.cmd
```

On macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Dependency installation requires a package index or a local wheelhouse. After installation the application runs offline without an account. Open [the local dashboard](http://127.0.0.1:8765) if the browser does not open automatically. Press Ctrl+C in the terminal to close the server. Use `python app.py --port 8766 --data-dir ./my-projects --no-browser` to choose a different port and data folder.

For a source installation without internet, pair the source ZIP with the [Windows x64 CPython 3.12 wheel kit](docs/WINDOWS-OFFLINE.md#source-zip-and-wheel-kit).

## Field workflow

1. The fictional **Alder Creek Fieldhouse** opens immediately. The sample report date is June 1, 2026. Use the project selector to create a project for live work. A blank fixed report date in Settings uses the computer's local date.
2. Choose **Import log** and select an XLSX or CSV. Choose the sheet and header row, inspect the raw cells and map each source column. The sample workbook has its headers on **row 2** of **Procurement log**. Apply the proposed changes after reviewing rejected rows and correction messages.
3. Use **Procurement** to search, filter, choose columns and save a view for the project in this browser. Select an item to see its milestones, owner, next action, documents, findings and notes in the side panel. Close the panel to return to the same register position. **Overview** shows the action queue and explains timing flags.
4. In **Submittal Review**, select a finding on the left, inspect its source in the center and read the comparison and decisions on the right. Adjust the pane widths for the drawing or excerpt you are reading. Use **Documents** to add revisions. Evidence entry records the exact page, excerpt, characteristic, model and selected options. A reviewer can record a dated decision with supporting evidence.
5. Use **Export** in the register or open **Reports** for the updated Excel log, CSV, meeting PDF and item-specific review PDF. Register exports use the active project and filters. An unfiltered meeting report includes all project items. Excel includes a report context sheet and CSV includes context columns. Formula-like CSV prefixes receive an apostrophe. XLSX stores imported text as literal strings.
6. Download a **project backup** after a meeting. Restore previews the project and requests confirmation, then creates a separate local copy with its complete source files and decision history.

## Planning conventions

Submission precedes review and resubmission, then purchase order/release, manufacturing, shipping and arrival. Approval and release share one latest planning date. All dates are civil dates. Positive whole-day durations exclude the start date. A zero-day stage consumes no time. For working days, define the eligible weekdays and holidays in project settings. A backward plan first rolls a closed onsite date back to the previous working day. The original required date stays visible.

The latest shipment is the planning onsite date less shipping. The latest release is shipment less manufacturing. The latest submission is release less review and resubmission. Record a zero explicitly when an allowance is known to be zero. A missing duration leaves dependent results blank. The due-soon window counts calendar days.

The forecast starts with the latest completed stage. Before release, an outstanding release is forecast no earlier than the reporting date. After release, the forecast starts on the actual release date. A recorded delivery closes the arrival forecast. Inconsistent actual dates get a sequence flag. A supplier promise and a calculated forecast can differ. Assess critical-path impact separately using the project schedule.

## Product comparison

Requirements and product observations retain the original excerpt, document revision, page, extraction method, value and unit. The reviewer defines what to check. Supported comparisons include exact text, equality, minimum and maximum measurements, compatible unit conversion and documented tolerances. Mark checks that need testing, calculation or professional judgment for technical review. Performance data needs matching documented operating conditions.

Catalog options need evidence of selection. Manufacturer statements remain attributed. Conflicting applicable requirements generate clarification questions. Accepted deviations remain attached as reviewer decisions alongside the original finding. A changed configuration or applicable revision marks prior checks for recheck. Only a user-entered procurement milestone records an approval, release or delivery.

Text PDFs index locally. The optional **Suggest fields from excerpt** action parses a single explicit characteristic/value line into editable fields. **Documents → Read requirements** adds a plan-reading register of explicit requirements, page identities, notes and unresolved references. Confirm ambiguous sheet identity, inspect the highlighted context crop and select an item before using a proposal as review evidence.

Opening a citation shows its excerpt and a locally rendered image of the source page. The original PDF opens at that page from the viewer.

Local OCR is available through the optional analysis setup, or through an existing Tesseract installation with English data. Put `tesseract` on PATH, or set `PROCUREMENT_TESSERACT` and `TESSDATA_PREFIX`. In Plan reading, select OCR to inspect scanned sheets and uncovered raster text on mixed pages. OCR proposals retain their method and uncertainty. Native text remains the preferred evidence for overlapping regions.

## Plan reading and private local analysis

The versioned [plan-reading skill](skills/plan-reading/SKILL.md) documents the workflow and evidence contract. It preserves printed sheet identifiers separately from PDF pages, original values, operating conditions, source regions and reviewer corrections. Submission requirements retain their bid-time, construction or closeout phase. Source or extraction-basis changes trigger recheck.

Use **Settings → Set up private local analysis** for a one-time download of Qwen3-VL-2B-Instruct, its vision projector, the pinned local runtime and English OCR. You can also select an existing verified artifact directory. The source application works with native text and supported comparisons before model setup. After installation, the model sees only local image regions and proposes structured records. Code validates their excerpts and supported values before they can become review evidence.

The **Windows x64 offline analysis ZIP** includes the application, embedded Python, all Python dependencies, both model components, the CPU inference runtime, English OCR and component notices. Extract the full ZIP and open **Start Offline.cmd**. Its first launch verifies all files and copies the included analysis assets locally. The included signed Microsoft C++ runtime installer can require administrator credentials on a clean Windows installation. [Installation options and model provenance](docs/LOCAL-MODEL.md)

Document processing uses the device's installed files. The inference service listens only on loopback, uses an ephemeral access key and writes no document prompts or outputs to logs. The application includes no cloud telemetry or crash uploader. Settings provides confirmed controls to remove a project and its embedded documents, stop inference, or remove installed model caches. Plan reading can clear derived proposals. Accepted evidence remains in the project for recheck.

The supported automated scope is explicit text, schedules and bounded image proposals. Symbols retain their project legend context. Geometric measurements, engineering calculations, general drawing interpretation and product acceptance require authorized review. [Measured extraction, highlights and offline verification](docs/PLAN-READING-VERIFICATION.md)

## Storage and recovery

Each project has an atomic JSON file with all original imports, PDFs and attachments embedded in base64. The default directory is `%LOCALAPPDATA%\ProcurementTracker\projects` on Windows or `~/ProcurementTracker/projects` on systems without LOCALAPPDATA. It appears in the startup console. Project files and backups are unencrypted. Use the operating system's disk and file protections as appropriate for your documents.

The app shows the last save and refuses an edit based on a stale project revision. One server owns a data folder at a time. The project file limit is 96 MiB including encoded documents and extracted text. Each import supports up to 16 MiB, 25,000 rows, 512 columns and one million cells. Indexed PDFs support up to 30 MiB and 2,000 pages each. Review large jobs in smaller project files. CSV supports UTF-8 and BOM-marked UTF-16. Save legacy XLS files as XLSX.

For an upgrade, download the v0.1 project backup, open v0.2, then restore the backup. Version 1 records retain their identifiers, notes, sources and milestones. Version 2 adds review collections. A current release can also open the earlier local format. Keep a backup before first saving from a newer release.

To upgrade v0.2.2 to v0.2.3, export a project backup, stop the older application and extract the new release to a separate short path. Start it with the same project data directory, or restore the backup through the confirmed recovery screen. Project format 2 is unchanged. Keep the older application and backup until the newer installation opens your project and its source citations. [Verified upgrade procedure](docs/RELEASE-0.2.3.md)

## Repository and verification

- [Five-minute demonstration](docs/DEMO.md)
- [Item detail panel](docs/screenshots/workspace/item-panel.png) and [submittal comparison workspace](docs/screenshots/workspace/review.png)
- [Sample spreadsheet and source documents](samples/)
- [Interface verification](docs/INTERFACE-VERIFICATION.md) and [baseline verification](docs/VERIFICATION.md)
- [Plan-reading demonstration](docs/PLAN-READING-DEMO.md) and [fictional drawing corpus](samples/plan-reading/README.md)
- [Scope and future releases](ROADMAP.md)
- [Integration contract](CONTRACT.md)
- [Release notes](CHANGELOG.md), [release packages](https://github.com/BenIskander/procurement-tracker/releases) and [license notices](THIRD-PARTY.md)

Run `python tools/ci_validate.py --profile full` with the verification environment from [AGENTS.md](AGENTS.md). It includes the unit, HTTP, browser, migration and local privacy checks. The [v0.2.3 verification record](docs/RELEASE-0.2.3.md) covers real extracted installations and upgrade preservation. Build new candidates in an ignored output directory as described in AGENTS.md; the release wrapper requires verified candidates and successful hosted checks before publishing.
