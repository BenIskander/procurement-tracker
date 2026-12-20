# Integration contract

Procurement Tracker runs a Python 3.11+ loopback HTTP service with a plain ES-module interface. MIT, maintained by Ben Iskander. Each project is a versioned JSON document saved atomically with embedded original files. API requests carry a project ID. Source file bytes are base64 at rest. Dates are ISO date-only strings. Missing values are empty strings or null. An empty field never implies a duration of zero.

## Entities

- Project: {id,name,number,location,version:2,revision:integer,savedAt,settings,items,documents,requirements,characteristics,decisions,imports}. Settings: {mode:"calendar"|"working",weekdays:[0,1,2,3,4],holidays:[],dueSoon:7,asOf:""}; Monday is 0. Blank asOf uses the local date. Sample uses a labeled fixed report date.
- Item: stable UUID or opaque id, identifier (external text), description, spec, trade, contractor, supplier, required, submitted, reviewDays, resubmitDays, approved, released, manufacturingDays, shippingDays, promised, delivered, stage, nextAction, owner, followup, notes, manufacturer, model, options (string), documentIds (array). Durations are whole days. Project is the containing project. Stage includes "On hold", "Delivered"; dates govern completed milestones. User-owned notes, existing attachments and decisions survive reimport. Related document applicability is explicitly curated.
- Document: {id,title,kind,revision,active,filename,data,mime,pages:[{number,text,method}]}. Kind values: Drawing, Specification, Addendum, Submittal, Manufacturer data, Clarification, Accepted deviation. An immutable revision has a distinct id. Citation {documentId,page,excerpt,method}. Requirement: {id,itemId,key,value,unit,operator,condition,tolerance,citation,...}. Product characteristic: {id,itemId,key,value,unit,condition,model,selected,citation,...}. Exact submitted model includes suffix. Decisions cite evidence, person, date, explanation, and preserve their original evidence fingerprint for invalidation. Findings derive from current evidence, with reproducible identifiers and explanations.
- The server adds computed fields solely in responses: item.schedule={latestShipment,latestRelease,latestSubmission,forecast,actionDate,nextAction,flags:[{kind,reason}],missing:[],...}; flag kinds overdue,soon,forecast,promise,missing,hold,delivered,sequence. item.review={status,findings,decisions,...}. Display status separately from schedule.

## Interfaces

Read `GET /api/state?project=ID` for the project view, project list, storage issues, report date and release. The view omits binary data. Fetch originals through `GET /api/file?project=ID&id=ID`. For an embedded PDF, append `#page=N` in the viewer.

Send JSON to `POST /api/<op>` with `projectId` and the last-read integer `revision`. A stale write returns HTTP 409. Refresh before retrying. Most writes return the updated state. Import previews, model operations and background jobs have separate responses.

- **Projects** — `project-new`, `project-edit` and `item-save` manage the register. `restore` takes a backup object and `confirm: true`, then creates a separate project copy.
- **Imports** — `import-preview` reads the base64 file, sheet, header row and mapping without saving changes. `import-apply` recalculates the proposed changes before applying the confirmed import. See [import handling](tracker/importing.py) and [scheduling](tracker/planning.py).
- **Evidence** — `document-add` takes a distinct `documentRevision` label. Use `document-link` for item applicability and `document-active` for revision status. [Review operations](tracker/review.py) handle evidence and decisions. The [plan-reading contract](docs/PLAN-READING-CONTRACT.md) covers analysis jobs, identity checks, transcription and proposal review.
- **Exports** — Use `GET /api/export?project=ID&type=TYPE`. Register and meeting exports (`xlsx`, `csv`, `meeting`) accept filters. For `review`, supply `item=ID`. For `plan` or `plan-json`, supply `document=ID`. The `backup` response includes the entire stored project with original files.

## Current verification

The [v0.2.3 installation and upgrade record](docs/RELEASE-0.2.3.md) covers both editions, migration from v0.2.2, project recovery, OCR and offline analysis.

## Historical release gates

1. v0.1.0: boot fictional project, preview/map CSV and XLSX, reconcile stable ids, surface rejects/ambiguities, verify backward and remaining-stage arithmetic with independent expected values, save/reopen, confirmed recovery and exports including report context. Package standalone source and sample.
2. v0.2.0: exact revision and model cited comparisons; covered, discrepant, uncertain and conflict cases; reviewer evidence and recheck when revisions/configuration change; no automatic ordering. PDF and spreadsheet independently reopened. Exercise UI, citation jumps and both zip contents; document measured results and limitations.
