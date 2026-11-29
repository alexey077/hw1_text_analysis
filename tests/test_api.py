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
    def request(cls, method, path, payload=None, raw=None):
        connection = http.client.HTTPConnection("127.0.0.1", cls.port, timeout=5)
        try:
            body = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else raw
            connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            return response.status, json.loads(response.read())
        finally:
            connection.close()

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
