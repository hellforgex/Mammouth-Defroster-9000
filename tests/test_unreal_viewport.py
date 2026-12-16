"""unreal_viewport tool against a fake ViewportContext plugin on 127.0.0.1."""
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from modules import unreal_viewport as uv  # noqa: E402

FAKE_JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64 + b"\xff\xd9"


class _FakePlugin(BaseHTTPRequestHandler):
    last_query: dict = {}

    def log_message(self, *args):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        _FakePlugin.last_query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/viewport/health":
            self._json({"ok": True, "plugin": "ViewportContext", "version": "0.1.0"})
        elif url.path == "/viewport/context":
            self._json({"ok": True, "mode": "editor", "look_at": {"hit": True, "actor": {"label": "Crate_01"}}})
        elif url.path == "/viewport/screenshot":
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(FAKE_JPEG)))
            self.end_headers()
            self.wfile.write(FAKE_JPEG)
        elif url.path == "/viewport/log":
            self._json({"ok": True, "lines": ["[Warning] LogTemp: test"]})
        else:
            self._json({"error": "not found"}, 404)


class TestUnrealViewport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _FakePlugin)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _cfg(self, port=None):
        return {"unreal_viewport": {"port": port or self.port, "timeout_seconds": 3}}

    def test_status(self):
        with patch("modules.unreal_viewport.load_config", return_value=self._cfg()):
            res = uv.unreal_viewport("status")
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["plugin"], "ViewportContext")

    def test_context_passes_limits(self):
        with patch("modules.unreal_viewport.load_config", return_value=self._cfg()):
            res = uv.unreal_viewport("context", max_actors=999, max_distance_m=50)
        self.assertEqual(res["look_at"]["actor"]["label"], "Crate_01")
        self.assertEqual(_FakePlugin.last_query["actors"], "200")  # clamped
        self.assertEqual(_FakePlugin.last_query["maxdist_m"], "50")

    def test_look_returns_text_and_image(self):
        if uv.FastMCPImage is None:
            self.skipTest("fastmcp not installed")
        with patch("modules.unreal_viewport.load_config", return_value=self._cfg()):
            res = uv.unreal_viewport("look", max_width=640)
        self.assertIsInstance(res, list)
        self.assertIn("Crate_01", res[0])
        self.assertIsInstance(res[1], uv.FastMCPImage)
        self.assertEqual(_FakePlugin.last_query["width"], "640")

    def test_log(self):
        with patch("modules.unreal_viewport.load_config", return_value=self._cfg()):
            res = uv.unreal_viewport("log", level="warning")
        self.assertEqual(res["lines"], ["[Warning] LogTemp: test"])

    def test_editor_not_running(self):
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        free_port = s.getsockname()[1]
        s.close()
        with patch("modules.unreal_viewport.load_config", return_value=self._cfg(free_port)):
            res = uv.unreal_viewport("context")
        self.assertEqual(res["status"], "error")
        self.assertIn("not reachable", res["error"])

    def test_host_is_always_loopback(self):
        # a configured host is ignored; only the port is read
        with patch("modules.unreal_viewport.load_config",
                   return_value={"unreal_viewport": {"host": "example.com", "port": 80}}):
            port, _ = uv._settings()
        self.assertEqual(port, uv.DEFAULT_PORT)  # <1024 rejected
        self.assertEqual(uv._HOST, "127.0.0.1")


if __name__ == "__main__":
    unittest.main()
