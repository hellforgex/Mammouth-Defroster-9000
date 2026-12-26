"""Regression tests for v0.9.9-beta security audit fixes and version alignment."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.testclient import TestClient

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import gui  # noqa: E402
import server  # noqa: E402
from modules import file_ops, shell_processes, web_tools  # noqa: E402


class TestV099SecurityFixes(unittest.TestCase):
    def test_m1_spoofed_loopback_forwarding_headers_never_get_exemption(self):
        # Direct loopback peer without forwarding headers keeps loopback identity
        self.assertEqual(server._resolve_client_ip("127.0.0.1", {}), "127.0.0.1")
        # Spoofed CF-Connecting-IP claiming loopback is downgraded to tunnel-unknown
        self.assertEqual(
            server._resolve_client_ip("127.0.0.1", {"cf-connecting-ip": "127.0.0.1"}),
            "tunnel-unknown",
        )
        self.assertEqual(
            server._resolve_client_ip("::1", {"cf-connecting-ip": "::1"}),
            "tunnel-unknown",
        )
        self.assertEqual(
            server._resolve_client_ip("127.0.0.1", {"x-forwarded-for": "203.0.113.5, 127.0.0.1"}),
            "tunnel-unknown",
        )
        # Legitimate external forwarded IP is preserved
        self.assertEqual(
            server._resolve_client_ip("127.0.0.1", {"cf-connecting-ip": "203.0.113.9"}),
            "203.0.113.9",
        )

    def test_m2_oauth_register_ignores_caller_client_id(self):
        saved = {}

        def fake_save(cid, secret, name, uris):
            saved[cid] = {"secret": secret, "name": name, "uris": uris}

        client = TestClient(server.build_app(token="expected-secret-token"))
        with (
            patch.object(server, "_save_oauth_client", side_effect=fake_save),
            patch.object(server, "_check_oauth_register_rate_limit", return_value=True),
        ):
            r = client.post(
                "/oauth/register",
                json={
                    "client_id": "victim_existing_client",
                    "client_name": "Attacker",
                    "redirect_uris": ["http://127.0.0.1:9999/cb"],
                },
            )
        self.assertEqual(r.status_code, 201)
        assigned = r.json()["client_id"]
        self.assertNotEqual(assigned, "victim_existing_client")
        self.assertTrue(assigned.startswith("mcp_"))
        self.assertNotIn("victim_existing_client", saved)
        self.assertIn(assigned, saved)

    def test_m4_ssrf_blocks_cgnat_and_tailscale(self):
        for blocked_ip in ("100.64.0.1", "100.100.100.200", "0.0.0.0", "169.254.169.254"):
            with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", (blocked_ip, 0))]):
                with self.assertRaises(PermissionError, msg=f"expected {blocked_ip} blocked"):
                    web_tools._resolve_and_validate_ip("internal.example")

    def test_l2_non_ascii_bearer_returns_401_and_counts_failure(self):
        import asyncio

        self.assertFalse(server._const_time_eq("töst", "secret"))
        self.assertFalse(server._verify_pkce("töst", "abc", "S256"))

        server._failed_ip_attempts.clear()
        sent = []

        async def dummy_app(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(msg):
            sent.append(msg)

        mw = server.SecurityAndAuthMiddleware(dummy_app, token="expected-secret-token", enforce_auth=True)
        scope = {
            "type": "http",
            "method": "GET",
            "path": "/mcp",
            "query_string": b"",
            "client": ("127.0.0.1", 50000),
            "headers": [
                (b"authorization", b"Bearer t\xf6st"),
                (b"cf-connecting-ip", b"198.51.100.77"),
            ],
        }
        asyncio.run(mw(scope, receive, send))
        self.assertEqual(sent[0]["status"], 401)
        self.assertIn("198.51.100.77", server._failed_ip_attempts)

    def test_l5_generate_secure_token_is_256_bit(self):
        tok = config.generate_secure_token()
        self.assertTrue(tok.startswith("mc_"))
        self.assertEqual(len(tok), 3 + 64)

    def test_s2_desktop_open_blocks_trailing_dot_and_file_uri_exec(self):
        with patch.object(shell_processes, "_is_admin_shell_allowed", return_value=False):
            for bad in (
                "evil.exe.",
                "evil.exe ",
                "evil.bat::$DATA",
                "file:///C:/Windows/System32/cmd.exe",
                "file:///C:/Windows/System32/calc.exe.",
            ):
                with self.assertRaises(PermissionError, msg=f"expected {bad} blocked"):
                    shell_processes.desktop_open(bad)

    def test_s3_is_secret_file_handles_ads_and_trailing_dots_spaces(self):
        for p in (
            SRC_DIR / "config.json.",
            SRC_DIR / "config.json ",
            SRC_DIR / "config.json::$DATA",
            SRC_DIR / "config.json.:$DATA",
            SRC_DIR / "oauth.db::$DATA",
            SRC_DIR / "id_rsa::$DATA",
            SRC_DIR / ".env.",
        ):
            self.assertTrue(file_ops.is_secret_file(p), f"expected secret: {p}")
        self.assertFalse(file_ops.is_secret_file(SRC_DIR / "config.json.example"))

    def test_version_alignment_v099_beta_ui_files(self):
        self.assertEqual(gui.APP_VERSION, "v0.9.9-beta")
        self.assertIn("v0.9.9-beta", (SRC_DIR / "assets" / "cockpit_ui" / "index.html").read_text(encoding="utf-8"))
        self.assertIn('|| "v0.9.9-beta"', (SRC_DIR / "assets" / "cockpit_ui" / "app.js").read_text(encoding="utf-8"))
        self.assertIn('"v0.9.9-beta"', (SRC_DIR / "modules" / "cockpit_bridge.py").read_text(encoding="utf-8"))
        self.assertIn("Defrostr/0.9.9-beta", (SRC_DIR / "modules" / "google_drive.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
