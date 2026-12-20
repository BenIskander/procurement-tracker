# Offline installation on Windows x64

Choose one installation from the [v0.2.3 downloads](https://github.com/BenIskander/procurement-tracker/releases/tag/v0.2.3). Download `SHA256SUMS-0.2.3.txt` with your ZIPs. In PowerShell, run `Get-FileHash -Algorithm SHA256 .\procurement-tracker*.zip` in the download folder. Check each filename and hash against the manifest before extracting.

## Complete offline analysis

1. Extract **procurement-tracker-local-analysis-win64.zip** into a short writable path. This edition includes Python, the libraries, English OCR, the vision model and the CPU runtime. It does not need the wheel kit.
2. Open **Start Offline.cmd**. The launcher verifies the package and installs the bundled analysis files locally. If the Microsoft C++ runtime is missing, the included installer can require administrator credentials.
3. Keep the console open while using the browser. Stop the server with Ctrl+C. Use the same launcher for later sessions.

For existing projects, [back up and stop the old application first](RELEASE-0.2.3.md#upgrade-from-v022). Project backups and the model cache are separate.

## Source ZIP and wheel kit

Use the application source ZIP and the companion `procurement-tracker-win64-py312-wheels.zip` on a computer running 64-bit Windows and CPython 3.12 for AMD64. Install Python first with the standard `venv`, `ensurepip` and Python launcher components. Both archives can be transferred to the jobsite computer before installation.

1. Extract the application ZIP and open PowerShell in the folder containing `app.py`.
2. Place the companion ZIP in that folder and run the commands below. They create a project-local virtual environment and install seven pinned libraries, checking each wheel against the included hash list.

```powershell
Expand-Archive -LiteralPath .\procurement-tracker-win64-py312-wheels.zip -DestinationPath .\wheelhouse
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip --isolated --disable-pip-version-check install --no-cache-dir --no-index --only-binary=:all: --require-hashes --find-links .\wheelhouse\wheels -r .\wheelhouse\requirements-win64-py312.txt
.\.venv\Scripts\python -m pip check
.\.venv\Scripts\python app.py
```

The dashboard opens in your browser. On subsequent launches use **Start.cmd**. Substitute the path to the 64-bit Python 3.12 interpreter for `py -3.12` if you installed Python without its launcher.

## Contents and provenance

The kit includes openpyxl, et-xmlfile, ReportLab, Pillow, charset-normalizer, pypdf and pypdfium2. The public source release supplies the application, sample documents and operating guide. These wheels were rebuilt from the licensed files and metadata of the exact installed distributions listed in the application's requirements. The kit records its own wheel hashes. Its wheel hashes differ from upstream archive hashes. Each wheel retains its dependency metadata, platform tags, upstream notices, binary extensions and required DLLs. Each wheel contains a freshly calculated RECORD of its contents. Copies of third-party notices are also under `licenses/`.

For offline OCR, separately provision Tesseract and its English language data. The kit supplies the Python side of the local rendering and OCR path. The application's core tracking, text PDF indexing, comparisons and exports work without Tesseract. Browser automation and the optional independent verification libraries have separate development requirements.

Build another kit from the matching licensed distributions with `python tools/offline_wheels.py`. The builder checks source file hashes against the installed distribution records. For Windows binaries that acquired a signature after installation, it recovers the recorded bytes in memory and requires an exact SHA-256 match before packaging.

## Verification of the wheel kit

The kit installed into a fresh Windows 11 x64 CPython 3.12.16 virtual environment using pip 26.3, isolated mode, disabled index and cache, wheel-only installation and required hashes. All seven packages resolved inside the virtual environment and `pip check` passed.

The v0.1.0 and v0.2.0 source releases launched their local HTTP service and opened the eight-item fictional project. Both returned the May 18 latest submission for AHU-01. Excel exports reopened with nine rows including headers. Both meeting PDFs reopened with two pages. The v0.2.0 review PDF reopened with the cited voltage comparison. PDFium rendered the first page and Pillow saved and reopened the 396 × 306 pixel PNG. The smoke test covers the rendering libraries. Recognizing text from scans also requires the separately installed Tesseract executable and language data.

See the [v0.2.3 verification record](RELEASE-0.2.3.md) for the current installations and upgrade checks. To repeat the historical checks in the repository, place the v0.1.0 and v0.2.0 source archives and the companion kit in `releases/` and run `python tools/offline_wheels.py --verify`. The check uses a temporary virtual environment and data directory.
