# Third-party notices

The application, interface artwork, generated training documents and training data are maintained by Ben Iskander and distributed under the project's MIT license. The release ZIPs contain application source and fixtures. Python dependencies install separately. Their upstream copyright and license texts are collected in `licenses/`.

| Dependency | Purpose | License notice |
| --- | --- | --- |
| openpyxl, et_xmlfile | Read and write Excel workbooks | MIT; et_xmlfile includes Python-derived code under the PSF license |
| ReportLab | Generate printable PDF reports and fictional project documents | BSD-style ReportLab license |
| Pillow | Imaging dependency and OCR raster preparation | MIT-CMU and component notices |
| charset-normalizer | ReportLab dependency | MIT |
| pypdf | Local text-layer extraction in v0.2 | BSD-3-Clause |
| pypdfium2, PDFium | Render cited PDF pages locally and rasterize scans for optional OCR | Apache-2.0 / BSD-3-Clause and PDFium component licenses |
| Tesseract OCR | Optional user-installed English OCR executable | Apache-2.0 |

The interface uses system fonts. Production operation uses Python's standard library web server and local browser APIs. Verification uses separately installed Playwright (Apache-2.0), Chromium-based Edge, and independent PDF and workbook readers. Release ZIPs contain no copies of those browser tools or OCR executables.
