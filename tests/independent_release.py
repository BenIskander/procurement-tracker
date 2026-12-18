"""Run after building both release archives: python tests/independent_release.py"""
import io
import tempfile
from pathlib import Path
from xml.etree import ElementTree
import zipfile

from independent_test import ReleaseClient, pdf_pages, ROOT


def check(version, parent):
    stem = "procurement-tracker-" + version
    with zipfile.ZipFile(ROOT/"releases"/(stem+".zip")) as archive:
        assert archive.testzip() is None
        archive.extractall(parent)
    root=parent/stem
    assert (root/"VERSION").read_text().strip()==version
    c=ReleaseClient(root,parent/(stem+"-data"))
    try:
        state=c.get("state")
        assert state["release"]==version and len(c.project["items"])==8
        assert b"Procurement Tracker" in c.call("/")
        original=c.get("file",id=c.project["imports"][0]["id"])
        assert original==(root/"samples"/"Alder-Creek-procurement.xlsx").read_bytes()
        with zipfile.ZipFile(io.BytesIO(c.get(type="xlsx"))) as book:
            rows=ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
            assert len(rows.findall(".//{*}row"))==9
        assert "2026-05-18" in " ".join(pdf_pages(c.get(type="meeting")))
        is_review=version=="0.2.0"
        assert ("review" in c.project["items"][0])==is_review
        if is_review:
            pdf=" ".join(pdf_pages(c.get(type="review",item=c.project["items"][0]["id"])))
            assert "Mira Cole" in pdf and "1300 mm" in pdf
            record=next(d for d in c.project["documents"] if d["filename"]=="23-73-00.pdf")
            assert c.get("page",id=record["id"],page=2).startswith(b"\x89PNG")
            assert len(pdf_pages((root/"samples/reports/AHU-01-submittal-review.pdf").read_bytes()))==2
        assert len(pdf_pages((root/"samples/reports/procurement-meeting.pdf").read_bytes())) >= 1
        print(stem,"PASS: extracted, started, source bytes, 8-item XLSX, meeting PDF",
              "and review PDF, page PNG" if is_review else "")
        return c.get(type="backup")
    finally:
        c.close()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        backup=check("0.1.0",root)
        check("0.2.0",root)
        c=ReleaseClient(root/"procurement-tracker-0.2.0",root/"final-migration")
        try:
            c.op("restore",backup=backup,confirm=True)
            assert c.project["version"]==2
            assert [x["id"] for x in c.project["items"]]==[x["id"] for x in backup["items"]]
            assert c.get(type="backup")["imports"]==backup["imports"]
            print("PASS: actual v0.1.0 backup migrated through v0.2.0 restore")
        finally:
            c.close()
