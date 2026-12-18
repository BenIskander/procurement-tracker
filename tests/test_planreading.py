"""Behavior checks for explicit plan-reading proposals and their review boundary."""

import copy
import base64
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen.canvas import Canvas

from tracker import planreading as plan, review


SAMPLE = Path(__file__).resolve().parents[1] / "samples/plan-reading"


class PlanReadingTests(unittest.TestCase):
    def setUp(self):
        self.project = json.loads((SAMPLE / "project.json").read_text(encoding="utf-8"))
        self.reference = json.loads(
            (SAMPLE / "reference.json").read_text(encoding="utf-8")
        )

    def document(self, filename):
        return next(d for d in self.project["documents"] if d["filename"] == filename)

    def analyzed(self, filename, **settings):
        document = self.document(filename)
        document["planReading"] = plan.analyze(
            document, self.project["documents"], **settings
        )
        return document

    def use(self, document, proposal, **changes):
        item = next(
            i for i in self.project["items"] if i["identifier"] == proposal["tag"]
        )
        plan.apply(
            self.project,
            "plan-proposal",
            dict(
                documentId=document["id"],
                proposalId=proposal["id"],
                status="accepted",
                itemId=item["id"],
                **changes
            ),
        )

    def test_native_sources_match_authored_reference(self):
        total = 0
        for source in self.reference["documents"]:
            if source.get("scan") or source.get("mixed"):
                continue
            document = self.analyzed(source["filename"])
            analysis = document["planReading"]
            actual = analysis["proposals"]
            self.assertEqual(len(actual), len(source["expected"]), source["filename"])
            for expected in source["expected"]:
                row = next(
                    r for r in actual if r["citation"]["excerpt"] == expected["excerpt"]
                )
                for key in (
                    "tag",
                    "key",
                    "value",
                    "unit",
                    "operator",
                    "condition",
                    "submissionPhase",
                ):
                    self.assertEqual(row[key], expected[key], (source["filename"], key))
                self.assertEqual(row["citation"]["sheetId"], source["sheetId"])
                self.assertEqual(row["citation"]["page"], 1)
                self.assertEqual(
                    row["citation"]["sourceHash"], plan.source_hash(document)
                )
                self.assertTrue(row["citation"]["bbox"])
                total += 1
        self.assertEqual(total, 23)

    def test_reference_resolution_and_project_legends(self):
        drawing = self.analyzed("A-101.pdf")
        page = drawing["planReading"]["pages"][0]
        self.assertTrue(
            any("D = fire-rated door" in c["text"] for c in page["context"])
        )
        resolved = next(r for r in page["references"] if r["target"] == "3/S-301")
        self.assertEqual(resolved["status"], "resolved")
        missing = next(r for r in page["references"] if "08 11 13" in r["target"])
        self.assertEqual(missing["status"], "unresolved")
        self.document("M-401-rev-B.pdf")["active"] = True
        spec = self.analyzed("23-73-00.pdf")
        self.assertEqual(
            spec["planReading"]["pages"][0]["references"][0]["status"], "ambiguous"
        )

    def test_ambiguous_identity_needs_confirmation(self):
        document = self.analyzed("A-099-ambiguous.pdf")
        document["active"] = True
        page = document["planReading"]["pages"][0]
        proposal = document["planReading"]["proposals"][0]
        self.assertEqual(page["identity"]["state"], "confirmation-required")
        with self.assertRaisesRegex(ValueError, "Confirm the source identity"):
            self.use(document, proposal)
        identity = {
            k: v for k, v in page["identity"].items() if k in plan.IDENTITY_FIELDS
        }
        identity["sheetId"], identity["revision"] = "A-099", "A"
        plan.apply(
            self.project,
            "plan-identity",
            dict(documentId=document["id"], page=1, identity=identity, confirmed=True),
        )
        self.use(document, proposal)
        self.assertEqual(
            self.project["requirements"][-1]["citation"]["sheetId"], "A-099"
        )
        self.assertEqual(document["planReading"]["proposals"][0]["status"], "accepted")

    def test_acceptance_correction_and_withdrawal(self):
        document = self.analyzed("A-101.pdf")
        proposal = document["planReading"]["proposals"][0]
        item = next(i for i in self.project["items"] if i["identifier"] == "DR-01")
        item["documentIds"] = []
        self.use(
            document,
            proposal,
            corrections={
                "uncertainty": ["Field fit to be verified before order."],
                "submissionPhase": "construction",
            },
        )
        accepted = document["planReading"]["proposals"][0]
        requirement_id = accepted["requirementId"]
        self.assertIn(document["id"], item["documentIds"])
        self.assertEqual(self.project["requirements"][-1]["operator"], "min")
        document["planReading"] = plan.analyze(document, self.project["documents"])
        retained = document["planReading"]["proposals"][0]
        self.assertEqual(retained["corrections"], accepted["corrections"])
        self.assertEqual(retained["requirementId"], requirement_id)
        self.assertFalse(retained["recheck"])
        plan.apply(
            self.project,
            "plan-proposal",
            dict(
                documentId=document["id"], proposalId=retained["id"], status="rejected"
            ),
        )
        self.assertFalse(
            any(r["id"] == requirement_id for r in self.project["requirements"])
        )
        self.assertIn(
            requirement_id,
            document["planReading"]["proposals"][0]["withdrawnRequirementIds"],
        )

    def test_reanalysis_retains_but_rechecks_old_source_evidence(self):
        document = self.analyzed("M-401.pdf")
        proposal = document["planReading"]["proposals"][0]
        self.use(document, proposal)
        old_hash = document["planReading"]["sourceHash"]
        document["data"] = self.document("M-401-rev-B.pdf")["data"]
        document["pages"] = copy.deepcopy(self.document("M-401-rev-B.pdf")["pages"])
        document["revision"] = "B"
        document["planReading"] = plan.analyze(document, self.project["documents"])
        self.assertNotEqual(old_hash, document["planReading"]["sourceHash"])
        previous = next(
            r for r in document["planReading"]["proposals"] if r["id"] == proposal["id"]
        )
        self.assertTrue(previous["recheck"] and previous["archived"])
        with self.assertRaisesRegex(ValueError, "current revision"):
            self.use(document, previous)
        self.assertEqual(previous["value"], "480")

    def test_accepted_requirement_correction_and_reassignment_gate(self):
        document = self.analyzed("A-101.pdf")
        proposal = document["planReading"]["proposals"][0]
        self.use(document, proposal)
        old_id = document["planReading"]["proposals"][0]["requirementId"]
        self.use(
            document,
            document["planReading"]["proposals"][0],
            corrections={
                "uncertainty": ["Coordinate door handing."],
                "submissionPhase": "construction",
            },
        )
        self.assertEqual(len(self.project["requirements"]), 1)
        document["planReading"] = plan.analyze(document, self.project["documents"])
        corrected = document["planReading"]["proposals"][0]
        self.assertEqual(corrected["requirementId"], old_id)
        self.assertEqual(corrected["uncertainty"], ["Coordinate door handing."])
        self.assertEqual(
            self.project["requirements"][0]["submissionPhase"], "construction"
        )
        different = next(i for i in self.project["items"] if i["identifier"] == "CP-01")
        with self.assertRaisesRegex(ValueError, "Withdraw the accepted requirement"):
            plan.apply(
                self.project,
                "plan-proposal",
                dict(
                    documentId=document["id"],
                    proposalId=corrected["id"],
                    status="accepted",
                    itemId=different["id"],
                ),
            )

    def test_printed_revision_and_document_label_both_retained(self):
        document = self.document("M-401-rev-B.pdf")
        document["active"] = True
        document["revision"] = "A"
        document["planReading"] = plan.analyze(document, self.project["documents"])
        identity = document["planReading"]["pages"][0]["identity"]
        self.assertEqual(identity["state"], "confirmation-required")
        plan.apply(
            self.project,
            "plan-identity",
            dict(
                documentId=document["id"],
                page=1,
                confirmed=True,
                reviewer="Harbor Vale",
                identity={
                    k: v for k, v in identity.items() if k in plan.IDENTITY_FIELDS
                },
            ),
        )
        citation = document["planReading"]["proposals"][0]["citation"]
        self.assertEqual((citation["revision"], citation["sheetRevision"]), ("A", "B"))
        self.assertEqual(citation["issueDate"], "2026-06-10")
        confirmed = document["planReading"]["pages"][0]["identity"]
        self.assertEqual(confirmed["confirmedBy"], "Harbor Vale")
        self.assertTrue(confirmed["confirmedAt"])
        self.assertEqual(document["revision"], "A")

    def test_model_uses_real_image_and_grounded_candidates_only(self):
        document = self.document("A-101.pdf")
        contexts = []

        def model(image, context):
            self.assertTrue(image.startswith(b"\x89PNG"))
            self.assertEqual(context["bbox"], [0.0, 0.0, 792.0, 1224.0])
            contexts.append(context)
            return [
                dict(
                    tag="DR-01",
                    key="Width",
                    value="915",
                    unit="mm",
                    operator="min",
                    condition="",
                    excerpt="DR-01 Width minimum 915 mm.",
                    submissionPhase="construction",
                )
            ]

        result = plan.analyze(document, self.project["documents"], model=model)
        self.assertTrue(result["modelUsed"])
        self.assertEqual(len(contexts), 1)
        self.assertEqual(len(result["proposals"]), 4)
        page = result["pages"][0]
        indexed = document["pages"][0]["text"]
        cases = [
            dict(
                key="Width",
                value="900",
                unit="mm",
                excerpt="DR-01 Width minimum 915 mm.",
            ),
            dict(
                key="Supply voltage",
                value="915",
                unit="",
                excerpt="DR-01 Width minimum 915 mm.",
            ),
            dict(
                key="Width",
                value="915",
                unit="mm",
                excerpt="DR-01 Width minimum 915 mm.",
                citation={"page": 2},
            ),
            dict(
                key="Width",
                value="915",
                unit="mm",
                excerpt="Width 915 mm not on this page.",
            ),
            dict(
                key="Width",
                value="915",
                unit="mm",
                excerpt="DR-01 Width minimum 915 mm.",
                tag="CP-01",
            ),
        ]
        for candidate in cases:
            proposals, questions = plan.validate_model_proposals(
                [candidate], document, page, indexed
            )
            self.assertEqual(proposals, [], candidate)
            self.assertTrue(questions, candidate)

    def test_all_model_fields_must_match_source_including_text_and_phase(self):
        document = self.analyzed("M-401.pdf")
        page = document["planReading"]["pages"][0]
        indexed = document["pages"][0]["text"]
        valid = dict(
            tag="AHU-01",
            key="Airflow",
            value="4800",
            unit="cfm",
            operator="min",
            condition="1.5 in. w.g.",
            submissionPhase="unspecified",
            excerpt="AHU-01 Airflow minimum 4800 cfm at 1.5 in. w.g.",
        )
        good, questions = plan.validate_model_proposals(
            [valid], document, page, indexed
        )
        self.assertEqual(len(good), 1)
        self.assertEqual(questions, [])
        for changes in (
            {"value": "minimum 4800 cfm"},
            {"unit": ""},
            {"operator": "eq"},
            {"condition": "at 1.5 in. w.g."},
            {"submissionPhase": "construction"},
            {"tag": ""},
            {"key": "Capacity"},
        ):
            metrics = {}
            proposals, questions = plan.validate_model_proposals(
                [{**valid, **changes}], document, page, indexed, metrics=metrics
            )
            self.assertFalse(proposals, changes)
            self.assertEqual(
                metrics,
                {"rawProposals": 1, "acceptedProposals": 0, "rejectedProposals": 1},
            )
            self.assertTrue(questions, changes)
        accessory = dict(
            tag="AHU-01",
            key="Accessory",
            value="freeze-stat",
            unit="FS-2",
            operator="eq",
            condition="",
            submissionPhase="unspecified",
            excerpt="AHU-01 Accessory: freeze-stat FS-2.",
        )
        self.assertFalse(
            plan.validate_model_proposals([accessory], document, page, indexed)[0]
        )

    def test_repeated_submission_quotation_preserves_phase_and_source_occurrence(self):
        stream = io.BytesIO()
        canvas = Canvas(stream, pagesize=(612, 792), invariant=True)
        lines = [
            "SHEET ID: A-201",
            "DRAWING TITLE: Submission phase register",
            "DISCIPLINE: Architectural",
            "REVISION: A",
            "ISSUE DATE: 2026-06-01",
            "BID-TIME",
            "DR-01 Submit a finish sample.",
            "CLOSEOUT",
            "DR-01 Submit a finish sample.",
        ]
        for n, line in enumerate(lines):
            canvas.drawString(40, 750 - 35 * n, line)
        canvas.showPage()
        canvas.save()
        document = {
            "id": "repeated",
            "title": "Repeated quote",
            "revision": "A",
            "kind": "Drawing",
            "active": True,
            "data": base64.b64encode(stream.getvalue()).decode(),
            "pages": review.extract_pages(stream.getvalue()),
        }
        analysis = plan.analyze(document, [document])
        rows = analysis["proposals"]
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["submissionPhase"] for r in rows], ["bid", "closeout"])
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
        self.assertNotEqual(rows[0]["citation"]["bbox"], rows[1]["citation"]["bbox"])
        model = dict(
            tag="DR-01",
            key="Submission requirement",
            value="Submit a finish sample",
            unit="",
            operator="technical",
            condition="",
            submissionPhase="bid",
            excerpt="DR-01 Submit a finish sample.",
        )
        proposals, questions = plan.validate_model_proposals(
            [model], document, analysis["pages"][0], document["pages"][0]["text"]
        )
        self.assertFalse(proposals)
        self.assertIn("conflicting submission phases", questions[0])

    def test_reviewed_transcription_survives_reanalysis_without_duplicate(self):
        from tracker import transcription

        document = self.analyzed("M-401.pdf")
        original = document["planReading"]["proposals"][0]
        source = copy.deepcopy(original["citation"])
        transcription.apply(
            self.project,
            dict(
                documentId=document["id"],
                proposalId=original["id"],
                text="AHU-01 | Supply voltage | 208 V.",
                reviewer="Harbor Vale",
                confirmed=True,
            ),
        )
        current = document["planReading"]["proposals"][0]
        self.use(document, current, corrections={"value": "208"})
        document["planReading"] = plan.analyze(document, self.project["documents"])
        rows = [
            r
            for r in document["planReading"]["proposals"]
            if r["key"] == "Supply voltage"
        ]
        self.assertEqual(len(rows), 1)
        corrected = rows[0]
        self.assertEqual(corrected["id"], original["id"])
        self.assertEqual(corrected["value"], "208")
        self.assertEqual(corrected["origin"], "reviewer")
        self.assertEqual(
            corrected["citation"]["method"], "Reviewer transcription • verify"
        )
        self.assertEqual(corrected["originalExtraction"]["citation"], source)
        self.assertEqual(corrected["transcriptions"][0]["reviewer"], "Harbor Vale")
        self.assertTrue(
            any(
                r["method"].startswith("Reviewer transcription")
                for r in document["planReading"]["pages"][0]["regions"]
            )
        )

    def test_reviewer_can_withdraw_after_source_transcription_before_field_correction(
        self,
    ):
        from tracker import transcription

        document = self.analyzed("M-401.pdf")
        original = document["planReading"]["proposals"][0]
        self.use(document, original)
        requirement_id = document["planReading"]["proposals"][0]["requirementId"]
        transcription.apply(
            self.project,
            dict(
                documentId=document["id"],
                proposalId=original["id"],
                text="AHU-01 | Supply voltage | 208 V.",
                reviewer="Harbor Vale",
                confirmed=True,
            ),
        )
        plan.apply(
            self.project,
            "plan-proposal",
            dict(
                documentId=document["id"], proposalId=original["id"], status="rejected"
            ),
        )
        self.assertFalse(
            any(r["id"] == requirement_id for r in self.project["requirements"])
        )
        self.assertEqual(document["planReading"]["proposals"][0]["status"], "rejected")

    def test_clear_analysis_then_reaccept_reuses_owned_requirement(self):
        document = self.analyzed("M-401.pdf")
        original = document["planReading"]["proposals"][0]
        self.use(document, original)
        requirement_id = document["planReading"]["proposals"][0]["requirementId"]
        document.pop("planReading")
        document["planReading"] = plan.analyze(document, self.project["documents"])
        regenerated = document["planReading"]["proposals"][0]
        self.assertNotIn("requirementId", regenerated)
        other = next(i for i in self.project["items"] if i["identifier"] == "DR-01")
        with self.assertRaisesRegex(ValueError, "Withdraw the accepted requirement"):
            plan.apply(
                self.project,
                "plan-proposal",
                dict(
                    documentId=document["id"],
                    proposalId=regenerated["id"],
                    status="accepted",
                    itemId=other["id"],
                ),
            )
        self.use(document, regenerated)
        self.assertEqual(len(self.project["requirements"]), 1)
        self.assertEqual(self.project["requirements"][0]["id"], requirement_id)
        self.assertEqual(
            document["planReading"]["proposals"][0]["requirementId"], requirement_id
        )

    def test_model_or_rule_change_rechecks_accepted_proposals(self):
        document = self.analyzed("A-101.pdf")
        self.use(document, document["planReading"]["proposals"][0])
        rerun = plan.analyze(
            document, self.project["documents"], model=lambda image, context: []
        )
        self.assertTrue(rerun["proposals"][0]["recheck"])

    def test_highlight_and_crop_coordinates(self):
        document = self.analyzed("M-401.pdf")
        proposal = document["planReading"]["proposals"][0]
        bbox = proposal["citation"]["bbox"]
        original = Image.open(io.BytesIO(plan.get_region(document, 1))).convert("RGB")
        marked = Image.open(
            io.BytesIO(plan.get_region(document, 1, highlight=bbox))
        ).convert("RGB")
        self.assertIsNotNone(ImageChops.difference(original, marked).getbbox())
        crop = [bbox[0] - 10, bbox[1] - 10, bbox[2] + 10, bbox[3] + 10]
        with Image.open(
            io.BytesIO(plan.get_region(document, 1, bbox=crop, highlight=bbox))
        ) as image:
            self.assertLess(image.height, image.width)
            self.assertGreater(image.width, 800)
        with self.assertRaises(ValueError):
            plan.get_region(document, 1, bbox=[0, 0, 99999, 99999])
        self.assertEqual(plan._tiles(2592, 1728)[1], [672.0, 0.0, 1392.0, 720.0])

    def test_scanned_source_remains_unresolved_without_local_ocr(self):
        document = self.document("E-501-scan.pdf")
        with patch.object(review, "_ocr_paths", return_value=(None, None)):
            result = plan.analyze(document, self.project["documents"], ocr=True)
        self.assertEqual(result["proposals"], [])
        self.assertTrue(any("unavailable" in q for q in result["questions"]))
        self.assertEqual(document["pages"][0]["text"], "")

    def test_mixed_native_and_raster_page_adds_ocr_without_duplicates(self):
        document = self.analyzed("A-102-mixed.pdf")
        native_text = document["pages"][0]["text"]
        self.assertEqual(len(document["planReading"]["proposals"]), 1)
        self.assertTrue(
            any("raster content" in q for q in document["planReading"]["questions"])
        )
        if not review._ocr_paths()[0]:
            self.skipTest("Optional English OCR executable is unavailable")
        document["planReading"] = plan.analyze(
            document, self.project["documents"], ocr=True
        )
        result = document["planReading"]
        self.assertEqual(len(result["proposals"]), 2)
        self.assertTrue(document["pages"][0]["text"].startswith(native_text))
        height = next(r for r in result["proposals"] if r["key"] == "Height")
        finish = next(r for r in result["proposals"] if r["key"] == "Casing finish")
        self.assertEqual((height["origin"], height["value"]), ("native", "2100"))
        self.assertEqual((finish["origin"], finish["value"]), ("ocr", "white oak"))
        self.assertIn("OCR", finish["citation"]["method"])

    def test_rotated_cropped_source_keeps_display_coordinates(self):
        original = self.document("A-101.pdf")
        raw = base64.b64decode(original["data"])
        for rotation in (90, 180, 270):
            document = copy.deepcopy(original)
            reader = PdfReader(io.BytesIO(raw))
            page = reader.pages[0]
            page.cropbox.lower_left = (20, 100)
            page.cropbox.upper_right = (760, 1180)
            page.rotate(rotation)
            stream = io.BytesIO()
            writer = PdfWriter()
            writer.add_page(page)
            writer.write(stream)
            document["data"] = base64.b64encode(stream.getvalue()).decode()
            result = plan.analyze(document, [document])
            row = next(r for r in result["proposals"] if r["key"] == "Width")
            box = row["citation"]["bbox"]
            source = result["pages"][0]
            self.assertEqual(plan._box(box, source["width"], source["height"]), box)
            with Image.open(io.BytesIO(plan.get_region(document, 1, bbox=box))) as crop:
                self.assertNotEqual(crop.convert("L").getextrema(), (255, 255))

    def test_scanned_source_local_ocr_matches_reference(self):
        if not review._ocr_paths()[0]:
            self.skipTest("Optional English OCR executable is unavailable")
        document = self.analyzed("E-501-scan.pdf", ocr=True)
        expected = next(d for d in self.reference["documents"] if d.get("scan"))[
            "expected"
        ]
        result = document["planReading"]
        self.assertEqual(len(result["proposals"]), 2)
        for reference in expected:
            row = next(r for r in result["proposals"] if r["key"] == reference["key"])
            self.assertEqual(
                (row["tag"], row["value"], row["unit"]),
                (reference["tag"], reference["value"], reference["unit"]),
            )
            self.assertEqual(row["origin"], "ocr")
            self.assertIn(row["citation"]["excerpt"], document["pages"][0]["text"])
            self.assertTrue(any("recognized text" in q for q in row["uncertainty"]))
        self.assertEqual(result["pages"][0]["identity"]["state"], "identified")


if __name__ == "__main__":
    unittest.main()
