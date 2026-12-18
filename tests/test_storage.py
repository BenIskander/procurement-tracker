"""Regression checks for interrupted writes, version changes and literal Excel text."""
import base64
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

from tracker import importing, reports
from tracker.storage import Store, new_project, upgrade


class RecoveryTests(unittest.TestCase):
    def test_project_copy_reconciles_pre_restore_register(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory, 1)
            try:
                project = new_project("Juniper Hall", version=1)
                project["items"] = [dict(id="pt-01", identifier="007", description="Circulation pump", notes="Field note")]
                restored = store.restore(project)
                raw = b"Project,Tracker ID,Item ID,Required onsite date\nJuniper Hall,pt-01,007,2026-06-19\n"
                result = importing.apply_import(restored, dict(filename="followup.csv", data=base64.b64encode(raw).decode(), accept=True))
                self.assertEqual(result["change"], 1)
                self.assertEqual(restored["items"][0]["notes"], "Field note")
                self.assertEqual(restored["items"][0]["required"], "2026-06-19")
            finally:
                store.lease.close()

    def test_damaged_sibling_does_not_block_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory, 1)
            try:
                project = new_project("Juniper Hall", version=1)
                store.save(project)
                path = Path(directory) / "damaged.json"
                path.write_bytes(b'{"version":')
                self.assertEqual(store.list(), [{"id":project["id"], "name":project["name"]}])
                self.assertEqual(store.issues[0]["file"], "damaged.json")
                self.assertEqual(path.read_bytes(), b'{"version":')
            finally:
                store.lease.close()

    def test_failed_replace_keeps_last_saved_project(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(directory, 1)
            try:
                project = new_project("Juniper Hall", version=1)
                store.save(project)
                path = store.path(project["id"])
                saved = path.read_bytes()
                project["name"] = "Pending edit"
                with patch("tracker.storage.os.replace", side_effect=OSError("Disk unavailable")):
                    with self.assertRaises(OSError):
                        store.save(project)
                self.assertEqual(path.read_bytes(), saved)
                self.assertEqual(sorted(p.name for p in Path(directory).iterdir()), sorted([".writer.lock",path.name]))
            finally:
                store.lease.close()

    def test_migration_keeps_source_bytes_and_internal_ids(self):
        v1 = new_project("Juniper Hall", version=1)
        v1["items"].append(dict(id="pump", description="Circulation pump", notes="Visit yard", attachmentIds=["drawing"]))
        v1["attachments"].append(dict(id="drawing", filename="field.txt", data=base64.b64encode(b"Note 4").decode()))
        v2 = upgrade(v1)
        self.assertEqual(v2["version"], 2)
        self.assertEqual(v2["requirements"], [])
        self.assertEqual(v2["attachments"], v1["attachments"])
        self.assertEqual(v2["items"], v1["items"])
        self.assertEqual(v1["version"], 1)
        with self.assertRaises(ValueError):
            upgrade(v2, 1)
        v1["attachments"][0]["data"] = "incomplete!"
        with self.assertRaises(ValueError):
            upgrade(v1)

    def test_workbook_preserves_punctuation_and_leading_zeroes(self):
        project = new_project("Juniper Hall", version=1)
        item = dict(id="uid-0001", identifier="=02", model="+001", spec="05 12 00", description="Field\x0bitem",
                    schedule=dict(flags=[], missing=[], nextAction="Review submittal"))
        raw = reports.register(project,[item],{}, "2026-06-01","xlsx")
        book = load_workbook(io.BytesIO(raw))
        sheet = book["Procurement log"]
        columns = {cell.value:cell.column for cell in sheet[1]}
        for name, value in (("Item ID","=02"),("Model","+001"),("Specification section","05 12 00"),("Item description","Field\ufffditem")):
            cell = sheet.cell(2, columns[name])
            self.assertEqual((cell.value,cell.data_type),(value,"s"))
        book.close()
