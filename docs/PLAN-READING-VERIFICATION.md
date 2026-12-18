# Plan-reading verification

Independent checks ran on December 18, 2026 using the fictional Cypress Crossing Community Pavilion set. The verifier compared extraction against the manually authored register and inspected the original source images. These results describe the included fixtures and the stated processing modes.

## Environment and fixture scope

The test computer ran Windows 11 build 26300 on an AMD Ryzen AI MAX+ 395 with 16 cores and 32 logical processors. The local runtime used its CPU profile with eight inference threads. Browser checks used Edge 159.0.4402.70 at 1440 × 1000 pixels. Python was 3.12.16.

The reference register contains 27 requirements across ten PDFs. The set includes architectural door and finish notes, a page combining native text and a scanned note, civil drainage materials, structural base-plate requirements and seven-point text, a 36 × 24 inch mechanical schedule, an electrical image scan, specifications, bid and closeout instructions, a revised mechanical sheet and an ambiguous architectural title block. The manually authored source regions and expected fields are in [reference.json](../samples/plan-reading/reference.json).

## Extraction measurements

An incorrect finding has a different tag, characteristic, value, unit, operator, operating condition or submission phase from its reference record. Missing requirements and incorrect findings are counted separately.

| Mode | Reference requirements found | Missed | Incorrect findings | Valid checked citations | Measured processing time | Measured peak working set |
| --- | --- | --- | --- | --- | --- | --- |
| Native PDF text | 24 / 27 | 3 | 0 | 24 / 24 | 0.065 s | 56.4 MB |
| Native PDF text with local English OCR | 27 / 27 | 0 | 0 | 27 / 27 | 0.887 s | 110.9 MB |
| Qwen proposals retained after source validation | 14 / 27 | 13 | 0 | 14 / 14 | 137.68 s | 3.116 GB model process |

The three native-text misses were the two requirements on the electrical image scan and the finish note embedded as an image on the mixed page. Both pages retained unresolved raster-content questions before OCR. Enabling OCR recovered the three requirements and preserved the original native height requirement without duplication. Processing times are one measured pass on this computer and exclude model inference.

The model benchmark supplied 27 high-resolution crops located by the manual reference register. Prompts contained sheet metadata and crop coordinates. They contained no extracted source text or reference values. The raw model returned 27 proposals with 14 fully correct field sets and 13 incorrect field sets. Source validation rejected all 13 incorrect proposals, leaving 13 requirements unresolved in the model mode. Raw errors included an incorrect characteristic, a dimension represented as prose, an accessory code assigned to the unit field, changed operating conditions and incorrect submission operators or phases. The benchmark covers extraction from prelocated crops. Automatic visual localization across arbitrary production drawings requires further evaluation.

An earlier validator accepted eight incorrect field sets despite valid quotations. Verification exposed that defect. The corrected validator checks the entire parsed source record, including text values, unit, operator, condition and submission phase. The final 27-crop run above retained zero incorrect field sets. Native extraction and OCR provide the measured coverage independently of model proposals.

## Sources and highlights

The verifier read the original PDFs with PDFium independently of the proposal records. Each native quotation occurred on its cited PDF page. Recognized quotations were checked against the retained OCR index and the manually authored raster fixtures. All 27 source boxes fell within their source pages and overlapped at least 90% of their manually prepared reference locations. Highlighted PNG output changed the intended source pixels.

The architectural width, civil connection size, structural thickness, mechanical voltage and scanned electrical voltage highlights were visually inspected. The source crop preserved the surrounding schedule heading and adjacent row. [Checked source highlights](screenshots/plan-reading/discipline-highlights.png) · [Application evidence view](screenshots/plan-reading/requirement-highlight.png)

## Review and browser checks

Fifteen independent Python cases passed, including the ambiguous identity gate, exact citations, additive OCR, source-region bounds, model field validation, corrected evidence retention, source revision changes, analysis-mode changes, clearing analysis, confirmed project deletion and the reviewer-transcription API.

The browser workflow uploaded documents through the application API, opened plan reading through Documents, confirmed the printed identity, inspected a real highlighted source crop and accepted a corrected requirement for a procurement item. It recorded a checked reviewer transcription, displayed the reviewer attribution and compared the original file response byte for byte with the fixture. Reanalysis retained the reviewer note and transcription audit. A proposal on the sheet with conflicting title blocks was blocked until identity confirmation. The test also opened local-model settings and exported a review PDF. No browser request went to an external origin. The final workflow completed in 4.83 seconds. [Ambiguous identity](screenshots/plan-reading/ambiguous-identity.png) · [Local setup](screenshots/plan-reading/local-setup.png)

The API regression required both a reviewer name and explicit source confirmation for a transcription. A mismatched old numeric field failed acceptance. Correcting it to the quoted value succeeded, preserved the original PDF and earlier extraction fields, and marked the earlier decision for recheck. Reanalysis against unchanged source bytes retained the correction and its audit record.

Source revision changes, a changed extraction mode and cleared analysis marked the affected checks and earlier reviewer decisions for recheck. The same source and mode retained the accepted requirement and user corrections. An accepted requirement stayed separate from procurement approval and order release.

## Actual vision path

Qwen3-VL-2B-Instruct ran through llama.cpp b13399 using the pinned Q4_K_M language GGUF and Q8_0 vision projector. Two control images used the same prompt and source context while the printed voltage changed from 480 V to 208 V. Both responses returned the correct voltage, unit and characteristic with an empty operating condition. The model received no control value as prompt text. Inference took 4.84 and 4.75 seconds. The measured runtime peak working set was 2.99 GB for this control run.

An unauthenticated request to the inference model endpoint returned HTTP 401. Public application model status contained no bearer key. The runtime command bound the service to 127.0.0.1, disabled its web UI and used offline operation with local language and vision files.

## Privacy verification

The verifier installed process-level Python audit hooks that rejected nonlocal TCP, UDP, DNS and URL requests. Four negative controls exercised those denials. Child processes inherited an unreachable HTTP(S) proxy with loopback exempted. Native inference used the runtime's offline option. The application completed native extraction, local OCR, indexing, a real twelve-region model analysis of the large mechanical sheet, requirement acceptance, a matching product comparison, highlighted source rendering, Excel export and both meeting and review PDF generation. No Python nonlocal request beyond the four deliberate negative controls occurred. The full model and application workflow took 213.21 seconds.

After the validation and transcription changes, the final source revision passed the complete privacy workflow again on a compact one-region fictional mechanical sheet. Native extraction, OCR, both model components, the application comparison, source PNG, Excel and both PDFs worked in 24.92 seconds. The four negative controls were the only denied Python operations in that run.

This session had no Administrator token. A scoped Windows firewall rule creation attempt returned Access denied, and WSL and container runtimes were unavailable. The executed denial proves Python application egress blocking and inherited HTTP(S) proxy denial for the native child. Native non-HTTP socket isolation remains unverified on this host. The optional `--firewall` mode creates executable-specific outbound firewall rules with loopback excluded, then removes those exact rules in a finally block. It requires an Administrator process.

The application and inference implementation contain no telemetry or crash-upload endpoint. Processing evidence and model prompts stay in local requests. Runtime stdout and stderr are discarded. Verification uses fictional documents throughout. The model cache and verification output directories are excluded from Git.

## Reproduce

Install the application dependencies and optionally provision the pinned model assets. Run these commands from the source directory.

```powershell
python -m unittest discover -s tests -p "plan_independent_test.py" -v
node tools/verify_plan_ui.cjs
python tools/verify_plan_privacy.py
python tools/verify_plan_privacy.py --with-model --model-cache .local-model
python tools/verify_plan_privacy.py --model-benchmark --model-cache .local-model
```

For the browser check, select a Python interpreter and Chromium-family browser with `PYTHON`, `PLAYWRIGHT_MODULE` and `CHROMIUM_EXE` when needed. Local OCR uses the installed English Tesseract engine. The suite reports an explicit skip for OCR cases when that engine is unavailable. Add `--firewall` to privacy verification from an Administrator shell to exercise the stronger native executable network boundary.

## Supported scope and limits

The supported automatic path reads explicit tagged text, simple schedule rows, printed metadata and submission instructions. It retains legends, notes and unresolved references. Symbol interpretation, geometric dimensions requiring calibration, unprinted technical assumptions and final product acceptance require reviewer work. The corpus is small, fictional and English. It establishes regression behavior for these examples. Recognition accuracy on production sheets, degraded scans and other languages requires further evaluation.

The authorized reviewer checks the source, configuration, operating conditions and unresolved questions before recording a product decision.
