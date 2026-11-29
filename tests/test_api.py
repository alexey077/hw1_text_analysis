"""HTTP contract checks against a real subprocess, without extra test packages."""

import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

from tests.cases import link


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            cls.port = sock.getsockname()[1]
        cls.log = tempfile.TemporaryFile(mode="w+")
        cls.process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1",
             "--port", str(cls.port), "--log-level", "warning"],
            cwd=Path(__file__).resolve().parents[1], stdout=cls.log, stderr=cls.log,
        )
        cls.addClassCleanup(cls.stop_server)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            try:
                status, _ = cls.request("GET", "/health")
                if status == 200:
                    return
            except OSError:
                pass
            if cls.process.poll() is not None:
                break
            time.sleep(0.05)
        cls.log.seek(0)
        raise RuntimeError("Server startup failed: " + cls.log.read())

    @classmethod
    def stop_server(cls):
        cls.process.terminate()
        try:
            cls.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.process.kill()
            cls.process.wait(timeout=5)
        cls.log.close()

    @classmethod
    def request_raw(cls, method, path, payload=None, raw=None):
        connection = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=5)
        try:
            body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else raw
            connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    @classmethod
    def request(cls, method, path, payload=None, raw=None):
        status, _, body = cls.request_raw(method, path, payload, raw)
        return status, json.loads(body)

    def test_health(self):
        self.assertEqual(self.request("GET", "/health"), (200, {"status": "healthy"}))

    def test_detect(self):
        self.assertEqual(self.request("POST", "/detect", {"text": "пп. 1 п. 2 ст. 3 НК РФ"}),
                         (200, {"links": [link(15, "3", "2", "1")]}))

    def test_empty(self):
        self.assertEqual(self.request("POST", "/detect", {"text": ""}), (200, {"links": []}))

    def test_missing_text(self):
        self.assertEqual(self.request("POST", "/detect", {})[0], 422)

    def test_null_text(self):
        self.assertEqual(self.request("POST", "/detect", {"text": None})[0], 422)

    def test_bad_json(self):
        self.assertEqual(self.request("POST", "/detect", raw=b'{"text":')[0], 422)

    def test_post_required(self):
        self.assertEqual(self.request("GET", "/detect")[0], 405)

    def test_order_and_duplicates(self):
        text = "ст. 1 НК РФ. ст. 2 АПК РФ. ст. 1 НК РФ."
        self.assertEqual(self.request("POST", "/detect", {"text": text}),
                         (200, {"links": [link(15, "1"), link(0, "2"), link(15, "1")]}))

    def test_web_interface_is_served(self):
        status, headers, body = self.request_raw("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["content-type"])
        self.assertIn(b'/ui/app.js', body)
        self.assertIn(b'/ui/styles.css', body)

    def test_interface_assets_are_available(self):
        for path, content_type in [("/ui/app.js", "javascript"), ("/ui/styles.css", "text/css"),
                                   ("/ui/icons.svg", "image/svg+xml")]:
            with self.subTest(path=path):
                status, headers, body = self.request_raw("GET", path)
                self.assertEqual(status, 200)
                self.assertIn(content_type, headers["content-type"])
                self.assertGreater(len(body), 100)

    def test_dictionary_metadata_preserves_zero_id(self):
        status, data = self.request("GET", "/api/ui/meta")
        self.assertEqual(status, 200)
        self.assertEqual(data["law_count"], 1055)
        self.assertIn("Арбитражный", data["laws"]["0"]["name"])
        self.assertEqual(data["laws"]["249"]["display_name"], "О полиции")
        self.assertEqual({x["id"]: x["count"] for x in data["suites"]},
                         {"courts": 200, "hard": 64, "adversarial": 76, "synthetic": 2000, "grammar": 2000})

    def test_real_court_suite_reports_sources_and_known_difference(self):
        status, data = self.request("POST", "/api/ui/evaluate", {"suite": "courts"})
        self.assertEqual(status, 200)
        self.assertEqual((data["total"], data["passed"], data["failed"]), (200, 199, 1))
        self.assertEqual(len(data["cases"]), 200)
        self.assertTrue(all(case["source_url"].startswith("https://sudact.ru/") for case in data["cases"]))
        self.assertEqual([case["id"] for case in data["cases"] if not case["passed"]], ["SK-03"])

    def test_hard_suite_is_available_in_ui(self):
        status, data = self.request("POST", "/api/ui/evaluate", {"suite": "hard"})
        self.assertEqual(status, 200)
        self.assertEqual((data["total"], data["passed"], data["failed"]), (64, 64, 0))
        self.assertEqual(len(data["groups"]), 6)

    def test_ui_evaluation_compares_actual_and_expected(self):
        status, data = self.request("POST", "/api/ui/evaluate", {"suite": "adversarial"})
        self.assertEqual(status, 200)
        self.assertEqual((data["total"], data["passed"], data["failed"]), (76, 76, 0))
        self.assertEqual(data["f1"], 1)
        self.assertEqual(len(data["cases"]), 76)
        for case in data["cases"]:
            self.assertEqual(case["passed"], case["actual"] == case["expected"])

    def test_unknown_ui_suite_is_rejected(self):
        self.assertEqual(self.request("POST", "/api/ui/evaluate", {"suite": "unknown"})[0], 422)
