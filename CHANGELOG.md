# Release notes

## v0.2.3 — Verified builds and release validation

- Packages the shared local and hosted validation workflow, clean-source pre-push checks and release gates that require passing tests, matching source/artifact hashes and successful exact-commit GitHub checks.
- Adds installable source and complete Windows x64 offline analysis downloads with verified dependencies and a complete SHA-256 manifest. Historical release assets remain unchanged.
- Retains the graceful Windows test-server shutdown that resolved the venv launcher/file-lock race. That functional correction was already present in v0.2.2; v0.2.3 adds permanent regression coverage and packages the subsequent build and publication safeguards.
- Preserves procurement calculations, document review, project format 2, saved notes, attachments, reviewer decisions and original source files.

See the [v0.2.3 installation and upgrade verification](docs/RELEASE-0.2.3.md) and [CI/CD audit](docs/CI-CD-AUDIT.md).

## v0.2.2 — Plan reading and private local analysis

- Added the versioned plan-reading skill and a source-grounded proposal workflow for drawings, specifications, bidding manuals and procurement requirements.
- Sheet identity, context, cross references, original values, submission phases and source regions remain attached to proposed requirements. Reviewers confirm ambiguous identity, correct proposals and send selected evidence into Submittal Review.
- Added optional verified Qwen3-VL-2B-Instruct image inference with its vision component, local English OCR, model setup and removal controls, and a complete Windows offline analysis package.
- Added fictional architectural, civil, structural and MEP reference sheets, corrected-source recheck behavior, highlighted context views, evidence reports and independent extraction/privacy verification.

See the [demonstration](docs/PLAN-READING-DEMO.md), [model installation and provenance](docs/LOCAL-MODEL.md) and [actual verification record](docs/PLAN-READING-VERIFICATION.md).

## v0.2.1 — Construction management workspace

The application opens to the procurement register. The project selector and navigation share a charcoal sidebar. A breadcrumb identifies the active workspace, and blue buttons identify its primary actions. Written status labels accompany color indicators.

- Search and filters, saved views, column selection, import, item creation and export sit above the register. Select a row for milestones, follow-ups, evidence and notes. [Procurement register](docs/screenshots/workspace/register.png) · [Item panel](docs/screenshots/workspace/item-panel.png)
- Review a proposed equal in three resizable panes. Select a finding, inspect the cited page and compare the submitted configuration with the requirement. Reviewer decisions remain visible with their supporting records. [Submittal Review](docs/screenshots/workspace/review.png)
- Overview retains the follow-up queue. Settings describes local processing and the available model configuration. View preferences live in the browser. Both v0.1 and v0.2 project backups use the existing recovery path.

The update uses project format 2. Verification covers the new controls and the existing import, scheduling, document review, backup, export and citation workflows. [Interface verification](docs/INTERFACE-VERIFICATION.md)

## v0.2.0 — Cited submittal review

Added local PDF indexing and optional English OCR, explicit requirement comparisons, model and option checks, revision applicability, confirmed reviewer decisions, source page previews and printable review reports. [Release and verified artifacts](https://github.com/BenIskander/procurement-tracker/releases/tag/v0.2.0)

## v0.1.0 — Procurement tracking

Added spreadsheet import and reconciliation, sequential calendar and working-day planning, follow-ups, local storage and recovery, attachments, Excel and CSV logs, and a PDF meeting report. [Release and verified artifact](https://github.com/BenIskander/procurement-tracker/releases/tag/v0.1.0)
