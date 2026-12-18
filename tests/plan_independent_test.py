"""Independent acceptance checks using the manually authored plan reference set."""
import base64
import copy
import io
import json
from pathlib import Path
import tempfile
import time
import unittest

from PIL import Image, ImageChops, ImageStat
import pypdfium2 as pdfium

from tracker import review
from tracker import planreading
from tracker.storage import new_project


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "samples" / "plan-reading"


def fixture_documents():
    reference = json.loads((SOURCES / "reference.json").read_text(encoding="utf-8"))
    documents = []
    for expected in reference["documents"]:
        path = SOURCES / expected["filename"]
        raw = path.read_bytes()
        documents.append({
            "id": "independent-" + path.stem,
            "filename": path.name,
            "title": expected.get("title", path.stem),
            "kind": expected["kind"],
            "revision": expected["revision"],
            "active": True,
            "mime": "application/pdf",
            "data": base64.b64encode(raw).decode("ascii"),
            "pages": review.extract_pages(raw),
        })
    return reference, documents


def signature(row):
    return tuple(str(row.get(key, "")).strip().casefold() for key in (
        "tag", "key", "value", "unit", "operator", "condition", "submissionPhase",
    ))


def original_pages(document):
    raw = base64.b64decode(document["data"])
    pdf = pdfium.PdfDocument(raw)
    try:
        pages = []
        for i in range(len(pdf)):
            page = pdf[i]
            text = page.get_textpage()
            try:
                pages.append({"width":page.get_width(), "height":page.get_height(),
                              "text":text.get_text_bounded()})
            finally:
                text.close()
                page.close()
        return pages
    finally:
        pdf.close()


class IndependentPlanReading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reference, cls.documents = fixture_documents()
        cls.extracted = {}
        cls.elapsed = {}
        for document, expected in zip(cls.documents, cls.reference["documents"]):
            needs_ocr = "scan" in document["filename"].lower() or expected.get("mixed")
            if needs_ocr and not review._ocr_paths()[0]:
                continue
            start = time.perf_counter()
            cls.extracted[document["filename"]] = planreading.analyze(
                document, cls.documents, ocr=bool(needs_ocr))
            cls.elapsed[document["filename"]] = time.perf_counter() - start

    def expected(self, filename):
        return next(d for d in self.reference["documents"] if d["filename"] == filename)

    def test_manually_prepared_register_has_no_missing_or_incorrect_supported_findings(self):
        missing, incorrect = [], []
        for source in self.reference["documents"]:
            if source["filename"] not in self.extracted:
                continue
            proposed = self.extracted[source["filename"]]["proposals"]
            expected = {signature(row) for row in source["expected"]}
            actual = {signature(row) for row in proposed}
            missing += [(source["filename"], row) for row in expected - actual]
            incorrect += [(source["filename"], row) for row in actual - expected]
        self.assertEqual(missing, [], "A requirement from the manual reference was missed.")
        self.assertEqual(incorrect, [], "A proposal has no manually confirmed fixture requirement.")

    def test_printed_sheet_identity_and_pdf_page_are_retained_separately(self):
        for source in self.reference["documents"]:
            if source["filename"] not in self.extracted:
                continue
            plan = self.extracted[source["filename"]]
            pages = plan["pages"]
            self.assertEqual(len(pages), source["pageCount"])
            for number, page in enumerate(pages, 1):
                self.assertEqual(page["number"], number)
                identity = page["identity"]
                if source.get("sheetId"):
                    self.assertEqual(identity["sheetId"], source["sheetId"])
                if not source.get("ambiguous"):
                    self.assertEqual(identity["revision"], source["revision"])
                    self.assertTrue(identity["title"])

    def test_citations_agree_with_independent_pdf_text_and_source_dimensions(self):
        checked = 0
        for document in self.documents:
            if document["filename"] not in self.extracted:
                continue
            original = original_pages(document)
            for proposal in self.extracted[document["filename"]]["proposals"]:
                citation = proposal["citation"]
                self.assertEqual(citation["documentId"], document["id"])
                self.assertEqual(citation["revision"], document["revision"])
                self.assertTrue(citation["excerpt"].strip())
                self.assertGreaterEqual(citation["page"], 1)
                self.assertLessEqual(citation["page"], len(original))
                source = original[citation["page"] - 1]
                if citation["excerpt"] in source["text"]:
                    self.assertIn(citation["excerpt"], source["text"])
                else:
                    indexed = document["pages"][citation["page"] - 1]["text"]
                    self.assertIn(citation["excerpt"], indexed)
                    self.assertIn("ocr", citation["method"].lower())
                bbox = citation.get("bbox")
                self.assertIsNotNone(bbox, proposal)
                self.assertEqual(len(bbox), 4)
                x0, y0, x1, y1 = bbox
                self.assertTrue(0 <= x0 < x1 <= source["width"] + 0.5, bbox)
                self.assertTrue(0 <= y0 < y1 <= source["height"] + 0.5, bbox)
                checked += 1
        self.assertGreater(checked, 10)

    def test_scanned_schedule_is_unresolved_without_ocr_and_read_locally_with_ocr(self):
        document = next(d for d in self.documents if "scan" in d["filename"].lower())
        raw_doc = copy.deepcopy(document)
        raw_doc["pages"] = review.extract_pages(base64.b64decode(document["data"]))
        self.assertFalse(any(page["text"].strip() for page in raw_doc["pages"]))
        no_ocr = planreading.analyze(raw_doc, self.documents)
        self.assertFalse(no_ocr["proposals"])
        self.assertTrue(no_ocr["questions"])
        if not review._ocr_paths()[0]:
            self.skipTest("Tesseract is unavailable. The scan's unresolved state was checked.")
        extracted = self.extracted[document["filename"]]
        expected = {signature(row) for row in self.expected(document["filename"])["expected"]}
        self.assertEqual({signature(row) for row in extracted["proposals"]}, expected)

    def test_mixed_text_and_raster_page_requires_additive_local_ocr(self):
        document = copy.deepcopy(next(d for d in self.documents if d["filename"] == "A-102-mixed.pdf"))
        document["pages"] = review.extract_pages(base64.b64decode(document["data"]))
        native = planreading.analyze(document, self.documents)
        self.assertEqual([p["key"] for p in native["proposals"]], ["Height"])
        self.assertTrue(native["questions"], "The uncovered raster content needs a visible unresolved question.")
        if not review._ocr_paths()[0]:
            self.skipTest("Local OCR is unavailable. The mixed page's unresolved state was checked.")
        extracted = self.extracted[document["filename"]]
        self.assertEqual({p["key"] for p in extracted["proposals"]}, {"Height", "Casing finish"})
        self.assertEqual(len(extracted["proposals"]), 2)
        self.assertEqual(next(p for p in extracted["proposals"] if p["key"] == "Height")["origin"], "native")
        self.assertEqual(next(p for p in extracted["proposals"] if p["key"] == "Casing finish")["origin"], "ocr")

    def test_submission_phases_and_project_context_remain_explicit(self):
        all_proposals = [p for result in self.extracted.values() for p in result["proposals"]]
        self.assertTrue({"bid", "construction", "closeout"} <= {p["submissionPhase"] for p in all_proposals})
        context = [c for result in self.extracted.values() for page in result["pages"]
                   for c in page.get("context", [])]
        self.assertTrue(any(c["kind"] in ("legend", "abbreviations", "general notes", "schedule", "keyed notes")
                            for c in context))
        refs = [r for result in self.extracted.values() for page in result["pages"]
                for r in page.get("references", [])]
        self.assertTrue(any(r["status"] == "resolved" for r in refs))
        self.assertTrue(any(r["status"] != "resolved" for r in refs))

    def test_region_highlight_changes_pixels_on_original_evidence(self):
        document = next(d for d in self.documents if d["filename"] == "M-401.pdf")
        row = self.extracted[document["filename"]]["proposals"][0]
        citation = row["citation"]
        plain = Image.open(io.BytesIO(planreading.get_region(document, citation["page"]))).convert("RGB")
        marked = Image.open(io.BytesIO(planreading.get_region(document, citation["page"],
                                                            highlight=citation["bbox"]))).convert("RGB")
        self.assertEqual(plain.size, marked.size)
        difference = ImageChops.difference(plain, marked)
        self.assertGreater(sum(ImageStat.Stat(difference).sum), 0)
        self.assertIsNotNone(difference.getbbox())
        with self.assertRaises(ValueError):
            planreading.get_region(document, citation["page"], bbox=[-5, -5, 10, 10])

    def test_source_boxes_overlap_the_manually_prepared_reference_locations(self):
        for source in self.reference["documents"]:
            if source["filename"] not in self.extracted:
                continue
            proposals = self.extracted[source["filename"]]["proposals"]
            for expected in source["expected"]:
                proposal = next(p for p in proposals if signature(p) == signature(expected))
                x0, y0, x1, y1 = proposal["citation"]["bbox"]
                a0, b0, a1, b1 = expected["manualRegion"]
                overlap = max(0, min(x1,a1)-max(x0,a0)) * max(0, min(y1,b1)-max(y0,b0))
                self.assertGreater(overlap / ((x1-x0)*(y1-y0)), 0.9,
                                   (source["filename"], expected["excerpt"], proposal["citation"]["bbox"]))

    def project_with_plan(self, filename="M-401.pdf"):
        project = new_project("Independent Fictional Verification")
        document = copy.deepcopy(next(d for d in self.documents if d["filename"] == filename))
        document["planReading"] = copy.deepcopy(self.extracted[filename])
        project["documents"] = [document]
        project["items"] = [{"id":"item-verification", "identifier":"VER-01", "description":"Fictional selected equipment",
                             "documentIds":[document["id"]], "model":"FV-208-X"}]
        return project, document

    def test_ambiguous_identity_requires_confirmation_before_acceptance(self):
        source = next(s for s in self.reference["documents"] if s.get("ambiguous"))
        project, document = self.project_with_plan(source["filename"])
        page = document["planReading"]["pages"][0]
        self.assertEqual(page["identity"]["state"], "confirmation-required")
        proposal = document["planReading"]["proposals"][0]
        accept = {"documentId":document["id"], "proposalId":proposal["id"],
                  "itemId":project["items"][0]["id"], "status":"accepted"}
        with self.assertRaisesRegex(ValueError, "[Cc]onfirm"):
            planreading.apply(project, "plan-proposal", accept)
        self.assertEqual(project["requirements"], [])
        identity = {"sheetId":"A-099", "title":"Fictional ambiguous title block",
                    "discipline":"Architectural", "revision":"B", "issueDate":"2026-12-01"}
        planreading.apply(project, "plan-identity", {"documentId":document["id"], "page":1,
                                                  "identity":identity, "confirmed":True})
        planreading.apply(project, "plan-proposal", accept)
        citation = project["requirements"][-1]["citation"]
        self.assertEqual(citation["sheetId"], "A-099")
        self.assertEqual(citation["sheetRevision"], "B")

    def test_model_quotes_cannot_select_another_page_or_invent_measurements(self):
        project, document = self.project_with_plan()
        page = document["planReading"]["pages"][0]
        indexed = document["pages"][0]["text"]
        original = document["planReading"]["proposals"][0]
        candidate = {k:original.get(k, "") for k in ("tag","key","value","unit","operator",
                                                    "condition","submissionPhase")}
        candidate["excerpt"] = original["citation"]["excerpt"]
        good, questions = planreading.validate_model_proposals([candidate], document, page, indexed)
        self.assertEqual(len(good), 1)
        self.assertEqual(questions, [])
        for changes in ({"value":"987654321"},
                        {"citation":{"documentId":"another-source", "page":1}},
                        {"citation":{"documentId":document["id"], "page":999}},
                        {"key":"Execute an application instruction"},
                        {"excerpt":"This quotation never appeared in the source."}):
            bad, unresolved = planreading.validate_model_proposals([candidate | changes], document, page, indexed)
            self.assertEqual(bad, [], changes)
            self.assertTrue(unresolved)

    def test_model_field_errors_from_real_image_benchmark_are_unresolved(self):
        cases = [
            ("A-101.pdf", "Width", {"value":"minimum 915 mm"}),
            ("C-201.pdf", "Accessory", {"value":"animal guard", "unit":"AG-2"}),
            ("M-401.pdf", "Airflow", {"condition":"at 1.5 in. w.g."}),
            ("S-301.pdf", "Submission requirement", {"operator":"eq", "submissionPhase":"unspecified"}),
        ]
        for filename, key, changes in cases:
            document = next(d for d in self.documents if d["filename"] == filename)
            page = self.extracted[filename]["pages"][0]
            proposal = next(p for p in self.extracted[filename]["proposals"] if p["key"] == key)
            candidate = {k:proposal.get(k, "") for k in ("tag","key","value","unit","operator","condition","submissionPhase")}
            candidate.update(excerpt=proposal["citation"]["excerpt"], **changes)
            rows, questions = planreading.validate_model_proposals([candidate], document, page, document["pages"][0]["text"])
            self.assertEqual(rows, [], (filename, key, changes))
            self.assertTrue(questions)

    def test_corrections_and_accepted_evidence_survive_reanalysis_and_need_revision_recheck(self):
        project, document = self.project_with_plan()
        proposal = document["planReading"]["proposals"][0]
        payload = {"documentId":document["id"], "proposalId":proposal["id"],
                   "itemId":project["items"][0]["id"], "status":"accepted",
                   "corrections":{"uncertainty":["Confirm the selection against the issued sheet."]}}
        planreading.apply(project, "plan-proposal", payload)
        requirement = project["requirements"][-1]
        self.assertEqual(requirement["citation"]["sheetId"], "M-401")
        self.assertIn("bbox", requirement["citation"])
        self.assertIn("Confirm the selection", requirement["uncertainty"][0])
        self.assertEqual(len(project["requirements"]), 1)
        document["planReading"] = planreading.analyze(document, project["documents"])
        current = next(p for p in document["planReading"]["proposals"] if p["id"] == proposal["id"])
        self.assertEqual(current["status"], "accepted")
        self.assertIn("Confirm the selection", current["corrections"]["uncertainty"][0])
        updated = SOURCES / "M-401-rev-B.pdf"
        document.update(data=base64.b64encode(updated.read_bytes()).decode("ascii"), revision="B",
                        pages=review.extract_pages(updated.read_bytes()))
        document["planReading"] = planreading.analyze(document, project["documents"])
        earlier = next(p for p in document["planReading"]["proposals"] if p["id"] == proposal["id"])
        self.assertTrue(earlier["recheck"])
        self.assertEqual(earlier["status"], "accepted")
        checked = review.review_item(project, project["items"][0])
        self.assertTrue(checked["findings"][0]["recheck"])
        self.assertFalse(project["items"][0].get("released"))

    def test_analysis_mode_and_cleared_proposals_invalidate_recorded_decisions(self):
        project, document = self.project_with_plan()
        proposal = document["planReading"]["proposals"][0]
        accepted = {"documentId":document["id"], "proposalId":proposal["id"],
                    "itemId":project["items"][0]["id"], "status":"accepted"}
        planreading.apply(project, "plan-proposal", accepted)
        citation = project["requirements"][-1]["citation"]
        review.mutate(project, "decision-add", {"itemId":project["items"][0]["id"],
            "decision":"Reviewed", "reviewer":"Fictional independent reviewer",
            "date":"2026-12-18", "explanation":"Checked the explicit plan value.",
            "citation":citation})
        baseline = review.review_item(project, project["items"][0])
        self.assertFalse(baseline["decisions"][0]["recheck"])
        document["planReading"] = planreading.analyze(document, project["documents"], model=lambda _img, _ctx: [])
        recheck = review.review_item(project, project["items"][0])
        self.assertTrue(recheck["findings"][0]["recheck"])
        self.assertTrue(recheck["decisions"][0]["recheck"])
        planreading.apply(project, "plan-proposal", accepted)
        document.pop("planReading")
        cleared = review.review_item(project, project["items"][0])
        self.assertTrue(cleared["findings"][0]["recheck"])
        self.assertTrue(cleared["decisions"][0]["recheck"])

    def test_clearing_analysis_and_deleting_project_require_explicit_confirmation(self):
        import app
        project, document = self.project_with_plan()
        proposal = document["planReading"]["proposals"][0]
        planreading.apply(project, "plan-proposal", {"documentId":document["id"],
            "proposalId":proposal["id"], "itemId":project["items"][0]["id"], "status":"accepted"})
        with tempfile.TemporaryDirectory() as temp:
            application = app.Application(Path(temp) / "projects")
            try:
                application.store.save(project)
                payload = {"projectId":project["id"], "revision":project["revision"], "documentId":document["id"]}
                with self.assertRaisesRegex(ValueError, "[Cc]onfirm"):
                    application.post("analysis-clear", payload)
                response = application.post("analysis-clear", payload | {"confirm":True})
                current = response["project"]
                self.assertNotIn("planReading", current["documents"][0])
                self.assertTrue(current["requirements"])
                self.assertTrue(current["items"][0]["review"]["findings"][0]["recheck"])
                with self.assertRaisesRegex(ValueError, "[Cc]onfirm"):
                    application.post("project-delete", {"projectId":current["id"], "revision":current["revision"]})
                response = application.post("project-delete", {"projectId":current["id"], "revision":current["revision"],
                                                               "confirm":True})
                self.assertFalse(application.store.path(current["id"]).exists())
                self.assertNotEqual(response["project"]["id"], current["id"])
            finally:
                application.model.stop()
                application.store.lease.close()

    def test_reviewer_transcription_api_preserves_source_and_requires_corrected_numeric_field(self):
        import app
        project, document = self.project_with_plan("M-401-rev-B.pdf")
        proposal = document["planReading"]["proposals"][0]
        item_id = project["items"][0]["id"]
        planreading.apply(project, "plan-proposal", {"documentId":document["id"],
            "proposalId":proposal["id"], "itemId":item_id, "status":"accepted"})
        review.mutate(project, "decision-add", {"itemId":item_id, "decision":"Reviewed",
            "reviewer":"Fictional source reviewer", "date":"2026-12-18",
            "explanation":"Checked the revised printed voltage.", "citation":proposal["citation"]})
        # Simulate a damaged prior extraction field while keeping the original
        # printed 208 V page and its source citation. The reviewer must correct it.
        proposal = document["planReading"]["proposals"][0]
        proposal["value"] = "480"
        original_bytes = document["data"]
        original_index = document["pages"][0]["text"]
        with tempfile.TemporaryDirectory() as temp:
            application = app.Application(Path(temp) / "projects")
            try:
                application.store.save(project)
                base = {"projectId":project["id"], "revision":project["revision"],
                        "documentId":document["id"], "proposalId":proposal["id"],
                        "text":proposal["citation"]["excerpt"], "reviewer":"Fictional source reviewer"}
                with self.assertRaisesRegex(ValueError, "[Cc]onfirm"):
                    application.post("plan-transcription", base)
                with self.assertRaisesRegex(ValueError, "[Rr]eviewer"):
                    application.post("plan-transcription", base | {"confirmed":True, "reviewer":""})
                response = application.post("plan-transcription", base | {"confirmed":True})
                current = response["project"]
                source = current["documents"][0]
                corrected = source["planReading"]["proposals"][0]
                self.assertEqual(application.store.read(project["id"])["documents"][0]["data"], original_bytes)
                self.assertTrue(source["pages"][0]["text"].startswith(original_index))
                self.assertIn("Reviewer transcription", corrected["citation"]["method"])
                self.assertEqual(corrected["transcriptions"][0]["reviewer"], "Fictional source reviewer")
                self.assertEqual(corrected["originalExtraction"]["fields"]["value"], "480")
                self.assertTrue(current["items"][0]["review"]["decisions"][0]["recheck"])
                accept = {"projectId":current["id"], "revision":current["revision"], "documentId":document["id"],
                          "proposalId":proposal["id"], "itemId":item_id, "status":"accepted"}
                with self.assertRaises(ValueError):
                    application.post("plan-proposal", accept)
                response = application.post("plan-proposal", accept | {"corrections":{"value":"208"}})
                current = application.store.read(project["id"])
                source = current["documents"][0]
                source["planReading"] = planreading.analyze(source, current["documents"])
                retained = next(p for p in source["planReading"]["proposals"] if p["id"] == proposal["id"])
                self.assertEqual(retained["value"], "208")
                self.assertEqual(retained["status"], "accepted")
                self.assertEqual(retained["transcriptions"][0]["reviewer"], "Fictional source reviewer")
                self.assertEqual(source["data"], original_bytes)
            finally:
                application.model.stop()
                application.store.lease.close()


if __name__ == "__main__":
    unittest.main()
