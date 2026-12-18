# Release verification

**35 automated tests passed, including 8 independently written HTTP workflows.** The final run used Python 3.12.16 on Windows x64 with the local English Tesseract engine configured. Every test ran. The browser workflow passed in Edge 159.0.4402.70 with no uncaught JavaScript exceptions. Verification used fictional projects and disposable local data directories.

## Schedule and import

| Field condition | Independent result |
| --- | --- |
| AHU-01, required August 24, 2026 | Subtracting 7 shipping days, 70 manufacturing days and 21 review days yields August 17, June 8 and May 18. On the June 1 report, submission was 14 days overdue. Starting June 1 forecasts September 7. |
| SWG-01 approved May 25, unreleased June 1 | The June 1 release assumption plus 28 manufacturing days and 4 shipping days gives July 3. |
| P-02 released May 20 | May 20 plus 21 manufacturing days and 3 shipping days gives June 13. Moving release before approval produced a sequence warning and withheld the forecast. |
| Supplier promise, hold, delivery and missing duration | LVR-03 flagged a late commitment. FLR-06 flagged a hold. EMB-02 had a closed delivery. DR-04 had no calculable forecast. |
| Stone Run, Sunday July 5 onsite, Friday July 3 holiday | The planning deadline rolled back to Thursday July 2. One shipping day, three manufacturing days and two review days gave July 1, June 26 and June 24 respectively. Zero-duration stages stayed on July 2. |
| Five-row source CSV | Three rows were eligible, both duplicate ID rows were rejected and the ambiguous 07/05/2026 date remained blank with a correction. Two identically described pumps kept distinct IDs, models and leading zeroes. |
| Reimport and recovery | Preview left persisted values intact. Apply changed the reviewed date and preserved notes, the linked sources, the accepted deviation, evidence fingerprint and attachment bytes. Stale writes returned 409. Confirmed restore created a separate recoverable copy. |

## Product comparison

The verifier used PDFium to read original PDFs from the file endpoint, compared their bytes with the distributed fictional sources and located every populated citation from the 11 sample requirement checks on its stated page. This included citations to conflicting requirements and the accepted deviation.

| Item / check | Evidence and outcome |
| --- | --- |
| AHU-01 supply voltage | Specification 23 73 00 Rev 2, p. 1 requires 480 V. SUB-017 Rev A, p. 1 gives 208 V for CA-48-LV. The 480 V catalog entry on p. 2 names the HV suffix. Result was a conflict. |
| AHU-01 cabinet width | Specification p. 1 limits width to 1200 mm. SUB-017 p. 1 gives 1300 mm. AD-003 Rev 1, p. 1 records the cabinet deviation. The automated conflict and the signed-off scope remained separately visible. |
| AHU-01 airflow | The two sources contain 4800 cfm, but the product rating lacks the specified operating condition. The finding requested evidence. |
| AHU-01 accessory and listing | SUB-017 p. 2 describes the FS-2 option. The selection on p. 1 includes DK-1. The accessory and the certificate required in A-02 both lacked evidence. |
| AHU-01 clearance and phase | M-201 Rev B, p. 1 calls for 900 mm. Specification p. 1 calls for 1000 mm. Both clearance checks requested technical review. The 3-phase check matched. |
| P-02, NC-050-B | Checked model, epoxy finish and outlet connection matched. The 2 in. connection on SUB-012 Rev C, p. 1 equals the 50.8 mm requirement on specification p. 2. |
| Riverbed ARC-475-X proposed equal | Independently created source PDFs document 980 cfm at 1 in. w.g. for both requirement and proposal. Capacity matched. Depth of 540 mm exceeded the 520 mm maximum, leaving the overall review discrepant and the order unreleased. |
| Revised selection, changed model, unreadable sheet | A new product revision retained the old PDF bytes. Archiving old evidence marked the recorded deviation for recheck. Changing the pump suffix invalidated its prior matches. An unreadable uploaded page remained unresolved. |

## Files, browser and packaging

- Both extracted release ZIPs started from fresh directories. Each exposed eight sample items and served the original spreadsheet bytes. The verifier opened each generated Excel register as an OOXML ZIP and checked eight data rows. PDFium independently read each meeting PDF and the v0.2.0 review PDF. An actual v0.1.0 backup restored under v0.2.0 with the same internal item IDs and original spreadsheet bytes.
- Formula-like text in the independent CSV fixture remained text in the updated workbook. The OOXML worksheet contained no formula elements. The CSV export protected the same input. The filtered meeting PDF included the selected supplier and omitted the unrelated switchboard.
- The distributed sample meeting and review PDFs each reopened as two pages. The distributed updated Excel log contained one header and eight item rows.
- The browser run created a new project, selected the XLSX worksheet and header, previewed and applied the log, edited a note and reconciled a changed CSV date. It downloaded a backup and restored a confirmed copy. The dashboard and procurement log fit the tested 1440 and 1280 pixel widths.
- Citation navigation opened pages 1 and 2, highlighted the expected excerpt and linked the original PDF with its page fragment. The independent page-image regression resized the returned PNG and compared pixel differences against fresh renderings of both original specification pages. The image matched page 2. The 4.24-second final browser run also uploaded a PDF through the document form and checked both the revision label and the indexed model text. The source-view screenshot shows the original page beside its highlighted 50.8 mm excerpt.

## Defect corrected during verification

A valid PDF upload initially returned HTTP 409 because the source revision label occupied the project's numeric concurrency field. The corrected form transmits both fields. The HTTP regression and the live browser upload both passed. Updating a record with a truly stale project revision still returned 409.

## Reproduce

From the application source directory, with the runtime dependencies and PDFium installed, run:

```text
python -m unittest discover -s tests -p "*test*.py" -v
python tests/independent_release.py
node tools/verify_ui.cjs
```

The archive test expects both application ZIPs in `releases/`. The browser check requires Playwright and a Chromium-family browser. Set `PLAYWRIGHT_MODULE`, `CHROMIUM_EXE` and `PYTHON` to use specific local installations. Set `PROCUREMENT_TESSERACT` and `TESSDATA_PREFIX` to exercise the optional OCR fixture. The suite reports a skip when the engine is unavailable.

The checks covered the documented deterministic comparisons, the fictional source set and local Windows operation. Other operating systems, enterprise browser configurations and recognition accuracy across production scan sets have not been measured.
