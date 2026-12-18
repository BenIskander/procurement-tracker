"""Verify installed local analysis with nonlocal network operations denied.

The default mode denies outbound Python sockets, DNS and URL opens in this
process, and gives child processes a dead proxy for nonlocal HTTP(S). Use
--firewall as Administrator to additionally deny native executable egress with
temporary, executable-specific Windows firewall rules. The result names the
boundary actually exercised.
"""
import argparse
import base64
from contextlib import contextmanager
import ctypes
import http.client
from http.server import ThreadingHTTPServer
import io
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlencode, urlsplit
import uuid


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DENIALS = {"connect": 0, "send": 0, "dns": 0, "url": 0}


def loopback(value):
    if value in (None, "", "localhost"):
        return True
    try:
        return ipaddress.ip_address(str(value).split("%", 1)[0]).is_loopback
    except ValueError:
        return False


def deny_nonlocal(event, args):
    if event == "socket.connect":
        target = args[1]
        if isinstance(target, tuple) and not loopback(target[0]):
            DENIALS["connect"] += 1
            raise PermissionError("Privacy verification denies nonlocal socket access.")
    if event in ("socket.sendto", "socket.sendmsg"):
        target = args[1]
        if isinstance(target, tuple) and not loopback(target[0]):
            DENIALS["send"] += 1
            raise PermissionError("Privacy verification denies nonlocal datagram access.")
    if event == "socket.getaddrinfo" and not loopback(args[0]):
        DENIALS["dns"] += 1
        raise PermissionError("Privacy verification denies nonlocal DNS access.")
    if event in ("socket.gethostbyname", "socket.gethostbyaddr") and not loopback(args[0]):
        DENIALS["dns"] += 1
        raise PermissionError("Privacy verification denies nonlocal DNS access.")
    if event == "urllib.Request" and not loopback(urlsplit(args[0]).hostname):
        DENIALS["url"] += 1
        raise PermissionError("Privacy verification denies nonlocal URL access.")


def install_denial():
    # The whitelist covers the local app and the private inference service.
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ[key] = "http://127.0.0.1:1"
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost,::1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    sys.addaudithook(deny_nonlocal)


def negative_controls():
    checks = []
    for label, operation in (
        ("nonlocal DNS", lambda: socket.getaddrinfo("privacy-probe.invalid", 443)),
    ):
        try:
            operation()
        except PermissionError:
            checks.append(label)
        else:
            raise AssertionError(label + " was not blocked.")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as stream:
        try:
            stream.connect(("198.51.100.17", 443))
        except PermissionError:
            checks.append("nonlocal TCP")
        else:
            raise AssertionError("Nonlocal TCP was not blocked.")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as datagram:
        try:
            datagram.sendto(b"fixture-negative-control", ("198.51.100.17", 9))
        except PermissionError:
            checks.append("nonlocal UDP")
        else:
            raise AssertionError("Nonlocal UDP was not blocked.")
    from urllib.request import urlopen
    try:
        urlopen("https://privacy-probe.invalid/no-project-content", timeout=0.3)
    except PermissionError:
        checks.append("nonlocal URL")
    else:
        raise AssertionError("Nonlocal URL was not blocked.")
    return checks


def private_memory():
    if os.name != "nt":
        import resource
        return {"processPeakRssBytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}
    from ctypes import wintypes
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                    *[(name, ctypes.c_size_t) for name in ("peak", "working", "poolPeak", "pool",
                      "nonpagedPeak", "nonpaged", "pagefile", "pagefilePeak", "private")]]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    get_memory = ctypes.WinDLL("psapi").GetProcessMemoryInfo
    get_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    get_memory.restype = wintypes.BOOL
    if not get_memory(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return {"processWorkingSetBytes": counters.working, "processPeakWorkingSetBytes": counters.peak}


@contextmanager
def firewall_denial(programs, enabled=False):
    if not enabled:
        yield {"enabled": False, "reason": "Default process denial; native non-HTTP socket isolation was not claimed."}
        return
    if os.name != "nt" or not ctypes.windll.shell32.IsUserAnAdmin():
        raise RuntimeError("--firewall requires an Administrator Windows process.")
    group = "ProcurementPlanPrivacy-" + uuid.uuid4().hex
    verified = [str(Path(program).resolve(strict=True)) for program in programs]
    quoted = ",".join("'" + path.replace("'", "''") + "'" for path in verified)
    script = (
        "$ErrorActionPreference='Stop'\n"
        f"$programs=@({quoted})\n"
        "foreach($program in $programs) {\n"
        f"New-NetFirewallRule -DisplayName '{group}' -Group '{group}' -Direction Outbound "
        "-Program $program -Action Block -Profile Any "
        "-RemoteAddress '0.0.0.0-126.255.255.255','128.0.0.0-255.255.255.255',"
        "'::2-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff' | Out-Null\n}"
    )
    try:
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                       check=True, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        yield {"enabled": True, "scope": "Temporary executable-specific Windows outbound block; loopback excluded.",
               "executables": [Path(p).name for p in verified]}
    finally:
        cleanup = f"Get-NetFirewallRule -Group '{group}' -ErrorAction SilentlyContinue | Remove-NetFirewallRule"
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cleanup],
                       check=True, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


class Client:
    def __init__(self, port):
        self.port = port
        self.state = self.get("/api/state")

    def call(self, path, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=1800)
        try:
            connection.request("GET" if body is None else "POST", path,
                               json.dumps(body).encode() if body is not None else None,
                               {"Content-Type": "application/json"} if body is not None else {})
            response = connection.getresponse()
            raw = response.read()
            if response.status != 200:
                raise AssertionError((path, response.status, raw[:200]))
            return json.loads(raw) if response.getheader("Content-Type", "").startswith("application/json") else raw
        finally:
            connection.close()

    def get(self, path):
        return self.call(path)

    def post(self, op, **payload):
        p = self.state["project"]
        result = self.call("/api/" + op, dict(projectId=p["id"], revision=p["revision"]) | payload)
        if "project" in result:
            self.state = result
        return result

    def wait_job(self, job):
        limit = time.monotonic() + 1800
        while job.get("status") in ("queued", "running") and time.monotonic() < limit:
            time.sleep(1)
            job = self.get("/api/job?" + urlencode({"id":job["id"]}))
        if job.get("status") != "complete":
            raise AssertionError("Local job failed: " + str(job))
        self.state = self.get("/api/state?" + urlencode({"project":self.state["project"]["id"]}))
        return job

    def export(self, kind, **query):
        return self.get("/api/export?" + urlencode({"project":self.state["project"]["id"],
                                                   "type":kind, **query}))


def http_workflow(model_cache, with_model):
    import app
    from tracker import review
    import pypdfium2 as pdfium
    from reportlab.pdfgen.canvas import Canvas
    from openpyxl import load_workbook
    old_cache = os.environ.get("PROCUREMENT_ANALYSIS_CACHE")
    os.environ["PROCUREMENT_ANALYSIS_CACHE"] = str(model_cache.resolve())
    try:
        class QuietHandler(app.Handler):
            def log_message(self, *_args):
                pass
        with tempfile.TemporaryDirectory() as temp, ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler) as server:
            server.app = app.Application(Path(temp) / "projects")
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                c = Client(server.server_port)
                c.post("project-new", name="Fictional Privacy Fieldhouse")
                c.post("item-save", item={"identifier":"PRIV-01", "description":"Privacy equipment selection",
                                         "model":"PRIVATE-FIXTURE-208"})
                item = c.state["project"]["items"][0]
                path = ROOT / "samples/plan-reading/M-401.pdf"
                plan_bytes = path.read_bytes()
                if with_model:
                    # A compact one-region control keeps repeated privacy gates
                    # practical. The corpus benchmark covers the full-sized set.
                    stream = io.BytesIO()
                    sheet = Canvas(stream, pagesize=(612, 600), invariant=True)
                    for y, line in zip((560, 535, 510, 485, 460, 420, 385), (
                        "SHEET ID: M-901", "DRAWING TITLE: Fictional privacy pump schedule",
                        "DISCIPLINE: Mechanical", "REVISION: A", "ISSUE DATE: 2026-12-18",
                        "EQUIPMENT SCHEDULE", "P-77 Supply voltage: 208 V.",
                    )):
                        sheet.drawString(35, y, line)
                    sheet.save()
                    plan_bytes = stream.getvalue()
                c.post("document-add", title="Fictional mechanical equipment plan", documentRevision="A",
                       kind="Drawing", filename=path.name, itemId=item["id"],
                       data=base64.b64encode(plan_bytes).decode("ascii"))
                document = c.state["project"]["documents"][-1]
                analysis_job = c.post("plan-analyze", documentId=document["id"], ocr=True, useModel=with_model)
                if "project" not in analysis_job:
                    c.wait_job(analysis_job)
                document = next(d for d in c.state["project"]["documents"] if d["id"] == document["id"])
                plan = document["planReading"]
                if not plan["proposals"]:
                    raise AssertionError("HTTP local analysis returned no fixture requirements.")
                proposal = plan["proposals"][0]
                page = next(p for p in plan["pages"] if p["number"] == proposal["citation"]["page"])
                c.post("plan-identity", documentId=document["id"], page=page["number"],
                       identity=page["identity"], confirmed=True)
                c.post("plan-proposal", documentId=document["id"], proposalId=proposal["id"],
                       itemId=item["id"], status="accepted")
                requirement = c.state["project"]["requirements"][-1]
                line = f"PRIVATE-FIXTURE-208 {requirement['key']}: {requirement['value']} {requirement.get('unit','')}."
                buffer = io.BytesIO()
                canvas = Canvas(buffer, invariant=True)
                canvas.drawString(40, 720, line)
                canvas.save()
                raw = buffer.getvalue()
                c.post("document-add", title="Fictional selected product data", documentRevision="1", kind="Submittal",
                       filename="private-control.pdf", itemId=item["id"],
                       data=base64.b64encode(raw).decode("ascii"))
                product = c.state["project"]["documents"][-1]
                excerpt = review.extract_pages(raw)[0]["text"]
                c.post("evidence-save", itemId=item["id"], collection="characteristics", evidence={
                    "key":requirement["key"], "value":requirement["value"], "unit":requirement.get("unit",""),
                    "condition":requirement.get("condition",""), "model":"PRIVATE-FIXTURE-208", "selected":True,
                    "citation":{"documentId":product["id"], "page":1, "excerpt":excerpt}})
                # Adding the product source invalidates earlier applicability. The
                # fictional reviewer explicitly rechecks the plan proposal.
                c.post("plan-proposal", documentId=document["id"], proposalId=proposal["id"],
                       itemId=item["id"], status="accepted")
                item = c.state["project"]["items"][0]
                assert item["review"]["findings"], "The accepted plan requirement did not reach comparison."
                assert item["review"]["findings"][0]["result"] == review.MATCH
                image_path = "/api/region?" + urlencode({"project":c.state["project"]["id"],
                    "id":document["id"], "page":proposal["citation"]["page"],
                    "highlight":",".join(str(v) for v in proposal["citation"]["bbox"])})
                assert c.get(image_path).startswith(b"\x89PNG"), "Local source highlight was unavailable."
                meeting, report = c.export("meeting"), c.export("review", item=item["id"])
                with pdfium.PdfDocument(meeting) as meeting_pdf, pdfium.PdfDocument(report) as review_pdf:
                    assert len(meeting_pdf) and len(review_pdf)
                book = load_workbook(io.BytesIO(c.export("xlsx")))
                assert book["Procurement log"].max_row == 2
                book.close()
                return {"httpWorkflow":"passed", "localAnalysis":True, "modelUsed":with_model,
                        "acceptedRequirement":True, "sourceHighlight":True,
                        "reviewResult":item["review"]["findings"][0]["result"],
                        "meetingPdfBytes":len(meeting), "reviewPdfBytes":len(report)}
            finally:
                server.shutdown()
                worker.join(timeout=5)
                manager = getattr(server.app, "model", None) or getattr(server.app, "model_manager", None)
                if manager is not None:
                    manager.stop()
                server.app.store.lease.close()
    finally:
        if old_cache is None:
            os.environ.pop("PROCUREMENT_ANALYSIS_CACHE", None)
        else:
            os.environ["PROCUREMENT_ANALYSIS_CACHE"] = old_cache


def evaluate_corpus(use_ocr=True):
    from tracker import planreading, review
    sys.path.insert(0, str(ROOT / "tests"))
    from plan_independent_test import fixture_documents, signature
    reference, documents = fixture_documents()
    metrics = {"mode":"native text with local OCR" if use_ocr else "native text only",
               "referenceRequirements": 0, "foundRequirements": 0, "missedRequirements": 0,
               "incorrectFindings": 0, "citationsChecked": 0, "citationsValid": 0, "documents": []}
    for document, expected in zip(documents, reference["documents"]):
        start = time.perf_counter()
        scan = use_ocr and ("scan" in document["filename"].lower() or expected.get("mixed", False))
        result = planreading.analyze(document, documents, ocr=scan)
        expected_signatures = {signature(row) for row in expected["expected"]}
        actual_signatures = {signature(row) for row in result["proposals"]}
        metrics["referenceRequirements"] += len(expected_signatures)
        metrics["foundRequirements"] += len(expected_signatures & actual_signatures)
        metrics["missedRequirements"] += len(expected_signatures - actual_signatures)
        metrics["incorrectFindings"] += len(actual_signatures - expected_signatures)
        for proposal in result["proposals"]:
            metrics["citationsChecked"] += 1
            citation = proposal["citation"]
            page = document["pages"][citation["page"] - 1]
            if citation["excerpt"] in page["text"] and citation["documentId"] == document["id"]:
                metrics["citationsValid"] += 1
        metrics["documents"].append({"filename":document["filename"], "seconds":round(time.perf_counter() - start, 3),
                                     "proposals":len(result["proposals"]), "questions":len(result["questions"])})
    metrics.update(private_memory())
    return metrics


def evaluate_model_corpus(manager, filenames=None):
    """Score image-only model proposals against the manual region register.

    Source quotations are used only after inference to validate the response.
    The model receives crop coordinates and sheet metadata, with no extracted
    text or reference values in its prompt.
    """
    from tracker import planreading
    sys.path.insert(0, str(ROOT / "tests"))
    from plan_independent_test import fixture_documents, signature
    reference, documents = fixture_documents()
    metrics = {"mode":"Image-only crops from manually authored reference regions",
               "referenceRequirements":0, "rawProposals":0, "rawCorrect":0, "rawIncorrect":0,
               "groundedCorrect":0, "groundedIncorrect":0, "missedRequirements":0,
               "rejectedProposals":0, "citationsChecked":0, "citationsValid":0, "regions":[]}
    started = time.perf_counter()
    for expected, document in zip(reference["documents"], documents):
        if filenames is not None and document["filename"] not in filenames:
            continue
        reading = planreading.analyze(document, documents, ocr="scan" in document["filename"].lower() or expected.get("mixed", False))
        document["planReading"] = reading
        all_expected = {signature(row) for row in expected["expected"]}
        for row in expected["expected"]:
            page = next(p for p in reading["pages"] if p["number"] == row["page"])
            source = document["pages"][row["page"] - 1]["text"]
            x0, y0, x1, y1 = row["manualRegion"]
            crop = [max(0,x0-24), max(0,y0-18), min(page["width"],x1+70), min(page["height"],y1+18)]
            png = planreading.get_region(document, row["page"], bbox=crop)
            begin = time.perf_counter()
            raw = manager.propose(png, {"documentId":document["id"], "page":row["page"],
                "sheetId":page["identity"]["sheetId"], "revision":document["revision"],
                "discipline":page["identity"]["discipline"], "bbox":crop,
                "pageSize":[page["width"],page["height"]]})
            valid, unresolved = planreading.validate_model_proposals(raw, document, page, source)
            raw_signatures, valid_signatures = {signature(r) for r in raw}, {signature(r) for r in valid}
            target = signature(row)
            found = target in valid_signatures
            metrics["referenceRequirements"] += 1
            metrics["rawProposals"] += len(raw)
            metrics["rawCorrect"] += len(raw_signatures & all_expected)
            metrics["rawIncorrect"] += len(raw_signatures - all_expected)
            metrics["groundedCorrect"] += len(valid_signatures & all_expected)
            metrics["groundedIncorrect"] += len(valid_signatures - all_expected)
            metrics["missedRequirements"] += not found
            metrics["rejectedProposals"] += len(raw) - len(valid)
            for proposal in valid:
                metrics["citationsChecked"] += 1
                if proposal["citation"]["excerpt"] in source and proposal["citation"]["documentId"] == document["id"]:
                    metrics["citationsValid"] += 1
            record = {"filename":document["filename"], "tag":row["tag"], "key":row["key"],
                      "found":found, "rawCount":len(raw), "groundedCount":len(valid),
                      "seconds":round(time.perf_counter()-begin, 3),
                      "unresolvedCount":len(unresolved), "rawRecords":raw,
                      "groundedRecords":valid, "validationQuestions":unresolved}
            if not found:
                record["expected"] = {k:row[k] for k in ("key","value","unit","operator","condition","submissionPhase")}
                record["actual"] = [{k:r.get(k,"") for k in ("key","value","unit","operator","condition","submissionPhase")} for r in raw]
            metrics["regions"].append(record)
            print("Image-only control", len(metrics["regions"]), document["filename"], row["key"],
                  "matched" if found else "unresolved", record["seconds"], "s", flush=True)
    metrics.update(seconds=round(time.perf_counter()-started, 3), modelMetrics=manager.status().get("metrics", {}))
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-cache", type=Path, default=ROOT / ".local-model")
    parser.add_argument("--with-model", action="store_true")
    parser.add_argument("--model-benchmark", action="store_true",
                        help="Score every manual source region using image-only model prompts.")
    parser.add_argument("--firewall", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / ".verify" / "plan-privacy.json")
    args = parser.parse_args()
    native = []
    if args.model_benchmark:
        args.with_model = True
    if args.with_model:
        native = list(args.model_cache.rglob("llama-server.exe"))
        if not native:
            raise RuntimeError("Install the pinned local model/runtime before the offline verification.")
    started = time.perf_counter()
    with firewall_denial([sys.executable, *native], args.firewall) as firewall:
        install_denial()
        result = {"networkBoundary":firewall, "negativeControls":negative_controls(),
                  "fixtureScope":"Fictional construction plan set", "nativeCorpus":evaluate_corpus(False),
                  "corpus":evaluate_corpus(),
                  "model":{"tested":False, "reason":"Model path not requested."}}
        if args.with_model:
            from tracker.local_model import ModelManager
            from PIL import Image, ImageDraw, ImageFont
            manager = ModelManager(args.model_cache)
            try:
                manager.start()
                image = Image.new("RGB", (1000, 480), "white")
                draw = ImageDraw.Draw(image)
                font_file = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts/arial.ttf"
                font = ImageFont.truetype(str(font_file), 36) if font_file.exists() else ImageFont.load_default()
                draw.text((35, 70), "M-901 / FICTIONAL MECHANICAL SCHEDULE", fill="black", font=font)
                draw.text((35, 160), "P-77 supply voltage: 208 V", fill="black", font=font)
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                before = time.perf_counter()
                proposed = manager.propose(buffer.getvalue(), {"documentId":"privacy-control", "page":1,
                    "sheetId":"M-901", "revision":"A", "text":"P-77 supply voltage: 208 V"})
                result["model"] = {"tested":True, "seconds":round(time.perf_counter() - before, 3),
                                   "proposalCount":len(proposed) if isinstance(proposed, list) else len(proposed.get("proposals",[])),
                                   "status":manager.status()}
                if "208" not in json.dumps(proposed):
                    raise AssertionError("The complete model image-input path did not recover the control value.")
                if args.model_benchmark:
                    result["modelBenchmark"] = evaluate_model_corpus(manager)
            finally:
                manager.stop()
        result["application"] = http_workflow(args.model_cache, args.with_model)
        if DENIALS != {"connect":1, "send":1, "dns":1, "url":1}:
            raise AssertionError("The application attempted an unexpected nonlocal Python network operation.")
        result.update(seconds=round(time.perf_counter()-started, 3), deniedOperations=dict(DENIALS))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
