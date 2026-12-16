"""Tests for Defrostr v0.9.7 Modern WebView2 Cockpit, CockpitBridge, and Qwen Desktop/CLI integration."""

import copy
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import gui  # noqa: E402
from modules import cockpit_bridge, modern_cockpit, qwen_integration  # noqa: E402


@pytest.fixture()
def isolated_modern_cfg(tmp_path, monkeypatch):
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["server"]["port"] = 8742
    cfg["server"]["api_token"] = "mc_modern_test_token_1234567890abcd"
    cfg["server"]["modern_ui"] = True
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_path)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    config.save_config(cfg)
    return cfg, cfg_path


def test_modern_cockpit_assets_and_origin_guard():
    ui_dir = modern_cockpit.resolve_cockpit_ui_dir()
    assert ui_dir is not None
    assert (ui_dir / "index.html").is_file()
    assert (ui_dir / "styles.css").is_file()
    assert (ui_dir / "app.js").is_file()

    assert modern_cockpit.is_trusted_cockpit_source("https://cockpit.defrostr.local/index.html")
    assert not modern_cockpit.is_trusted_cockpit_source("http://cockpit.defrostr.local/index.html")
    assert not modern_cockpit.is_trusted_cockpit_source("https://evil.example/index.html")
    assert not modern_cockpit.is_trusted_cockpit_source("https://cockpit.defrostr.local:8443/index.html")
    assert not modern_cockpit.is_trusted_cockpit_source("")

    srv, port, nonce, entry_url = modern_cockpit._start_cockpit_asset_server(ui_dir)
    try:
        assert entry_url == f"http://127.0.0.1:{port}/{nonce}/index.html"
        assert modern_cockpit.is_trusted_cockpit_source(entry_url, loopback_port=port, nonce=nonce)
        assert not modern_cockpit.is_trusted_cockpit_source(f"http://127.0.0.1:{port}/wrong/index.html", loopback_port=port, nonce=nonce)
        assert not modern_cockpit.is_trusted_cockpit_source(f"http://localhost:{port}/{nonce}/index.html", loopback_port=port, nonce=nonce)
        assert not modern_cockpit.is_trusted_cockpit_source(f"http://127.0.0.1:{port + 1}/{nonce}/index.html", loopback_port=port, nonce=nonce)

        import urllib.error
        import urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(entry_url, timeout=3) as resp:
            assert resp.status == 200
            assert b"Defrostr" in resp.read()
        with opener.open(f"http://127.0.0.1:{port}/{nonce}/brand-icon.png", timeout=3) as resp_icon:
            assert resp_icon.status == 200
            assert resp_icon.read(4) == b"\x89PNG"
        with pytest.raises(urllib.error.HTTPError) as err_trav:
            opener.open(f"http://127.0.0.1:{port}/{nonce}/../config.json", timeout=3)
        assert err_trav.value.code == 404
        with pytest.raises(urllib.error.HTTPError) as err_info:
            opener.open(f"http://127.0.0.1:{port}/index.html", timeout=3)
        assert err_info.value.code == 403
    finally:
        srv.shutdown()
        srv.server_close()


def test_qwen_desktop_and_cli_oauth_sync(tmp_path, isolated_modern_cfg, monkeypatch):
    desk_cfg = tmp_path / "QwenDesktop" / "settings.json"
    desk_cfg.parent.mkdir(parents=True)
    desk_cfg.write_text(json.dumps({"app_language": "de-DE"}), encoding="utf-8")

    cli_cfg = tmp_path / ".qwen" / "settings.json"

    res_desk = qwen_integration.sync_qwen_desktop_mcp(
        server_url="https://demo.ts.net/sse",
        api_token="mc_secret_qwen_123",
        desktop_config_path=desk_cfg,
    )
    assert res_desk["url"] == "https://demo.ts.net/mcp"
    saved_desk = json.loads(desk_cfg.read_text(encoding="utf-8"))
    assert saved_desk["app_language"] == "de-DE"
    entry_desk = saved_desk["mcp_config"][qwen_integration.SERVER_NAME]
    assert entry_desk["transportType"] == "httpStream"
    assert entry_desk["url"] == "https://demo.ts.net/mcp"
    assert entry_desk["headers"]["Authorization"] == "Bearer mc_secret_qwen_123"

    res_cli = qwen_integration.sync_qwen_cli_mcp(
        server_url="https://demo.ts.net/mcp",
        use_oauth=True,
        cli_config_path=cli_cfg,
    )
    assert res_cli["auth_mode"] == "oauth"
    saved_cli = json.loads(cli_cfg.read_text(encoding="utf-8"))
    entry_cli = saved_cli["mcpServers"][qwen_integration.SERVER_NAME]
    assert entry_cli["httpUrl"] == "https://demo.ts.net/mcp"
    assert entry_cli["oauth"]["enabled"] is True

    monkeypatch.setattr(qwen_integration, "get_qwen_executable", lambda: None)
    status = qwen_integration.get_qwen_status(desktop_config_path=desk_cfg, cli_config_path=cli_cfg)
    assert status["desktop"]["configured"] is True
    assert status["desktop"]["has_bearer_prefix"] is True
    assert status["cli"]["configured"] is True
    assert status["cli"]["auth_mode"] == "oauth"


def test_cockpit_bridge_state_masks_secrets_and_saves_security(tmp_path, isolated_modern_cfg, monkeypatch):
    cfg, _ = isolated_modern_cfg
    fake_app = SimpleNamespace(
        APP_VERSION="v0.9.7",
        config_data=cfg,
        is_server_running=True,
        server_start_time=None,
        _cockpit_log_ring=["[12:00:00] Server is LIVE"],
        _modern_active_tab="overview",
        _modern_rail_collapsed=False,
        zen_mode_active=False,
        _resolve_connector_mcp_url=lambda: ("https://demo.ts.net/mcp", True),
        _calculate_active_endpoint_url=lambda: "https://demo.ts.net/mcp",
        _hidden_shortcuts=lambda: set(),
        _BUILTIN_WEB_APPS={"Qwen Chat": ("qwen", "https://chat.qwen.ai/")},
        _refresh_all_endpoint_labels=Mock(),
        _update_workspace_button_labels=Mock(),
        _sync_modern_layout=Mock(),
        _load_hosts_file=lambda: {"prod": {"host": "10.0.0.5", "username": "root", "port": 22, "password": "dpapi:SECRET"}},
        _log=Mock(),
    )
    bridge = cockpit_bridge.CockpitBridge(fake_app)

    snap = bridge.build_state_snapshot()
    assert snap["auth"]["token_masked"] != cfg["server"]["api_token"]
    assert "token_plain" not in snap["auth"]
    assert snap["hosts"][0]["has_password"] is True
    assert "password" not in snap["hosts"][0]
    assert "telemetry" in snap
    assert snap["telemetry"]["tools_total"] >= snap["telemetry"]["tools_active"] >= 0

    resp_tel = bridge.handle_message({"id": 99, "action": "get_telemetry", "params": {}})
    assert resp_tel["ok"] is True
    assert "cpu_percent" in resp_tel["data"]
    assert "ram_percent" in resp_tel["data"]

    resp_sec = bridge.handle_message(
        {
            "id": 1,
            "action": "save_security",
            "params": {
                "enforce_auth": True,
                "extra_oauth_redirect_hosts": ["chat.example.org", "*.bad.com", "http://bad.example"],
                "protect_secret_files": True,
            },
        }
    )
    assert resp_sec["ok"] is True
    assert resp_sec["data"]["invalid_hosts"] == ["*.bad.com", "http://bad.example"]
    assert config.load_config()["server"]["extra_oauth_redirect_hosts"] == ["chat.example.org"]

    copied = {}
    monkeypatch.setattr(bridge, "_copy_text", lambda txt: copied.setdefault("text", txt))
    resp_cp = bridge.handle_message({"id": 2, "action": "copy_connector", "params": {"client": "qwen_cli_oauth"}})
    assert resp_cp["ok"] is True
    assert '"oauth"' in copied["text"]
    assert '"httpUrl": "https://demo.ts.net/mcp"' in copied["text"]

    resp_nav = bridge.handle_message({"id": 3, "action": "navigate", "params": {"target": "workspace"}})
    assert resp_nav["ok"] is True
    assert fake_app._modern_active_tab == "workspace"
    fake_app._sync_modern_layout.assert_called()

    # Copy MCP JSON uses canonical "defrostr" server key
    resp_json = bridge.handle_message({"id": 4, "action": "copy_connector", "params": {"client": "mcp_json"}})
    assert resp_json["ok"] is True
    assert '"defrostr"' in copied["text"]

    # Prompt send calls DefrostrBrowserFrame.send_chat_prompt cleanly
    fake_tab_br = MagicMock()
    fake_tab_br.is_embedded = True
    fake_tab_br.embedded_only = False
    fake_tab_br.send_chat_prompt.return_value = True
    fake_app._get_active_chat_browser = lambda: fake_tab_br
    resp_send = bridge.handle_message(
        {"id": 5, "action": "prompt_send", "params": {"target": "chatgpt", "prompt": "Hello Defrostr"}}
    )
    assert resp_send["ok"] is True
    fake_tab_br.send_chat_prompt.assert_called_once_with("Hello Defrostr")


def test_gui_attaches_modern_shell_safely_in_isolation(isolated_modern_cfg):
    from modules.embedded_browser import DefrostrBrowserFrame, MammouthBrowserFrame

    assert MammouthBrowserFrame is DefrostrBrowserFrame

    with patch.object(gui.DefrostrControlCenter, "_start_server", lambda self: None), patch.object(
        DefrostrBrowserFrame, "ensure_initialized", lambda self: None
    ):
        app = gui.DefrostrControlCenter()
        try:
            assert hasattr(app, "modern_shell")
            assert hasattr(app, "_cockpit_bridge")
            # Under DEFROSTR_TEST_ISOLATION=1 headless tests keep classic widgets safe without spawning Edge HWNDs.
            assert app.modern_shell.is_embedded is False
            with patch.object(app.modern_shell, "send_to_js") as mock_send:
                app.modern_shell.open_view("settings", "hub")
                mock_send.assert_called_once_with({"type": "open_view", "view": "settings", "subtab": "hub"})
            snap = app._cockpit_bridge.build_state_snapshot()
            assert snap["version"] == gui.APP_VERSION
            assert snap["security"]["modern_ui"] is True
            assert snap["ui"]["builtin_web_apps"][0]["label"] == "Qwen Chat"

            # Scaled rail geometry matches DPI scaling factor in embedded chat rail mode
            app.modern_shell.is_embedded = True
            app._modern_active_tab = "🤖 ChatGPT Web"
            app._modern_rail_collapsed = False
            with patch.object(gui, "_window_scaling", return_value=1.25):
                app._sync_modern_layout()
                place_info = app.modern_shell.place_info()
                body_place = app.body_container.place_info()
                assert int(place_info["width"]) == round(248 * 1.25)
                assert int(body_place["x"]) == round(248 * 1.25)
            app.modern_shell.is_embedded = False

            # Gemini dynamic hint wraplength updates without right-edge clipping
            app.gemini_browser.lbl_gemini_hint.configure(wraplength=100)
            app.gemini_browser._gemini_hint_wrap_last = 100
            app.gemini_browser._update_gemini_hint_wrap(SimpleNamespace(width=520))
            assert int(app.gemini_browser.lbl_gemini_hint.cget("wraplength")) >= 240

            app._log("Test line with mc_secret_1234567890abcd token")
            assert app._cockpit_log_ring
        finally:
            app.destroy()
