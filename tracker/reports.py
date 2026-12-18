"""Portable project registers and paginated meeting and review reports."""
import csv
import io
import re
from datetime import date
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle


FIELDS = [
    ("id", "Tracker ID"), ("identifier", "Item ID"), ("description", "Item description"),
    ("spec", "Specification section"), ("trade", "Trade"), ("contractor", "Responsible contractor"),
    ("supplier", "Supplier"), ("required", "Required onsite date"), ("submitted", "Actual submission date"),
    ("reviewDays", "Review and approval allowance"), ("resubmitDays", "Resubmission allowance"),
    ("approved", "Actual approval date"), ("released", "Actual purchase order or release date"),
    ("manufacturingDays", "Manufacturing duration"), ("shippingDays", "Shipping duration"),
    ("promised", "Supplier-promised delivery date"), ("delivered", "Actual delivery date"),
    ("stage", "Current stage"), ("nextAction", "Next action"), ("owner", "Action owner"),
    ("followup", "Follow-up date"), ("notes", "Notes"), ("manufacturer", "Manufacturer"),
    ("model", "Model"), ("options", "Selected options")
]
CALCULATED = [("latestSubmission", "Latest submission"), ("latestApproval", "Latest approval"), ("latestRelease", "Latest release"),
              ("latestShipment", "Latest shipment"), ("forecast", "Calculated delivery forecast")]


def filtered(items, filters):
    for item in items:
        if any(filters.get(k) and item.get(k) != filters[k] for k in ("trade", "contractor", "supplier", "owner")):
            continue
        if filters.get("flag") and not any(f["kind"] == filters["flag"] for f in item["schedule"]["flags"]):
            continue
        haystack = " ".join(str(v) for v in item.values() if type(v) in (str, int, float))
        haystack += " " + str(item["schedule"].get("nextAction") or "")
        if filters.get("q", "").lower() in haystack.lower():
            yield item


def context(project, filters, today):
    s = project["settings"]
    week = ", ".join(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][i] for i in sorted(s["weekdays"]))
    return [
        ("Project", project["name"]),
        ("Report date", today),
        ("Active filters", ", ".join(f"{k} = {filters[k]}" for k in ("trade","contractor","supplier","owner","flag","q") if filters.get(k)) or "All project items"),
        ("Planning assumption", f"Sequential {s['mode']} days: submission, review and resubmission, release, manufacturing, shipping, onsite."),
        ("Working calendar", f"{week}. Holidays: " + (", ".join(s["holidays"]) or "none")),
        ("Counting", "Positive durations exclude the start. A zero-day stage takes no elapsed days. Working-day planning rolls a nonworking onsite deadline back to the preceding workday."),
        ("Due soon", f"{s['dueSoon']} calendar days"),
    ]


def spreadsheet_safe(value):
    if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t","\r","\n"))):
        return "'" + value
    return value


def xlsx_row(sheet, index, values):
    for column, value in enumerate(values, 1):
        if isinstance(value, str):
            # XML 1.0 cannot represent these control characters from text imports.
            value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "\ufffd", value)
            cell = sheet.cell(index, column, value)
            cell.data_type = "s"
        else:
            sheet.cell(index, column, value)


def register(project, items, filters, today, kind):
    labels = ["Project"] + [v for _, v in FIELDS + CALCULATED] + ["Calculated next action", "Missing information", "Flags and reasons", "Related sources"]
    if project["version"] >= 2:
        labels += ["Product review status"]
    doc_names = {d["id"]: d.get("title",d.get("filename","")) for d in project["documents"] + project.get("attachments",[])}
    meta = context(project, filters, today)
    rows = []
    for item in items:
        sch = item["schedule"]
        row = [project["name"]] + [item.get(k) for k,_ in FIELDS] + [sch.get(k) for k,_ in CALCULATED]
        row += [sch.get("nextAction"), " | ".join(sch.get("missing",[])),
                " | ".join(f["reason"] for f in sch["flags"]),
                ", ".join(doc_names.get(d,d) for d in item.get("documentIds",[])+item.get("attachmentIds",[]))]
        if project["version"] >= 2:
            row += [item["review"]["status"]]
        rows.append(row)
    if kind == "csv":
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        # Context columns preserve a rectangular, reimportable file.
        writer.writerow(labels + [k for k,_ in meta[1:]])
        for row in rows or [[project["name"]] + [None] * (len(labels) - 1)]:
            writer.writerow([spreadsheet_safe(v) for v in row + [v for _,v in meta[1:]]])
        return stream.getvalue().encode("utf-8-sig")
    book = Workbook()
    sheet = book.active
    sheet.title = "Procurement log"
    sheet.append(labels)
    for index, row in enumerate(rows, 2):
        xlsx_row(sheet, index, row)
    sheet.freeze_panes = "D2"
    sheet.auto_filter.ref = sheet.dimensions
    info = book.create_sheet("Report context")
    info.append(["Procurement meeting", "Report context"])
    for index, pair in enumerate(meta, 2):
        xlsx_row(info, index, pair)
    for tab in book:
        tab.sheet_view.showGridLines = False
        for c in tab[1]:
            c.font = Font(name="Calibri", bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="203E52")
        tab.row_dimensions[1].height = 24
        for n, column in enumerate(tab.columns, 1):
            tab.column_dimensions[get_column_letter(n)].width = min(65, max(14, max(len(str(c.value or "")) for c in column) + 3))
        for row in tab.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
    dest = io.BytesIO()
    book.save(dest)
    return dest.getvalue()


NAVY = colors.HexColor("#17394c")
BLUE = colors.HexColor("#265c76")
GRID = colors.HexColor("#c6d2d8")


def paragraph(text, size=9, bold=False, color=NAVY):
    # Long tokens, markup and line breaks are all treated as document content.
    style = ParagraphStyle("body", fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size,
                           leading=size * 1.33, textColor=color, splitLongWords=1, spaceAfter=2)
    return Paragraph(escape(str(text if text not in ("", None) else "—")).replace("\n","<br/>"), style)


def table(rows, widths):
    cooked = [[paragraph(value, 8.5, i == 0, colors.white if i == 0 else NAVY) for value in row] for i,row in enumerate(rows)]
    t = LongTable(cooked, colWidths=widths, repeatRows=1, splitByRow=1, splitInRow=1, hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),NAVY), ("VALIGN",(0,0),(-1,-1),"TOP"),
        ("LINEBELOW",(0,0),(-1,-1),0.45,GRID), ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5)]))
    return t


def report(project, items, filters, today, kind, selected=None):
    dest = io.BytesIO()
    name = "Procurement meeting" if kind == "meeting" else "Submittal review"
    pdf = SimpleDocTemplate(dest, pagesize=landscape(letter), leftMargin=36, rightMargin=36,
                            topMargin=40, bottomMargin=40, title=name + " | " + project["name"], author="Procurement Tracker")
    body = [paragraph(project.get("number") or "PROJECT RECORD", 10, True, BLUE),
            paragraph(name, 24, True), paragraph(project["name"] + "   /   " + today, 12), Spacer(1,10)]
    if kind == "meeting":
        for key, value in context(project, filters, today)[2:]:
            body.append(paragraph(key + "   /   " + value))
        body += [Spacer(1,8), paragraph(f"Action register   /   {len(items)} items",14,True)]
        rows = [["Item / responsible party","Planning / actual","Delivery","Outstanding action and reasons"]]
        for i in items:
            s = i["schedule"]
            rows.append([f"{i.get('identifier','')}  {i.get('description','')}\n{i.get('contractor') or 'Contractor unassigned'}\nOwner: {i.get('owner') or 'unassigned'}",
                "\n".join(f"{label}: {s.get(k) or 'unknown'}" for k,label in CALCULATED[:-1]) + f"\nActual approval: {i.get('approved') or 'unrecorded'}\nActual release: {i.get('released') or 'unrecorded'}",
                f"Required: {i.get('required') or 'unknown'}\nForecast: {s.get('forecast') or 'unknown'}\nPromised: {i.get('promised') or 'unrecorded'}\nDelivered: {i.get('delivered') or 'unrecorded'}",
                (s.get("nextAction") or "No open action") + "\n" + "\n".join(f["reason"] for f in s["flags"]) +
                ("\nMissing: " + ", ".join(s["missing"]) if s["missing"] else "")])
        body.append(table(rows,[153,142,124,292]))
    else:
        i = selected
        review = i["review"]
        body += [paragraph(i.get("identifier","") + "   /   " + i["description"], 15,True),
                 paragraph(f"Submitted product: {i.get('manufacturer') or 'unknown'}   {i.get('model') or 'model missing'}   |   Options: {i.get('options') or 'none recorded'}"),
                 paragraph("Automated review: " + review["status"],11,True), paragraph(review["scope"])]
        docs = {d["id"]: d for d in project["documents"]}
        def citation(c):
            if not c:
                return "No citation"
            d = docs.get(c.get("documentId"),{})
            sheet = (" · Sheet " + str(c["sheetId"])) if c.get("sheetId") else ""
            if c.get("sheetRevision") and c["sheetRevision"] != c.get("revision"):
                sheet += " · Printed rev " + str(c["sheetRevision"])
            return f"{d.get('title','Missing source')} · Rev {d.get('revision','?')}{sheet} · PDF p. {c.get('page','?')} · {c.get('method','')}\n{c.get('excerpt','')}"
        body += [paragraph("Applicable revisions",12,True),
                 paragraph("  /  ".join(f"{d['title']} (Rev {d['revision']})" for d in review["documents"]) or "None assigned"),
                 Spacer(1,7)]
        rows = [["Checked characteristic","Requirement / source","Submitted / source","Result and explanation"]]
        for f in review["findings"]:
            others = "\n".join(citation(c) for c in f.get("relatedCitations",[]) if c)
            product_note = ""
            if f.get("productCitation") and not f.get("productSelected"):
                product_note = "\nCatalog / unconfirmed configuration"
            if f.get("sourceStatement"):
                product_note += "\nManufacturer statement"
            rows.append([f["key"],str(f["required"]) + "\n" + citation(f.get("requirementCitation")),
                         str(f["submitted"]) + product_note + "\n" + citation(f.get("productCitation")),
                         "\n".join(str(v) for v in [f["result"],f["explanation"],others] if v)])
        body += [table(rows,[105,180,180,246]),Spacer(1,8),paragraph("Unresolved items and draft clarification questions",12,True)]
        questions = list(dict.fromkeys(review["unresolved"] + [f["clarification"] for f in review["findings"] if f.get("clarification")]))
        body.extend(paragraph(q) for q in questions or ["None recorded within the checked scope."])
        body.append(paragraph("Recorded reviewer decisions",12,True))
        for d in review["decisions"]:
            body.append(paragraph(f"{d.get('date','')}  {d.get('reviewer','')}  /  {d.get('decision','')}  /  {d.get('explanation','')}"))
            body.append(paragraph(citation(d.get("citation")) + ("   |   Recheck required" if d.get("recheck") else "")))
        if not review["decisions"]:
            body.append(paragraph("No reviewer decision recorded."))
    def footer(canvas, doc):
        w,_ = doc.pagesize
        canvas.setStrokeColor(GRID)
        canvas.line(36,30,w-36,30)
        canvas.setFont("Helvetica",8)
        canvas.setFillColor(BLUE)
        canvas.drawString(36,18,"PROCUREMENT TRACKER   /   " + name.upper())
        canvas.drawRightString(w-36,18,f"{today}   /   Sheet {doc.page}")
    pdf.build(body, onFirstPage=footer, onLaterPages=footer)
    return dest.getvalue()


def plan_report(project, document):
    """Export the proposed scope, reviewer corrections and their source register."""
    reading = document.get("planReading", {})
    if not reading:
        raise ValueError("Analyze this document before exporting its plan-reading report.")
    dest = io.BytesIO()
    today = project["settings"].get("asOf") or date.today().isoformat()
    pdf = SimpleDocTemplate(dest, pagesize=landscape(letter), leftMargin=36, rightMargin=36,
                            topMargin=36, bottomMargin=36, title="Plan-reading evidence", author="Procurement Tracker")
    body = [paragraph("Plan-reading evidence", 24, True), paragraph(project["name"], 12),
            paragraph(document["title"] + "   /   Revision " + document["revision"]),
            paragraph("Report " + today + "   /   Workflow " + str(reading.get("version", "1.0.0"))),
            paragraph("Source SHA-256 " + str(reading.get("sourceHash", "")), 8),
            paragraph("Proposals require source confirmation and authorized reviewer acceptance."),
            Spacer(1, 10), paragraph("Drawing identity and context", 13, True)]
    for page in reading.get("pages", []):
        identity = page.get("identity", {})
        body.append(paragraph(f"Sheet {identity.get('sheetId') or '?'}   /   PDF page {page['number']}   /   {identity.get('title') or '?'}",11,True))
        body.append(paragraph(f"{identity.get('discipline') or '?'}   /   Revision {identity.get('revision') or '?'}   /   Issued {identity.get('issueDate') or '?'}   /   {identity.get('state') or 'unconfirmed'}"))
        body.extend(paragraph("Identity question   /   " + str(q)) for q in identity.get("questions", []))
        for context in page.get("context", []):
            body.append(paragraph(str(context.get("kind", "Context")) + "   /   " + str(context.get("text", ""))))
        for ref in page.get("references", []):
            body.append(paragraph("Reference " + str(ref.get("target", "")) + "   /   " + str(ref.get("status", "unresolved"))))
    body += [Spacer(1, 10), paragraph("Proposed requirement register", 13, True)]
    rows = [["Tag / phase / status", "Characteristic / original value", "Document revision / sheet / PDF page", "Supporting excerpt / method / uncertainty"]]
    for proposal in reading.get("proposals", []):
        c = proposal.get("citation", {})
        rows.append([
            f"{proposal.get('tag') or 'Unassigned'}\n{proposal.get('submissionPhase', 'unspecified')}\n{proposal.get('status', 'proposed')}" + ("\nRecheck required" if proposal.get("recheck") else ""),
            f"{proposal.get('key', '')}\n{proposal.get('operator', 'eq')}  {proposal.get('value', '')} {proposal.get('unit', '')}\n{proposal.get('condition', '')}",
            f"{document['filename']}\nRevision {c.get('revision', document['revision'])}\nSheet {c.get('sheetId') or '?'} / PDF p. {c.get('page', '?')}",
            str(c.get("excerpt", "")) + "\n" + str(c.get("method", "")) + "\n" + str(proposal.get("uncertainty", ""))])
    body.append(table(rows, [100, 152, 160, 299]))
    body += [Spacer(1, 10), paragraph("Unresolved questions", 13, True)]
    body.extend(paragraph(str(q)) for q in reading.get("questions", []) or ["No additional questions recorded."])
    body += [paragraph("Measured processing", 13, True), paragraph(str(reading.get("metrics", {})), 8)]
    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(BLUE)
        canvas.drawString(36, 18, "PROCUREMENT TRACKER   /   PLAN-READING EVIDENCE")
        canvas.drawRightString(756, 18, f"{today}   /   Sheet {doc.page}")
    pdf.build(body, onFirstPage=footer, onLaterPages=footer)
    return dest.getvalue()
