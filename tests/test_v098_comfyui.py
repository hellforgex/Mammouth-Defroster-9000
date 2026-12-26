"""Focused tests for the Workspace ComfyUI link/panel, URL config and auto-discovery (v0.9.8)."""

import copy
import http.server
import json
import sys
import threading
import time
from pathlib import Path
from unittest.mock import Mock

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
from modules import cockpit_bridge as cb  # noqa: E402
from modules import comfyui  # noqa: E402


def _isolated_cfg(tmp_path, monkeypatch):
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["server"]["api_token"] = "mc_comfy_test_token_1234567890"
    cfg["server"]["modern_ui"] = True
    cfg["agent_hub"] = {"enabled": False, "active": "", "agents": []}
    cfg_path = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_path)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    assert config.save_config(cfg)
    loaded = config.load_config()
    return loaded, cfg_path


@pytest.fixture()
def comfy_env(tmp_path, monkeypatch):
    cfg, cfg_path = _isolated_cfg(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "get_lan_ip", lambda: "192.168.1.50")
    comfyui.clear_cache()
    yield cfg, cfg_path
    comfyui.clear_cache()


class FakeComfyApp:
    APP_VERSION = "v0.9.8"
    is_server_running = False
    server_start_time = None
    _cockpit_log_ring = []
    _modern_active_tab = "workspace"
    _modern_rail_collapsed = False
    zen_mode_active = False

    def __init__(self, cfg):
        self.config_data = cfg
        self._BUILTIN_WEB_APPS = {}
        self._log = Mock()

    def _hidden_shortcuts(self):
        return set()

    def _resolve_connector_mcp_url(self):
        return "http://127.0.0.1:8742/mcp", False

    def _calculate_active_endpoint_url(self):
        return "http://127.0.0.1:8742/mcp"

    def _load_hosts_file(self):
        return {}

    def _sync_modern_layout(self):
        pass

    def _refresh_all_endpoint_labels(self):
        pass


class _JsonHandler(http.server.BaseHTTPRequestHandler):
    routes: dict = {}

    def log_message(self, format, *args):  # noqa: A002
        return

    def do_GET(self):  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path in self.routes:
            body = json.dumps(self.routes[path]).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()


def _serve_json(routes):
    handler = type("TestJsonHandler", (_JsonHandler,), {"routes": routes})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


# ---------------------------------------------------------------------------
# Config + URL helpers
# ---------------------------------------------------------------------------

def test_config_default_and_example_define_comfyui_url(comfy_env):
    cfg, _ = comfy_env
    assert config.DEFAULT_CONFIG["comfyui"]["url"] == "http://127.0.0.1:8188"
    assert "comfyui" in config._MERGED_SECTIONS
    assert cfg["comfyui"]["url"] == "http://127.0.0.1:8188"
    example = json.loads((SRC_DIR / "config.example.json").read_text(encoding="utf-8-sig"))
    assert example["comfyui"]["url"] == "http://127.0.0.1:8188"


def test_load_config_merges_comfyui_section_from_defaults(tmp_path, monkeypatch):
    bare = copy.deepcopy(config.DEFAULT_CONFIG)
    bare.pop("comfyui", None)
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(bare), encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_path)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    loaded = config.load_config()
    assert loaded["comfyui"]["url"] == "http://127.0.0.1:8188"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", "http://127.0.0.1:8188"),
        (None, "http://127.0.0.1:8188"),
        ("127.0.0.1:8189/", "http://127.0.0.1:8189"),
        ("http://127.0.0.1:8190/", "http://127.0.0.1:8190"),
        ("https://gpu.local:8188/comfy/", "https://gpu.local:8188/comfy"),
        ("ftp://127.0.0.1:8188", "http://127.0.0.1:8188"),
        ("http://", "http://127.0.0.1:8188"),
    ],
)
def test_normalize_comfyui_url(raw, expected):
    assert comfyui.normalize_comfyui_url(raw) == expected


def test_candidate_urls_cover_local_hosts_ports_and_lan_ip():
    urls = comfyui.candidate_urls("http://127.0.0.1:8188", lan_ip="192.168.1.50")
    assert urls[0] == "http://127.0.0.1:8188"
    assert len(urls) == len(set(u.lower() for u in urls))
    for port in comfyui.COMFYUI_PORTS:
        assert f"http://127.0.0.1:{port}" in urls
        assert f"http://localhost:{port}" in urls
        assert f"http://192.168.1.50:{port}" in urls
    custom = comfyui.candidate_urls("http://127.0.0.1:9000", lan_ip="192.168.1.50")
    assert custom[0] == "http://127.0.0.1:9000"
    assert "http://127.0.0.1:8188" in custom
    assert len(custom) == 16


# ---------------------------------------------------------------------------
# Real HTTP probing (/system_stats or /queue)
# ---------------------------------------------------------------------------

def test_probe_comfyui_accepts_system_stats_and_queue_endpoints():
    srv1, url1 = _serve_json({"/system_stats": {"system": {"os": "nt"}, "devices": []}})
    srv2, url2 = _serve_json({"/queue": {"queue_running": [], "queue_pending": []}})
    srv3, url3 = _serve_json({"/system_stats": {"hello": "world"}, "/queue": {"hello": "world"}})
    try:
        assert comfyui.probe_comfyui(url1, timeout=1.0) is True
        assert comfyui.probe_comfyui(url2, timeout=1.0) is True
        assert comfyui.probe_comfyui(url3, timeout=1.0) is False
        assert comfyui.probe_comfyui(url1, timeout=1.0) is not None
    finally:
        for srv in (srv1, srv2, srv3):
            srv.shutdown()
            srv.server_close()


# ---------------------------------------------------------------------------
# check_comfyui: running / found / offline + save + cache
# ---------------------------------------------------------------------------

def test_check_reports_running_for_configured_url(comfy_env, monkeypatch):
    cfg, _ = comfy_env
    calls = []

    def fake_probe(url, timeout=0.5):
        calls.append(url)
        return url == "http://127.0.0.1:8188"

    monkeypatch.setattr(comfyui, "probe_comfyui", fake_probe)
    res = comfyui.check_comfyui(cfg, force=True)
    assert res["status"] == "running"
    assert res["online"] is True
    assert res["label"] == "Running"
    assert res["status_text"] == "Running at http://127.0.0.1:8188"
    assert res["url"] == "http://127.0.0.1:8188"
    assert res["changed"] is False
    assert calls == ["http://127.0.0.1:8188"]


def test_check_discovers_saves_and_reports_found_url(comfy_env, monkeypatch):
    cfg, cfg_path = comfy_env
    seen = []

    def fake_probe(url, timeout=0.5):
        seen.append(url)
        return url == "http://127.0.0.1:8189"

    monkeypatch.setattr(comfyui, "probe_comfyui", fake_probe)
    res = comfyui.check_comfyui(cfg, force=True)
    assert res["status"] == "found"
    assert res["online"] is True
    assert res["label"] == "Found"
    assert res["url"] == "http://127.0.0.1:8189"
    assert res["status_text"] == "Found at http://127.0.0.1:8189"
    assert res["changed"] is True and res["saved"] is True
    assert cfg["comfyui"]["url"] == "http://127.0.0.1:8189"
    disk = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert disk["comfyui"]["url"] == "http://127.0.0.1:8189"
    # Configured URL was probed first, then neighbours.
    assert seen[0] == "http://127.0.0.1:8188"
    assert "http://127.0.0.1:8189" in seen
    # A follow-up check within the TTL uses the cache and does not probe again.
    before = len(seen)
    cached = comfyui.check_comfyui(cfg)
    assert cached["status"] == "found"
    assert len(seen) == before


def test_check_finds_comfyui_on_lan_ip(comfy_env, monkeypatch):
    cfg, cfg_path = comfy_env
    monkeypatch.setattr(comfyui, "probe_comfyui", lambda url, timeout=0.5: url == "http://192.168.1.50:8190")
    res = comfyui.check_comfyui(cfg, force=True)
    assert res["status"] == "found"
    assert res["url"] == "http://192.168.1.50:8190"
    assert json.loads(cfg_path.read_text(encoding="utf-8"))["comfyui"]["url"] == "http://192.168.1.50:8190"


def test_check_reports_offline_and_keeps_configured_url(comfy_env, monkeypatch):
    cfg, cfg_path = comfy_env
    cfg["comfyui"]["url"] = "http://127.0.0.1:8188"
    calls = []

    def fake_probe(url, timeout=0.5):
        calls.append(url)
        return False

    monkeypatch.setattr(comfyui, "probe_comfyui", fake_probe)
    res = comfyui.check_comfyui(cfg, force=True)
    assert res["status"] == "offline"
    assert res["online"] is False
    assert res["label"] == "Offline"
    assert res["status_text"] == "Offline at http://127.0.0.1:8188"
    assert res["url"] == "http://127.0.0.1:8188"
    assert res["changed"] is False
    assert len(calls) > 1  # configured + neighbour candidates were tried
    assert json.loads(cfg_path.read_text(encoding="utf-8"))["comfyui"]["url"] == "http://127.0.0.1:8188"


def test_check_without_discovery_only_probes_configured_url(comfy_env, monkeypatch):
    cfg, _ = comfy_env
    calls = []
    monkeypatch.setattr(comfyui, "probe_comfyui", lambda url, timeout=0.5: calls.append(url) or False)
    res = comfyui.check_comfyui(cfg, discover=False, force=True)
    assert res["status"] == "offline"
    assert calls == ["http://127.0.0.1:8188"]


def test_cache_respects_ttl_and_force(comfy_env, monkeypatch):
    cfg, _ = comfy_env
    calls = []
    monkeypatch.setattr(comfyui, "probe_comfyui", lambda url, timeout=0.5: calls.append(url) or url.endswith(":8188"))
    comfyui.check_comfyui(cfg)
    first = len(calls)
    comfyui.check_comfyui(cfg)
    assert len(calls) == first
    comfyui.check_comfyui(cfg, force=True)
    assert len(calls) > first
    second = len(calls)
    monkeypatch.setattr(comfyui, "STATUS_TTL_S", 0.0)
    comfyui.check_comfyui(cfg)
    assert len(calls) > second


# ---------------------------------------------------------------------------
# Cockpit bridge actions + snapshot
# ---------------------------------------------------------------------------

def test_snapshot_includes_comfyui_block(comfy_env, monkeypatch):
    cfg, _ = comfy_env
    monkeypatch.setattr(comfyui, "probe_comfyui", lambda url, timeout=0.5: url == "http://127.0.0.1:8188")
    app = FakeComfyApp(cfg)
    bridge = cb.CockpitBridge(app)
    snap = bridge.build_state_snapshot()
    block = snap["comfyui"]
    assert block["status"] == "running"
    assert block["url"] == "http://127.0.0.1:8188"
    assert block["status_text"] == "Running at http://127.0.0.1:8188"


def test_bridge_check_action_discovers_saves_and_updates_snapshot(comfy_env, monkeypatch):
    cfg, cfg_path = comfy_env
    monkeypatch.setattr(comfyui, "probe_comfyui", lambda url, timeout=0.5: url == "http://127.0.0.1:8189")
    app = FakeComfyApp(cfg)
    bridge = cb.CockpitBridge(app)
    resp = bridge.handle_message({
        "id": 1,
        "action": "comfyui_check",
        "params": {"force": True},
    })
    assert resp["ok"] is True
    data = resp["data"]
    assert data["comfyui"]["status"] == "found"
    assert data["comfyui"]["url"] == "http://127.0.0.1:8189"
    assert data["state"]["comfyui"]["url"] == "http://127.0.0.1:8189"
    assert app.config_data["comfyui"]["url"] == "http://127.0.0.1:8189"
    assert json.loads(cfg_path.read_text(encoding="utf-8"))["comfyui"]["url"] == "http://127.0.0.1:8189"
    app._log.assert_called()
    assert any("[COMFYUI]" in str(c) for c in app._log.call_args_list)


def test_bridge_open_action_uses_discovered_url(comfy_env, monkeypatch):
    cfg, _ = comfy_env
    monkeypatch.setattr(comfyui, "probe_comfyui", lambda url, timeout=0.5: url == "http://127.0.0.1:8189")
    opened = []
    monkeypatch.setattr(cb.webbrowser, "open_new_tab", lambda url: opened.append(url))
    app = FakeComfyApp(cfg)
    bridge = cb.CockpitBridge(app)
    resp = bridge.handle_message({"id": 2, "action": "comfyui_open", "params": {}})
    assert resp["ok"] is True
    assert resp["data"]["opened"] == "http://127.0.0.1:8189"
    assert resp["data"]["online"] is True
    assert opened == ["http://127.0.0.1:8189"]
    assert resp["data"]["state"]["comfyui"]["url"] == "http://127.0.0.1:8189"


def test_bridge_open_action_offline_opens_configured_url_with_warning(comfy_env, monkeypatch):
    cfg, _ = comfy_env
    monkeypatch.setattr(comfyui, "probe_comfyui", lambda url, timeout=0.5: False)
    opened = []
    monkeypatch.setattr(cb.webbrowser, "open_new_tab", lambda url: opened.append(url))
    app = FakeComfyApp(cfg)
    bridge = cb.CockpitBridge(app)
    resp = bridge.handle_message({"id": 3, "action": "comfyui_open", "params": {}})
    assert resp["ok"] is True
    assert resp["data"]["opened"] == "http://127.0.0.1:8188"
    assert resp["data"]["online"] is False
    assert resp["data"]["comfyui"]["status"] == "offline"
    assert opened == ["http://127.0.0.1:8188"]


def test_startup_discovery_is_skipped_in_test_isolation(comfy_env, monkeypatch):
    cfg, _ = comfy_env
    calls = []
    monkeypatch.setattr(comfyui, "probe_comfyui", lambda url, timeout=0.5: calls.append(url) or False)
    monkeypatch.setenv("DEFROSTR_TEST_ISOLATION", "1")
    app = FakeComfyApp(cfg)
    bridge = cb.CockpitBridge(app)
    bridge.start_comfyui_discovery_async()
    time.sleep(0.05)
    assert calls == []


# ---------------------------------------------------------------------------
# UI asset + wiring markers
# ---------------------------------------------------------------------------

def test_workspace_ui_assets_and_gui_wire_comfyui_panel():
    app_js = (SRC_DIR / "assets" / "cockpit_ui" / "app.js").read_text(encoding="utf-8")
    css = (SRC_DIR / "assets" / "cockpit_ui" / "styles.css").read_text(encoding="utf-8")
    gui_src = (SRC_DIR / "gui.py").read_text(encoding="utf-8")
    bridge_src = (SRC_DIR / "modules" / "cockpit_bridge.py").read_text(encoding="utf-8")
    for marker in (
        "renderComfyuiPanel",
        "comfy-panel",
        "comfy-status-text",
        "comfyui_check",
        "comfyui_open",
        'data-action="comfy-open"',
        'data-action="comfy-check"',
        "Open ComfyUI",
        "Check again",
        "maybeCheckComfyui",
        "comfyuiCheckedAt",
    ):
        assert marker in app_js, marker
    for marker in (
        ".comfy-panel",
        ".comfy-open-btn",
        ".comfy-pill-running",
        ".comfy-pill-found",
        ".comfy-pill-offline",
        ".comfy-dot-running",
    ):
        assert marker in css, marker
    assert "start_comfyui_discovery_async" in gui_src
    assert '"comfyui_open"' in bridge_src
    assert '"comfyui_check"' in bridge_src
    assert '"comfyui": comfyui_state' in bridge_src


def test_non_discovery_cache_does_not_mask_discovery(comfy_env, monkeypatch):
    cfg, cfg_path = comfy_env
    calls = []

    def fake_probe(url, timeout=0.5):
        calls.append(url)
        return url == "http://127.0.0.1:8189"

    monkeypatch.setattr(comfyui, "probe_comfyui", fake_probe)
    # Quick snapshot check (discover=False) sees offline on default port without scanning neighbours.
    quick = comfyui.check_comfyui(cfg, discover=False, save=False)
    assert quick["status"] == "offline"
    assert calls == ["http://127.0.0.1:8188"]
    # A subsequent discover=True call (e.g. comfyui_open) must NOT be shadowed by the discover=False cache.
    found = comfyui.check_comfyui(cfg, discover=True, force=False, save=True)
    assert found["status"] == "found"
    assert found["url"] == "http://127.0.0.1:8189"
    assert json.loads(cfg_path.read_text(encoding="utf-8"))["comfyui"]["url"] == "http://127.0.0.1:8189"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
