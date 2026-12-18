# Plan-reading integration

Feature schema and skill version 1.0.0. Existing project format 2 accepts optional document analysis metadata. The comparison engine continues to validate approved evidence through its existing entry point.

## Stored records

Each document may have planReading {version,sourceHash,pages,proposals,questions,metrics}. Each page includes number (PDF page, 1-based), width and height (PDF points), identity {sheetId,title,discipline,revision,issueDate,state,questions}, context [{kind,text,citation}], references [{target,status,source}], and regions [{id,bbox,text,method}].

A bbox is [left,top,right,bottom] in PDF points relative to the displayed page, top-left origin. Regions retain whole-page coordinates including crop offsets and displayed-page rotation. Source regions are visual evidence. Geometric measurements require separately verified scale and calibration. No geometric measurement proposals in v1.

Each proposal includes id,tag,key,value,unit,operator,condition,submissionPhase (bid|construction|closeout|unspecified),citation {documentId,revision,sheetId,page,excerpt,method,bbox?},context,uncertainty,origin (native|ocr|local-model),status (proposed|accepted|rejected), itemId?, requirementId?, corrections?, recheck. Missing context is recorded. The source excerpt must occur on the indexed page. Native/ocr extraction proposals use explicit text patterns, never arbitrary engineering inference.

Citation sheetRevision and issueDate retain the confirmed printed identity separately from the original uploaded document revision label. Identity confirmation retains reviewer and timestamp. An explicit reviewer transcription retains originalExtraction, correctedCitation and dated transcriptions. It appends the reviewed line to the local index as Reviewer transcription evidence while preserving the original extracted line and source bytes.

## Python interfaces

- tracker/planreading.py owns deterministic extraction and proposal validation. analyze(document, all_documents=[], ocr=False, model=None) -> planReading. model optionally callable(image_png:bytes, context:dict) -> proposed structured records. get_region(document,page,bbox=None,highlight=None) -> PNG bytes. apply(project,op,payload) supports plan-identity {documentId,page,identity,confirmed:true}, plan-proposal {documentId,proposalId,status,itemId,corrections?}, plan-reanalyze done by lead. Accepted evidence is saved through review.mutate('evidence-save') and carries extended citation metadata. Refuse acceptance for unresolved identity, inactive source or unsupported/ungrounded values. Reanalysis preserves reviewer corrections and flags changed source/model assumptions.
- tracker/local_model.py owns private local runtime installation/configuration, subprocess and complete image inference. ModelManager(cache_directory) supplies status(), install(existing_dir=None), start(), propose(image_png,context), stop(), clear_cache(confirm=True), pack_offline(destination). Only download during explicit install. Install uses pinned manifest hashes. Config and binaries live outside project JSON. Return process timing and working-set metrics without logging document input. Expose errors suitable for UI. Manager binds llama-server to 127.0.0.1 with ephemeral secret API key, no remote API, no web UI, no content logs. Settings reports exact readiness and required missing artifacts. Model specialist documents optional platform limits.
- Lead wires document upload and plan-analyze/identity/proposal, source-region PNG endpoint, UI, skill and exports. Plan analysis runs after document-add for requirement sources; manual analysis can rerun on prior documents. Proposal review links to current item. Existing evidence functions preserve citation sheetId, revision, bbox and method when validated.

## API additions

POST plan-analyze {documentId,ocr?:bool,useModel?:bool} -> current project state. POST plan-identity, plan-proposal as above. GET /api/region?project=ID&id=DOC&page=N&bbox=l,t,r,b&highlight=... -> local PNG. GET /api/local-model -> local status, never project data. POST model-install {existingDirectory?:str,acceptDownload?:true}, model-start, model-stop, model-clear {confirm:true} operate local config. POST project-delete {confirm:true} deletes the selected project file and derived data only, then selects or creates another project. POST analysis-clear {documentId?,confirm:true} removes derived proposal data, retains accepted evidence with recheck. Original bytes stay within project backups unless project is explicitly deleted.

plan-analyze and model setup return a job id. Poll GET /api/job?id=ID for queued/running/complete/failed status, current page/region message and elapsed seconds, then refresh the project after completion. A project changed during analysis requires a new run. plan-transcription accepts {documentId,proposalId,text,reviewer,confirmed:true}. Generic evidence edits redirect plan-owned requirements through the proposal workflow.

## Acceptance

Read fictional architectural, civil, structural and MEP sources, schedules, small text, image scans and revision changes. Demonstrate manually checked reference metrics for deterministic and optional model modes separately. Real Qwen3-VL-2B-Instruct image input through language GGUF plus mmproj is required before declaring the model ready. Validate all model proposals against original local sources and existing comparison rules. Block nonlocal network access after install and run extraction, image inference, review and reports. Independent verifier reviews highlights and privacy results. Report unsupported language/geometry/symbol and accuracy limits accurately.
