"""Preview spreadsheet changes and reconcile only unambiguous, explicitly keyed rows."""
import base64
import binascii
import csv
import io
import re
import uuid
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

from openpyxl import load_workbook

from .planning import DATES, DURATIONS, duration, parse_date


FIELDS = {
    "id": "Tracker ID", "identifier": "Item ID", "description": "Item description", "project": "Project",
    "spec": "Specification section", "trade": "Trade", "contractor": "Responsible contractor",
    "supplier": "Supplier", "required": "Required onsite date", "submitted": "Actual submission date",
    "reviewDays": "Review allowance (days)", "resubmitDays": "Resubmission allowance (days)",
    "approved": "Actual approval date", "released": "Actual release date",
    "manufacturingDays": "Manufacturing duration (days)", "shippingDays": "Shipping duration (days)",
    "promised": "Supplier-promised delivery date", "delivered": "Actual delivery date",
    "stage": "Current stage", "nextAction": "Next action", "owner": "Action owner",
    "followup": "Follow-up date", "notes": "Notes", "manufacturer": "Manufacturer",
    "model": "Submitted model", "options": "Selected options",
}
ALIASES = {
    "identifier": ["ID", "Item number", "Item identifier", "Item #", "External ID"],
    "description": ["Item", "Material", "Product description"],
    "spec": ["Spec section", "Spec no"], "trade": ["Trade or bid package", "Bid package"],
    "required": ["Required onsite", "Required on site", "Need by"],
    "reviewDays": ["Review days", "Review and approval allowance"],
    "resubmitDays": ["Resubmission allowance", "Resubmittal days"],
    "released": ["Actual purchase order or release date", "PO date", "Order release date"],
    "manufacturingDays": ["Manufacturing duration", "Manufacturing days", "Lead time (days)"],
    "shippingDays": ["Shipping duration", "Shipping days"], "promised": ["Promised date"],
    "model": ["Model number"], "notes": ["Remarks"],
}
MAX_FILE = 16 * 1024 * 1024
MAX_CELLS = 1_000_000
MAX_ROWS = 25000
MAX_COLS = 512


def _binary(payload):
    encoded = payload.get("data")
    if not isinstance(encoded, str) or not encoded or len(encoded) > 4 * ((MAX_FILE + 2) // 3):
        raise ValueError("Choose a nonempty CSV or XLSX file up to 16 MiB.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid file encoding. Select the file again.") from exc
    if len(raw) > MAX_FILE:
        raise ValueError("File exceeds the 16 MiB import limit.")
    return raw


def _csv_rows(raw):
    try:
        codec = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
        source = raw.decode(codec)
    except UnicodeDecodeError as exc:
        raise ValueError("Save the CSV as UTF-8 or UTF-16 with a byte order mark.") from exc
    if "\x00" in source:
        raise ValueError("Invalid text encoding. Save the CSV as UTF-8.")
    try:
        dialect = csv.Sniffer().sniff(source[:8192], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    try:
        yield from csv.reader(io.StringIO(source, newline=""), dialect, strict=True)
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV: {exc}") from exc


def _cell(cell):
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (date, datetime)):
        if isinstance(value, datetime) and value.time().isoformat() != "00:00:00":
            return value.isoformat(sep=" ")
        return value.strftime("%Y-%m-%d")
    # Respect spreadsheet padding and simple literal separators in identity fields.
    fmt = cell.number_format or ""
    if isinstance(value, int) and value >= 0 and re.fullmatch(r"0+(?:[ ./-]0+)*", fmt):
        digits = str(value).zfill(fmt.count("0"))
        if len(digits) == fmt.count("0"):
            seq = iter(digits)
            return "".join(next(seq) if c == "0" else c for c in fmt)
    return str(value)


def _limited(rows):
    result, cells = [], 0
    for row in rows:
        cells += len(row)
        if len(row) > MAX_COLS or len(result) >= MAX_ROWS or cells > MAX_CELLS:
            raise ValueError("Sheet exceeds 25,000 rows, 512 columns, or one million cells.")
        result.append(row)
    return result


def _table(payload):
    raw = _binary(payload)
    filename = str(payload.get("filename", "")).replace("\\", "/").split("/")[-1]
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        return filename, ["CSV"], "CSV", _limited(_csv_rows(raw))
    if ext != ".xlsx":
        raise ValueError("Choose .xlsx or .csv. Save older binary Excel workbooks as .xlsx first.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(f.file_size for f in archive.infolist()) > 96 * 1024 * 1024:
                raise ValueError("Expanded workbook exceeds 96 MiB.")
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            names = book.sheetnames
            sheet = payload.get("sheet") or names[0]
            if sheet not in names:
                raise ValueError("Select an available worksheet.")
            ws = book[sheet]
            if not hasattr(ws, "iter_rows"):
                raise ValueError("Choose a worksheet containing cells.")
            if ws.max_row and ws.max_column and (ws.max_row > MAX_ROWS or ws.max_column > MAX_COLS
                                                  or ws.max_row * ws.max_column > MAX_CELLS):
                raise ValueError("Sheet exceeds 25,000 rows, 512 columns, or one million cells.")
            return filename, names, sheet, _limited([_cell(c) for c in row] for row in ws.iter_rows())
        finally:
            book.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Could not read this workbook. Check that it is an unencrypted XLSX file.") from exc


def _normalize(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())


def _mapping(headers, custom):
    if custom is not None:
        if not isinstance(custom, dict):
            raise ValueError("Invalid mapping.")
        for key, index in custom.items():
            if key not in FIELDS or type(index) is not int or not 0 <= index < len(headers):
                raise ValueError("Column mapping contains an unknown field or invalid index.")
        if len(set(custom.values())) != len(custom):
            raise ValueError("Assign each source column to at most one field.")
        return custom
    cleaned = [_normalize(h) for h in headers]
    mapping = {}
    for field, label in FIELDS.items():
        names = [label, *ALIASES.get(field, [])]
        if field != "id":
            names.append(field)
        aliases = {_normalize(x) for x in names}
        matches = [idx for idx, col in enumerate(cleaned) if col in aliases]
        if len(matches) == 1 and matches[0] not in mapping.values():
            mapping[field] = matches[0]
    return mapping


def _value(key, value):
    if key in DATES:
        if parse_date(value):
            return value
        split = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", value)
        if split:
            first, second, year = map(int, split.groups())
            if first != second and first <= 12 and second <= 12:
                raise ValueError("Ambiguous day/month order. Use YYYY-MM-DD.")
            month, day = (second, first) if first > 12 else (first, second)
            try:
                return date(year, month, day).isoformat()
            except ValueError:
                pass
        for fmt in ("%d %b %Y", "%b %d, %Y", "%B %d, %Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(value, fmt).date().isoformat()
            except ValueError:
                continue
        raise ValueError("Unrecognized date. Use YYYY-MM-DD or an Excel date cell.")
    if key in DURATIONS:
        match = re.fullmatch(r"(\d+)(?:\.0+)?(?:\s*(?:days?|d))?", value, re.I)
        num = duration(match[1]) if match else None
        if num is None:
            raise ValueError("Use whole days from 0 to 36,500.")
        return num
    return value


def preview(project, payload):
    filename, sheets, sheet, grid = _table(payload)
    header = payload.get("header", 1)
    if not grid and sheets != ["CSV"]:
        grid = [[]]  # Keep the worksheet selector available when the cover sheet is blank.
    if type(header) is not int or not 1 <= header <= len(grid):
        raise ValueError(f"Choose a header row from 1 through {len(grid)}." if grid else "Worksheet is empty.")
    width = max((len(row) for row in grid[header-1:]), default=0)
    raw_header = grid[header - 1]
    headers = [(raw_header[i].strip() if i < len(raw_header) else "") or f"Column {i + 1}"
               for i in range(width)]
    mapping = _mapping(headers, payload.get("mapping"))
    records = []
    for num, row in enumerate(grid[header:], header+1):
        if any(value.strip() for value in row):
            records.append((num, {key: row[idx].strip() for key, idx in mapping.items()
                                  if idx < len(row) and row[idx].strip()}))
    keys = Counter(r["identifier"] for _, r in records if r.get("identifier"))
    ids = Counter(r["id"] for _, r in records if r.get("id"))
    by_id = {item["id"]: item for item in project["items"]}
    by_key = defaultdict(list)
    for item in project["items"]:
        if item.get("identifier"):
            by_key[item["identifier"]].append(item)
    proposals, issues = [], []
    summary = {status: 0 for status in ("add", "change", "unchanged", "rejected")}
    for num, row in records:
        key, internal = row.get("identifier", ""), row.get("id", "")
        why = ""
        existing = by_id.get(internal) if internal else None
        candidates = by_key[key]
        if row.get("project") and row["project"] not in (project.get("name"), project.get("number"), *project.get("sourceNames", [])):
            why = "Project does not match this register. Check the destination or column mapping."
        elif not key and not internal:
            why = "Missing item identifier. Map Item ID or a previously exported Tracker ID."
        elif keys[key] > 1 or ids[internal] > 1:
            why = "Duplicate identifier in this sheet. Give each row a unique identifier."
        elif internal and not existing:
            why = "Tracker ID is unknown in this project. Verify the source and destination."
        elif internal and any(other["id"] != internal for other in candidates):
            why = "Tracker ID and Item ID point to different records."
        elif not internal and len(candidates) > 1:
            why = "Item ID matches multiple existing records. Map Tracker ID to distinguish them."
        if not internal and len(candidates) == 1:
            existing = candidates[0]
        if not why and not existing and not row.get("description"):
            why = "New items need a description."
        changes = {}
        if why:
            status = "rejected"
            issues.append({"row": num, "field": "Row", "value": key or internal, "message": why})
        else:
            for field, value in row.items():
                if field in ("id", "project") or (existing and field == "notes"):
                    continue
                try:
                    new = _value(field, value)
                except ValueError as exc:
                    issues.append({"row": num, "field": FIELDS[field], "value": value, "message": str(exc)})
                    continue
                old = existing.get(field, "") if existing else ""
                if new != old:
                    changes[field] = {"old": old, "new": new}
            status = ("change" if changes else "unchanged") if existing else "add"
        summary[status] += 1
        proposals.append({"row": num, "status": status, "identifier": key, "description": row.get("description", ""),
                          "itemId": existing["id"] if existing else "", "changes": changes, "reason": why})
    # A renamed row and a second row matched by the old external key can converge on one id.
    targets = Counter(p["itemId"] for p in proposals if p["itemId"] and p["status"] != "rejected")
    for p in proposals:
        if p["status"] != "rejected" and targets[p["itemId"]] > 1:
            summary[p["status"]] -= 1
            p.update(status="rejected", changes={}, reason="Multiple source rows target this same Tracker ID.")
            summary["rejected"] += 1
            issues.append({"row": p["row"], "field": "Tracker ID", "value": p["itemId"], "message": p["reason"]})
    summary["corrections"] = sum(1 for i in issues if i["field"] not in ("Row", "Tracker ID"))
    return {"filename": filename, "sheets": sheets, "sheet": sheet, "header": header,
            "headers": headers, "rows": grid[header:header+6], "mapping": mapping, "fields": FIELDS,
            "proposals": proposals, "summary": summary, "issues": issues}


def apply_import(project, payload):
    if payload.get("accept") is not True:
        raise ValueError("Preview the proposed changes and confirm before applying.")
    result = preview(project, payload)
    if not sum(result["summary"][x] for x in ("add", "change", "unchanged")):
        raise ValueError("No eligible rows. Correct identifiers and mapping before applying.")
    by_id = {i["id"]: i for i in project["items"]}
    for p in result["proposals"]:
        if p["status"] not in ("add", "change"):
            continue
        if p["status"] == "add":
            item = {"id": str(uuid.uuid4()), "documentIds": []}
            project["items"].append(item)
        else:
            item = by_id[p["itemId"]]
        item.update({field: edit["new"] for field, edit in p["changes"].items()})
    entry = {"id": str(uuid.uuid4()), "filename": result["filename"], "title": result["filename"],
             "data": payload["data"], "mime": ("text/csv" if result["filename"].lower().endswith(".csv")
             else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
             "importedAt": datetime.now(timezone.utc).isoformat(),
             **{key: result[key] for key in ("sheet", "header", "mapping", "summary", "issues")}}
    project.setdefault("imports", []).append(entry)
    return result["summary"]
