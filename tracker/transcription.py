"""Explicit reviewer corrections of OCR/source transcription, with original evidence retained."""

import copy
import hashlib
from datetime import datetime, timezone

from . import planreading, review


def apply(project, payload):
    if payload.get("confirmed") is not True:
        raise ValueError(
            "Confirm the corrected text against the original highlighted source."
        )
    reviewer = payload.get("reviewer")
    text = payload.get("text")
    if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 200:
        raise ValueError("Record the reviewer who checked this transcription.")
    if not isinstance(text, str) or not text.strip() or len(text) > 4000:
        raise ValueError("Enter a supporting source line of up to 4,000 characters.")
    text = text.strip()
    document = review._find(project["documents"], payload.get("documentId"), "document")
    analysis = document.get("planReading", {})
    if not document.get("active") or analysis.get(
        "sourceHash"
    ) != planreading.source_hash(document):
        raise ValueError(
            "Analyze the applicable source revision before correcting its transcription."
        )
    proposal = review._find(
        analysis.get("proposals", []), payload.get("proposalId"), "proposal"
    )
    source = proposal["citation"]
    if source.get("sourceHash") != analysis["sourceHash"] or not source.get("bbox"):
        raise ValueError(
            "A current highlighted source region is required for reviewer transcription."
        )
    indexed = next(
        (p for p in document["pages"] if p["number"] == source["page"]), None
    )
    evidence_page = next(
        (p for p in analysis["pages"] if p["number"] == source["page"]), None
    )
    if indexed is None or evidence_page is None:
        raise ValueError(
            "Reanalyze this source page before correcting its transcription."
        )
    proposal.setdefault(
        "originalExtraction",
        {
            "citation": copy.deepcopy(source),
            "fields": {
                k: copy.deepcopy(proposal.get(k)) for k in planreading.CORRECTION_FIELDS
            },
        },
    )
    record = {
        "reviewer": reviewer.strip(),
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "text": text,
        "previousExcerpt": source["excerpt"],
        "sourceHash": analysis["sourceHash"],
    }
    proposal.setdefault("transcriptions", []).append(record)
    corrected = dict(source, excerpt=text, method="Reviewer transcription • verify")
    proposal["correctedCitation"] = corrected
    proposal["citation"] = copy.deepcopy(corrected)
    proposal["recheck"] = True
    proposal["status"] = "proposed"
    if text not in indexed["text"]:
        indexed["text"] += "\n" + text
    if "Reviewer transcription" not in indexed["method"]:
        indexed["method"] += " + Reviewer transcription • verify"
    region_id = (
        "manual-" + hashlib.sha256((proposal["id"] + text).encode()).hexdigest()[:16]
    )
    if not any(r["id"] == region_id for r in evidence_page["regions"]):
        evidence_page["regions"].append(
            {
                "id": region_id,
                "bbox": copy.deepcopy(source["bbox"]),
                "text": text,
                "method": corrected["method"],
                "reviewer": reviewer.strip(),
            }
        )
    # Existing comparison evidence remains on its prior basis until explicit acceptance.
