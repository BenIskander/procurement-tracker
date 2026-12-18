# Local vision analysis

The initial optional vision model is **Qwen3-VL-2B-Instruct** with its official Q4_K_M language GGUF and Q8_0 vision projector. The pinned Windows x64 CPU runtime is llama.cpp b13399. PDF text extraction and the comparison rules work independently of the model. The model proposes cited characteristics for review. Final product acceptance is recorded by the authorized reviewer.

The language file alone cannot read images. Installation verifies both GGUF files and the runtime archive against config/model-manifest.json. The model repository's immutable revision is 52d6c8ffea26cc873ac5ad116f8631268d7eb503. The combined language, vision and native runtime download is 1,580,006,509 bytes. English OCR and the Microsoft C++ prerequisite add about 35 MB. [Official model components](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF) · [Runtime image-input documentation](https://github.com/ggml-org/llama.cpp/blob/b13399/docs/multimodal.md)

## Installation choices

Use Settings to download the pinned model once, or choose an existing local bundle. Installation requests may contact Hugging Face, GitHub, and Microsoft's download host. Document processing has its own local operation and does not perform these downloads.

For command-line installation from the application directory, choose one of these commands:

```powershell
python tools/model_setup.py install --download
python tools/model_setup.py install --existing C:\LocalModels\ProcurementTracker
```

An existing bundle contains the exact language GGUF, vision GGUF and runtime ZIP filenames from the manifest, either directly in the chosen directory or in its artifacts subdirectory. A different quantization or runtime is outside this verified profile. The existing-bundle path copies verified files into the application's cache and does not contact a download server. OCR files are copied when included. An installed system OCR engine can also be used.

The default cache directory is %LOCALAPPDATA%\ProcurementTracker\analysis-cache. PROCUREMENT_ANALYSIS_CACHE selects a dedicated alternative. The application shows the directory in model status. Starting inference is a separate action from installing its files. Inference requires the Microsoft Visual C++ x64 runtime. Its signed installer is included in the complete offline package and is downloaded with the online model setup for a computer that needs it. A Windows administrator may be required to install that prerequisite.

## Complete offline package

The companion **procurement-tracker-local-analysis-win64.zip** includes the application, skill, fictional examples, CPython 3.12.10, all seven pinned Python libraries, standalone Tesseract 5.5.4, English language data, both model components, llama.cpp, Microsoft C++ prerequisite installer and component licenses. It runs on 64-bit Windows. The ZIP is about 1.64 GB and needs approximately 5 GB of free disk space for extraction and the first local cache copy.

Extract the whole ZIP to a writable directory and open **Start Offline.cmd**. The launcher verifies the internal file manifest before it initializes the cache from analysis-assets. It uses the bundled Python interpreter and libraries. It can install the bundled Microsoft runtime if it is absent. No package index or model download is needed on the destination computer. Keep the installer assets if you want to rebuild the model cache offline.

To build this package from a prepared checkout, run python tools/package_analysis.py --cache PATH_TO_VERIFIED_CACHE. The package builder verifies the existing offline Python wheel kit, model hashes and installer hashes. It can fetch missing installation extras while building the distribution. It uses explicit application directories and excludes project storage, private analysis output, inference processes and logs. The builder writes a separate SHA-256 sidecar for the complete ZIP. Inside an extracted installation, python tools/package_analysis.py --verify-installation checks every distributed file against INSTALL-SHA256SUMS.txt.

## Processing and privacy

The application reads native PDF text first. Local OCR and region crops supply additional evidence on scanned or visually dense pages. Each crop retains its original page and PDF-point bounds. Qwen receives one in-memory PNG crop and bounded source context through a loopback request. The caller validates the returned keys, values, units, phase and verbatim evidence before a proposal can enter a review.

The inference subprocess binds to 127.0.0.1 on a temporary port. An unpredictable bearer key remains in memory and the child environment. The browser receives neither the key nor the runtime port. The web UI, slot-monitoring endpoint and persistent prompt caches are disabled. The runtime is launched in offline mode, with standard output and error discarded. The application keeps no model input or output log and sends no telemetry or crash upload. Windows system diagnostics are governed by the device's Windows settings.

Use Settings to stop inference or remove the model cache. Cache removal requires confirmation, stops the process, and removes only the application's known model/runtime assets. User-created files in that directory are retained. Project removal is a separate confirmed action. The original installer bundle remains available for reuse. Keep project backups and private caches out of source commits.

## Measured image-input path

The real language model, mmproj and server processed two fictional 900 × 280 pixel schedule crops with identical instructions. The sole factual change was the image's voltage, 480 V versus 208 V. Both readings returned the corresponding value and equipment tag AHU-07. There was no voltage text in the request context. Initial startup took 1.58 seconds; the two requests took 4.56 and 4.40 seconds. Peak server working set was approximately 2.96 GB. These measurements cover the llama process on the development Windows computer, excluding Python, OCR and the operating system.

The same image path ran from a freshly extracted offline package using its embedded Python and bundled libraries. A fictional 208 V crop produced the exact numeric characteristic and an empty operating condition. Startup took 2.38 seconds, image inference 4.94 seconds, and peak server working set 2.96 GB. The system had its Microsoft C++ runtime installed. The supplied Microsoft installer was hash-checked and its Authenticode signature was valid.

The first unrestricted output schema assigned some source words to the wrong fields. The implemented schema constrains characteristic names and comparison operators, and source validation remains essential. These two image controls establish that the image and vision projector affect the output.

On December 18, 2026 the independent verifier tested 27 manually selected high-resolution regions across the fictional architectural, civil, structural and MEP set. The requests contained the images without extracted text or reference values. The model produced 27 proposals, of which 14 matched the complete manual reference and 13 had incorrect fields. The strict source validator retained 14 correct proposals and zero incorrect proposals. It rejected 13, leaving 13 requirements missed by this optional vision path. All 14 retained citations were correct. Total model processing time was 137.68 seconds and peak server working set was 3,116,150,784 bytes, approximately 3.116 GB.

Native PDF text with local OCR recovered all 27 requirements in this same fictional corpus. The corpus uses supported explicit text and schedules, small text and scans. Its result does not establish accuracy for arbitrary issued drawings. The tested CPU was an AMD Ryzen AI MAX+ 395 with eight inference threads. [Independent scope, quality, privacy and highlight checks](PLAN-READING-VERIFICATION.md)

## Limits

The supported model profile is Windows x64 CPU with the pinned artifacts. English is the tested OCR language. Large sheets are processed as regions and can take substantially longer than the small control images. The model can omit visible facts, misread suffixes, or assign the wrong characteristic. Native text and OCR can also lose schedule relationships. A proposal with missing or contradictory evidence remains unresolved.

Printed dimensions can support a numeric comparison. This workflow does not derive dimensions from uncalibrated geometry. A verified scale and calibration are required for a separate measurement workflow. Symbols need the project's own legend, and ambiguous references or revision identities need reviewer confirmation. Unsupported engineering calculations and technical judgments remain with the reviewer. All original values, citations, operating conditions, selected options and reviewer corrections remain part of the evidence record.
