# Local analysis components

Qwen3-VL-2B-Instruct and its official GGUF conversion are from the Qwen team under Apache-2.0. The selected language and vision components use the immutable revision and SHA-256 entries in config/model-manifest.json. The license is included here. [Official weights](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF)

llama.cpp is Copyright (c) 2023-2026 the llama.cpp contributors, under MIT. The CPU runtime also includes LLVM OpenMP under the LLVM license, reproduced in LICENSE-LLVM-OpenMP. [Pinned release](https://github.com/ggml-org/llama.cpp/releases/tag/b13399)

The standalone Tesseract 5.5.4 executable is distributed by cyanfish/naps2-tesseract under Apache-2.0. The source revision and its reproducible build recipe are linked below. The offline package includes that standalone executable. Its linked image libraries include Leptonica, libjpeg-turbo, libpng, libtiff, zlib, libwebp, OpenJPEG and giflib. Their notices are reproduced here. This software is based in part on the work of the Independent JPEG Group. [Tesseract build and source](https://github.com/cyanfish/naps2-tesseract/tree/638c2e40b54eb2b30b00898e12a514448462da63)

The English traineddata is from tesseract-ocr/tessdata_fast, under Apache-2.0, pinned at revision 87416418657359cb625c412a48b6e1d6d41c29bd. [Language data](https://github.com/tesseract-ocr/tessdata_fast/tree/87416418657359cb625c412a48b6e1d6d41c29bd)

The complete offline package contains CPython 3.12.10's unmodified Windows embeddable runtime plus its Python license and the existing seven-library Python dependency kit with all of its notices. The python312._pth file is adjusted to load the bundled application and libraries. [Python distribution](https://www.python.org/downloads/release/python-31210/)

The Microsoft Visual C++ 2015-2022 x64 Redistributable 14.44.35211.0 installer is Copyright (c) Microsoft Corporation. It is included unmodified and has a valid Microsoft Authenticode signature. Its SHA-256 is pinned in the manifest. Microsoft's installer supplies the applicable license terms and may require local administrator credentials. [Microsoft runtime license terms](https://visualstudio.microsoft.com/license-terms/vs2022-cruntime/)
