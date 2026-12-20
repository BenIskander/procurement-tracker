# Plan-reading integration

Feature schema and skill version 1.0.0. Existing project format 2 accepts optional document analysis metadata. The comparison engine continues to validate approved evidence through its existing entry point.

## Stored records

Each document may have planReading {version,sourceHash,pages,proposals,questions,metrics}. Each page includes number (PDF page, 1-based), width and height (PDF points), identity {sheetId,title,discipline,revision,issueDate,state,questions}, context [{kind,text,citation}], references [{target,status,source}], and regions [{id,bbox,text,method}].

A bbox is [left,top,right,bottom] in PDF points relative to the displayed page, top-left origin. Regions retain whole-page coordinates including crop offsets and displayed-page rotation. Source regions are visual evidence. Geometric measurements require separately verified scale and calibration. No geometric measurement proposals in v1.

Each proposal includes id,tag,key,value,unit,operator,condition,submissionPhase (bid|construction|closeout|unspecified),citation {documentId,revision,sheetId,page,excerpt,method,bbox?},context,uncertainty,origin (native|ocr|local-model),status (proposed|accepted|rejected), itemId?, requirementId?, corrections?, recheck. Missing context is recorded. The source excerpt must occur on the indexed page. Native/ocr extraction proposals use explicit text patterns, never arbitrary engineering inference.

Citation sheetRevision and issueDate retain the confirmed printed identity separately from the original uploaded document revision label. Identity confirmation retains reviewer and timestamp. An explicit reviewer transcription retains originalExtraction, correctedCitation and dated transcriptions. It appends the reviewed line to the local index as Reviewer transcription evidence while preserving the original extracted line and source bytes.

## Analysis and background jobs

[The application](../app.py) analyzes new requirement sources on upload. Submittals, manufacturer data and accepted deviations skip this automatic step. [Plan reading](../tracker/planreading.py) extracts proposals and checks them against the indexed text. [The model manager](../tracker/local_model.py) handles optional local image analysis.

Include the current `projectId` and `revision` in each JSON POST as described in the [integration contract](../CONTRACT.md#interfaces). These operations return a **job object** with an `id` and `status`:

| Operation | Additional fields |
| --- | --- |
| `POST /api/plan-analyze` | `documentId`, optional `ocr` and `useModel` booleans |
| `POST /api/model-install` | `existingDirectory` for local files or `acceptDownload: true` for a download |
| `POST /api/model-start` | None |

Poll `GET /api/job?id=ID` while the status is `queued` or `running`. Read `message` for progress and `elapsedSeconds` when finished. On `complete`, refresh the project or read `GET /api/local-model`. On `failed`, inspect the message. If the project changed during analysis, refresh and rerun against the new revision. Only one background job can run at a time.

## Evidence and review

- `GET /api/region?project=ID&id=DOC&page=N` returns a local PNG. Optional `bbox` and `highlight` take comma-separated coordinates in the order described above.
- `POST /api/plan-identity` requires `documentId`, `page`, the printed `identity` fields and `confirmed: true`. Record the reviewer and use an ISO issue date or the literal `not printed`.
- `POST /api/plan-proposal` takes `documentId`, `proposalId`, `status` and optional `corrections`. Select an `itemId` for acceptance. Resolve the sheet identity and check the active source before accepting evidence. Edit plan-owned requirements through their proposals.
- `POST /api/plan-transcription` takes `documentId`, `proposalId`, `text`, `reviewer` and `confirmed: true`. The original extraction remains available.

## Local controls

`model-stop` requests cancellation and stops local inference. `model-clear` removes the managed cache. `analysis-clear` removes derived analysis for one `documentId` or all documents if omitted, keeping accepted evidence for recheck. `project-delete` removes the selected project file, including embedded documents. These last three POST operations require `confirm: true`. Previously exported backups remain separate.

## Acceptance

Read fictional architectural, civil, structural and MEP sources, schedules, small text, image scans and revision changes. Demonstrate manually checked reference metrics for deterministic and optional model modes separately. Real Qwen3-VL-2B-Instruct image input through language GGUF plus mmproj is required before declaring the model ready. Validate all model proposals against original local sources and existing comparison rules. Block nonlocal network access after install and run extraction, image inference, review and reports. Independent verifier reviews highlights and privacy results. Report unsupported language/geometry/symbol and accuracy limits accurately.
