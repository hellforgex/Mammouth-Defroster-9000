"""Regression tests for Defrostr v0.9.7 OAuth, Streamable HTTP, Security UI, and Tunnel fixes."""

import base64
import copy
import hashlib
import json
import re
import sqlite3
import sys
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from starlette.testclient import TestClient

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import gui  # noqa: E402
import server  # noqa: E402


def _make_pkce_pair(verifier: str = "defrostr_v097_oauth_pkce_verifier_43_chars_min_0123") -> tuple[str, str]:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier, challenge


@pytest.fixture()
def isolated_oauth_env(tmp_path, monkeypatch):
    """Isolate config.json, oauth.db, and module caches per test."""
    orig_cfg_file = config.CONFIG_FILE
    temp_cfg_file = tmp_path / "config.json"
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["server"]["host"] = "127.0.0.1"
    cfg["server"]["port"] = 8742
    cfg["server"]["enforce_auth"] = True
    cfg["server"]["api_token"] = "mc_test_v097_owner_token_1234567890"
    cfg["server"]["auto_tunnel"] = False
    temp_cfg_file.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

    monkeypatch.setattr(config, "CONFIG_FILE", temp_cfg_file)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    config.save_config(cfg)

    temp_db = tmp_path / "oauth.db"
    monkeypatch.setattr(server, "OAUTH_DB_PATH", temp_db)
    server._init_oauth_db()
    with server._valid_token_cache_lock:
        server._valid_token_cache.clear()
    monkeypatch.setattr(server, "_oauth_register_attempts", {})

    yield SimpleNamespace(config_file=temp_cfg_file, oauth_db=temp_db, token=cfg["server"]["api_token"])

    monkeypatch.setattr(config, "CONFIG_FILE", orig_cfg_file)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None


def test_normalize_extra_oauth_redirect_hosts_fail_closed():
    raw = "chat.custom.ai, *.wildcard.com\nhttps://with-scheme.com; host:8443 bad/path 192.168.1.50 [::1] localhost CHAT.CUSTOM.AI valid-2.example.org."
    valid, invalid = config.normalize_extra_oauth_redirect_hosts(raw)
    assert valid == ["chat.custom.ai", "valid-2.example.org"]
    assert invalid == [
        "*.wildcard.com",
        "https://with-scheme.com",
        "host:8443",
        "bad/path",
        "192.168.1.50",
        "[::1]",
        "localhost",
    ]
    valid2, invalid2 = config.normalize_extra_oauth_redirect_hosts(["a.example.com", "not valid", 123])
    assert valid2 == ["a.example.com"]
    assert set(invalid2) == {"not valid", "123"}


def test_trusted_oauth_uris_builtin_chat_apps_and_dynamic_extra_hosts(isolated_oauth_env):
    for good in (
        "https://chat.qwen.ai/oauth/callback",
        "https://qwen.ai/callback",
        "https://chat.mistral.ai/callback",
        "https://grok.com/oauth/callback",
        "https://huggingface.co/oauth/callback",
        "http://127.0.0.1:7777/oauth/callback",
    ):
        assert server._is_trusted_oauth_redirect_uri(good), good

    for bad in (
        "http://chat.qwen.ai/oauth/callback",
        "https://evil.googleusercontent.com/cb",
        "https://custom-ai.example.org/cb",
        "http://custom-ai.example.org/cb",
    ):
        assert not server._is_trusted_oauth_redirect_uri(bad), bad

    assert server._detect_oauth_client_name(["https://chat.qwen.ai/cb"]) == "Qwen"
    assert server._detect_oauth_client_name(["https://chat.mistral.ai/cb"]) == "Mistral"
    assert server._detect_oauth_client_name(["https://grok.com/cb"]) == "Grok"
    assert server._detect_oauth_client_name(["https://huggingface.co/cb"]) == "HuggingChat"

    cfg = config.load_config()
    cfg["server"]["extra_oauth_redirect_hosts"] = ["custom-ai.example.org", "*.wildcard.invalid"]
    assert config.save_config(cfg)

    assert server._is_trusted_oauth_redirect_uri("https://custom-ai.example.org/oauth/callback")
    # Extra hosts are exact HTTPS only (no wildcard subdomain expansion or plain HTTP)
    assert not server._is_trusted_oauth_redirect_uri("https://sub.custom-ai.example.org/oauth/callback")
    assert not server._is_trusted_oauth_redirect_uri("http://custom-ai.example.org/oauth/callback")
    assert not server._is_trusted_oauth_redirect_uri("https://sub.wildcard.invalid/cb")
    assert server.is_allowed_origin("https://custom-ai.example.org")
    assert not server.is_allowed_origin("https://sub.custom-ai.example.org")


def test_rfc8252_loopback_port_rotation_and_scope_roundtrip(isolated_oauth_env):
    app = server.build_app(token=isolated_oauth_env.token)
    verifier, challenge = _make_pkce_pair()

    with TestClient(app) as client:
        reg = client.post(
            "/oauth/register",
            json={
                "client_name": "Qwen Code CLI",
                "redirect_uris": ["http://127.0.0.1:7777/oauth/callback"],
                "token_endpoint_auth_method": "none",
            },
        )
        assert reg.status_code == 201
        cid = reg.json()["client_id"]

        # Same loopback host & path, new ephemeral callback port -> RFC 8252 match
        rotated_uri = "http://127.0.0.1:54321/oauth/callback"
        get_auth = client.get(
            "/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": cid,
                "redirect_uri": rotated_uri,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "scope": "mcp offline_access",
                "state": "st_qwen_1",
            },
        )
        assert get_auth.status_code == 200
        csrf_match = re.search(r'name="csrf_token"\s+value="([^"]+)"', get_auth.text)
        assert csrf_match

        post_auth = client.post(
            "/oauth/authorize",
            data={
                "csrf_token": csrf_match.group(1),
                "action": "allow",
                "owner_token": isolated_oauth_env.token,
            },
            follow_redirects=False,
        )
        assert post_auth.status_code == 302
        location = urllib.parse.urlparse(post_auth.headers["location"])
        qs = urllib.parse.parse_qs(location.query)
        assert qs["state"] == ["st_qwen_1"]
        code = qs["code"][0]

        tok_resp = client.post(
            "/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "client_id": cid,
                "redirect_uri": rotated_uri,
                "code_verifier": verifier,
            },
        )
        assert tok_resp.status_code == 200
        tok_json = tok_resp.json()
        assert tok_json["access_token"].startswith("mcp_at_")
        assert tok_json["scope"] == "mcp offline_access"

        # Different path on loopback for confidential client or different path check
        mismatch = client.get(
            "/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": cid,
                "redirect_uri": "https://evil.example/steal",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        assert mismatch.status_code == 400


def test_gemini_public_client_rotation_and_confidential_strict_rejection(isolated_oauth_env):
    app = server.build_app(token=isolated_oauth_env.token)
    _, challenge = _make_pkce_pair()

    with TestClient(app) as client:
        # Auto-registered public Gemini client on sandbox URI
        sandbox_uri = "https://oauth-redirect-sandbox.googleusercontent.com/r/testproj"
        prod_uri = "https://oauth-redirect.googleusercontent.com/r/testproj"
        first = client.get(
            "/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": "gemini_public_client_1",
                "redirect_uri": sandbox_uri,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        assert first.status_code == 200

        # Same public client_id switches to prod Gemini redirect URI -> allowed & persisted
        second = client.get(
            "/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": "gemini_public_client_1",
                "redirect_uri": prod_uri,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        assert second.status_code == 200
        assert prod_uri in server._get_oauth_client("gemini_public_client_1")["redirect_uris"]

        # Confidential client MUST NOT silently expand redirect_uris on GET
        reg_conf = client.post(
            "/oauth/register",
            json={
                "client_name": "Confidential Custom",
                "redirect_uris": ["https://chat.qwen.ai/cb1"],
                "token_endpoint_auth_method": "client_secret_post",
            },
        )
        assert reg_conf.status_code == 201
        conf_cid = reg_conf.json()["client_id"]
        bad_rot = client.get(
            "/oauth/authorize",
            params={
                "response_type": "code",
                "client_id": conf_cid,
                "redirect_uri": "https://chat.qwen.ai/cb2",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        assert bad_rot.status_code == 400


def test_trailing_slash_metadata_csp_and_streamable_http_get_mcp(isolated_oauth_env):
    cfg = config.load_config()
    cfg["server"]["extra_oauth_redirect_hosts"] = ["my-custom-ui.example.com"]
    config.save_config(cfg)

    app = server.build_app(token=isolated_oauth_env.token)
    with TestClient(app) as client:
        unauth_mcp = client.post("/mcp/")
        assert unauth_mcp.status_code == 401
        assert "/.well-known/oauth-protected-resource/mcp" in unauth_mcp.headers["www-authenticate"]
        assert unauth_mcp.headers.get("x-frame-options") == "DENY"

        unauth_sse = client.get("/sse/")
        assert unauth_sse.status_code == 401
        assert "/.well-known/oauth-protected-resource/sse" in unauth_sse.headers["www-authenticate"]

        _, challenge = _make_pkce_pair()
        auth_page = client.get(
            "/oauth/authorize",
            params={
                "response_type": "code",
                "redirect_uri": "https://my-custom-ui.example.com/callback",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            },
        )
        assert auth_page.status_code == 200
        csp = auth_page.headers.get("content-security-policy", "")
        assert "https://my-custom-ui.example.com" in csp
        assert "https://*.qwen.ai" in csp
        assert "https://*.mistral.ai" in csp

        # Streamable HTTP GET /mcp must route to streamable_http_app instead of legacy SSE
        probe_get = client.get(
            "/mcp",
            headers={
                "Authorization": f"Bearer {isolated_oauth_env.token}",
                "Accept": "application/json",
                "MCP-Protocol-Version": "2025-03-26",
            },
        )
        assert probe_get.status_code == 406

        with client.stream(
            "GET",
            "/mcp",
            headers={
                "Authorization": f"Bearer {isolated_oauth_env.token}",
                "Accept": "text/event-stream",
                "MCP-Protocol-Version": "2025-03-26",
            },
        ) as stream_get:
            assert stream_get.status_code == 200
            assert "text/event-stream" in stream_get.headers.get("content-type", "")

        # Streamable HTTP POST /mcp initialize & tools/call -> default structuredContent is off
        init_resp = client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {isolated_oauth_env.token}",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "v097-test", "version": "1.0"},
                },
            },
        )
        assert init_resp.status_code == 200

        cat_resp = client.post(
            "/mcp",
            headers={
                "Authorization": f"Bearer {isolated_oauth_env.token}",
                "Accept": "application/json, text/event-stream",
            },
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "defroster_catalog", "arguments": {"category": "memory"}},
            },
        )
        assert cat_resp.status_code == 200
        assert "structuredContent" not in cat_resp.json()["result"]


def test_legacy_sqlite_migration_adds_scope_column(tmp_path, monkeypatch):
    legacy_db = tmp_path / "legacy_oauth.db"
    with sqlite3.connect(legacy_db) as conn:
        conn.execute(
            """
            CREATE TABLE oauth_codes (
                code TEXT PRIMARY KEY,
                client_id TEXT,
                redirect_uri TEXT,
                code_challenge TEXT,
                code_challenge_method TEXT,
                expires_at REAL,
                used INTEGER DEFAULT 0
            )
            """
        )
        conn.commit()
    monkeypatch.setattr(server, "OAUTH_DB_PATH", legacy_db)
    server._init_oauth_db()
    with sqlite3.connect(legacy_db) as conn:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(oauth_codes)")}
    assert "scope" in cols


def test_gui_security_tab_extra_oauth_hosts_and_tunnel_guard(isolated_oauth_env):
    from modules.embedded_browser import MammouthBrowserFrame

    with patch.object(gui.MammouthControlCenter, "_start_server", lambda self: None), patch.object(
        MammouthBrowserFrame, "ensure_initialized", lambda self: None
    ):
        app = gui.MammouthControlCenter()
        try:
            assert hasattr(app, "entry_extra_oauth_hosts")
            app.entry_extra_oauth_hosts.delete(0, "end")
            app.entry_extra_oauth_hosts.insert(
                0, "custom-a.example.com, *.bad.com, http://insecure.example, custom-b.example.net"
            )
            with patch("tkinter.messagebox.showwarning") as mock_warn, patch("tkinter.messagebox.showinfo") as mock_info:
                app._save_security()

            mock_warn.assert_called_once()
            mock_info.assert_not_called()
            saved = config.load_config()["server"]["extra_oauth_redirect_hosts"]
            assert saved == ["custom-a.example.com", "custom-b.example.net"]
            assert app.entry_extra_oauth_hosts.get() == "custom-a.example.com, custom-b.example.net"

            app.entry_extra_oauth_hosts.delete(0, "end")
            app.entry_extra_oauth_hosts.insert(0, "clean-only.example.org")
            with patch("tkinter.messagebox.showwarning") as mock_warn2, patch("tkinter.messagebox.showinfo") as mock_info2:
                app._save_security()
            mock_warn2.assert_not_called()
            mock_info2.assert_called_once()
            assert config.load_config()["server"]["extra_oauth_redirect_hosts"] == ["clean-only.example.org"]

            # Funnel guard: NEVER disable external Funnel when auto_tunnel=False and _funnel_active=False
            app.config_data["server"]["tunnel_mode"] = "Tailscale Funnel"
            app.config_data["server"]["auto_tunnel"] = False
            app._funnel_active = False
            with patch.object(app, "_enqueue_funnel_op") as mock_enqueue:
                app._stop_all_tunnels()
            mock_enqueue.assert_not_called()

            # Funnel IS disabled when auto_tunnel=True or _funnel_active=True
            app.config_data["server"]["auto_tunnel"] = True
            with patch.object(app, "_enqueue_funnel_op") as mock_enqueue:
                app._stop_all_tunnels()
            mock_enqueue.assert_called_once_with(app._disable_tailscale_funnel)

            app.config_data["server"]["auto_tunnel"] = False
            app._funnel_active = True
            with patch.object(app, "_enqueue_funnel_op") as mock_enqueue:
                app._stop_all_tunnels()
            mock_enqueue.assert_called_once_with(app._disable_tailscale_funnel)
        finally:
            app.destroy()
