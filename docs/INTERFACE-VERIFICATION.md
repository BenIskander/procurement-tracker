# Workspace interface verification

This verification exercises the application through its local HTTP server and an actual browser. It uses disposable projects and captures the pages that the test operator sees. The baseline release test record is in [VERIFICATION.md](VERIFICATION.md).

**The redesigned branch passed all 35 Python regressions with local English OCR enabled.** Comparison with the v0.2.0 tag found identical application-server and tracking-engine source files and identical version 1 and version 2 sample project files.

The final Edge 159.0.4402.70 run exited successfully in 6.57 seconds on Windows. It exercised the register, saved views, drawer, review panes, source navigation and zoom, imports, export and recovery, with zero uncaught JavaScript exceptions. Visual inspection of the four captures confirmed that the selected row remains identifiable alongside item details, the 480 V requirement and 208 V submission are legible beside the actual source page, and long names wrap inside the narrow register. An initial narrow layout hid the selected project. The corrected header keeps a truncated project name beside the active section. [Register](screenshots/workspace/register.png) · [Item panel](screenshots/workspace/item-panel.png) · [Review](screenshots/workspace/review.png) · [Narrow register](screenshots/workspace/narrow.png)

## Fixtures and expected results

| Exercise | Observable result checked |
| --- | --- |
| First launch and navigation | Procurement opens as the default view. Overview shows overdue work, Documents opens the local library, Reports produces a readable XLSX, and Settings identifies the deterministic engine and local processing. |
| Register preferences | A mechanical trade filter, “hydronic” search and changed column selection are saved as a view. Restoring it after reload shows the pump. Its CSV export includes P-02 and excludes AHU-01. |
| Dense register | Cypress Crossing has 90 related equipment packages with long descriptions, party names and a long project title. The test opens an item deep in the filtered list, closes the panel, checks the search and compares the actual scroll offsets. |
| Keyboard and sizing | Enter opens the selected item. Closing its panel restores focus to that item. Desktop testing uses 1440 × 960 and 1280 × 800. The narrow register uses 390 × 844 and has no document-level horizontal overflow. |
| Narrow panel focus | Shift+Tab from Close moved to a visible control inside the panel. Tab wrapped back to Close. Escape dismissed the panel and returned focus to the row opener. The test checked the element under the focused control’s screen position. |
| Attachment during a project switch | The test paused the native file read, selected a restored copy containing the same item ID and resumed the read. The original project received the attachment with identical bytes. The restored project's attachment list and active selection stayed intact. |
| Empty, loading and error states | A newly created project has an empty-log prompt, and an unmatched search returns zero items. The test delays the initial state request, returns an error, checks its message, restores the connection and uses the offered retry button. |
| Procurement workflow | The operator selects a worksheet and the second header row, imports eight items, edits a note and reconciles a changed date from CSV. Download and confirmed restore preserve the project. |
| Review workflow | The workspace displays the selected requirement, submitted characteristic and source page. The test opens the 480 V citation on p. 1 and the 50.8 mm citation on p. 2, checks the original bytes and waits for the local page image. Both splitters are exercised with the keyboard and pointer. |
| Reviewer action | A fictional reviewer records a cited clarification. The automated comparison and purchase-order milestone retain their previous values. A separate upload adds a source revision through the document form and confirms the indexed text and revision. |
| Baseline arithmetic | With the sample report date of June 1, AHU-01 still has a May 18 latest submission and a September 7 forecast. The sample still uses project format 2. |

## Reproduce

Use a Python interpreter with the project dependencies, Node.js, Playwright and a Chromium-family browser. Run `node tools/verify_ui.cjs` from the source directory. Set `PYTHON`, `PLAYWRIGHT_MODULE` or `CHROMIUM_EXE` to select local installations. The test launches its own server, collects images in `docs/screenshots/workspace/` and removes its temporary test project directory.
