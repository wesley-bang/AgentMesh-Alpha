import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tools.viewer import server


class ViewerServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.http.server_port
        cls.origin = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join()
        cls.http.server_close()

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            result = connection.getresponse()
            return result.status, result.headers, result.read()
        finally:
            connection.close()

    def post(self, body, *, headers=None):
        return self.request("POST", "/api/build", body, {
            "Origin": self.origin, "Content-Type": "application/json", **(headers or {}),
        })

    def test_current_contract_and_security_headers(self):
        status, headers, body = self.request("GET", "/api/contract")
        self.assertEqual(status, 200)
        contract = json.loads(body)
        self.assertEqual(contract["schema"], server.SCHEMA)
        self.assertEqual(contract["catalog"], server.CATALOG)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cross-Origin-Resource-Policy"], "same-origin")

    def test_requests_are_local_and_bounded(self):
        with mock.patch.object(server, "build") as build:
            self.assertEqual(self.post("{}", headers={"Origin": "https://example.invalid"})[0], 403)
            self.assertEqual(self.post("{}", headers={"Host": "example.invalid"})[0], 403)
            self.assertEqual(self.post("{}", headers={"Content-Type": "text/plain"})[0], 415)
            self.assertEqual(self.post(" " * (server.MAX_CONFIG + 1))[0], 413)
            for config in [
                {"model": "invalid"}, {"model": "anime_female_01", "out": "explicit-path"},
                {"model": "anime_female_01", "parameters": {"unknown": 1}},
                {"model": "anime_female_01", "parameters": {"height": 2.001}},
                {"model": "anime_female_01", "parameters": {"height": True}},
            ]:
                self.assertEqual(self.post(json.dumps(config))[0], 400)
            build.assert_not_called()

    def test_fixed_and_missing_sources(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(server, "WORKSPACE", Path(tmp)),
            mock.patch.object(server.subprocess, "run") as run,
        ):
            for model, spec in server.CATALOG.items():
                status, _, body = self.post(json.dumps({"model": model}))
                self.assertEqual(status, 422)
                self.assertIn(
                    "python -m agentmesh fetch " + model, json.loads(body)["error"]
                )
                if not spec["capabilities"]["morph"]:
                    self.assertEqual(
                        self.post(
                            json.dumps({"model": model, "parameters": {"height": 1.65}})
                        )[0],
                        400,
                    )
            run.assert_not_called()

    def test_response_after_build_lock_release(self):
        send = server.Handler.json
        states = []

        def observe(handler, status, payload):
            states.append((status, server.BUILD_LOCK.locked()))
            send(handler, status, payload)

        config = json.dumps({"model": "anime_female_01"})
        with (
            mock.patch.object(server.Handler, "json", observe),
            mock.patch.object(server, "build", side_effect=[{}, ValueError("missing")]),
        ):
            self.assertEqual(self.post(config)[0], 201)
            self.assertEqual(self.post(config)[0], 422)
        self.assertEqual(states, [(201, False), (422, False)])

    def test_only_one_build_at_a_time(self):
        config = {"model": "anime_female_01", "parameters": {"height": 1.71}}
        with mock.patch.object(server, "build", return_value={"id": "sample"}) as build:
            self.assertEqual(self.post(json.dumps(config))[0], 201)
            build.assert_called_once_with(config, "重建候選")
            with server.BUILD_LOCK:
                self.assertEqual(self.post(json.dumps(config))[0], 409)

    def test_artifact_allowlist_and_publication_marker(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(server, "OUTPUT", Path(tmp).resolve()):
            identifier = "a" * 32
            root = server.OUTPUT / "runs" / identifier
            root.mkdir(parents=True)
            (root / "character.glb").write_bytes(b"glb")
            prefix = f"/models/{identifier}"
            self.assertEqual(self.request("GET", f"{prefix}/character.glb")[0], 404)
            (root / "record.json").write_text("{}")
            self.assertEqual(self.request("GET", f"{prefix}/character.glb")[2], b"glb")
            for path in ("/catalog.json", f"{prefix}/character.blend", f"{prefix}/../presets.json", f"{prefix}/%2e%2e/record.json"):
                self.assertEqual(self.request("GET", path)[0], 404)
