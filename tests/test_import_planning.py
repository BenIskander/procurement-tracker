import base64
import io
import unittest
from datetime import date, timedelta

from openpyxl import Workbook
from tracker.importing import apply_import, preview
from tracker.planning import Calendar, schedule


def csv_payload(text):
    return {"filename": "north-quay.csv", "data": base64.b64encode(text.encode()).decode()}


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.item = {"required": "2026-04-06", "manufacturingDays": 70, "shippingDays": 7,
                     "reviewDays": 21, "resubmitDays": 0}

    def test_14_week_plan_against_12_weeks(self):
        out = schedule(self.item, {}, "2026-01-12")
        self.assertEqual(out["latestShipment"], "2026-03-30")
        self.assertEqual(out["latestRelease"], "2026-01-19")
        self.assertEqual(out["latestSubmission"], "2025-12-29")
        self.assertEqual(out["forecast"], "2026-04-20")
        self.assertIn("14 calendar day", next(f["reason"] for f in out["flags"] if f["kind"] == "overdue"))

    def test_working_holiday_weekend_and_zero(self):
        settings = dict(mode="working", weekdays=[0,1,2,3,4], holidays=["2026-05-25"])
        item = dict(self.item, required="2026-05-31", manufacturingDays=3, shippingDays=1, reviewDays=1)
        out = schedule(item, settings, "2026-05-15")
        self.assertEqual((out["planningOnsite"], out["latestShipment"], out["latestRelease"], out["latestSubmission"]),
                         ("2026-05-29", "2026-05-28", "2026-05-22", "2026-05-21"))
        self.assertEqual(Calendar(settings).shift(date(2026,5,24), 0, 1), date(2026,5,24))

    def test_calendar_matches_simple_counter(self):
        c = Calendar({"mode":"working","weekdays":[1,2,5],"holidays":["2026-05-30","2026-06-03"]})
        for start in (date(2026,5,4), date(2026,5,30), date(2026,7,3)):
            for direction in (-1,1):
                day = start
                for count in range(100):
                    self.assertEqual(c.shift(start,count,direction), day)
                    day += timedelta(days=direction)
                    while day.weekday() not in (1,2,5) or day.isoformat() in ("2026-05-30","2026-06-03"):
                        day += timedelta(days=direction)

    def test_approved_released_and_submitted(self):
        item = dict(self.item, manufacturingDays=10, shippingDays=1, approved="2026-03-01", promised="2026-04-07")
        out = schedule(item, {}, "2026-03-09")
        self.assertEqual((out["forecast"],out["nextAction"]), ("2026-03-20","Release purchase order"))
        self.assertIn("promise", [f["kind"] for f in out["flags"]])
        item.update(released="2026-03-02", reviewDays="")
        self.assertEqual(schedule(item,{}, "2026-03-09")["forecast"],"2026-03-13")
        item.pop("released")
        item.pop("approved")
        item.update(submitted="2026-03-08",reviewDays=3)
        self.assertEqual(schedule(item,{}, "2026-03-09")["forecast"],"2026-03-22")

    def test_missing_delivered_inconsistent(self):
        out = schedule(dict(self.item,shippingDays=""), {}, "2026-03-09")
        self.assertFalse(out["forecast"] or out["latestShipment"])
        self.assertTrue(out["missing"])
        out = schedule(dict(self.item,submitted="2026-03-05",approved="2026-03-04"),{}, "2026-03-09")
        self.assertIn("sequence", [f["kind"] for f in out["flags"]])
        self.assertFalse(out["forecast"])
        out = schedule(dict(self.item,delivered="2026-02-10",followup="2026-01-01"),{}, "2026-03-09")
        self.assertEqual([f["kind"] for f in out["flags"]], ["delivered"])


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.project = {"name":"North Quay", "items":[], "imports":[]}

    def test_reconciliation_and_original_file(self):
        csv = "Item ID,Item description,Specification section,Required onsite date,Notes\n001,Pump,00102,2026-12-02,Initial\n"
        first = csv_payload(csv)
        self.assertEqual(preview(self.project,first)["summary"]["add"],1)
        self.assertFalse(self.project["items"])
        with self.assertRaises(ValueError): apply_import(self.project,first)
        apply_import(self.project,dict(first,accept=True))
        i = self.project["items"][0]
        i.update(notes="Keep local note",documentIds=["old-file"])
        self.project["decisions"] = [{"itemId":i["id"], "decision":"Pending"}]
        self.assertEqual((i["identifier"],i["spec"]),("001","00102"))
        self.assertEqual(self.project["imports"][0]["data"], first["data"])
        revised = csv_payload(csv.replace("12-02","12-09"))
        out = preview(self.project,revised)
        self.assertEqual(out["proposals"][0]["changes"],{"required":{"old":"2026-12-02","new":"2026-12-09"}})
        apply_import(self.project,dict(revised,accept=True))
        self.assertEqual((i["notes"],i["documentIds"],i["required"]),("Keep local note",["old-file"],"2026-12-09"))
        self.assertEqual(len(self.project["items"]),1)
        self.assertEqual(self.project["decisions"][0]["itemId"],i["id"])

    def test_ambiguous_duplicates_and_missing(self):
        p = csv_payload("Item ID,Description,Required,Shipping days\n01,Outlet,1/3/2026,3\n02,Valve,2026-02-10,1\n02,Valve,2026-02-11,2\n03,,2026-02-11,2")
        result = preview(self.project,p)
        self.assertEqual(result["summary"], dict(add=1,change=0,unchanged=0,rejected=3,corrections=1))
        apply_import(self.project,dict(p,accept=True))
        self.assertNotIn("required",self.project["items"][0])
        self.assertEqual(self.project["items"][0]["shippingDays"],3)

    def test_sheet_header_mapping_and_format(self):
        wb = Workbook()
        wb.active.title = "Cover"
        ws = wb.create_sheet("Procurement")
        ws.append(["Illustrative project"])
        ws.append(["Tag","Description","Model number","Spec section","Actual release date"])
        ws.append([4,"Damper",8,23000,date(2026,4,8)])
        ws["A3"].number_format = "000"
        ws["C3"].number_format = "0000"
        ws["D3"].number_format = "00 00 00"
        dest = io.BytesIO()
        wb.save(dest)
        payload = {"filename":"sample.xlsx", "data":base64.b64encode(dest.getvalue()).decode(),
                   "header":2, "sheet":"Procurement", "mapping":{"identifier":0,"description":1,"model":2,"spec":3,"released":4}}
        self.assertEqual(preview(self.project,{k:payload[k] for k in ("filename","data")})["sheet"],"Cover")
        r = preview(self.project,payload)
        self.assertEqual(r["sheets"],["Cover","Procurement"])
        self.assertEqual(r["rows"][0],["004","Damper","0008","02 30 00","2026-04-08"])
        self.assertEqual(r["summary"]["add"],1)

    def test_two_rows_cannot_target_same_or_merge_similar_names(self):
        self.project["items"] = [dict(id="stable",identifier="01",description="Pump")]
        csv = "Tracker ID,Item ID,Description\nstable,02,Pump\n,01,Pump\n,03,Pump\n"
        self.assertEqual(preview(self.project,csv_payload(csv))["summary"]["rejected"],2)
        result = preview(self.project,csv_payload("Item ID,Description\n03,Pump\n"))
        self.assertEqual(result["summary"]["add"],1)


if __name__ == "__main__":
    unittest.main()
