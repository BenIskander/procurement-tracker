"""Release acceptance tests over public HTTP. PDFium and OOXML verify output independently."""
import base64
import csv
import http.client
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlencode
from xml.etree import ElementTree
import zipfile

import pypdfium2 as pdfium
from PIL import Image, ImageChops, ImageStat
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).with_name("fixtures")
SOURCES = ROOT / "samples"


def pdf_pages(raw):
    doc = pdfium.PdfDocument(raw)
    try:
        result = []
        for i in range(len(doc)):
            page = doc[i]
            text = page.get_textpage()
            result.append(text.get_text_bounded())
            text.close()
            page.close()
        return result
    finally:
        doc.close()


def enc(raw):
    return base64.b64encode(raw).decode("ascii")


class ReleaseClient:
    def __init__(self, root, directory):
        self.server = subprocess.Popen([sys.executable, "-B", str(ROOT/"tools/test_server.py"), str(root/"app.py"), "--port","0",
            "--no-browser","--data-dir",str(directory)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env={**os.environ,"PYTHONIOENCODING":"utf-8"}, text=True, encoding="utf-8")
        line = self.server.stdout.readline()
        if "127.0.0.1:" not in line:
            self.close()
            raise ValueError("Application did not start: " + line)
        self.port = int(line.split("127.0.0.1:")[1].strip())
        self.project = self.call("/api/state")["project"]

    def call(self, path, body=None, status=200):
        conn = http.client.HTTPConnection("127.0.0.1",self.port,timeout=30)
        try:
            conn.request("POST" if body is not None else "GET",path,
                         json.dumps(body).encode() if body is not None else None,
                         {"Content-Type":"application/json"} if body is not None else {})
            res = conn.getresponse()
            raw = res.read()
            if res.status != status:
                raise AssertionError((path,res.status,raw[:1000]))
            if res.getheader("Content-Type","").startswith("application/json"):
                return json.loads(raw)
            return raw
        finally:
            conn.close()

    def op(self, op, status=200, **args):
        result = self.call("/api/" + op, dict(projectId=self.project["id"],revision=self.project["revision"]) | args,status)
        if isinstance(result,dict) and "project" in result:
            self.project = result["project"]
        return result

    def get(self, route="export", **query):
        return self.call("/api/" + route + "?" + urlencode(dict(project=self.project["id"]) | query))

    def close(self):
        self.server.stdin.close()
        self.server.wait(timeout=10)
        self.server.stdout.close()


class IndependentWorkflow(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.client = ReleaseClient(ROOT, self.directory.name)
        self.addCleanup(self.client.close)

    def item(self, code):
        return next(i for i in self.client.project["items"] if i["identifier"]==code)

    def test_calendar_and_actuals(self):
        # Jun 1 plus twelve weeks is Aug 24. Back up 1 + 10 + 3 weeks to May 18.
        s=self.item("AHU-01")["schedule"]
        self.assertEqual([s[k] for k in ("latestShipment","latestRelease","latestSubmission","forecast")],
                         ["2026-08-17","2026-06-08","2026-05-18","2026-09-07"])
        self.assertIn("14 calendar day",str(s["flags"]))
        self.assertEqual(self.item("SWG-01")["schedule"]["forecast"],"2026-07-03")  # Jun 1 + 32
        self.assertEqual(self.item("P-02")["schedule"]["forecast"],"2026-06-13")   # May 20 + 24
        self.assertIn("promise",{f["kind"] for f in self.item("LVR-03")["schedule"]["flags"]})
        self.assertFalse(self.item("DR-04")["schedule"]["forecast"])
        self.assertEqual({f["kind"] for f in self.item("EMB-02")["schedule"]["flags"]},{"delivered"})
        self.assertIn("hold",{f["kind"] for f in self.item("FLR-06")["schedule"]["flags"]})
        self.client.op("item-save",item={"id":self.item("P-02")["id"],"released":"2026-05-16"})
        schedule=self.item("P-02")["schedule"]
        self.assertIn("sequence",{f["kind"] for f in schedule["flags"]})
        self.assertFalse(schedule["forecast"])

    def test_import_reconcile_working_days_export(self):
        c=self.client
        c.op("project-new", name="Stone Run Bathhouse",number="SR-009")
        c.op("project-edit",settings={"mode":"working","holidays":["2026-07-03"],"asOf":"2026-06-25","dueSoon":0})
        raw=(FIXTURES/"stone-run-register.csv").read_bytes()
        src=dict(filename="stone-run-register.csv",data=enc(raw))
        preview=c.op("import-preview",**src)
        self.assertEqual(preview["summary"],dict(add=3,change=0,unchanged=0,rejected=2,corrections=1))
        self.assertEqual(c.get("state")["project"]["items"],[])
        c.op("import-apply",status=400,**src)
        c.op("import-apply",accept=True,**src)
        self.assertEqual(c.get("file",id=c.project["imports"][-1]["id"]),raw)
        a,b=self.item("0004"),self.item("0005")
        self.assertNotEqual(a["id"],b["id"])
        self.assertEqual((a["spec"],a["model"]),("02 01 07","007-B"))
        self.assertFalse(b.get("required"))
        # Sun Jul 5 rolls past Sat and the Fri holiday to Thu Jul 2.
        # Ship Wed Jul 1, release Fri Jun 26, submit Wed Jun 24.
        self.assertEqual([a["schedule"][k] for k in ("planningOnsite","latestShipment","latestRelease","latestSubmission")],
                         ["2026-07-02","2026-07-01","2026-06-26","2026-06-24"])
        self.assertEqual(self.item("0006")["schedule"]["latestSubmission"],"2026-07-02")
        c.op("item-save",item={"id":a["id"],"notes":"Keep commissioning witness note"})
        c.op("attachment-add",itemId=a["id"],filename="note.txt",data=enc(b"Field record 19"))
        updated=raw.replace(b"2026-07-05",b"2026-07-06")
        src["data"]=enc(updated)
        change=c.op("import-preview",**src)
        self.assertEqual(change["summary"]["change"],2)
        self.assertEqual(self.item("0004")["required"],"2026-07-05")
        c.op("import-apply",accept=True,**src)
        self.assertEqual(self.item("0004")["notes"],"Keep commissioning witness note")
        self.assertEqual(c.get("file",id=self.item("0004")["attachmentIds"][0]),b"Field record 19")
        stale=c.op("item-save",status=409,revision=1,item={"id":a["id"],"notes":"stale"})
        self.assertIn("error",stale)
        exported=c.get(type="xlsx")
        with zipfile.ZipFile(io.BytesIO(exported)) as book:
            tab=ElementTree.fromstring(book.read("xl/worksheets/sheet1.xml"))
            self.assertFalse(tab.findall(".//{*}f"))
            values=[t.text for t in tab.findall(".//{*}t")]
            self.assertIn("=2+2",values)  # OOXML text cell, no formula element
            self.assertIn("007-B",values)
            self.assertIn("Keep commissioning witness note",values)
            self.assertIn("Working calendar",book.read("xl/worksheets/sheet2.xml").decode())
        csv_text=c.get(type="csv").decode("utf-8-sig")
        self.assertIn("'=2+2",[i["Item description"] for i in csv.DictReader(io.StringIO(csv_text))])
        self.assertIn("2026-07-03",csv_text)

    def test_source_evidence_and_reports(self):
        c=self.client
        air=self.item("AHU-01")["review"]
        self.assertEqual(air["status"],"Discrepancies identified")
        expected={"Supply voltage":"Conflicts","Cabinet width":"Conflicts","Power phase":"Matches",
            "Airflow":"Evidence missing","Freeze-stat":"Evidence missing",
            "Service clearance":"Requires technical review","Listing certificate":"Evidence missing"}
        data={}
        for d in c.project["documents"]:
            raw=c.get("file",id=d["id"])
            self.assertEqual(raw,(SOURCES/d["filename"]).read_bytes())
            data[d["id"]]=pdf_pages(raw)
        self.assertEqual(len(air["findings"]),8)
        self.assertEqual(air["decisions"][0]["decision"],"Accepted deviation")
        self.assertFalse(air["decisions"][0]["recheck"])
        for code in ("AHU-01","P-02"):
            review=self.item(code)["review"]
            citations=[]
            for f in review["findings"]:
                if code=="AHU-01":
                    self.assertTrue(f["result"].startswith(expected[f["key"]]),(f["key"],f["result"]))
                else:
                    self.assertEqual(f["result"],"Matches the checked requirement")
                citations += [f["requirementCitation"],f["productCitation"],*f["relatedCitations"]]
                if f["key"]=="Supply voltage":
                    self.assertIn("208",f["submitted"])
                if f["key"]=="Service clearance":
                    self.assertTrue(f["relatedCitations"])
            citations += [d["citation"] for d in review["decisions"]]
            for cite in filter(None,citations):
                text=data[cite["documentId"]][cite["page"]-1]
                self.assertIn(cite["excerpt"],text)
        self.assertEqual(self.item("P-02")["review"]["status"],"No discrepancy found in checked characteristics")
        report=" ".join(" ".join(pdf_pages(c.get(type="review",item=self.item("AHU-01")["id"]))).split())
        for term in ("480 V","208 V","1300 mm","AD-003","Mira Cole","RFI-019","p. 1","Cabinet width","FS-2"):
            self.assertIn(term,report)
        meeting=" ".join(" ".join(pdf_pages(c.get(type="meeting",supplier="Cairn Airworks"))).split())
        for term in ("AHU-01","2026-06-01","2026-05-18","Sequential","Cairn Airworks"):
            self.assertIn(term,meeting)
        self.assertNotIn("SWG-01",meeting)

    def test_revision_model_recheck_and_unreadable(self):
        c=self.client
        air=self.item("AHU-01")["id"]
        old=next(d for d in c.project["documents"] if d["filename"]=="AHU-01-submittal.pdf")
        new=(SOURCES/"AHU-01-submittal-B.pdf").read_bytes()
        c.op("document-add",title=old["title"],documentRevision="B",kind="Submittal",itemId=air,data=enc(new),filename="revision-B.pdf")
        c.op("document-active",documentId=old["id"],active=False)
        self.assertEqual(c.get("file",id=old["id"]),(SOURCES/old["filename"]).read_bytes())
        self.assertTrue(self.item("AHU-01")["review"]["decisions"][0]["recheck"])
        voltage=next(f for f in self.item("AHU-01")["review"]["findings"] if f["key"]=="Supply voltage")
        self.assertEqual(voltage["result"],"Evidence missing")
        # Changing the suffix invalidates the independently matched pump record.
        c.op("item-save",item={"id":self.item("P-02")["id"],"model":"NC-050-C"})
        fs=self.item("P-02")["review"]["findings"]
        self.assertTrue(all(f["recheck"] and f["result"]=="Evidence missing" for f in fs))
        self.assertFalse(self.item("AHU-01").get("released"))
        buf=io.BytesIO()
        sheet=Canvas(buf,invariant=True)
        sheet.rect(190,190,6,3,fill=1)
        sheet.showPage()
        sheet.save()
        c.op("document-add",itemId=air,title="Unreadable equipment label",documentRevision="1",kind="Manufacturer data",data=enc(buf.getvalue()))
        self.assertTrue(any("Unreadable equipment label" in msg for msg in self.item("AHU-01")["review"]["unresolved"]))

    def test_recovery_and_old_format(self):
        c=self.client
        backup=c.get(type="backup")
        c.op("restore",backup=backup,status=400)
        c.op("restore",backup=backup,confirm=True)
        self.assertNotEqual(c.project["id"],backup["id"])
        self.assertEqual(c.get(type="backup")["documents"],backup["documents"])
        self.assertEqual(c.project["decisions"],backup["decisions"])
        self.assertFalse(self.item("AHU-01")["review"]["decisions"][0]["recheck"])
        v1=json.loads((SOURCES/"project-v1.json").read_text(encoding="utf-8"))
        c.op("restore",backup=v1,confirm=True)
        self.assertEqual(c.project["version"],2)
        self.assertEqual(c.project["requirements"],[])
        self.assertEqual(c.get("file",id=v1["imports"][0]["id"]),base64.b64decode(v1["imports"][0]["data"]))
        self.assertEqual([i["id"] for i in c.project["items"]],[i["id"] for i in v1["items"]])

    def test_citation_page_image_agrees_with_original_second_page(self):
        c=self.client
        spec=next(d for d in c.project["documents"] if d["filename"]=="23-73-00.pdf")
        raw=c.get("page",id=spec["id"],page=2)
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
        def thumbnail(im):
            return im.convert("L").resize((180,232),Image.Resampling.LANCZOS)
        actual=thumbnail(Image.open(io.BytesIO(raw)))
        original=pdfium.PdfDocument((SOURCES/spec["filename"]).read_bytes())
        differences=[]
        try:
            for idx in range(2):
                page=original[idx]
                bitmap=page.render(scale=1.5)
                reference=thumbnail(bitmap.to_pil())
                differences.append(ImageStat.Stat(ImageChops.difference(reference,actual)).mean[0])
                bitmap.close()
                page.close()
        finally:
            original.close()
        self.assertLess(differences[1],differences[0]/3)

    def test_reimport_preserves_review_and_attachment(self):
        c = self.client
        item = self.item("AHU-01")
        before = item["review"]
        c.op("attachment-add",itemId=item["id"],filename="witness.txt",data=enc(b"Preserve this file"))
        raw = b"Item ID,Required onsite date,Notes\nAHU-01,2026-08-27,Workbook note\n"
        src = dict(filename="revised-date.csv",data=enc(raw))
        self.assertEqual(c.op("import-preview",**src)["summary"]["change"],1)
        c.op("import-apply",accept=True,**src)
        after = self.item("AHU-01")
        self.assertEqual(after["notes"],item["notes"])
        self.assertEqual(after["documentIds"],item["documentIds"])
        self.assertEqual(after["required"],"2026-08-27")
        self.assertEqual(after["review"]["decisions"],before["decisions"])
        self.assertEqual(after["review"]["fingerprint"],before["fingerprint"])
        self.assertEqual(c.get("file",id=after["attachmentIds"][0]),b"Preserve this file")

    def test_capacity_and_dimension_of_same_proposed_equal(self):
        c = self.client
        c.op("project-new",name="Riverbed Fan Annex")
        c.op("item-save",item={"identifier":"F-07","description":"Proposed supply fan equal","model":"ARC-475-X"})
        iid = self.item("F-07")["id"]
        sources = [
            ("Specification","requirements",["Required capacity: 980 cfm at 1 in. w.g.","Maximum overall depth: 520 mm."]),
            ("Submittal","characteristics",["ARC-475-X capacity: 980 cfm at 1 in. w.g.","ARC-475-X overall depth: 540 mm."])]
        for kind,collection,lines in sources:
            buf = io.BytesIO()
            doc = Canvas(buf,invariant=True)
            for i,line in enumerate(lines):
                doc.drawString(40,740-i*35,line)
            doc.showPage()
            doc.save()
            c.op("document-add",title=kind+" fan record",documentRevision="C",kind=kind,itemId=iid,data=enc(buf.getvalue()))
        # Set the complete applicable revision scope before recording comparisons.
        for kind,collection,lines in sources:
            did=next(d["id"] for d in c.project["documents"] if d["kind"]==kind)
            for i,(key,val,unit,condition) in enumerate([("Capacity","980","cfm","1 in. w.g."),
                    ("Overall depth","520" if collection=="requirements" else "540","mm","")]):
                evidence=dict(key=key,value=val,unit=unit,condition=condition,citation=dict(documentId=did,page=1,excerpt=lines[i]))
                if collection=="requirements":
                    evidence.update(operator="min" if i==0 else "max",performance=i==0)
                else:
                    evidence.update(model="ARC-475-X",selected=True)
                c.op("evidence-save",collection=collection,itemId=iid,evidence=evidence)
        r=self.item("F-07")["review"]
        self.assertEqual(r["status"],"Discrepancies identified")
        self.assertEqual({f["key"]:f["result"] for f in r["findings"]},
                         {"Capacity":"Matches the checked requirement","Overall depth":"Conflicts with the requirement"})
        self.assertFalse(self.item("F-07").get("approved"))
        self.assertFalse(self.item("F-07").get("released"))


if __name__=="__main__":
    unittest.main()
