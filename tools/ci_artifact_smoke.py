"""Exercise an unpacked release using its actual interpreter and fictional data."""
import argparse
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))


def verify(kind):
    from independent_test import ReleaseClient, pdf_pages
    from openpyxl import load_workbook
    with tempfile.TemporaryDirectory(prefix="procurement-candidate-") as temporary:
        workspace = Path(temporary)
        os.environ["PROCUREMENT_ANALYSIS_CACHE"] = str(workspace / "model")
        client = ReleaseClient(ROOT, workspace / "projects")
        try:
            state = client.get("state")
            assert state["release"] == (ROOT / "VERSION").read_text().strip()
            assert len(client.project["items"]) == 8
            original = client.get("file", id=client.project["imports"][0]["id"])
            assert original == (ROOT / "samples/Alder-Creek-procurement.xlsx").read_bytes()
            book = load_workbook(io.BytesIO(client.get(type="xlsx")))
            try:
                assert book["Procurement log"].max_row == 9
            finally:
                book.close()
            assert pdf_pages(client.get(type="meeting"))
            report = client.get(type="review", item=client.project["items"][0]["id"])
            assert "1300 mm" in " ".join(pdf_pages(report))
            source = next(d for d in client.project["documents"] if d["filename"] == "23-73-00.pdf")
            assert client.get("page", id=source["id"], page=2).startswith(b"\x89PNG")
        finally:
            client.close()
        if kind == "offline":
            from package_analysis import verify_installation
            from tracker.local_model import ModelManager
            verify_installation(ROOT)
            os.environ["PROCUREMENT_TESSERACT"] = str(ROOT / ".runtime/ocr/tesseract.exe")
            os.environ["TESSDATA_PREFIX"] = str(ROOT / ".runtime/ocr")
            manager = ModelManager(workspace / "model")
            manager.install(existing_dir=ROOT / "analysis-assets")
            subprocess.run([sys.executable, "tools/verify_plan_privacy.py", "--with-model",
                            "--model-cache", str(workspace / "model"),
                            "--output", str(workspace / "privacy.json")], cwd=ROOT, check=True)
    print("Candidate installation passed: original import, 8-item XLSX, meeting/review PDFs and source page.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("source", "offline"), required=True)
    verify(parser.parse_args().kind)
