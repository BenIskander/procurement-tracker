"""Keep source navigation and job polling responsive during private image inference."""

import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

import app


class PlanJobTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(
            os.environ,
            {"PROCUREMENT_ANALYSIS_CACHE": str(Path(self.temp.name) / "model")},
        )
        self.env.start()
        self.addCleanup(self.env.stop)
        self.application = app.Application(Path(self.temp.name) / "projects")
        self.addCleanup(self.application.store.lease.close)
        self.addCleanup(self.application.model.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        self.server.app = self.application
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.project = self.application.store.read("alder-creek")
        self.document = self.project["documents"][0]

    def request(self, path, body=None):
        conn = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=3
        )
        try:
            conn.request(
                "POST" if body else "GET",
                path,
                json.dumps(body) if body else None,
                {"Content-Type": "application/json"} if body else {},
            )
            response = conn.getresponse()
            data = response.read()
            self.assertEqual(response.status, 200, data)
            return (
                json.loads(data)
                if response.getheader("Content-Type").startswith("application/json")
                else data
            )
        finally:
            conn.close()

    def test_source_preview_works_while_model_waits(self):
        entered, release = threading.Event(), threading.Event()

        def inference(image, context):
            entered.set()
            if not release.wait(5):
                raise RuntimeError("Test inference was not released.")
            return []

        def analyze(document, all_documents, **kwargs):
            kwargs["progress"]("Model region 1 of 1.")
            kwargs["model"](b"fixture", {})
            return {"version": "1.0.0", "pages": [], "proposals": []}

        with patch.object(self.application.model, "start"), patch.object(
            self.application.model, "propose", side_effect=inference
        ), patch("app.planreading.analyze", side_effect=analyze), patch(
            "app.review.render_page", return_value=b"fixture-png"
        ):
            try:
                job = self.request(
                    "/api/plan-analyze",
                    {
                        "projectId": self.project["id"],
                        "revision": self.project["revision"],
                        "documentId": self.document["id"],
                        "useModel": True,
                    },
                )
                self.assertTrue(entered.wait(3))
                image = self.request(
                    "/api/page?"
                    + urlencode(
                        {
                            "project": self.project["id"],
                            "id": self.document["id"],
                            "page": 1,
                        }
                    )
                )
                self.assertEqual(image, b"fixture-png")
                self.assertEqual(
                    self.request("/api/job?id=" + job["id"])["status"], "running"
                )
            finally:
                release.set()
                deadline = time.monotonic() + 5
                while (
                    self.application.jobs[job["id"]]["status"] == "running"
                    and time.monotonic() < deadline
                ):
                    time.sleep(0.01)
                self.assertEqual(self.application.jobs[job["id"]]["status"], "complete")

    def test_stop_does_not_restart_inference_for_the_next_region(self):
        def inference(image, context):
            self.request(
                "/api/model-stop",
                {"projectId": self.project["id"], "revision": self.project["revision"]},
            )
            return []

        def analyze(document, all_documents, **kwargs):
            kwargs["model"](b"first", {})
            kwargs["model"](b"second", {})
            return {"version": "1.0.0", "pages": [], "proposals": []}

        with patch.object(self.application.model, "start"), patch.object(
            self.application.model, "propose", side_effect=inference
        ) as proposed, patch("app.planreading.analyze", side_effect=analyze):
            job = self.request(
                "/api/plan-analyze",
                {
                    "projectId": self.project["id"],
                    "revision": self.project["revision"],
                    "documentId": self.document["id"],
                    "useModel": True,
                },
            )
            deadline = time.monotonic() + 5
            while (
                self.application.jobs[job["id"]]["status"] in ("queued", "running")
                and time.monotonic() < deadline
            ):
                time.sleep(0.01)
            state = self.request("/api/job?id=" + job["id"])
            self.assertEqual(state["status"], "failed")
            self.assertIn("stopped", state["message"])
            self.assertEqual(proposed.call_count, 1)

    def test_waiting_pdf_request_does_not_block_job_poll(self):
        snapshot = threading.Event()
        original_read = self.application.store.read

        def read(key):
            result = original_read(key)
            if threading.current_thread().name.startswith("Thread-"):
                snapshot.set()
            return result

        self.application.jobs["pending"] = {"id": "pending", "status": "running"}
        result = []
        with patch.object(self.application.store, "read", side_effect=read), patch(
            "app.review.render_page", return_value=b"fixture-png"
        ):
            self.application.pdf_lock.acquire()
            image = threading.Thread(
                target=lambda: result.append(
                    self.request(
                        "/api/page?"
                        + urlencode(
                            {
                                "project": self.project["id"],
                                "id": self.document["id"],
                                "page": 1,
                            }
                        )
                    )
                ),
                daemon=True,
            )
            try:
                image.start()
                self.assertTrue(snapshot.wait(3))
                self.assertEqual(
                    self.request("/api/job?id=pending")["status"], "running"
                )
            finally:
                self.application.pdf_lock.release()
                image.join(5)
        self.assertEqual(result, [b"fixture-png"])
