"""Fictional round trips through the source index and review API."""
import base64
import io
import tempfile
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from PIL import Image, ImageDraw
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from tracker import review


def pdf_pages(*pages, scan=False):
    stream = io.BytesIO()
    pdf = Canvas(stream)
    for line in pages:
        if scan:
            image = Image.new("RGB",(1200,180),"white")
            ImageDraw.Draw(image).text((20,30),line,fill="black",font_size=70)
            pdf.drawImage(ImageReader(image),40,500,width=500,height=75)
        else:
            pdf.drawString(72,700,line)
        pdf.showPage()
    pdf.save()
    return stream.getvalue()


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.item = {"id":"i","model":"BV-42A","manufacturer":"Fiction Forge",
                     "options":"R2, EX","documentIds":[]}
        self.p = {"items":[self.item],"documents":[],"requirements":[],"characteristics":[],"decisions":[]}
        self.spec = self.doc("Specification", "Basis of design", "A",
                             ["Verify operating point.", "Voltage: 480 V. Width: 30 in. Tolerance: 0.5 in."])
        self.sub = self.doc("Submittal", "Selected BV-42A", "A",
                            ["Selected BV-42A EX.", "Voltage: 208 V. Width: 762 mm. Finish: blue."])
        self.rc = {"documentId":self.spec,"page":2,"excerpt":"Voltage: 480 V."}
        self.pc = {"documentId":self.sub,"page":2,"excerpt":"Voltage: 208 V."}

    def doc(self,kind,title,revision,lines):
        review.mutate(self.p,"document-add",
                      {"title":title,"kind":kind,"documentRevision":revision,"itemId":"i","filename":"test.pdf",
                       "data":base64.b64encode(pdf_pages(*lines)).decode()})
        return self.p["documents"][-1]["id"]

    def record(self,req=True,**kw):
        values=({"operator":"eq","citation":self.rc,"value":"480"} if req else
                {"selected":True,"model":"BV-42A","citation":self.pc,"value":"208"})
        coll="requirements" if req else "characteristics"
        review.mutate(self.p,"evidence-save",
                      {"itemId":"i","collection":coll,"evidence":{"key":"Voltage","unit":"V",**values,**kw}})
        return self.p[coll][-1]

    def view(self):
        return review.review_item(self.p,self.item)

    def test_wrong_voltage_with_openable_page(self):
        self.record()
        self.record(False)
        r=self.view()
        self.assertEqual(r["status"],"Discrepancies identified")
        f=r["findings"][0]
        self.assertEqual(f["result"],review.CONFLICT)
        self.assertEqual(f["productCitation"]["page"],2)
        self.assertEqual(f["requirementCitation"]["excerpt"],"Voltage: 480 V.")
        self.assertTrue(f["clarification"])

    def test_rendered_citation_pages(self):
        raw = pdf_pages("Page A / project plan", "Page B / revised product detail")
        first, second = (review.render_page(raw, n) for n in (1, "2"))
        self.assertNotEqual(first, second)
        for png in (first, second):
            with Image.open(io.BytesIO(png)) as image:
                self.assertEqual(image.format, "PNG")
                self.assertLessEqual(max(image.size), 1600)
                self.assertNotEqual(image.convert("L").getextrema(), (255, 255))
        for bad in ("-1", 0, 3, "1.2", True):
            with self.assertRaises(ValueError):
                review.render_page(raw, bad)
        with self.assertRaises(ValueError):
            review.render_page(b"unreadable", 1)

    def test_upload_separates_document_label_from_project_revision(self):
        from app import Application, Conflict
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
            app=Application(tmp)
            cleanup.callback(app.store.lease.close)
            project=app.get("/api/state",{})["project"]
            upload={"projectId":project["id"],"revision":project["revision"],
                    "title":"Fictional revised schedule","documentRevision":"B","kind":"Drawing",
                    "data":base64.b64encode(pdf_pages("Revision B")).decode(),"filename":"b.pdf"}
            updated=app.post("document-add",upload)["project"]
            self.assertEqual(updated["documents"][-1]["revision"],"B")
            self.assertGreater(updated["revision"],upload["revision"])
            with self.assertRaises(Conflict):
                app.post("document-add",upload)
            upload.update(revision=updated["revision"])
            del upload["documentRevision"]
            with self.assertRaisesRegex(ValueError,"revision"):
                app.post("document-add",upload)

    def test_compatible_units(self):
        self.record(key="Width",value="30",unit="in",citation={**self.rc,"excerpt":"Width: 30 in."})
        self.record(False,key="Width",value="762",unit="mm",citation={**self.pc,"excerpt":"Width: 762 mm."})
        self.assertEqual(self.view()["status"],"No discrepancy found in checked characteristics")
        self.assertFalse(self.view()["decisions"])

    def test_tolerance_and_unknown_units(self):
        r={"value":"30","unit":"in","key":"Width","operator":"max","tolerance":"0.5","toleranceCitation":self.rc}
        self.assertEqual(review._compare(r,{"value":"30.2","unit":"in"})[0],review.MATCH)
        self.assertEqual(review._compare(r,{"value":"30.6","unit":"in"})[0],review.CONFLICT)
        self.assertEqual(review._compare(r,{"value":"30","unit":"A"})[0],review.TECH)
        r.pop("toleranceCitation")
        self.assertEqual(review._compare(r,{"value":"30.1","unit":"in"})[0],review.TECH)

    def test_unselected_option_and_model_suffix(self):
        self.record()
        c=self.record(False,option="EX2")
        self.assertEqual(self.view()["findings"][0]["result"],review.MISSING)
        c.update(option="EX",selected=False)
        self.assertEqual(self.view()["findings"][0]["result"],review.MISSING)
        c.update(selected=True,model="BV-42B")
        self.assertEqual(self.view()["findings"][0]["result"],review.MISSING)

    def test_changed_model_requires_recheck_even_if_other_suffix_has_evidence(self):
        r=self.record(key="Width",value="30",unit="in",citation={**self.rc,"excerpt":"Width: 30 in."})
        for suffix in ("A","B"):
            self.record(False,key="Width",model="BV-42"+suffix,value="762",unit="mm",
                        citation={**self.pc,"excerpt":"Width: 762 mm."})
        self.assertEqual(self.view()["findings"][0]["result"],review.MATCH)
        self.item["model"]="BV-42B"
        self.assertEqual(self.view()["findings"][0]["result"],review.TECH)
        self.assertTrue(self.view()["findings"][0]["recheck"])
        review.mutate(self.p,"evidence-save",{"itemId":"i","collection":"requirements","evidence":r})
        self.assertEqual(self.view()["findings"][0]["result"],review.MATCH)

    def test_statements_conditions_and_judgment(self):
        self.record(performance=True)
        c=self.record(False,statement=True)
        self.assertEqual(self.view()["findings"][0]["result"],review.TECH)
        c.update(statement=False,condition="100 Pa")
        self.assertEqual(self.view()["findings"][0]["result"],review.MISSING)
        self.p["requirements"][0].update(condition="120 Pa")
        self.assertEqual(self.view()["findings"][0]["result"],review.TECH)
        self.p["requirements"][0].update(operator="technical",condition="100 Pa")
        self.assertEqual(self.view()["findings"][0]["result"],review.TECH)

    def test_conflict_between_sources(self):
        draw=self.doc("Drawing","Fictional one-line","B",["Voltage: 208 V."])
        self.record()
        self.record(value="208",citation={"documentId":draw,"page":1,"excerpt":"Voltage: 208 V."})
        self.record(False)
        for f in self.view()["findings"]:
            self.assertEqual(f["result"],review.TECH)
            self.assertIn("conflict",f["explanation"])
            self.assertEqual(len(f["relatedCitations"]),1)

    def test_revision_and_acceptance(self):
        self.record()
        self.record(False)
        deviation=self.doc("Accepted deviation","Fictional deviation","1",["Approved change to 208 V."])
        d={"itemId":"i","date":"2026-03-04","reviewer":"Val Reed","decision":"Accepted deviation",
           "explanation":"208 V of this configuration accepted per deviation.",
           "citation":{"documentId":deviation,"page":1,"excerpt":"Approved change to 208 V."}}
        review.mutate(self.p,"decision-add",d)
        self.assertFalse(self.view()["decisions"][0]["recheck"])
        self.assertEqual(self.view()["status"],"Discrepancies identified")
        self.assertNotIn("released",self.item)
        self.item["model"]="BV-42B"
        self.assertTrue(self.view()["decisions"][0]["recheck"])
        self.assertTrue(self.view()["findings"][0]["recheck"])
        self.item["model"]="BV-42A"
        review.mutate(self.p,"document-active",{"documentId":self.spec,"active":False})
        self.assertTrue(self.view()["decisions"][0]["recheck"])
        self.assertEqual(self.view()["findings"][0]["result"],review.MISSING)

    def test_rejects_invented_or_off_page_citations(self):
        for c in ({**self.rc,"page":1},{**self.rc,"excerpt":"Invented text"}):
            with self.assertRaisesRegex(ValueError,"verbatim"):
                self.record(citation=c)
        with self.assertRaises(ValueError):
            self.record(citation=self.pc)

    def test_scan_fallback(self):
        pdf=pdf_pages("VOLTAGE 208 V",scan=True)
        self.assertEqual(review.extract_pages(pdf)[0]["method"],"Unreadable")
        with patch.object(review,"_ocr_paths",return_value=(None,None)):
            self.assertEqual(review.extract_pages(pdf,True)[0]["method"],"OCR unavailable")

    def test_local_ocr_when_installed(self):
        if not review._ocr_paths()[0]:
            self.skipTest("Optional local Tesseract is unavailable")
        try:
            import pypdfium2
        except ImportError:
            self.skipTest("Optional local renderer unavailable")
        page=review.extract_pages(pdf_pages("VOLTAGE 208 V",scan=True),True)[0]
        self.assertEqual(page["method"],"Local OCR • verify")
        self.assertIn("208",page["text"])

if __name__=="__main__":
    unittest.main()

