"""Launch Procurement Tracker on this computer's loopback interface."""
import argparse
import copy
import hashlib
import http.client
import json
import mimetypes
import os
import threading
import time
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from tracker import importing, planning, reports
from tracker.storage import Store, decode_file, iso, new_project, uid, upgrade, validate_settings

ROOT = Path(__file__).resolve().parent
RELEASE = (ROOT / "VERSION").read_text().strip()
FORMAT = 1 if RELEASE == "0.1.0" else 2
if FORMAT >= 2:
    from tracker import review, planreading, transcription
    from tracker.local_model import ModelManager

TEXT = {k for k, _ in reports.FIELDS} - {"id"}
DATES = {"required", "submitted", "approved", "released", "promised", "delivered", "followup"}
DURATIONS = {"reviewDays", "resubmitDays", "manufacturingDays", "shippingDays"}
LIMIT = 128 * 1024 * 1024


def by_id(entries, key):
    match = next((entry for entry in entries if entry["id"] == key), None)
    if not match:
        raise ValueError("Record was not found in this project.")
    return match


def item_save(project, changes):
    if not isinstance(changes, dict):
        raise ValueError("Missing item.")
    item = by_id(project["items"], changes["id"]) if changes.get("id") else {"id": uid(), "documentIds": [], "attachmentIds": []}
    for key in TEXT & changes.keys():
        value = changes[key]
        if value is None or value == "":
            item[key] = ""
        elif key in DATES:
            item[key] = iso(value)
        elif key in DURATIONS:
            normalized = planning.duration(value)
            if normalized is None:
                raise ValueError(key + " requires a nonnegative whole number of days (up to 36500).")
            item[key] = normalized
        elif isinstance(value, str):
            item[key] = value.strip()
        else:
            raise ValueError("Invalid value for " + key)
    if not item.get("description"):
        raise ValueError("Enter an item description.")
    if item.get("identifier") and any(x["id"] != item["id"] and x.get("identifier") == item["identifier"] for x in project["items"]):
        raise ValueError("An item already uses that identifier in this project.")
    if "documentIds" in changes:
        ids = changes["documentIds"]
        if not isinstance(ids, list) or not all(any(d["id"]==k for d in project["documents"]) for k in ids):
            raise ValueError("Choose existing project documents.")
        item["documentIds"] = list(dict.fromkeys(ids))
    if not changes.get("id"):
        project["items"].append(item)


def project_view(project):
    today = project["settings"].get("asOf") or date.today().isoformat()
    view = {k:v for k,v in project.items() if k not in ("items", "documents", "imports", "attachments")}
    for key in ("documents", "imports", "attachments"):
        view[key] = [{k:v for k,v in record.items() if k != "data"} for record in project.get(key,[])]
    view["items"] = []
    for item in project["items"]:
        row = dict(item, schedule=planning.schedule(item,project["settings"],today))
        if FORMAT >= 2:
            row["review"] = review.review_item(project,item)
        view["items"].append(row)
    return view, today


class Conflict(ValueError):
    pass


class Application:
    def __init__(self, directory):
        self.store = Store(directory, FORMAT)
        self.lock = threading.RLock()
        self.pdf_lock = threading.Lock()
        self.jobs = {}
        self.cancel_analysis = threading.Event()
        self.model = ModelManager(Path(os.environ.get("PROCUREMENT_ANALYSIS_CACHE",
            str(self.store.directory.parent / "analysis-cache"))))
        if not self.store.list():
            sample = json.loads((ROOT / "samples" / f"project-v{FORMAT}.json").read_text(encoding="utf-8"))
            if self.store.path(sample["id"]).exists():
                sample["id"] = uid()
            self.store.save(upgrade(sample, FORMAT))

    def state(self, project):
        view,today = project_view(project)
        return dict(projects=self.store.list(), storageIssues=self.store.issues, project=view, today=today, release=RELEASE)

    def start_job(self, kind, work, project_id=None):
        if any(j["status"] in ("queued", "running") for j in self.jobs.values()):
            raise ValueError("Another local analysis or installation is running. Wait for it to finish.")
        key = uid()
        if kind == "plan-analysis":
            self.cancel_analysis.clear()
        job = dict(id=key, kind=kind, projectId=project_id, status="queued", message="Waiting for local processing.")
        self.jobs[key] = job
        def run():
            started = time.monotonic()
            job.update(status="running", message="Processing on this computer.")
            try:
                def progress(message):
                    if kind == "plan-analysis" and self.cancel_analysis.is_set():
                        raise ValueError("Local plan analysis was stopped.")
                    job.update(message=str(message))
                work(progress)
                job.update(status="complete", message="Completed locally.")
            except Exception as exc:
                # The in-memory job carries a local message, with no source text in server logs.
                job.update(status="failed", message=str(exc) if isinstance(exc, (ValueError, RuntimeError, OSError)) else "Local processing failed.")
            finally:
                job["elapsedSeconds"] = round(time.monotonic() - started, 3)
        threading.Thread(target=run, daemon=True).start()
        return dict(job)

    def analyze_document(self, project_id, revision, document_id, ocr, use_model, progress=None):
        with self.lock:
            project = self.store.read(project_id)
            document = by_id(project["documents"], document_id)
            original = copy.deepcopy(document)
        def model_proposal(image, context):
            if self.cancel_analysis.is_set():
                raise ValueError("Local plan analysis was stopped.")
            # PDFium is idle while the native model works on the in-memory PNG.
            self.pdf_lock.release()
            try:
                result = self.model.propose(image, context)
                if self.cancel_analysis.is_set():
                    raise ValueError("Local plan analysis was stopped.")
                return result
            finally:
                self.pdf_lock.acquire()
        model = model_proposal if use_model else None
        if use_model:
            self.model.start()
        with self.pdf_lock:
            analysis = planreading.analyze(document, project["documents"], ocr=ocr, model=model, progress=progress)
        if use_model:
            analysis.setdefault("metrics", {})["localModel"] = self.model.status().get("metrics", {})
        document["planReading"] = analysis
        with self.lock:
            current = self.store.read(project_id)
            if current["revision"] != revision or by_id(current["documents"], document_id)["data"] != original["data"]:
                raise ValueError("This project changed during analysis. Your edits are saved. Run the analysis again.")
            current["documents"][current["documents"].index(by_id(current["documents"], document_id))] = document
            self.store.save(current)

    def post(self, op, payload):
        project = self.store.read(payload["projectId"])
        if op != "import-preview" and payload.get("revision") != project["revision"]:
            raise Conflict("This project changed in another window. Refresh the project and retry your edit.")
        if op == "import-preview":
            return importing.preview(project,payload)
        if FORMAT >= 2:
            review.seed_basis(project)
        if op == "plan-analyze":
            document_id = payload["documentId"]
            by_id(project["documents"], document_id)
            return self.start_job("plan-analysis", lambda progress: self.analyze_document(project["id"], project["revision"],
                document_id, payload.get("ocr") is True, payload.get("useModel") is True, progress), project["id"])
        if op == "model-install":
            if not payload.get("existingDirectory") and payload.get("acceptDownload") is not True:
                raise ValueError("Confirm the one-time model installation download.")
            return self.start_job("model-install", lambda progress: self.model.install(existing_dir=payload.get("existingDirectory")))
        if op == "model-start":
            return self.start_job("model-start", lambda progress: self.model.start())
        if op == "model-stop":
            self.cancel_analysis.set()
            self.model.stop()
            return self.model.status()
        if op == "model-clear":
            if payload.get("confirm") is not True:
                raise ValueError("Confirm removal of the local model cache.")
            if any(j["status"] in ("queued", "running") for j in self.jobs.values()):
                raise ValueError("Wait for current processing to finish before removing the model cache.")
            self.model.clear_cache(confirm=True)
            return self.model.status()
        if op == "project-delete":
            if payload.get("confirm") is not True:
                raise ValueError("Confirm deletion of this project and its embedded source files.")
            if any(j["status"] in ("queued", "running") for j in self.jobs.values()):
                raise ValueError("Wait for current processing to finish before removing project data.")
            self.store.path(project["id"]).unlink()
            remaining = self.store.list()
            if remaining:
                return self.state(self.store.read(remaining[0]["id"]))
            project = new_project("New project", version=FORMAT)
        elif op == "analysis-clear":
            if payload.get("confirm") is not True:
                raise ValueError("Confirm removal of derived plan-reading proposals.")
            for document in project["documents"]:
                if payload.get("documentId") in (None, document["id"]):
                    document.pop("planReading", None)
            for requirement in project.get("requirements", []):
                if requirement.get("citation", {}).get("sourceHash"):
                    item = by_id(project["items"], requirement["itemId"])
                    item.setdefault("reviewBasis", {})[requirement["id"]] = "analysis-cleared"
        elif op in ("plan-identity", "plan-proposal"):
            planreading.apply(project, op, payload)
        elif op == "plan-transcription":
            transcription.apply(project, payload)
        elif op == "project-new":
            project = new_project(payload["name"],payload.get("number",""),payload.get("location",""),FORMAT)
        elif op == "restore":
            if payload.get("confirm") is not True:
                raise ValueError("Confirm creation of a restored project copy.")
            restored = upgrade(payload["backup"], FORMAT)
            for i in restored["items"]:
                # Validate saved field types before slotting the copy into the project list.
                for k in DATES:
                    if i.get(k):
                        iso(i[k])
                for k in DURATIONS:
                    if i.get(k) not in ("",None) and planning.duration(i[k]) is None:
                        raise ValueError("Invalid saved duration in " + k)
            project_view(restored)
            return self.state(self.store.restore(restored))
        elif op == "project-edit":
            for k in ("name","number","location"):
                if k in payload:
                    if not isinstance(payload[k],str) or (k=="name" and not payload[k].strip()):
                        raise ValueError("Enter a project name.")
                    if k == "name" and project[k] != payload[k].strip():
                        project["sourceNames"] = list(dict.fromkeys([*project.get("sourceNames", []), project[k]]))
                    project[k] = payload[k].strip()
            project["settings"].update(payload.get("settings",{}))
            validate_settings(project["settings"])
        elif op == "item-save":
            item_save(project,payload["item"])
        elif op == "attachment-add":
            item = by_id(project["items"], payload["itemId"])
            decode_file(payload["data"])
            record = dict(id=uid(), filename=Path(payload["filename"]).name, data=payload["data"], mime="application/octet-stream")
            project["attachments"].append(record)
            item.setdefault("attachmentIds",[]).append(record["id"])
        elif op == "import-apply":
            importing.apply_import(project,payload)
        elif FORMAT >= 2:
            review.mutate(project,op,payload)
            if op == "document-add":
                document = project["documents"][-1]
                if document["kind"] not in ("Submittal", "Manufacturer data", "Accepted deviation"):
                    with self.pdf_lock:
                        document["planReading"] = planreading.analyze(document, project["documents"])
        else:
            raise ValueError("Unknown operation.")
        # Compute before committing, so malformed edits cannot break the next launch.
        view,today = project_view(project)
        self.store.save(project)
        view.update(revision=project["revision"],savedAt=project["savedAt"])
        return dict(projects=self.store.list(), storageIssues=self.store.issues, project=view, today=today, release=RELEASE)

    def get(self, route, query):
        if route == "/api/local-model":
            return self.model.status()
        if route == "/api/job":
            return dict(by_id(list(self.jobs.values()), query["id"]))
        with self.lock:
            project = self.store.read(query.get("project") or self.store.list()[0]["id"])
        if route == "/api/state":
            return self.state(project)
        if route == "/api/file":
            src = by_id(project["documents"] + project["imports"] + project.get("attachments",[]), query["id"])
            is_pdf = any(d["id"] == src["id"] for d in project["documents"])
            return (decode_file(src["data"]), "application/pdf" if is_pdf else "application/octet-stream",
                    src["filename"], is_pdf)
        if route == "/api/page" and FORMAT >= 2:
            source = by_id(project["documents"], query["id"])
            number = int(query["page"])
            with self.pdf_lock:
                png = review.render_page(decode_file(source["data"]), number)
            return png, "image/png", None, True
        if route == "/api/region" and FORMAT >= 2:
            source = by_id(project["documents"], query["id"])
            bbox = [float(v) for v in query["bbox"].split(",")] if query.get("bbox") else None
            highlight = [float(v) for v in query["highlight"].split(",")] if query.get("highlight") else None
            with self.pdf_lock:
                png = planreading.get_region(source, int(query["page"]), bbox=bbox, highlight=highlight)
            return png, "image/png", None, True
        if route != "/api/export":
            raise ValueError("Unknown endpoint.")
        kind = query["type"]
        stem = (project.get("number") or "project") + "-" + kind
        if kind == "backup":
            return json.dumps(project,ensure_ascii=False,indent=2).encode(),"application/json",stem+".json",False
        if kind in ("plan", "plan-json"):
            document = by_id(project["documents"], query["document"])
            if kind == "plan-json":
                return json.dumps(document.get("planReading", {}), ensure_ascii=False, indent=2).encode(), "application/json", stem+".json",False
            return reports.plan_report(project, document), "application/pdf", stem+".pdf",False
        view,today = project_view(project)
        items = list(reports.filtered(view["items"],query))
        if kind in ("xlsx","csv"):
            mime = "text/csv; charset=utf-8" if kind=="csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            return reports.register(view,items,query,today,kind),mime,stem+"."+kind,False
        if kind == "meeting" or (kind=="review" and FORMAT>=2):
            selected = by_id(view["items"],query["item"]) if kind == "review" else None
            return reports.report(view,items,query,today,kind,selected),"application/pdf",stem+".pdf",False
        raise ValueError("Unknown export type.")


class Handler(BaseHTTPRequestHandler):
    server_version = "ProcurementTracker/" + RELEASE

    def write(self, data, mime, status=200, filename=None, inline=False):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'self' blob:; object-src 'self'; base-uri 'none'; frame-ancestors 'self'; form-action 'self'")
        if filename:
            self.send_header("Content-Disposition",("inline" if inline else "attachment") + "; filename*=UTF-8''" + quote(filename,safe=""))
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self, post=False):
        try:
            host = self.headers.get("Host","")
            port = self.server.server_port
            if host not in (f"127.0.0.1:{port}", f"localhost:{port}") or self.headers.get("Origin", "http://" + host) != "http://" + host:
                self.write(b"Local requests only.","text/plain",403)
                return
            url = urlsplit(self.path)
            if not post and url.path == "/api/health":
                self.write(json.dumps({"app":"Procurement Tracker","release":RELEASE,
                    "dataKey":data_key(self.server.app.store.directory)}).encode(),"application/json")
                return
            if post:
                if self.headers.get_content_type() != "application/json" or not url.path.startswith("/api/"):
                    self.write(b"Send a JSON operation.","text/plain",415)
                    return
                length = int(self.headers.get("Content-Length",0))
                if not 0 < length <= LIMIT:
                    raise ValueError("Request exceeds the 128 MiB limit or is empty.")
                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload,dict):
                    raise ValueError("Expected a JSON object.")
                with self.server.app.lock:
                    result = self.server.app.post(url.path[5:],payload)
            elif url.path.startswith("/api/"):
                query = {k:v[-1] for k,v in parse_qs(url.query).items()}
                if url.path in ("/api/job", "/api/local-model", "/api/page", "/api/region"):
                    result = self.server.app.get(url.path, query)
                else:
                    with self.server.app.lock:
                        result = self.server.app.get(url.path, query)
            else:
                name = url.path.lstrip("/") or "index.html"
                if "/" in name or "\\" in name or name.startswith(".") or not (ROOT/"web"/name).is_file():
                    self.write(b"Not found.","text/plain",404)
                    return
                self.write((ROOT/"web"/name).read_bytes(),mimetypes.guess_type(name)[0] or "application/octet-stream")
                return
            if isinstance(result,tuple):
                data,mime,filename,inline = result
                self.write(data,mime,filename=filename,inline=inline)
            else:
                self.write(json.dumps(result,ensure_ascii=False).encode(),"application/json; charset=utf-8")
        except (ValueError,KeyError,TypeError,OverflowError) as exc:
            self.write(json.dumps({"error":str(exc)}).encode(),"application/json",409 if isinstance(exc,Conflict) else 400)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            pass
        except Exception as exc:
            print("Local operation failed (" + type(exc).__name__ + ").", flush=True)
            self.write(b'{"error":"The local operation failed. No project change was committed."}',"application/json",500)

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request(post=True)


def data_key(directory):
    return hashlib.sha256(os.path.normcase(str(Path(directory).resolve())).encode()).hexdigest()


def running_instance(port, directory):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.request("GET","/api/health")
        response = conn.getresponse()
        if response.status != 200:
            return False
        info = json.loads(response.read(2048))
        return info.get("app") == "Procurement Tracker" and info.get("release") == RELEASE and info.get("dataKey") == data_key(directory)
    except (OSError, ValueError, http.client.HTTPException, AttributeError):
        return False
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--data-dir",default=str(Path(os.environ.get("LOCALAPPDATA") or Path.home())/"ProcurementTracker"/"projects"))
    parser.add_argument("--no-browser",action="store_true")
    args = parser.parse_args()
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1",args.port),Handler)
    except OSError:
        if args.port and running_instance(args.port, args.data_dir):
            url = f"http://127.0.0.1:{args.port}"
            print("Procurement Tracker is already running at " + url)
            if not args.no_browser:
                webbrowser.open(url)
            return
        parser.exit(1,f"Could not open local port {args.port}. Choose another with --port.\n")
    with httpd as server:
        server.app = Application(args.data_dir)
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Procurement Tracker {RELEASE}  |  {url}\nProjects: {server.app.store.directory}\nPress Ctrl+C to close.",flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.app.model.stop()
            server.app.store.lease.close()


if __name__ == "__main__":
    main()
