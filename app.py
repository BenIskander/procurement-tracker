"""Launch Procurement Tracker on this computer's loopback interface."""
import argparse
import hashlib
import http.client
import json
import mimetypes
import os
import threading
import traceback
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
    from tracker import review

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
        if not self.store.list():
            sample = json.loads((ROOT / "samples" / f"project-v{FORMAT}.json").read_text(encoding="utf-8"))
            if self.store.path(sample["id"]).exists():
                sample["id"] = uid()
            self.store.save(upgrade(sample, FORMAT))

    def state(self, project):
        view,today = project_view(project)
        return dict(projects=self.store.list(), storageIssues=self.store.issues, project=view, today=today, release=RELEASE)

    def post(self, op, payload):
        project = self.store.read(payload["projectId"])
        if op != "import-preview" and payload.get("revision") != project["revision"]:
            raise Conflict("This project changed in another window. Refresh the project and retry your edit.")
        if op == "import-preview":
            return importing.preview(project,payload)
        if FORMAT >= 2:
            review.seed_basis(project)
        if op == "project-new":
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
        else:
            raise ValueError("Unknown operation.")
        # Compute before committing, so malformed edits cannot break the next launch.
        view,today = project_view(project)
        self.store.save(project)
        view.update(revision=project["revision"],savedAt=project["savedAt"])
        return dict(projects=self.store.list(), storageIssues=self.store.issues, project=view, today=today, release=RELEASE)

    def get(self, route, query):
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
            return review.render_page(decode_file(source["data"]), number), "image/png", None, True
        if route != "/api/export":
            raise ValueError("Unknown endpoint.")
        kind = query["type"]
        stem = (project.get("number") or "project") + "-" + kind
        if kind == "backup":
            return json.dumps(project,ensure_ascii=False,indent=2).encode(),"application/json",stem+".json",False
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
                with self.server.app.lock:
                    result = self.server.app.get(url.path,{k:v[-1] for k,v in parse_qs(url.query).items()})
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
        except Exception:
            traceback.print_exc()
            self.write(b'{"error":"Operation failed. See the local server console for details."}',"application/json",500)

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
            server.app.store.lease.close()


if __name__ == "__main__":
    main()
