"""Atomic, versioned project files. A running server holds the directory lease."""
import base64
import binascii
import copy
import hashlib
import json
import os
import re
import tempfile
import uuid
from datetime import date, datetime, timezone
from pathlib import Path


def uid():
    return str(uuid.uuid4())


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_settings():
    return {"mode": "calendar", "weekdays": [0, 1, 2, 3, 4], "holidays": [], "dueSoon": 7, "asOf": ""}


def new_project(name, number="", location="", version=2):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Enter a project name.")
    project = dict(id=uid(), name=name.strip(), number=number, location=location,
                   version=version, revision=0, savedAt="", settings=default_settings(),
                   items=[], documents=[], imports=[], attachments=[])
    if version >= 2:
        project.update(requirements=[], characteristics=[], decisions=[])
    return project


def iso(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Use a date in YYYY-MM-DD format.")
    date.fromisoformat(value)
    return value


def validate_settings(settings):
    if settings.get("mode") not in ("calendar", "working"):
        raise ValueError("Select calendar or working days.")
    week = settings.get("weekdays")
    if not isinstance(week, list) or not week or any(type(d) is not int or d not in range(7) for d in week):
        raise ValueError("Select at least one valid working weekday.")
    if not isinstance(settings.get("holidays"), list):
        raise ValueError("Enter holiday dates as a list.")
    for day in settings["holidays"]:
        iso(day)
    if settings.get("asOf"):
        iso(settings["asOf"])
    if type(settings.get("dueSoon")) is not int or not 0 <= settings["dueSoon"] <= 365:
        raise ValueError("Due-soon window must be 0 to 365 calendar days.")


def decode_file(data):
    if not isinstance(data, str):
        raise ValueError("The source file is missing.")
    try:
        return base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("The source file has invalid base64 content.") from exc


def upgrade(raw, target=2):
    if not isinstance(raw, dict) or type(raw.get("version")) is not int or raw["version"] not in range(1, target + 1):
        raise ValueError("Unsupported project format for this release.")
    project = copy.deepcopy(raw)
    for key in ["name", "id"]:
        if not isinstance(project.get(key), str) or not project[key].strip():
            raise ValueError("Project is missing " + key + ".")
    if not isinstance(project.get("items"), list) or not isinstance(project.get("settings"), dict):
        raise ValueError("Project items or settings are missing.")
    aliases = project.get("sourceNames", [])
    if not isinstance(aliases, list) or any(not isinstance(alias, str) for alias in aliases):
        raise ValueError("Invalid project source names.")
    if target == 2 and project["version"] == 1:
        project.update(version=2, requirements=[], characteristics=[], decisions=[])
    project.setdefault("attachments", [])
    project["settings"] = default_settings() | project["settings"]
    validate_settings(project["settings"])
    collections = ["items", "documents", "imports", "attachments"]
    if target == 2:
        collections += ["requirements", "characteristics", "decisions"]
    for key in collections:
        entries = project.get(key)
        if not isinstance(entries, list):
            raise ValueError("Invalid or missing collection: " + key)
        seen = set()
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"] or entry["id"] in seen:
                raise ValueError("Invalid or duplicate record ID in " + key)
            seen.add(entry["id"])
            if key in ("documents", "imports", "attachments"):
                raw_source = decode_file(entry.get("data"))
                if key == "documents" and entry.get("sourceHash"):
                    source_hash = hashlib.sha256(raw_source).hexdigest()
                    if source_hash != entry["sourceHash"]:
                        entry["sourceHash"] = source_hash
                        if entry.get("planReading"):
                            entry["planReading"]["recheck"] = True
                            for proposal in entry["planReading"].get("proposals", []):
                                proposal["recheck"] = True
    return project


class Store:
    def __init__(self, directory, version):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.version = version
        self.lease = (self.directory / ".writer.lock").open("a+b")
        self.lease.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.lease.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.lease.close()
            raise RuntimeError("Another Procurement Tracker instance is using this data folder.") from exc

    def list(self):
        projects = []
        self.issues = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                project = self.read(path.stem)
                projects.append({"id": project["id"], "name": project["name"]})
            except (ValueError, OSError, KeyError, TypeError) as exc:
                self.issues.append({"file": path.name, "reason": str(exc)})
        return projects

    def path(self, key):
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", key):
            raise ValueError("Invalid project ID.")
        return self.directory / (key + ".json")

    def read(self, key):
        path = self.path(key)
        if not path.is_file():
            raise ValueError("Project was not found.")
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("id") != key:
            raise ValueError("Project ID does not match its local file.")
        if not isinstance(raw.get("items"), list) or not isinstance(raw.get("settings"), dict):
            raise ValueError("Project items or settings are missing.")
        if raw.get("version") != self.version:
            return upgrade(raw, self.version)
        return raw

    def save(self, project):
        path = self.path(project["id"])
        project["revision"] = project.get("revision", 0) + 1
        project["savedAt"] = stamp()
        with tempfile.NamedTemporaryFile(mode="w", dir=self.directory, encoding="utf-8", delete=False) as temp:
            try:
                json.dump(project, temp, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                temp.flush()
                if os.fstat(temp.fileno()).st_size > 96 * 1024 * 1024:
                    raise ValueError("This save exceeds the 96 MiB project limit. Split the document set into smaller projects.")
                os.fsync(temp.fileno())
                temp.close()
                os.replace(temp.name, path)
            finally:
                temp.close()
                Path(temp.name).unlink(missing_ok=True)

    def restore(self, raw):
        project = upgrade(raw, self.version)
        project["id"] = uid()
        project["revision"] = 0
        project["sourceNames"] = list(dict.fromkeys([*project.get("sourceNames", []), project["name"]]))
        project["name"] += " (restored)"
        self.save(project)
        return project
