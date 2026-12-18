"""Cited plan-reading proposals from local PDF text, OCR and optional image inference.

Coordinates use PDF points with a top-left origin. Proposals need a reviewer before
they enter the deterministic submittal comparison engine.
"""

import base64
import copy
import csv
import hashlib
import io
import json
import math
import re
import subprocess
import tempfile
import time
from contextlib import ExitStack
from datetime import date
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw
import pypdfium2 as pdfium

from . import review


VERSION = "1.0.0"
PHASES = ("bid", "construction", "closeout", "unspecified")
IDENTITY_FIELDS = ("sheetId", "title", "discipline", "revision", "issueDate")
DISCIPLINES = {
    "A": "Architectural",
    "C": "Civil",
    "S": "Structural",
    "M": "Mechanical",
    "E": "Electrical",
    "P": "Plumbing",
    "F": "Fire protection",
}
TAG = r"[A-Z]{1,8}-\d{1,5}(?:-[A-Z0-9]+)?"
KEYS = {
    "Supply voltage": ("supply voltage", "voltage"),
    "Power phase": ("power phase", "phase"),
    "Cabinet width": ("cabinet width",),
    "Cabinet height": ("cabinet height",),
    "Cabinet depth": ("cabinet depth",),
    "Width": ("width", "clear width"),
    "Height": ("height",),
    "Depth": ("depth",),
    "Thickness": ("thickness",),
    "Service clearance": ("service clearance", "clearance"),
    "Outlet connection": ("outlet connection", "connection size", "connection"),
    "Casing finish": ("casing finish", "finish", "coating"),
    "Material": ("casing material", "material"),
    "Airflow": ("airflow", "air flow"),
    "Capacity": ("capacity", "rated capacity"),
    "Model": ("model", "exact model"),
    "Manufacturer": ("manufacturer",),
    "Accessory": ("accessory", "accessories", "required accessory"),
    "Controls": ("controls", "control"),
    "Certification": ("certification", "listing", "certificate"),
    "Description": ("description", "product description"),
    "Submission requirement": ("submission requirement",),
}
NUMERIC_UNITS = {
    "v",
    "kv",
    "mm",
    "cm",
    "m",
    "in",
    "inch",
    "inches",
    "ft",
    "w",
    "kw",
    "cfm",
    "l/s",
    "l/min",
    "m3/s",
    "m³/s",
    "gpm (us)",
    "pa",
    "kpa",
    "hz",
    "a",
    "kg",
    "lb",
}
UNIT_ALIASES = {
    "in.": "in",
    "inch": "in",
    "inches": "in",
    "volts": "V",
    "v": "V",
    "kv": "kV",
    "m3/s": "m³/s",
    "kw": "kW",
    "w": "W",
    "pa": "Pa",
    "kpa": "kPa",
    "hz": "Hz",
}
CORRECTION_FIELDS = {
    "tag",
    "key",
    "value",
    "unit",
    "operator",
    "condition",
    "submissionPhase",
    "uncertainty",
}


def _text(value):
    return "" if value is None else str(value).strip()


def _norm(value):
    return " ".join(_text(value).casefold().split())


def _hash(value):
    return hashlib.sha256(value).hexdigest()


def source_hash(document):
    try:
        return _hash(base64.b64decode(document["data"], validate=True))
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("The document has no valid original PDF bytes.") from exc


def _raw(document):
    try:
        return base64.b64decode(document["data"], validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("Choose a retained source PDF.") from exc


def _box(value, width, height):
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 4
        or any(type(v) not in (int, float) for v in value)
    ):
        raise ValueError("A source region needs four PDF-point coordinates.")
    left, top, right, bottom = map(float, value)
    if (
        not all(math.isfinite(v) for v in value)
        or not 0 <= left < right <= width
        or not 0 <= top < bottom <= height
    ):
        raise ValueError("The source region is outside its PDF page.")
    return [round(left, 3), round(top, 3), round(right, 3), round(bottom, 3)]


def _render(page, bbox=None, max_side=2200):
    width, height = page.get_size()
    if bbox is None:
        bbox = [0.0, 0.0, width, height]
    left, top, right, bottom = _box(bbox, width, height)
    scale = min(5.0, max_side / max(right - left, bottom - top))
    crop = (left, height - bottom, width - right, top)
    bitmap = page.render(scale=scale, crop=crop)
    try:
        image = bitmap.to_pil().copy()
    finally:
        bitmap.close()
    return image


def get_region(document, page, bbox=None, highlight=None):
    """Return original source pixels, with an optional translucent evidence box."""
    if type(page) is not int or page < 1:
        raise ValueError("Choose a positive PDF page number.")
    with pdfium.PdfDocument(_raw(document)) as pdf:
        if page > len(pdf):
            raise ValueError("The source page is outside this document.")
        source = pdf[page - 1]
        try:
            width, height = source.get_size()
            bounds = _box(bbox or [0, 0, width, height], width, height)
            image = _render(source, bounds)
            try:
                if highlight:
                    h = _box(highlight, width, height)
                    sx, sy = image.width / (bounds[2] - bounds[0]), image.height / (
                        bounds[3] - bounds[1]
                    )
                    rect = [
                        (h[0] - bounds[0]) * sx,
                        (h[1] - bounds[1]) * sy,
                        (h[2] - bounds[0]) * sx,
                        (h[3] - bounds[1]) * sy,
                    ]
                    if (
                        rect[2] > 0
                        and rect[3] > 0
                        and rect[0] < image.width
                        and rect[1] < image.height
                    ):
                        layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
                        ImageDraw.Draw(layer).rectangle(
                            rect,
                            fill=(255, 198, 42, 75),
                            outline=(197, 100, 0, 255),
                            width=3,
                        )
                        image = Image.alpha_composite(image.convert("RGBA"), layer)
                with io.BytesIO() as stream:
                    image.save(stream, "PNG")
                    return stream.getvalue()
            finally:
                image.close()
        finally:
            source.close()


def _display_box(page, rectangle):
    """Map unrotated PDF text coordinates into the displayed crop-box frame."""
    crop_left, crop_bottom, crop_right, crop_top = page.get_bbox()
    left, bottom, right, top = rectangle
    left, right = max(left, crop_left) - crop_left, min(right, crop_right) - crop_left
    bottom, top = (
        max(bottom, crop_bottom) - crop_bottom,
        min(top, crop_top) - crop_bottom,
    )
    if right <= left or top <= bottom:
        return None
    width, height = crop_right - crop_left, crop_top - crop_bottom
    rotation = page.get_rotation()
    if rotation == 90:
        return [bottom, left, top, right]
    if rotation == 180:
        return [width - right, bottom, width - left, top]
    if rotation == 270:
        return [height - top, width - right, height - bottom, width - left]
    return [left, height - top, right, height - bottom]


def _native_regions(page):
    width, height = page.get_size()
    text_page = page.get_textpage()
    try:
        regions = []
        count = text_page.count_rects()
        for index in range(count):
            left, bottom, right, top = text_page.get_rect(index)
            text = text_page.get_text_bounded(left, bottom, right, top).strip()
            bbox = _display_box(page, [left, bottom, right, top])
            if text and bbox:
                regions.append({"bbox": bbox, "text": text, "method": "PDF text"})
        if page.get_rotation():
            return regions
        # A horizontal table row often arrives as separate cell rectangles.
        rows = []
        for region in sorted(
            regions, key=lambda r: (round(r["bbox"][1] / 3), r["bbox"][0])
        ):
            if (
                rows
                and abs(rows[-1]["bbox"][1] - region["bbox"][1]) < 2.5
                and region["bbox"][0] >= rows[-1]["bbox"][2] - 1
            ):
                old = rows[-1]
                old["text"] += " " + region["text"]
                old["bbox"] = [
                    old["bbox"][0],
                    min(old["bbox"][1], region["bbox"][1]),
                    region["bbox"][2],
                    max(old["bbox"][3], region["bbox"][3]),
                ]
            else:
                rows.append(copy.deepcopy(region))
        return rows
    finally:
        text_page.close()


def _tiles(width, height):
    # Limit raster dimensions while keeping readable text at a useful DPI.
    if max(width, height) <= 1400:
        return [[0.0, 0.0, width, height]]
    side, overlap = 720.0, 48.0
    xs, ys = [0.0], [0.0]
    while xs[-1] + side < width:
        xs.append(xs[-1] + side - overlap)
    while ys[-1] + side < height:
        ys.append(ys[-1] + side - overlap)
    return [[x, y, min(x + side, width), min(y + side, height)] for y in ys for x in xs]


def _ocr_regions(page):
    exe, data = review._ocr_paths()
    if not exe:
        return [], [
            "Local English OCR is unavailable. Supply a readable PDF or install local OCR tools."
        ]
    width, height = page.get_size()
    regions, questions = [], []
    for bounds in _tiles(width, height):
        image = _render(page, bounds, max_side=2600)
        try:
            with tempfile.TemporaryDirectory(prefix="procurement-plan-ocr-") as tmp:
                file = Path(tmp) / "region.png"
                image.save(file)
                args = [exe, str(file), "stdout", "-l", "eng", "--psm", "11"]
                if data:
                    args += ["--tessdata-dir", data]
                result = subprocess.run(
                    args + ["-c", "tessedit_create_tsv=1"],
                    capture_output=True,
                    timeout=40,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if result.returncode:
                    questions.append("A page region could not be read by local OCR.")
                    continue
                groups = {}
                table = csv.DictReader(
                    io.StringIO(result.stdout.decode("utf-8-sig", "replace")),
                    delimiter="\t",
                )
                if not {
                    "level",
                    "text",
                    "left",
                    "top",
                    "width",
                    "height",
                    "conf",
                } <= set(table.fieldnames or []):
                    questions.append(
                        "Local OCR did not produce a coordinate table. Verify the installed engine."
                    )
                    continue
                for word in table:
                    if word["level"] != "5" or not word["text"].strip():
                        continue
                    key = tuple(word[k] for k in ("block_num", "par_num", "line_num"))
                    groups.setdefault(key, []).append(word)
                sx, sy = (bounds[2] - bounds[0]) / image.width, (
                    bounds[3] - bounds[1]
                ) / image.height
                for words in groups.values():
                    x = min(int(w["left"]) for w in words)
                    y = min(int(w["top"]) for w in words)
                    right = max(int(w["left"]) + int(w["width"]) for w in words)
                    bottom = max(int(w["top"]) + int(w["height"]) for w in words)
                    confidence = min(float(w["conf"]) for w in words)
                    regions.append(
                        {
                            "bbox": [
                                bounds[0] + x * sx,
                                bounds[1] + y * sy,
                                bounds[0] + right * sx,
                                bounds[1] + bottom * sy,
                            ],
                            "text": " ".join(w["text"] for w in words),
                            "method": "Local OCR • verify",
                            "confidence": round(confidence, 1),
                        }
                    )
        finally:
            image.close()
    dedup = {}
    for region in regions:
        key = (_norm(region["text"]), round(region["bbox"][1] / 8))
        if key not in dedup or region.get("confidence", 0) > dedup[key].get(
            "confidence", 0
        ):
            dedup[key] = region
    unique = []
    candidates = sorted(dedup.values(), key=lambda r: len(r["text"]), reverse=True)
    for region in candidates:
        if not any(
            _norm(region["text"]) in _norm(known["text"])
            and abs(region["bbox"][1] - known["bbox"][1]) < 5
            and region["bbox"][0] < known["bbox"][2]
            and region["bbox"][2] > known["bbox"][0]
            for known in unique
        ):
            unique.append(region)
    return sorted(unique, key=lambda r: (r["bbox"][1], r["bbox"][0])), questions


def _exact_excerpt(indexed, text):
    text = text.strip()
    if text in indexed:
        return text
    tokens = re.split(r"\s+", text)
    match = re.search(r"\s+".join(re.escape(token) for token in tokens), indexed, re.I)
    return match[0] if match else ""


def _overlaps_text(region, native):
    left, top, right, bottom = region["bbox"]
    for known in native:
        l, t, r, b = known["bbox"]
        intersection = max(0, min(right, r) - max(left, l)) * max(
            0, min(bottom, b) - max(top, t)
        )
        smaller = min((right - left) * (bottom - top), (r - l) * (b - t))
        if smaller > 0 and intersection / smaller > 0.5:
            return True
    return False


def _has_raster_content(page):
    return any(page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]))


def _citation(document, page, text, region=None):
    citation = {
        "documentId": document["id"],
        "revision": document.get("revision", ""),
        "sheetId": page["identity"]["sheetId"],
        "page": page["number"],
        "excerpt": text,
        "method": region["method"] if region else "PDF text",
        "sourceHash": source_hash(document),
        "sheetRevision": page["identity"]["revision"],
        "issueDate": page["identity"]["issueDate"],
    }
    if region:
        citation["bbox"] = _box(region["bbox"], page["width"], page["height"])
    return citation


def _identity(text, document):
    def distinct(pattern):
        return list(
            dict.fromkeys(m.strip() for m in re.findall(pattern, text, re.I | re.M))
        )

    sheets = distinct(
        r"^(?:SHEET(?: NUMBER| ID)?|DOCUMENT ID)\s*[:#]?\s*([A-Z]\s*[-.]?\s*\d{2,4}(?:\.\d+)?|\d{2}\s+\d{2}\s+\d{2})\b"
    )
    if not sheets:
        sheets = distinct(r"^([ACSMEPF]-\d{2,4}(?:\.\d+)?)\s*(?:/|\||\s{2,})\s*REV")
    revisions = distinct(r"\bREV(?:ISION)?\s*[:#]?\s*([A-Z0-9][A-Z0-9.-]{0,15})\b")
    titles = distinct(r"^(?:DRAWING TITLE|SHEET TITLE|DOCUMENT TITLE)\s*:\s*(.+)$")
    disciplines = distinct(r"^DISCIPLINE\s*:\s*(.+)$")
    dates = distinct(r"\b(?:ISSUE DATE|ISSUED)\s*:\s*(\d{4}-\d{2}-\d{2})\b")
    questions = []
    for label, values in (
        ("sheet identifier", sheets),
        ("revision", revisions),
        ("drawing title", titles),
        ("discipline", disciplines),
        ("issue date", dates),
    ):
        if len(values) != 1:
            questions.append(
                "Confirm the printed "
                + label
                + (
                    "; competing values were found."
                    if values
                    else "; it was not identified."
                )
            )
    sheet = (
        re.sub(r"\s+", "", sheets[0])
        if sheets and not sheets[0][0].isdigit()
        else (sheets[0] if sheets else "")
    )
    discipline = (
        disciplines[0] if len(disciplines) == 1 else DISCIPLINES.get(sheet[:1], "")
    )
    revision = revisions[0] if len(revisions) == 1 else ""
    if revision and _norm(revision) != _norm(document.get("revision")):
        questions.append(
            "The printed revision differs from the document revision label. Confirm applicability."
        )
    issue = dates[0] if len(dates) == 1 else ""
    if issue:
        try:
            date.fromisoformat(issue)
        except ValueError:
            questions.append(
                "The printed issue date is invalid. Confirm the correct date."
            )
            issue = ""
    return {
        "sheetId": sheet,
        "title": titles[0] if len(titles) == 1 else "",
        "discipline": discipline,
        "revision": revision,
        "issueDate": issue,
        "state": "confirmation-required" if questions else "identified",
        "questions": questions,
        "printed": {
            "sheetIds": sheets,
            "revisions": revisions,
            "titles": titles,
            "issueDates": dates,
        },
    }


def _phase(text):
    if re.search(
        r"\b(closeout|as[- ]built|operation(?:s)? and maintenance|o&m)\b", text, re.I
    ):
        return "closeout"
    if re.search(r"\b(bid[- ]time|with (?:the )?bid|at bid|bidding)\b", text, re.I):
        return "bid"
    if re.search(
        r"\b(construction|before (?:fabrication|ordering|installation)|shop drawing|submittal)\b",
        text,
        re.I,
    ):
        return "construction"
    return "unspecified"


def _explicit_lines(indexed):
    phase = "unspecified"
    for number, line in enumerate(indexed.splitlines(), 1):
        if re.match(
            r"^\s*(?:BID[- ]TIME|CONSTRUCTION|CLOSEOUT)(?:\s+SUBMISSIONS)?\s*:?\s*$",
            line,
            re.I,
        ):
            phase = (
                "construction"
                if re.search("construction", line, re.I)
                else _phase(line)
            )
        fields = _parse_line(line.strip(), phase)
        if fields:
            yield number, line.strip(), fields


def _parse_line(line, default_phase="unspecified"):
    cleaned = re.sub(
        r"^(?:BID[- ]TIME|CONSTRUCTION|CLOSEOUT)\s*:\s*", "", line, flags=re.I
    )
    tagged = re.match(r"^(" + TAG + r")\s*(?:\||:|—)?\s+(.+)$", cleaned)
    tag, body = (tagged[1], tagged[2]) if tagged else ("", cleaned)
    if "|" in body:
        body = ": ".join(s.strip() for s in body.split("|", 1))
    if re.match(r"submit\b", body, re.I) or (
        re.match(r"provide\b", body, re.I)
        and re.search(
            r"\b(submittals?|shop drawings?|certificates?|samples?|bid|manuals?|closeout|submission)\b",
            body,
            re.I,
        )
    ):
        return dict(
            tag=tag,
            key="Submission requirement",
            value=body.rstrip("."),
            unit="",
            operator="technical",
            condition="",
            submissionPhase=(
                _phase(line) if _phase(line) != "unspecified" else default_phase
            ),
        )
    for key, aliases in KEYS.items():
        pattern = (
            r"^(?:"
            + "|".join(re.escape(a) for a in sorted(aliases, key=len, reverse=True))
            + r")\s*(shall not exceed|must not exceed|shall be at least|shall be|shall include|must be|minimum|maximum|at least|not less than|not more than|shall equal|:|=|>=|<=)\s*(.+)$"
        )
        match = re.match(pattern, body, re.I)
        if not match:
            continue
        cue, raw = match[1].casefold(), match[2].strip()
        operator = (
            "max"
            if cue
            in ("shall not exceed", "must not exceed", "maximum", "not more than", "<=")
            else (
                "min"
                if cue
                in ("shall be at least", "minimum", "at least", "not less than", ">=")
                else "eq"
            )
        )
        condition = ""
        if " at " in raw:
            raw, condition = raw.split(" at ", 1)
        raw = raw.rstrip(".")
        number = re.fullmatch(
            r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(\S+(?:\s*\(US\))?)", raw
        )
        value, unit, original_unit = raw, "", ""
        if number and number[2].casefold().rstrip(".") in NUMERIC_UNITS:
            value, original_unit = number[1], number[2]
            unit = UNIT_ALIASES.get(original_unit.casefold(), original_unit)
        return dict(
            tag=tag,
            key=key,
            value=value,
            unit=unit,
            originalValue=raw,
            originalUnit=original_unit,
            operator=operator,
            condition=condition,
            submissionPhase=(
                _phase(line) if _phase(line) != "unspecified" else default_phase
            ),
        )
    return None


def _ground_value(proposal, excerpt):
    value, unit, condition = (
        _text(proposal.get(k)) for k in ("value", "unit", "condition")
    )
    if (
        not value
        or not _text(proposal.get("key"))
        or proposal.get("operator", "eq") not in review.OPERATORS
    ):
        raise ValueError(
            "The proposed requirement is missing a supported key, value or operator."
        )
    if review._decimal(value) is not None:
        if not review._quoted_number({"excerpt": excerpt}, value):
            raise ValueError(
                "The numeric value does not occur in the supporting source excerpt."
            )
        if unit and not re.search(
            r"(?<!\w)" + re.escape(unit) + r"(?!\w)", excerpt, re.I
        ):
            aliases = [
                k for k, v in UNIT_ALIASES.items() if v.casefold() == unit.casefold()
            ]
            if not any(
                re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", excerpt, re.I)
                for a in aliases
            ):
                raise ValueError(
                    "The unit does not occur in the supporting source excerpt."
                )
    elif _norm(value) not in _norm(excerpt):
        raise ValueError("The proposed value does not occur in the source excerpt.")
    if condition and _norm(condition) not in _norm(excerpt):
        raise ValueError(
            "The operating condition does not occur in the source excerpt."
        )
    tag = _text(proposal.get("tag"))
    if tag and not re.search(
        r"(?<![A-Z0-9-])" + re.escape(tag) + r"(?![A-Z0-9-])", excerpt, re.I
    ):
        raise ValueError("The equipment tag does not occur in the supporting excerpt.")
    if proposal.get("submissionPhase", "unspecified") not in PHASES:
        raise ValueError(
            "Choose bid, construction, closeout or unspecified submission phase."
        )
    if len(value) > 2000 or len(_text(proposal.get("key"))) > 120:
        raise ValueError("Split the source into individual requirements.")
    explicit = _parse_line(excerpt)
    if explicit and proposal.get("key") != "Submission requirement":
        aliases = KEYS.get(proposal["key"], (proposal["key"],))
        if not any(
            re.search(r"\b" + re.escape(alias) + r"\b", excerpt, re.I)
            for alias in aliases
        ):
            raise ValueError(
                "The characteristic is not identified in this supporting excerpt."
            )
        if review._decimal(value) is not None:
            if review._decimal(explicit["value"]) != review._decimal(value) or _norm(
                explicit["unit"]
            ) != _norm(unit):
                raise ValueError(
                    "The proposed measurement must retain the explicit source value and unit."
                )
        if proposal.get("operator") not in (explicit["operator"], "technical"):
            raise ValueError(
                "The proposed operator contradicts the explicit source constraint."
            )
    elif proposal.get("key") != "Submission requirement":
        raise ValueError(
            "This source wording needs manual technical review; no supported explicit characteristic was parsed."
        )


def _proposal(document, page, fields, excerpt, region=None, origin="native"):
    _ground_value(fields, excerpt)
    citation = _citation(document, page, excerpt, region)
    identity = f"{document['id']}|{page['number']}|{fields.get('tag','')}|{fields['key']}|{fields.get('submissionPhase','unspecified')}|{excerpt}"
    uncertainty = []
    if page["identity"]["state"] == "confirmation-required":
        uncertainty.append("Sheet identity or revision needs reviewer confirmation.")
    if origin == "ocr":
        uncertainty.append("Verify locally recognized text against the source pixels.")
    if not region:
        uncertainty.append("No precise source region was identified.")
    if fields["key"] in ("Capacity", "Airflow") and not fields.get("condition"):
        uncertainty.append("The performance operating condition is missing.")
    return {
        "id": "pr-" + _hash(identity.encode())[:24],
        **fields,
        "citation": citation,
        "context": [],
        "uncertainty": uncertainty,
        "origin": origin,
        "status": "proposed",
        "recheck": False,
    }


def _context_and_refs(document, page, indexed):
    context, references = [], []
    mode = ""
    for line in indexed.splitlines():
        line = line.strip()
        heading = re.match(
            r"^(LEGEND|ABBREVIATIONS|GENERAL NOTES|KEYED NOTES|SCHEDULE|EQUIPMENT SCHEDULE|SUBMISSION REQUIREMENTS)\b",
            line,
            re.I,
        )
        if heading:
            mode = heading[1].casefold()
        if mode and line:
            context.append(
                {
                    "kind": mode,
                    "text": line,
                    "citation": _citation(document, page, line),
                }
            )
        pattern = r"\b(?:SEE|REFER TO|PER)\s+((?:\d+\s*/\s*)?[ACSMEPF]-\d{2,4}(?:\.\d+)?|SECTION\s+\d{2}\s+\d{2}\s+\d{2})\b"
        for match in re.finditer(pattern, line, re.I):
            references.append(
                {
                    "target": match[1],
                    "status": "unresolved",
                    "source": _citation(document, page, line),
                    "question": "Confirm the referenced document and applicable revision.",
                }
            )
    return context, references


def _resolve_references(pages, all_documents):
    targets = {}
    for document in all_documents:
        if not document.get("active", True):
            continue
        for page in document.get("pages", []):
            saved = document.get("planReading", {})
            identity_page = next(
                (p for p in saved.get("pages", []) if p["number"] == page["number"]), {}
            )
            printed = (
                identity_page.get("identity")
                if saved.get("sourceHash") == source_hash(document)
                else None
            )
            printed = printed or _identity(page.get("text", ""), document)
            if printed["sheetId"]:
                targets.setdefault(_norm(printed["sheetId"]), []).append(
                    {
                        "documentId": document["id"],
                        "page": page["number"],
                        "revision": document.get("revision", ""),
                        "identityConfirmed": printed["state"]
                        != "confirmation-required",
                    }
                )
    for page in pages:
        for reference in page["references"]:
            target = re.sub(
                r"^(?:\d+\s*/\s*|SECTION\s+)", "", reference["target"], flags=re.I
            )
            matches = targets.get(_norm(target), [])
            reference["matches"] = matches
            if len(matches) == 1 and matches[0]["identityConfirmed"]:
                reference["status"], reference["question"] = "resolved", ""
            elif len(matches) > 1:
                reference["status"] = "ambiguous"
                reference["question"] = (
                    "Several applicable source revisions match this reference. Confirm the intended one."
                )


def validate_model_proposals(output, document, page, indexed, metrics=None):
    """Return grounded model proposals and questions; supplied citations never govern."""
    if isinstance(output, dict):
        output = output.get("proposals", output.get("findings"))
    if not isinstance(output, list) or len(output) > 100:
        return [], ["The local model did not return a bounded proposal list."]
    if metrics is not None:
        metrics["rawProposals"] = metrics.get("rawProposals", 0) + len(output)
    proposals, questions = [], []
    for candidate in output:
        try:
            if not isinstance(candidate, dict):
                raise ValueError("A model proposal was not a structured object.")
            fields = {
                k: _text(candidate.get(k))
                for k in ("tag", "key", "value", "unit", "condition")
            }
            fields["operator"] = candidate.get("operator", "eq")
            fields["submissionPhase"] = candidate.get("submissionPhase", "unspecified")
            if fields["key"] not in KEYS:
                raise ValueError(
                    "A model proposal used an unsupported characteristic. Enter it manually for technical review."
                )
            citation = candidate.get("citation") or {}
            if not isinstance(citation, dict):
                raise ValueError(
                    "A model source reference was not a structured citation."
                )
            requested = candidate.get("excerpt") or citation.get("excerpt")
            excerpt = _exact_excerpt(indexed, _text(requested)) if requested else ""
            if not excerpt:
                raise ValueError(
                    "A local-model quotation could not be verified in the indexed source page."
                )
            if (
                citation.get("documentId", document["id"]) != document["id"]
                or citation.get("page", page["number"]) != page["number"]
            ):
                raise ValueError("A model proposal cited another document or PDF page.")
            explicit = [
                parsed
                for _, line, parsed in _explicit_lines(indexed)
                if _norm(line) == _norm(excerpt)
            ]
            if not explicit:
                raise ValueError(
                    "The model quotation is outside the supported explicit requirement grammar. Keep it unresolved for manual technical review."
                )
            variants = {
                tuple(
                    _norm(row.get(k))
                    for k in (
                        "tag",
                        "key",
                        "value",
                        "unit",
                        "operator",
                        "condition",
                        "submissionPhase",
                    )
                )
                for row in explicit
            }
            if len(variants) != 1:
                raise ValueError(
                    "This repeated source quotation has conflicting submission phases or characteristic context. Select and review each source occurrence manually."
                )
            parsed = explicit[0]
            checked_fields = (
                "tag",
                "key",
                "value",
                "unit",
                "operator",
                "condition",
                "submissionPhase",
            )
            differences = [
                k for k in checked_fields if _norm(fields[k]) != _norm(parsed.get(k))
            ]
            if differences:
                raise ValueError(
                    "The model fields differ from the explicit source in "
                    + ", ".join(differences)
                    + ". Keep the proposal unresolved; source parsing has not corrected the model output."
                )
            region = next(
                (
                    r
                    for r in page["regions"]
                    if _norm(excerpt) in _norm(r["text"])
                    or _norm(r["text"]) in _norm(excerpt)
                ),
                None,
            )
            proposal = _proposal(document, page, fields, excerpt, region, "local-model")
            proposal["uncertainty"].append(
                "Local-model proposal. Verify the characteristic, selected configuration and source context."
            )
            proposals.append(proposal)
        except (ValueError, TypeError) as exc:
            questions.append(str(exc))
    if metrics is not None:
        metrics["acceptedProposals"] = metrics.get("acceptedProposals", 0) + len(
            proposals
        )
        metrics["rejectedProposals"] = (
            metrics.get("rejectedProposals", 0) + len(output) - len(proposals)
        )
    return proposals, list(dict.fromkeys(questions))


def analyze(document, all_documents=None, ocr=False, model=None, progress=None):
    """Analyze retained bytes, preserving existing index text and reviewed corrections."""
    start = time.perf_counter()
    raw = _raw(document)
    digest = _hash(raw)
    previous = document.get("planReading") or {}
    transcript_excerpts = {
        _norm(p["correctedCitation"].get("excerpt"))
        for p in previous.get("proposals", [])
        if p.get("correctedCitation") and previous.get("sourceHash") == digest
    }
    prior_pages = {p["number"]: p for p in previous.get("pages", [])}
    indexed_pages = {p["number"]: p for p in document.get("pages", [])}
    pages, proposals, questions = [], [], []
    model_metrics = {"rawProposals": 0, "acceptedProposals": 0, "rejectedProposals": 0}
    with pdfium.PdfDocument(raw) as pdf:
        if len(pdf) > 2000:
            raise ValueError("Split plan documents into at most 2,000 PDF pages.")
        for index in range(len(pdf)):
            if progress:
                progress(f"Reading PDF page {index+1} of {len(pdf)}.")
            pdfpage = pdf[index]
            try:
                width, height = pdfpage.get_size()
                regions = _native_regions(pdfpage)
                page_questions = []
                raster = _has_raster_content(pdfpage)
                extra_ocr = []
                if ocr and (not regions or raster):
                    recognized, page_questions = _ocr_regions(pdfpage)
                    extra_ocr = [
                        r for r in recognized if not _overlaps_text(r, regions)
                    ]
                    regions += extra_ocr
                elif regions and raster:
                    page_questions.append(
                        "This page contains raster content. Image-only notes remain unresolved until local OCR or source inspection."
                    )
                saved = indexed_pages.get(index + 1)
                if not saved:
                    saved = {"number": index + 1, "text": "", "method": "Unreadable"}
                    document.setdefault("pages", []).append(saved)
                if not saved.get("text", "").strip() and regions:
                    saved.update(
                        text="\n".join(r["text"] for r in regions),
                        method=regions[0]["method"],
                    )
                elif extra_ocr:
                    additional = [
                        r["text"]
                        for r in extra_ocr
                        if not _exact_excerpt(saved["text"], r["text"])
                    ]
                    if additional:
                        saved["text"] += "\n" + "\n".join(additional)
                        saved["method"] = "PDF text + Local OCR • verify"
                indexed = saved.get("text", "")
                identity = _identity(indexed, document)
                prior_identity = prior_pages.get(index + 1, {}).get("identity", {})
                if (
                    previous.get("sourceHash") == digest
                    and prior_identity.get("state") == "confirmed"
                ):
                    identity = copy.deepcopy(prior_identity)
                page = {
                    "number": index + 1,
                    "width": width,
                    "height": height,
                    "identity": identity,
                    "regions": [],
                    "questions": page_questions,
                }
                for n, region in enumerate(regions):
                    page["regions"].append(
                        {
                            "id": f"p{index+1}-r{n+1}",
                            **region,
                            "bbox": _box(region["bbox"], width, height),
                        }
                    )
                page["context"], page["references"] = _context_and_refs(
                    document, page, indexed
                )
                occurrences = {}
                for line_number, excerpt, fields in _explicit_lines(indexed):
                    matches = [
                        r for r in page["regions"] if _norm(excerpt) == _norm(r["text"])
                    ]
                    count = occurrences.get(_norm(excerpt), 0)
                    region = matches[min(count, len(matches) - 1)] if matches else None
                    occurrences[_norm(excerpt)] = count + 1
                    if not region and _norm(excerpt) in transcript_excerpts:
                        continue
                    origin = (
                        "ocr"
                        if "OCR"
                        in (region or {}).get("method", saved.get("method", ""))
                        else "native"
                    )
                    proposal = _proposal(
                        document, page, fields, excerpt, region, origin
                    )
                    proposal["citation"]["sourceLine"] = line_number
                    proposal["context"] = page["context"]
                    proposals.append(proposal)
                if previous.get("sourceHash") == digest:
                    manual_regions = [
                        copy.deepcopy(r)
                        for r in prior_pages.get(index + 1, {}).get("regions", [])
                        if r.get("method", "").startswith("Reviewer transcription")
                    ]
                    page["regions"].extend(manual_regions)
                if not indexed.strip():
                    page["questions"].append(
                        "Unreadable page. Requirement coverage remains unresolved."
                    )
                if model:
                    tiles = _tiles(width, height)
                    for tile_number, bounds in enumerate(tiles, 1):
                        if progress:
                            progress(
                                f"Local image inspection on PDF page {index+1} of {len(pdf)}, region {tile_number} of {len(tiles)}."
                            )
                        image = _render(pdfpage, bounds, max_side=1800)
                        try:
                            buffer = io.BytesIO()
                            image.save(buffer, "PNG")
                            context = {
                                "documentId": document["id"],
                                "page": index + 1,
                                "sheetId": identity["sheetId"],
                                "revision": document.get("revision", ""),
                                "bbox": bounds,
                                "pageSize": [width, height],
                                "sourceText": indexed,
                                "text": "\n".join(
                                    r["text"]
                                    for r in page["regions"]
                                    if bounds[0] <= r["bbox"][0] < bounds[2]
                                    and bounds[1] <= r["bbox"][1] < bounds[3]
                                ),
                                "discipline": identity["discipline"],
                                "supportedKeys": list(KEYS),
                            }
                            proposed = model(buffer.getvalue(), context)
                            rows, rejected = validate_model_proposals(
                                proposed, document, page, indexed, metrics=model_metrics
                            )
                            proposals.extend(rows)
                            questions.extend(rejected)
                        except (ValueError, RuntimeError, OSError, TimeoutError) as exc:
                            questions.append(
                                "Local-model inspection unresolved: " + str(exc)
                            )
                        finally:
                            image.close()
                pages.append(page)
            finally:
                pdfpage.close()
    _resolve_references(pages, all_documents or [document])
    unique = {}
    for proposal in proposals:
        key = (
            proposal["tag"],
            proposal["key"],
            proposal["submissionPhase"],
            proposal["citation"]["page"],
            proposal["citation"]["excerpt"],
        )
        if key not in unique:
            unique[key] = proposal
    proposals = list(unique.values())
    prior = {p["id"]: p for p in previous.get("proposals", [])}
    for proposal in proposals:
        old = prior.get(proposal["id"])
        if old:
            for key in (
                "status",
                "corrections",
                "itemId",
                "requirementId",
                "reviewedAt",
                "recheck",
                "correctedCitation",
                "transcriptions",
                "originalExtraction",
            ):
                if key in old:
                    proposal[key] = copy.deepcopy(old[key])
            if (
                previous.get("sourceHash") != digest
                or previous.get("version") != VERSION
                or bool(previous.get("modelUsed")) != bool(model)
            ):
                proposal["recheck"] = True
            if proposal.get("corrections"):
                proposal.update(copy.deepcopy(proposal["corrections"]))
            if old.get("correctedCitation") and previous.get("sourceHash") == digest:
                proposal["citation"] = copy.deepcopy(old["correctedCitation"])
                proposal["origin"] = "reviewer"
    current_ids = {p["id"] for p in proposals}
    for old in prior.values():
        if old["id"] not in current_ids and (
            old.get("status") != "proposed" or old.get("corrections")
        ):
            proposals.append({**copy.deepcopy(old), "recheck": True, "archived": True})
    for page in pages:
        questions.extend(page["identity"]["questions"] + page["questions"])
        questions.extend(r["question"] for r in page["references"] if r["question"])
    return {
        "version": VERSION,
        "sourceHash": digest,
        "pages": pages,
        "proposals": proposals,
        "questions": list(dict.fromkeys(questions)),
        "modelUsed": bool(model),
        "metrics": {
            "seconds": round(time.perf_counter() - start, 3),
            "pageCount": len(pages),
            "proposalCount": len(proposals),
            "indexedRegions": sum(len(p["regions"]) for p in pages),
            "model": model_metrics,
        },
    }


def apply(project, op, payload):
    document = review._find(project["documents"], payload.get("documentId"), "document")
    analysis = document.get("planReading")
    if not analysis or analysis.get("sourceHash") != source_hash(document):
        raise ValueError(
            "Analyze the current source document before reviewing its proposals."
        )
    if not document.get("active", True):
        raise ValueError(
            "Choose an applicable source revision before accepting evidence."
        )
    if op == "plan-identity":
        if payload.get("confirmed") is not True:
            raise ValueError(
                "Confirm the printed identity and revision against the source page."
            )
        page = next(
            (p for p in analysis["pages"] if p["number"] == payload.get("page")), None
        )
        if not page:
            raise ValueError("Choose a source PDF page.")
        identity = payload.get("identity") or {}
        if any(
            not isinstance(identity.get(k), str) or not identity[k].strip()
            for k in IDENTITY_FIELDS
        ):
            raise ValueError(
                "Record the sheet identifier, title, discipline, revision and issue date."
            )
        if identity["issueDate"] != "not printed":
            try:
                date.fromisoformat(identity["issueDate"])
            except ValueError as exc:
                raise ValueError(
                    "Use YYYY-MM-DD for the issue date, or record 'not printed'."
                ) from exc
        old_questions = page["identity"]["questions"]
        page["identity"] = {
            **page["identity"],
            **{k: identity[k].strip() for k in IDENTITY_FIELDS},
            "state": "confirmed",
            "questions": [],
            "confirmedBy": _text(payload.get("reviewer")),
            "confirmedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        for proposal in analysis["proposals"]:
            if proposal["citation"]["page"] == page["number"]:
                proposal["citation"]["sheetId"] = identity["sheetId"].strip()
                proposal["citation"]["sheetRevision"] = identity["revision"].strip()
                proposal["citation"]["issueDate"] = identity["issueDate"].strip()
                proposal["uncertainty"] = [
                    u
                    for u in proposal["uncertainty"]
                    if not u.startswith("Sheet identity")
                ]
        prior_questions = set(analysis.get("questions", [])) - set(old_questions)
        for unresolved in analysis["pages"]:
            prior_questions.update(unresolved["identity"]["questions"])
        analysis["questions"] = sorted(prior_questions)
        return
    if op != "plan-proposal":
        raise ValueError("Unknown plan-reading operation.")
    proposal = review._find(
        analysis["proposals"], payload.get("proposalId"), "proposal"
    )
    status = payload.get("status")
    if status not in ("proposed", "accepted", "rejected"):
        raise ValueError("Choose proposed, accepted or rejected.")
    corrections = payload.get("corrections") or {}
    if not isinstance(corrections, dict) or any(
        k not in CORRECTION_FIELDS for k in corrections
    ):
        raise ValueError("Only extracted characteristic fields can be corrected.")
    edited = {**proposal, **corrections}
    owned = [
        r
        for r in project.get("requirements", [])
        if r.get("planProposalId") == proposal["id"]
        and r.get("citation", {}).get("documentId") == document["id"]
    ]
    if len(owned) > 1:
        raise ValueError(
            "Several requirements claim this proposal. Resolve the duplicate evidence before accepting it."
        )
    if owned:
        edited.update(requirementId=owned[0]["id"], itemId=owned[0]["itemId"])
    else:
        edited.pop("requirementId", None)
    if any(
        k in corrections and not isinstance(corrections[k], str)
        for k in CORRECTION_FIELDS - {"uncertainty"}
    ):
        raise ValueError("Enter extracted fields as text.")
    if "uncertainty" in corrections and (
        not isinstance(corrections["uncertainty"], list)
        or any(not isinstance(u, str) for u in corrections["uncertainty"])
    ):
        raise ValueError("Uncertainty must be a list of reviewer questions.")
    if status == "accepted" or (status == "proposed" and corrections):
        _ground_value(edited, proposal["citation"]["excerpt"])
    if status == "accepted":
        page = next(
            p for p in analysis["pages"] if p["number"] == proposal["citation"]["page"]
        )
        if page["identity"]["state"] == "confirmation-required" or proposal.get(
            "archived"
        ):
            raise ValueError(
                "Confirm the source identity and current revision before accepting this proposal."
            )
        item = review._find(project["items"], payload.get("itemId"), "procurement item")
        if edited.get("requirementId") and edited.get("itemId") != item["id"]:
            raise ValueError(
                "Withdraw the accepted requirement before assigning the proposal to another item."
            )
        if document["id"] not in item.get("documentIds", []):
            item.setdefault("documentIds", []).append(document["id"])
        evidence = {
            k: edited[k] for k in ("key", "value", "unit", "operator", "condition")
        }
        evidence.update(
            citation=copy.deepcopy(proposal["citation"]),
            performance=edited["key"] in ("Airflow", "Capacity"),
        )
        if edited.get("requirementId"):
            evidence["id"] = edited["requirementId"]
        review.mutate(
            project,
            "evidence-save",
            {"itemId": item["id"], "collection": "requirements", "evidence": evidence},
            plan_authorized=True,
        )
        requirement = (
            next(r for r in project["requirements"] if r["id"] == evidence.get("id"))
            if evidence.get("id")
            else project["requirements"][-1]
        )
        requirement["citation"].update(copy.deepcopy(proposal["citation"]))
        requirement.update(
            planProposalId=proposal["id"],
            submissionPhase=edited.get("submissionPhase", "unspecified"),
            sourceHash=analysis["sourceHash"],
            uncertainty=copy.deepcopy(edited.get("uncertainty", [])),
            originalValue=edited.get("originalValue", edited["value"]),
            originalUnit=edited.get("originalUnit", edited["unit"]),
        )
        edited.update(itemId=item["id"], requirementId=requirement["id"], recheck=False)
    elif edited.get("requirementId"):
        requirement = next(
            (
                r
                for r in project.get("requirements", [])
                if r["id"] == edited["requirementId"]
            ),
            None,
        )
        if requirement and requirement.get("planProposalId") == proposal["id"]:
            review.mutate(
                project,
                "evidence-delete",
                {
                    "itemId": requirement["itemId"],
                    "collection": "requirements",
                    "evidence": {"id": requirement["id"]},
                },
                plan_authorized=True,
            )
            edited.setdefault("withdrawnRequirementIds", []).append(requirement["id"])
            edited.pop("requirementId", None)
    edited["status"] = status
    if corrections:
        edited["corrections"] = {
            **proposal.get("corrections", {}),
            **copy.deepcopy(corrections),
        }
    analysis["proposals"][analysis["proposals"].index(proposal)] = edited
