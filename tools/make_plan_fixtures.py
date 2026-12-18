"""Generate fictional interdisciplinary plan sources and a manual reference register."""

import base64
import io
import json
import sys
import uuid
from pathlib import Path

from PIL import Image, ImageDraw
import pypdfium2 as pdfium
from reportlab.lib import colors
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tracker import review
from tracker.storage import new_project

OUT = ROOT / "samples" / "plan-reading"
NAVY = colors.HexColor("#17394c")
BLUE = colors.HexColor("#336b87")
GRAY = colors.HexColor("#cad4da")


def uid(name):
    return str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            "https://github.com/BenIskander/procurement-tracker/fictional-plan-reading/"
            + name,
        )
    )


# The expected requirements below are specified before extraction. They are the
# fictional design brief, with independently readable source wording.
SHEETS = [
    {
        "filename": "A-101.pdf",
        "sheetId": "A-101",
        "title": "Door and interior finish plan",
        "discipline": "Architectural",
        "revision": "A",
        "date": "2026-06-01",
        "kind": "Drawing",
        "size": [792, 1224],
        "notes": [
            "LEGEND",
            "D = fire-rated door; F = interior finish.",
            "GENERAL NOTES",
            "Use printed dimensions. Do not scale drawings.",
            "Refer to section 08 11 13.",
            "See 3/S-301 for lintel support.",
            "EQUIPMENT SCHEDULE",
        ],
        "expected": [
            {
                "tag": "DR-01",
                "key": "Width",
                "value": "915",
                "unit": "mm",
                "operator": "min",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "DR-01 Width minimum 915 mm.",
            },
            {
                "tag": "DR-01",
                "key": "Material",
                "value": "galvanized steel",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "DR-01 Material: galvanized steel.",
            },
            {
                "tag": "DR-01",
                "key": "Casing finish",
                "value": "powder coat blue",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "DR-01 Finish: powder coat blue.",
            },
            {
                "tag": "DR-01",
                "key": "Submission requirement",
                "value": "Submit a finish sample before installation",
                "unit": "",
                "operator": "technical",
                "condition": "",
                "submissionPhase": "construction",
                "page": 1,
                "excerpt": "DR-01 Submit a finish sample before installation.",
            },
        ],
        "unresolvedReferences": ["section 08 11 13"],
        "notesAboutScope": "Legend meanings are retained verbatim. The diagonal door mark is not measured.",
    },
    {
        "filename": "A-102-mixed.pdf",
        "sheetId": "A-102",
        "title": "Mixed text and scanned finish note",
        "discipline": "Architectural",
        "revision": "A",
        "date": "2026-06-01",
        "kind": "Drawing",
        "size": [792, 1224],
        "notes": [
            "GENERAL NOTES",
            "The finish note below is an embedded raster image.",
            "SCHEDULE",
        ],
        "mixed": True,
        "expected": [
            {
                "tag": "DR-03",
                "key": "Height",
                "value": "2100",
                "unit": "mm",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "DR-03 Height: 2100 mm.",
            },
            {
                "tag": "DR-03",
                "key": "Casing finish",
                "value": "white oak",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "DR-03 Finish: white oak.",
            },
        ],
        "notesAboutScope": "Native text and a scanned finish note share the same page. Opt-in OCR must recover the raster note without duplicating the native height.",
    },
    {
        "filename": "C-201.pdf",
        "sheetId": "C-201",
        "title": "Site drainage procurement plan",
        "discipline": "Civil",
        "revision": "C",
        "date": "2026-06-02",
        "kind": "Drawing",
        "size": [792, 1224],
        "notes": [
            "ABBREVIATIONS",
            "HDPE = high-density polyethylene.",
            "KEYED NOTES",
            "Refer to section 33 41 00.",
            "See C-901 for outlet detail.",
            "SCHEDULE",
        ],
        "expected": [
            {
                "tag": "CP-01",
                "key": "Outlet connection",
                "value": "200",
                "unit": "mm",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "CP-01 Connection size: 200 mm.",
            },
            {
                "tag": "CP-01",
                "key": "Material",
                "value": "HDPE",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "CP-01 Material: HDPE.",
            },
            {
                "tag": "CP-01",
                "key": "Accessory",
                "value": "animal guard AG-2",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "CP-01 Accessory: animal guard AG-2.",
            },
        ],
        "unresolvedReferences": ["section 33 41 00", "C-901"],
        "notesAboutScope": "The animal-guard symbol is defined in the project's note, without interpreting a generic icon.",
    },
    {
        "filename": "S-301.pdf",
        "sheetId": "S-301",
        "title": "Steel lintel and anchor details",
        "discipline": "Structural",
        "revision": "2",
        "date": "2026-06-03",
        "kind": "Drawing",
        "size": [792, 1224],
        "notes": [
            "LEGEND",
            "BP = base plate; AB = anchor bolt.",
            "GENERAL NOTES",
            "See A-101 for door opening locations.",
            "SCHEDULE",
        ],
        "expected": [
            {
                "tag": "BP-01",
                "key": "Thickness",
                "value": "16",
                "unit": "mm",
                "operator": "min",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "BP-01 Thickness minimum 16 mm.",
            },
            {
                "tag": "BP-01",
                "key": "Casing finish",
                "value": "hot-dip galvanized",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "BP-01 Finish: hot-dip galvanized.",
            },
            {
                "tag": "AB-01",
                "key": "Submission requirement",
                "value": "Submit anchor bolt shop drawings before fabrication",
                "unit": "",
                "operator": "technical",
                "condition": "",
                "submissionPhase": "construction",
                "page": 1,
                "excerpt": "AB-01 Submit anchor bolt shop drawings before fabrication.",
            },
        ],
        "smallText": True,
        "notesAboutScope": "The final required submission appears at 7 pt to exercise native small-text extraction.",
    },
    {
        "filename": "M-401.pdf",
        "sheetId": "M-401",
        "title": "Mechanical equipment schedule",
        "discipline": "Mechanical",
        "revision": "A",
        "date": "2026-06-04",
        "kind": "Drawing",
        "size": [2592, 1728],
        "notes": [
            "ABBREVIATIONS",
            "ESP = external static pressure; FS = freeze-stat.",
            "GENERAL NOTES",
            "See A-101 for access doors.",
            "Refer to section 23 73 00.",
            "EQUIPMENT SCHEDULE",
        ],
        "expected": [
            {
                "tag": "AHU-01",
                "key": "Supply voltage",
                "value": "480",
                "unit": "V",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "AHU-01 | Supply voltage | 480 V.",
            },
            {
                "tag": "AHU-01",
                "key": "Power phase",
                "value": "3-phase",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "AHU-01 | Power phase | 3-phase.",
            },
            {
                "tag": "AHU-01",
                "key": "Cabinet width",
                "value": "1200",
                "unit": "mm",
                "operator": "max",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "AHU-01 Cabinet width shall not exceed 1200 mm.",
            },
            {
                "tag": "AHU-01",
                "key": "Airflow",
                "value": "4800",
                "unit": "cfm",
                "operator": "min",
                "condition": "1.5 in. w.g.",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "AHU-01 Airflow minimum 4800 cfm at 1.5 in. w.g.",
            },
            {
                "tag": "AHU-01",
                "key": "Accessory",
                "value": "freeze-stat FS-2",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "AHU-01 Accessory: freeze-stat FS-2.",
            },
        ],
        "notesAboutScope": "Large sheet is tiled in PDF-point coordinates. Printed dimensions govern; the schematic is deliberately not to scale.",
    },
    {
        "filename": "E-501-scan.pdf",
        "sheetId": "E-501",
        "title": "Electrical equipment selection",
        "discipline": "Electrical",
        "revision": "B",
        "date": "2026-06-05",
        "kind": "Drawing",
        "size": [792, 1224],
        "notes": [
            "GENERAL NOTES",
            "Scanned issue. Verify all OCR text against original pixels.",
            "SCHEDULE",
        ],
        "scan": True,
        "expected": [
            {
                "tag": "EF-01",
                "key": "Supply voltage",
                "value": "208",
                "unit": "V",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "EF-01 Supply voltage: 208 V.",
            },
            {
                "tag": "EF-01",
                "key": "Power phase",
                "value": "3-phase",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "EF-01 Power phase: 3-phase.",
            },
        ],
        "notesAboutScope": "The PDF contains pixels only. Local English OCR is required; OCR errors remain reviewer-visible.",
    },
    {
        "filename": "23-73-00.pdf",
        "sheetId": "23 73 00",
        "title": "Air-handling procurement specification",
        "discipline": "Mechanical",
        "revision": "2",
        "date": "2026-06-06",
        "kind": "Specification",
        "size": [612, 792],
        "notes": [
            "GENERAL NOTES",
            "See M-401 for equipment tag locations.",
            "SUBMISSION REQUIREMENTS",
        ],
        "expected": [
            {
                "tag": "AHU-01",
                "key": "Model",
                "value": "CA-48-HV",
                "unit": "",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "AHU-01 Model: CA-48-HV.",
            },
            {
                "tag": "AHU-01",
                "key": "Service clearance",
                "value": "1000",
                "unit": "mm",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "AHU-01 Service clearance: 1000 mm.",
            },
            {
                "tag": "AHU-01",
                "key": "Submission requirement",
                "value": "Submit the selected configuration and performance data before ordering",
                "unit": "",
                "operator": "technical",
                "condition": "",
                "submissionPhase": "construction",
                "page": 1,
                "excerpt": "AHU-01 Submit the selected configuration and performance data before ordering.",
            },
        ],
        "notesAboutScope": "The exact submitted suffix and operating point must be checked independently.",
    },
    {
        "filename": "00-21-13.pdf",
        "sheetId": "00 21 13",
        "title": "Bidding and submission instructions",
        "discipline": "Procurement",
        "revision": "1",
        "date": "2026-06-07",
        "kind": "Bidding manual",
        "size": [612, 792],
        "notes": ["SUBMISSION REQUIREMENTS"],
        "expected": [
            {
                "tag": "AHU-01",
                "key": "Submission requirement",
                "value": "Submit proposed equal data with the bid",
                "unit": "",
                "operator": "technical",
                "condition": "",
                "submissionPhase": "bid",
                "page": 1,
                "excerpt": "BID-TIME: AHU-01 Submit proposed equal data with the bid.",
            },
            {
                "tag": "AHU-01",
                "key": "Submission requirement",
                "value": "Submit shop drawings before fabrication",
                "unit": "",
                "operator": "technical",
                "condition": "",
                "submissionPhase": "construction",
                "page": 1,
                "excerpt": "CONSTRUCTION: AHU-01 Submit shop drawings before fabrication.",
            },
            {
                "tag": "AHU-01",
                "key": "Submission requirement",
                "value": "Submit operation and maintenance manuals at closeout",
                "unit": "",
                "operator": "technical",
                "condition": "",
                "submissionPhase": "closeout",
                "page": 1,
                "excerpt": "CLOSEOUT: AHU-01 Submit operation and maintenance manuals at closeout.",
            },
        ],
        "notesAboutScope": "Bid-time, construction and closeout obligations have separate phases.",
    },
    {
        "filename": "M-401-rev-B.pdf",
        "sheetId": "M-401",
        "title": "Mechanical equipment schedule",
        "discipline": "Mechanical",
        "revision": "B",
        "date": "2026-06-10",
        "kind": "Drawing",
        "size": [792, 1224],
        "notes": [
            "GENERAL NOTES",
            "Revision B changes the supply voltage only. Confirm which issue applies.",
            "EQUIPMENT SCHEDULE",
        ],
        "expected": [
            {
                "tag": "AHU-01",
                "key": "Supply voltage",
                "value": "208",
                "unit": "V",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "AHU-01 Supply voltage: 208 V.",
            }
        ],
        "notesAboutScope": "This separate revision must not silently replace the earlier applicable voltage requirement.",
    },
    {
        "filename": "A-099-ambiguous.pdf",
        "sheetId": "A-099",
        "title": "Door schedule with conflicting title blocks",
        "discipline": "Architectural",
        "revision": "A",
        "date": "2026-06-01",
        "kind": "Drawing",
        "size": [612, 792],
        "notes": [
            "SHEET ID: A-100",
            "REVISION: B",
            "GENERAL NOTES",
            "Two title-block candidates were included by mistake.",
        ],
        "expected": [
            {
                "tag": "DR-02",
                "key": "Width",
                "value": "1000",
                "unit": "mm",
                "operator": "eq",
                "condition": "",
                "submissionPhase": "unspecified",
                "page": 1,
                "excerpt": "DR-02 Width: 1000 mm.",
            }
        ],
        "ambiguous": True,
        "notesAboutScope": "Acceptance must be blocked until a reviewer confirms source identity and applicable revision.",
    },
]


def draw_sheet(spec):
    stream = io.BytesIO()
    width, height = spec["size"]
    canvas = Canvas(stream, pagesize=(width, height), invariant=True)
    canvas.setTitle(spec["title"] + " / fictional Cypress Crossing")
    canvas.setAuthor("Cypress Crossing fictional project team")
    canvas.setFillColor(NAVY)
    canvas.rect(0, height - 64, width, 64, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont("Helvetica-Bold", 13)
    canvas.drawString(36, height - 30, "CYPRESS CROSSING / COMMUNITY PAVILION")
    canvas.setFont("Helvetica", 8)
    canvas.drawRightString(
        width - 36, height - 48, "CC-041  /  FICTIONAL TRAINING SOURCE"
    )
    canvas.setFillColor(NAVY)
    y = height - 101
    labels = [
        ("SHEET ID" if spec["kind"] == "Drawing" else "DOCUMENT ID", spec["sheetId"]),
        ("DRAWING TITLE", spec["title"]),
        ("DISCIPLINE", spec["discipline"]),
        ("REVISION", spec["revision"]),
        ("ISSUE DATE", spec["date"]),
    ]
    for label, value in labels:
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(36, y, label + ": " + value)
        y -= 22
    y -= 22
    canvas.setStrokeColor(GRAY)
    canvas.line(36, y + 10, width - 36, y + 10)
    for line in spec["notes"]:
        canvas.setFont("Helvetica-Bold" if line.isupper() else "Helvetica", 10)
        canvas.drawString(36, y, line)
        y -= 23
    y -= 12
    expected = []
    for index, row in enumerate(spec["expected"]):
        size = 7 if spec.get("smallText") and index == len(spec["expected"]) - 1 else 10
        if spec.get("scan"):
            size = 14
        canvas.setFont("Helvetica", size)
        line = row["excerpt"]
        if spec.get("mixed") and index == 1:
            image = Image.new("RGB", (1100, 90), "white")
            ImageDraw.Draw(image).text((0, 12), line, fill="black", font_size=42)
            canvas.drawImage(ImageReader(image), 36, y - 8, width=420, height=34.4)
            image.close()
        else:
            canvas.drawString(36, y, line)
        region = [
            34,
            round(height - y - size - 2, 1),
            round(
                min(width - 30, 36 + canvas.stringWidth(line, "Helvetica", size) + 2), 1
            ),
            round(height - y + 4, 1),
        ]
        if spec.get("mixed") and index == 1:
            region = [34, round(height - y - 28, 1), 458, round(height - y + 10, 1)]
        expected.append({**row, "manualRegion": region})
        canvas.line(36, y - 11, width - 36, y - 11)
        y -= 46
    if width > 1000:
        canvas.setStrokeColor(BLUE)
        canvas.setLineWidth(2)
        canvas.rect(1220, 450, 710, 400, stroke=1, fill=0)
        canvas.setFont("Helvetica-Bold", 23)
        canvas.drawString(1410, 620, "AHU-01")
        canvas.setFont("Helvetica", 13)
        canvas.drawString(1410, 480, "SCHEMATIC / NOT TO SCALE")
        canvas.line(1220, 900, 1930, 900)
        canvas.drawString(1500, 916, "1200 mm MAX")
        # Unkeyed geometry is deliberately outside the supported parser.
    canvas.setStrokeColor(GRAY)
    canvas.line(36, 55, width - 36, 55)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(36, 38, "FICTIONAL PROJECT / TRAINING AND VERIFICATION ONLY")
    canvas.drawRightString(
        width - 36, 38, spec["sheetId"] + " / REV " + spec["revision"] + " / PDF PAGE 1"
    )
    canvas.showPage()
    canvas.save()
    return stream.getvalue(), expected


def image_pdf(raw, size):
    with pdfium.PdfDocument(raw) as doc:
        page = doc[0]
        bitmap = page.render(scale=2.5)
        try:
            image = bitmap.to_pil().convert("L")
            stream = io.BytesIO()
            canvas = Canvas(stream, pagesize=size, invariant=True)
            canvas.drawImage(ImageReader(image), 0, 0, width=size[0], height=size[1])
            canvas.showPage()
            canvas.save()
            image.close()
        finally:
            bitmap.close()
            page.close()
    return stream.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    reference = {
        "version": "1.0.0",
        "project": "Cypress Crossing Community Pavilion",
        "basis": "Manual fictional design brief, authored independently of extraction output.",
        "documents": [],
    }
    project = new_project(
        "Cypress Crossing Community Pavilion", "CC-041", "Fictional training site", 2
    )
    project["id"] = "cypress-plan-reading"
    for tag, description in (
        ("DR-01", "Steel access door"),
        ("DR-02", "Door with ambiguous schedule source"),
        ("DR-03", "Door with scanned finish note"),
        ("CP-01", "Site drain outlet"),
        ("BP-01", "Lintel base plates"),
        ("AB-01", "Anchor bolts"),
        ("AHU-01", "Pavilion air-handling unit"),
        ("EF-01", "Exhaust fan"),
    ):
        project["items"].append(
            {
                "id": uid(tag),
                "identifier": tag,
                "description": description,
                "documentIds": [],
                "attachmentIds": [],
                "model": "",
                "notes": "Fictional verification item.",
            }
        )
    for spec in SHEETS:
        raw, expected = draw_sheet(spec)
        if spec.get("scan"):
            raw = image_pdf(raw, spec["size"])
        (OUT / spec["filename"]).write_bytes(raw)
        ref = {k: v for k, v in spec.items() if k not in ("notes", "expected")}
        ref.update(expected=expected, pageCount=1)
        reference["documents"].append(ref)
        # The analysis loader accepts Bidding manual as a requirement source.
        document = {
            "id": uid(spec["filename"]),
            "filename": spec["filename"],
            "title": spec["title"],
            "kind": spec["kind"],
            "revision": spec["revision"],
            "active": not spec.get("ambiguous")
            and spec["filename"] != "M-401-rev-B.pdf",
            "data": base64.b64encode(raw).decode(),
            "mime": "application/pdf",
            "pages": review.extract_pages(raw),
        }
        project["documents"].append(document)
        tags = {r["tag"] for r in expected}
        for item in project["items"]:
            if item["identifier"] in tags:
                item["documentIds"].append(document["id"])
    (OUT / "reference.json").write_text(
        json.dumps(reference, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT / "project.json").write_text(
        json.dumps(project, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT / "README.md").write_text(
        """# Fictional plan-reading corpus

Cypress Crossing Community Pavilion is an invented training project. All document
titles, design values and requirement excerpts were authored for this application.
The manual reference register is `reference.json`. It includes expected values,
original units, phases and page regions independently specified before extraction.

Restore `project.json` as a separate project to inspect the source PDFs. Analyze
the active documents, then confirm the printed source identity and inspect each
proposal before using it as a procurement requirement. The E-501 source is an
image-only PDF and requires local English OCR. M-401 is a 36 by 24 inch sheet;
its geometry is deliberately schematic and must not be used for measurement.
S-301 includes a 7-point submission note.

The revised M-401-B issue and ambiguous A-099 page start inactive. Use them for
revision and title-block confirmation exercises. A-099 has two printed sheet and
revision candidates. The civil detail and two specification references are
deliberately absent. A matching sheet title never settles which revision governs.

Native extraction is an explicit-text parser. It retains legends and context but
does not independently interpret construction symbols, calculate design loads,
verify manufacturer claims or infer unprinted dimensions.
""",
        encoding="utf-8",
    )
    print(
        f"Wrote {len(SHEETS)} fictional source PDFs and {sum(len(s['expected']) for s in SHEETS)} manually specified requirements."
    )


if __name__ == "__main__":
    main()
