"""Local document indexing, cited observations, and deterministic comparison."""
import base64
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
from contextlib import ExitStack
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4

from pypdf import PdfReader

MATCH = "Matches the checked requirement"
CONFLICT = "Conflicts with the requirement"
MISSING = "Evidence missing"
TECH = "Requires technical review"
KINDS = ("Drawing", "Specification", "Bidding manual", "Procurement requirements", "Addendum", "Submittal", "Manufacturer data",
         "Clarification", "Accepted deviation")
PRODUCT_KINDS = {"Submittal", "Manufacturer data", "Clarification"}
OPERATORS = {"eq", "min", "max", "technical"}
LABELS = {"eq": "", "min": "≥ ", "max": "≤ ", "technical": ""}
# Factors are finite decimals relative to a common unit within a dimension.
UNITS = {}
for dimension, factors in {
    "length": {"mm":"1", "cm":"10", "m":"1000", "in":"25.4", "inch":"25.4", "inches":"25.4", "ft":"304.8"},
    "voltage": {"v":"1", "kv":"1000"},
    "power": {"w":"1", "kw":"1000"},
    "flow": {"l/s":"1", "l/min":"0.01666666666666666666666666667", "m³/s":"1000", "cfm":"0.4719474432", "gpm (us)":"0.0630901964"},
    "pressure": {"pa":"1", "kpa":"1000"},
    "mass": {"kg":"1", "g":"0.001", "lb":"0.45359237"},
    "frequency":{"hz":"1", "khz":"1000"},
    "current":{"a":"1", "ma":"0.001"},
}.items():
    for unit, factor in factors.items():
        UNITS[unit] = (dimension, Decimal(factor))


def _text(v):
    return "" if v is None else str(v).strip()


def _norm(v):
    return " ".join(_text(v).casefold().split())


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def _decimal(value):
    s = _text(value)
    if not re.fullmatch(r"[+-]?(?:\d{1,24}(?:\.\d{1,12})?|\.\d{1,12})", s):
        return None
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def _convert(value, source, target):
    n = _decimal(value)
    if n is None:
        return None
    s, t = _norm(source), _norm(target)
    if s == t:
        return n
    if s in UNITS and t in UNITS and UNITS[s][0] == UNITS[t][0]:
        return n * UNITS[s][1] / UNITS[t][1]
    return None


def _quoted_number(citation, value):
    numbers = re.findall(r"(?<![\w.])[-+]?(?:\d[\d,]*(?:\.\d+)?|\.\d+)(?![\d.])",
                         _text((citation or {}).get("excerpt")))
    return any(_decimal(n.replace(",", "")) == _decimal(value) for n in numbers)


def _find(seq, uid, label):
    for row in seq:
        if row["id"] == uid:
            return row
    raise ValueError(f"Choose an existing {label}.")


def _applicable(project, item):
    ids = set(item.get("documentIds", []))
    return {d["id"]: d for d in project.get("documents", [])
            if d["id"] in ids and d.get("active", True)}


def _citation(docs, raw):
    c = raw or {}
    d = docs.get(c.get("documentId"))
    if not d:
        raise ValueError("Select an applicable document revision.")
    p = next((p for p in d.get("pages", []) if p["number"] == c.get("page")), None)
    excerpt = _text(c.get("excerpt"))
    if not p or not excerpt or excerpt not in p["text"]:
        raise ValueError("The excerpt must occur verbatim on the selected indexed page.")
    result = {"documentId": d["id"], "title": d["title"], "revision": d["revision"],
              "page": p["number"], "excerpt": excerpt, "method": p["method"]}
    if c.get("sourceHash"):
        current_hash = d.get("sourceHash") or hashlib.sha256(base64.b64decode(d["data"])).hexdigest()
        if c["sourceHash"] != current_hash:
            raise ValueError("The cited source bytes changed. Recheck the source page.")
        result["sourceHash"] = current_hash
    if c.get("sheetId"):
        result["sheetId"] = _text(c["sheetId"])
    source_identity = next((p.get("identity", {}) for p in d.get("planReading", {}).get("pages", []) if p.get("number") == c.get("page")), {})
    for key, identity_key in (("sheetRevision", "revision"), ("issueDate", "issueDate")):
        if c.get(key):
            if c[key] != source_identity.get(identity_key):
                raise ValueError("The cited sheet identity changed. Recheck its confirmed revision.")
            result[key] = _text(c[key])
    if c.get("bbox") is not None:
        bounds = c["bbox"]
        if (not isinstance(bounds, list) or len(bounds) != 4
                or any(type(v) not in (float, int) or not math.isfinite(v) for v in bounds)
                or not (0 <= bounds[0] < bounds[2] and 0 <= bounds[1] < bounds[3])):
            raise ValueError("The source region must be a valid PDF-point rectangle.")
        identity_page = next((v for v in d.get("planReading", {}).get("pages", []) if v.get("number") == p["number"]), {})
        if not identity_page.get("width") or not identity_page.get("height"):
            raise ValueError("Analyze the source page before recording its highlighted region.")
        if bounds[2] > identity_page["width"] or bounds[3] > identity_page["height"]:
            raise ValueError("The source region is outside the saved page.")
        result["bbox"] = bounds
        regions = identity_page.get("regions", [])
        supported_region = next((r for r in regions if r.get("method") == c.get("method")
            and _norm(excerpt) in _norm(r.get("text", ""))), None)
        if supported_region:
            result["method"] = supported_region["method"]
    return result


def _ocr_paths():
    exe = os.environ.get("PROCUREMENT_TESSERACT") or shutil.which("tesseract")
    data = os.environ.get("TESSDATA_PREFIX")
    if not exe and os.name == "nt":
        roots = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs"
        for root in sorted(roots.glob("NAPS2*"), reverse=True):
            candidate = root / "App/lib/_win64/tesseract.exe"
            trained = root / "Data/components/tesseract4/fast"
            if candidate.is_file() and (trained/"eng.traineddata").is_file():
                return str(candidate), str(trained)
    return exe, data


def render_page(raw, page_number):
    """Render one 1-based source page for a citation, bounded to 1,600 pixels."""
    import pypdfium2 as pdfium
    if not re.fullmatch(r"[1-9][0-9]{0,8}", str(page_number)):
        raise ValueError("Choose a positive whole page number.")
    index = int(page_number) - 1
    try:
        with ExitStack() as resources:
            pdf = pdfium.PdfDocument(raw)
            resources.callback(pdf.close)
            if index >= len(pdf):
                raise ValueError("The requested page is outside this document.")
            page = pdf[index]
            resources.callback(page.close)
            width, height = page.get_size()
            if not all(math.isfinite(v) and v > 0 for v in (width, height)):
                raise ValueError("This page has invalid dimensions.")
            scale = min(3, math.nextafter(1600 / max(width, height), 0))
            bitmap = page.render(scale=scale)
            resources.callback(bitmap.close)
            image = bitmap.to_pil()
            resources.callback(image.close)
            with io.BytesIO() as buffer:
                image.save(buffer, format="PNG")
                return buffer.getvalue()
    except (pdfium.PdfiumError, OSError) as exc:
        raise ValueError("The saved PDF page could not be rendered.") from exc


def _ocr_page(pdf, index, exe, data):
    page = pdf[index]
    try:
        width, height = page.get_size()
        scale = min(2.5, 2600 / max(width, height, 1))
        bmp = page.render(scale=scale)
        try:
            bitmap = bmp.to_pil().convert("L")
        finally:
            bmp.close()
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/"page.png"
            bitmap.save(src, format="PNG")
            args = [exe, str(src), "stdout", "-l", "eng"]
            if data:
                args += ["--tessdata-dir", data]
            result = subprocess.run(args, capture_output=True, timeout=25,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result.returncode == 0:
                return result.stdout.decode("utf-8", "replace").strip()
    finally:
        page.close()
    return ""


def extract_pages(data, ocr=False):
    """OCR is opt-in and local. Each failed page remains in the index."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("Supply an unlocked PDF.")
        count = len(reader.pages)
    except Exception as exc:
        raise ValueError("Cannot index this PDF. Supply a readable, unlocked PDF.") from exc
    if not 1 <= count <= 2000:
        raise ValueError("Split documents into PDFs of 1 to 2,000 pages.")
    exe, tessdata = _ocr_paths() if ocr else (None, None)
    rendered = None
    rows = []
    try:
        for i, page in enumerate(reader.pages):
            try:
                text = (page.extract_text() or "").strip()
            except Exception:
                text = ""
            method = "PDF text" if text else "Unreadable"
            if not text and ocr:
                method = "OCR unavailable" if not exe else "OCR unresolved"
                if exe:
                    try:
                        if rendered is None:
                            import pypdfium2
                            rendered = pypdfium2.PdfDocument(data)
                        text = _ocr_page(rendered, i, exe, tessdata)
                        if text:
                            method = "Local OCR • verify"
                    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                        pass
            rows.append({"number": i+1, "text": text, "method": method})
    finally:
        if rendered is not None:
            rendered.close()
    return rows


def _show(row, required=False):
    if not row:
        return ""
    value = " ".join(filter(None, [_text(row.get("value")), _text(row.get("unit"))]))
    if required:
        value = LABELS.get(row.get("operator", "eq"), "") + value
        if _text(row.get("tolerance")):
            value += " ± " + _text(row["tolerance"])
    if row.get("condition"):
        value += " at " + row["condition"]
    return value


def _compare(r, c):
    op = r.get("operator", "eq")
    if op == "technical":
        return TECH, "The recorded requirement calls for testing, calculation or technical judgment."
    if c.get("statement"):
        return TECH, "The cited manufacturer compliance statement needs corroborating product evidence."
    perf = r.get("performance") or any(k in _norm(r["key"]) for k in
                                         ("capacity", "performance", "flow", "head pressure"))
    if perf and (not _text(r.get("condition")) or not _text(c.get("condition"))):
        return MISSING, "The requirement and product need a documented common operating condition."
    if _norm(r.get("condition")) != _norm(c.get("condition")):
        return TECH, "The cited operating conditions differ. Obtain data at the required operating point."
    target = _decimal(r.get("value"))
    if target is None:
        if op != "eq" or r.get("unit") or c.get("unit"):
            return TECH, "The value or comparison requires technical interpretation."
        ok = _norm(r["value"]) == _norm(c["value"])
        return (MATCH, "The cited text matches.") if ok else (
            CONFLICT, "The submitted text differs from the explicit required value.")
    actual = _convert(c.get("value"), c.get("unit"), r.get("unit"))
    if actual is None:
        return TECH, "A compatible, supported numeric measurement is required."
    tolerance = Decimal(0)
    if _text(r.get("tolerance")):
        tolerance = _decimal(r["tolerance"])
        if not r.get("toleranceCitation") or tolerance is None or tolerance < 0:
            return TECH, "The tolerance needs a cited nonnegative allowance."
    checks = {"eq": abs(actual-target) <= tolerance, "min": actual >= target-tolerance,
              "max": actual <= target+tolerance}
    if op not in checks:
        return TECH, "This comparison operator requires review."
    ok = checks[op]
    message = f"Submitted {actual.normalize():f} {_text(r.get('unit'))} compared with {_show(r, True)}."
    return (MATCH if ok else CONFLICT), message


def _incompatible(a, b):
    """Only flag mutually exclusive active constraints at the same operating point."""
    if _norm(a.get("condition")) != _norm(b.get("condition")):
        return False
    if "technical" in (a.get("operator"), b.get("operator")):
        return False
    na, nb = _decimal(a["value"]), _convert(b["value"], b.get("unit"), a.get("unit"))
    if na is None or nb is None:
        if _decimal(a["value"]) is not None and _decimal(b["value"]) is not None:
            return True  # dimension or unsupported-unit disagreement warrants clarification
        return a.get("operator", "eq") == b.get("operator", "eq") == "eq" and _norm(a["value"]) != _norm(b["value"])

    def interval(row, number, unit):
        op = row.get("operator", "eq")
        tolerance = _convert(row.get("tolerance", 0) or 0, row.get("unit"), unit) or Decimal(0)
        return (Decimal("-Infinity") if op == "max" else number-tolerance,
                Decimal("Infinity") if op == "min" else number+tolerance)
    alo, ahi = interval(a, na, a.get("unit"))
    blo, bhi = interval(b, nb, a.get("unit"))
    return ahi < blo or bhi < alo


def _fingerprint(project, item):
    docs = _applicable(project, item)
    config = [item.get(k) for k in ("model", "manufacturer", "options")]
    entries = [[r for r in project.get(k, []) if r["itemId"] == item["id"]]
               for k in ("requirements", "characteristics")]
    hashed_sources = {r.get("citation", {}).get("documentId") for rows in entries for r in rows if r.get("citation", {}).get("sourceHash")}
    source_versions = []
    for d in docs.values():
        source_hash = d.get("sourceHash")
        if not source_hash and d["id"] in hashed_sources:
            source_hash = hashlib.sha256(base64.b64decode(d["data"])).hexdigest()
        source_versions.append((d["id"], d["revision"]) + ((source_hash,) if source_hash else ()))
    source_versions.sort()
    values = [config, source_versions, entries]
    plan_checks = []
    for rows in entries:
        for entry in rows:
            if entry.get("planProposalId"):
                source = docs.get(entry["citation"]["documentId"], {})
                analysis = source.get("planReading", {})
                proposal = next((p for p in analysis.get("proposals", []) if p["id"] == entry["planProposalId"]), {})
                plan_checks.append([entry["id"], proposal.get("status"), proposal.get("recheck"),
                                    proposal.get("archived"), proposal.get("citation"), analysis.get("version"), analysis.get("modelUsed")])
    if plan_checks:
        values.append(plan_checks)
    return _digest(values)


def _basis(project, item):
    return _digest([[item.get(k) for k in ("manufacturer", "model", "options")],
                    sorted((d["id"], d["revision"]) for d in _applicable(project, item).values())])


def seed_basis(project):
    """Remember the configuration on which pre-existing checks were recorded."""
    for item in project["items"]:
        reqs = [r for r in project.get("requirements", []) if r["itemId"] == item["id"]]
        if reqs:
            current = _basis(project, item)
            recorded = item.setdefault("reviewBasis", {})
            for r in reqs:
                recorded.setdefault(r["id"], current)


def review_item(project, item):
    docs = _applicable(project, item)
    all_docs = {d["id"]: d for d in project.get("documents", [])}
    fingerprint = _fingerprint(project, item)
    basis = _basis(project, item)
    reqs = [r for r in project.get("requirements", []) if r["itemId"] == item["id"]]
    chars = [c for c in project.get("characteristics", []) if c["itemId"] == item["id"]]
    active_reqs = [r for r in reqs if r["citation"]["documentId"] in docs]
    choices = {_norm(x) for x in re.split(r"[,;\n]", _text(item.get("options"))) if _norm(x)}
    findings = []
    for r in reqs:
        key = r["key"]
        active = r in active_reqs
        if not active and any(_norm(v["key"]) == _norm(key) for v in active_reqs):
            continue
        evidence = [c for c in chars if _norm(c["key"]) == _norm(key)]
        configured = [c for c in evidence if c.get("model") == item.get("model") and item.get("model")
                      and (not c.get("manufacturer") or c["manufacturer"] == item.get("manufacturer"))
                      and c.get("selected") is True
                      and (not c.get("option") or _norm(c["option"]) in choices)
                      and c["citation"]["documentId"] in docs]
        matching_condition = [c for c in configured if _norm(c.get("condition")) == _norm(r.get("condition"))]
        if matching_condition:
            configured = matching_condition
        direct = [c for c in configured if not c.get("statement")]
        if direct:
            configured = direct
        product = configured[0] if configured else (evidence[0] if evidence else None)
        rc = r.get("citation")
        pc = product.get("citation") if product else None
        related = []
        new_basis = item.get("reviewBasis", {}).get(r["id"], basis) != basis
        plan_recheck = False
        if r.get("planProposalId"):
            analysis = all_docs.get(r["citation"]["documentId"], {}).get("planReading", {})
            plan = next((p for p in analysis.get("proposals", []) if p["id"] == r["planProposalId"]), {})
            plan_recheck = not plan or plan.get("recheck") or plan.get("archived") or plan.get("status") != "accepted"
        need_recheck = new_basis or not active or plan_recheck
        try:
            if plan_recheck:
                result, reason = TECH, "The plan-reading source or extraction basis changed. Recheck the cited proposal before relying on this comparison."
            elif not active:
                result, reason = MISSING, "Requirement revision is no longer applicable. Recheck against the selected sources."
            else:
                rc = _citation(docs, rc)
                if r.get("toleranceCitation"):
                    related.append(_citation(docs, r["toleranceCitation"]))
                others = [v for v in active_reqs if v["id"] != r["id"] and _norm(v["key"]) == _norm(key)
                          and _incompatible(r, v)]
                if others:
                    result, reason = TECH, "Applicable sources conflict. Obtain a recorded clarification identifying the governing requirement."
                    related += [_citation(docs, v["citation"]) for v in others]
                elif not configured:
                    result, reason = MISSING, ("No cited, selected product value for this exact submitted configuration."
                                               if evidence else "No submitted value is cited for this requirement.")
                else:
                    pc = _citation(docs, product["citation"])
                    result, reason = _compare(r, product)
                    for alt in configured[1:]:
                        ac = _citation(docs, alt["citation"])
                        related.append(ac)
                        if _incompatible(dict(product, operator="eq"), dict(alt, operator="eq")) or _compare(r, alt)[0] != result:
                            result, reason = TECH, "The cited product data disagree. Clarify the selected configuration."
        except ValueError as exc:
            result, reason = MISSING, f"Recheck the source evidence. {exc}"
            need_recheck = True
        if new_basis:
            if result == MATCH:
                result = TECH
            reason += " Applicable revisions or the submitted configuration changed. Recheck the cited requirement and product data."
        if evidence and not configured:
            reason += f" Reference value shown from model {product.get('model') or 'unknown'}; it does not establish inclusion in this selection."
        if result == MATCH:
            question = ""
        elif result == CONFLICT:
            question = f"How will the proposed {key} satisfy {_show(r, True)}, or which deviation has been authorized?"
        else:
            question = f"Please clarify {key} for {item.get('model') or 'the submitted model'}. {reason}"
        # Enrich archived citations too, so historical references still open.
        def enrich(c):
            if not c:
                return None
            d = all_docs.get(c.get("documentId"), {})
            return {**c, "title": d.get("title", "Unavailable source"), "revision": d.get("revision","")}
        findings.append({"id": r["id"], "key": key, "required": _show(r, True),
                         "submissionPhase": r.get("submissionPhase", "unspecified"),
                         "extractionUncertainty": r.get("uncertainty", []),
                         "planProposalId": r.get("planProposalId"),
                         "submitted": _show(product), "result": result, "explanation": reason,
                         "clarification": question, "requirementCitation": enrich(rc),
                         "productCitation": enrich(pc), "relatedCitations": related,
                         "recheck": need_recheck, "sourceStatement": bool(product and product.get("statement")),
                         "productModel": product.get("model", "") if product else "",
                         "productSelected": bool(configured)})
    unresolved = [f"{d['title']} · {d['revision']} · p. {p['number']} has no indexed text."
                  for d in docs.values() for p in d.get("pages",[]) if not _text(p.get("text"))]
    decisions = [{**d, "recheck": d.get("fingerprint") != fingerprint} for d in project.get("decisions", [])
                 if d["itemId"] == item["id"]]
    results = {f["result"] for f in findings}
    if CONFLICT in results:
        status = "Discrepancies identified"
    elif MISSING in results or not findings or unresolved:
        status = "Insufficient information"
    elif TECH in results or (decisions and decisions[-1]["recheck"]):
        status = "Pending authorized review"
    else:
        status = "No discrepancy found in checked characteristics"
    return {"status": status, "findings": findings, "decisions": decisions, "fingerprint": fingerprint,
            "scope": f"{len(findings)} cited requirement checks across {len(docs)} applicable document revisions.",
            "documents": [{k:d[k] for k in ("id","title","revision","kind")} for d in docs.values()],
            "unresolved": unresolved + [f["clarification"] for f in findings if f["clarification"]]}


def mutate(project, op, payload, *, plan_authorized=False):
    """Validate inputs before mutation. Document revisions never overwrite source bytes."""
    docs = project.setdefault("documents", [])
    if op == "document-add":
        title, rev = _text(payload.get("title")), _text(payload.get("documentRevision"))
        kind = payload.get("kind")
        if not title or not rev or kind not in KINDS:
            raise ValueError("Enter a title, revision and document type.")
        raw = base64.b64decode(payload.get("data", ""), validate=True)
        if not raw or len(raw) > 30*1024*1024:
            raise ValueError("Choose a PDF up to 30 MiB.")
        pages = extract_pages(raw, payload.get("ocr") is True)
        doc = {"id": str(uuid4()), "title":title, "kind":kind, "revision":rev, "active":True,
               "sourceHash": hashlib.sha256(raw).hexdigest(),
               "filename":_text(payload.get("filename")) or "document.pdf", "mime":"application/pdf",
               "data":payload["data"], "pages":pages}
        item = _find(project["items"], payload["itemId"], "item") if payload.get("itemId") else None
        docs.append(doc)
        if item:
            item.setdefault("documentIds", []).append(doc["id"])
        return
    if op == "document-active":
        doc = _find(docs, payload.get("documentId"), "document")
        if not isinstance(payload.get("active"), bool):
            raise ValueError("Choose an applicability state.")
        doc["active"] = payload["active"]
        return
    item = _find(project["items"], payload.get("itemId"), "item")
    if op == "document-link":
        doc = _find(docs, payload.get("documentId"), "document")
        ids = item.setdefault("documentIds", [])
        if payload.get("linked") is True:
            if doc["id"] not in ids:
                ids.append(doc["id"])
        elif payload.get("linked") is False and doc["id"] in ids:
            ids.remove(doc["id"])
        return
    active = _applicable(project, item)
    if op == "decision-add":
        c = _citation(active, payload.get("citation"))
        d = {k: _text(payload.get(k)) for k in ("decision", "reviewer", "explanation", "date")}
        if not all(d.values()) or date.fromisoformat(d["date"]).isoformat() != d["date"]:
            raise ValueError("Enter the reviewer, decision, date, explanation and supporting citation.")
        if d["decision"] == "Accepted deviation" and active[c["documentId"]]["kind"] != "Accepted deviation":
            raise ValueError("An accepted deviation requires a documented accepted-deviation source.")
        seed_basis(project)
        project.setdefault("decisions", []).append({**d, "id":str(uuid4()), "itemId":item["id"],
                                                   "citation":c, "fingerprint":_fingerprint(project,item)})
        return
    if op not in ("evidence-save","evidence-delete"):
        raise ValueError("Unknown review operation.")
    collection = payload.get("collection")
    if collection not in ("requirements","characteristics"):
        raise ValueError("Choose the evidence type.")
    rows = project.setdefault(collection, [])
    v = payload.get("evidence", {})
    existing = _find(rows,v["id"],"evidence record") if v.get("id") else None
    if existing and existing["itemId"] != item["id"]:
        raise ValueError("Evidence belongs to another item.")
    if existing and existing.get("planProposalId") and not plan_authorized:
        source = next((d for d in docs if d["id"] == existing.get("citation", {}).get("documentId")), {})
        owned = any(p["id"] == existing["planProposalId"] for p in source.get("planReading", {}).get("proposals", []))
        if op != "evidence-delete" or owned:
            raise ValueError("Review this requirement in Plan reading to preserve its source and correction history.")
    if op == "evidence-delete":
        if not existing:
            raise ValueError("Select the evidence to remove.")
        rows.remove(existing)
        if collection == "requirements":
            item.get("reviewBasis", {}).pop(existing["id"], None)
        return
    c = _citation(active,v.get("citation"))
    record = {k:_text(v.get(k)) for k in ("key","value","unit","condition")}
    if not record["value"] or not record["key"]:
        raise ValueError("Enter the characteristic and cited value.")
    kind = active[c["documentId"]]["kind"]
    if collection == "requirements":
        if kind in ("Submittal","Manufacturer data"):
            raise ValueError("Choose an applicable requirement source.")
        op = v.get("operator","eq")
        if op not in OPERATORS:
            raise ValueError("Choose a supported comparison.")
        record.update(operator=op, performance=v.get("performance") is True, tolerance=_text(v.get("tolerance")))
        if record["tolerance"]:
            n = _decimal(record["tolerance"])
            if n is None or n < 0:
                raise ValueError("Enter a nonnegative numeric tolerance.")
            record["toleranceCitation"] = _citation(active, v.get("toleranceCitation"))
            if not _quoted_number(record["toleranceCitation"], record["tolerance"]):
                raise ValueError("The tolerance excerpt must contain the documented numeric allowance.")
    else:
        if kind not in PRODUCT_KINDS:
            raise ValueError("Choose a cited product submittal, manufacturer data or clarification.")
        record.update({k:_text(v.get(k)) for k in ("manufacturer","model","option")})
        if not record["model"]:
            raise ValueError("Enter the exact model and suffix cited by the product source.")
        record.update(selected=v.get("selected") is True, statement=v.get("statement") is True)
    if _decimal(record["value"]) is not None and not _quoted_number(c, record["value"]):
        raise ValueError("The cited excerpt must include the recorded numeric value.")
    record.update(citation=c,id=existing["id"] if existing else str(uuid4()),itemId=item["id"])
    if existing:
        rows[rows.index(existing)] = record
    else:
        rows.append(record)
    if collection == "requirements":
        item.setdefault("reviewBasis", {})[record["id"]] = _basis(project, item)

