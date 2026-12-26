"""Focused tests for automatic agent-tab reconnect and restart recovery (v0.9.8, no version bump).

Covers:
- stale submission fences clear on navigation/new document and reconcile automatically on the next send
  without ever resending the old prompt
- startup restore prepares configured tabs, reloads previously open tabs once, and re-selects/syncs the
  Gemini DevMode connector without sending chat messages
- API token + public MCP endpoint + Gemini DevMode app name persist across config reloads
- stale auto-tracked chat task cards from a previous process are discarded on startup; manual cards stay
- Workspace send no longer blocks on stale tab_fenced/navigated caches and auto-reloads at most once
"""

import copy
import json
import sys
import threading
import time
import uuid
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

import config  # noqa: E402
import gui  # noqa: E402
import modules.tab_control as tc  # noqa: E402
from modules import cockpit_bridge as cb  # noqa: E402
from modules import tasks_kanban as kanban  # noqa: E402
from test_v093_tab_control import FakeHost  # noqa: E402

DOC = "a1b2c3d4e5f60708"


@pytest.fixture()
def fast_read_timeouts(monkeypatch):
    for name, val in (("READY_TIMEOUT_S", 1.0), ("READ_TIMEOUT_S", 0.25), ("STEP_TIMEOUT_S", 1.0), ("READY_TIMEOUT_S", 1.0)):
        monkeypatch.setattr(tc, name, val)
    monkeypatch.setattr(tc, "MIN_TIMEOUT_S", 0.05)


class NoSnapshotHost(FakeHost):
    """FakeHost whose page never answers a snapshot (unreachable/hung page)."""

    def bridge_command(self, target, command, gen=None, deadline=None):
        page = self.pages.get(target)
        if page is None:
            return False
        if command.get("op") == "snapshot":
            return True  # command delivered, but no bridge event ever arrives
        return super().bridge_command(target, command, gen, deadline)


class RestoreHost:
    """Tab host for restore_tabs: records prepare/reload/bridge ops and answers ping + connector."""

    def __init__(self, hub, targets, opened=None):
        self.hub = hub
        self.targets = list(targets)
        self.opened = dict(opened or {})
        self.docs = {t: "d0c" + uuid.uuid4().hex[:13] for t in targets}
        self.prepared = []
        self.reloaded = []
        self.commands = []
        self.inserted = []
        self.submitted = []
        self.connector_apps = []

    def _emit(self, target, ev, delay=0.005):
        event = dict(ev, type="df_tab", v=1, doc=self.docs[target])
        timer = threading.Timer(delay, self.hub.on_bridge_event, (target, event))
        timer.daemon = True
        timer.start()

    def describe_tabs(self):
        return [{"target": t, "provider": t, "enabled": True, "opened": bool(self.opened.get(t, False))} for t in self.targets]

    def resolve_target(self, target):
        return (target, "") if target in self.targets else (None, f"Tab '{target}' is not configured.")

    def prepare_tab(self, target, switch_tab, timeout):
        self.prepared.append((target, bool(switch_tab)))
        self.opened[target] = True
        self._emit(target, {"ev": "ready", "busy": False, "login": False, "composer": True})
        return True, ""

    def reload_tab(self, target):
        self.reloaded.append(target)
        self._emit(target, {"ev": "ready", "busy": False, "login": False, "composer": True})
        return True

    def nav_generation(self, target):
        return 1

    def bridge_command(self, target, command, gen=None, deadline=None):
        if target not in self.docs:
            return False
        self.commands.append((target, dict(command)))
        op, rid = command.get("op"), command.get("rid")
        if op == "ping":
            self._emit(target, {"ev": "state", "busy": False, "login": False, "composer": True})
        elif op == "connector":
            self.connector_apps.append(command.get("app") or "")
            self._emit(target, {"ev": "connector", "rid": rid, "ok": True,
                                "app": command.get("app") or "MyDefrostr",
                                "action": ["select_app", "sync_schema"], "reason": ""})
        elif op == "snapshot":
            self._emit(target, {"ev": "snapshot", "rid": rid, "messages": [], "title": "Conv", "busy": False})
        elif op == "prepare":
            self._emit(target, {"ev": "prepared", "rid": rid, "ok": True})
        elif op == "submit":
            self.submitted.append(command.get("text"))
            self._emit(target, {"ev": "submitted", "rid": rid, "ok": True, "confirmed": True})
        return True

    def insert_text(self, target, text, timeout, gen=None, deadline=None):
        self.inserted.append((target, text))
        return True

    def current_url(self, target):
        return "http://127.0.0.1:9120/"


# ---------------------------------------------------------------------------
# Fence recovery
# ---------------------------------------------------------------------------

def test_navigation_and_new_document_clear_stale_fence():
    hub = tc.TabControlHub()
    ch = hub.channel("gemini_web")
    ch.handle_event({"type": "df_tab", "v": 1, "doc": DOC, "ev": "ready", "busy": False, "login": False, "composer": True})
    ch.fence("submission in progress")
    hub.on_navigation("gemini_web", "navigated")
    assert ch.fenced == ""
    ch.fence("submission in progress")
    ch.handle_event({"type": "df_tab", "v": 1, "doc": "ffffffffffffffff", "ev": "ready",
                     "busy": False, "login": False, "composer": True})
    assert ch.fenced == ""
    assert ch.doc_id == "ffffffffffffffff"


def test_next_send_reconciles_stale_fence_without_resending_old_prompt(fast_read_timeouts):
    hub = tc.TabControlHub()
    host = FakeHost(hub)
    page = host.add("gemini_web")
    hub.attach_host(host)
    ch = hub.channel("gemini_web")
    ch.handle_event({"type": "df_tab", "v": 1, "doc": page.doc, "ev": "ready", "busy": False, "login": False, "composer": True})
    ch.fence("submission in progress")  # stale fence left by an earlier, unfinished submission
    res = hub.tab_send("gemini_web", "fresh message", wait=True, timeout_s=6)
    assert res["status"] == "success", res
    assert page.submitted_texts == ["fresh message"]  # the old prompt was never resent
    assert ch.fenced == ""
    assert any(c.get("op") == "snapshot" for _, c in host.commands)


def test_next_send_keeps_fence_when_page_cannot_be_read(fast_read_timeouts):
    hub = tc.TabControlHub()
    host = NoSnapshotHost(hub)
    page = host.add("gemini_web")
    hub.attach_host(host)
    ch = hub.channel("gemini_web")
    ch.handle_event({"type": "df_tab", "v": 1, "doc": page.doc, "ev": "ready", "busy": False, "login": False, "composer": True})
    ch.fence("submission in progress")
    res = hub.tab_send("gemini_web", "should stay blocked", wait=True, timeout_s=3)
    assert res["error_code"] == "tab_fenced"
    assert page.submitted_texts == []
    assert ch.fenced == "submission in progress"


def test_auto_recover_tab_refuses_when_request_in_flight():
    hub = tc.TabControlHub()
    host = FakeHost(hub)
    page = host.add("gemini_web")
    hub.attach_host(host)
    host.reload_tab = lambda target: True
    ch = hub.channel("gemini_web")
    ch.handle_event({"type": "df_tab", "v": 1, "doc": page.doc, "ev": "ready", "busy": False, "login": False, "composer": True})
    req = tc.TabRequest("r-live", "gemini_web", "work", 300, False)
    ch.current = req
    res = hub.auto_recover_tab("gemini_web")
    assert res["status"] == "error" and res["error_code"] == "tab_busy"
    assert ch.current is req and page.submitted_texts == []
    ch.current = None
    res = hub.auto_recover_tab("gemini_web")
    assert res["status"] == "success" and res["reloaded"] is True
    assert ch.fenced == ""


# ---------------------------------------------------------------------------
# Startup restore
# ---------------------------------------------------------------------------

def test_restore_tabs_prepares_workspace_tabs_and_syncs_gemini_without_sending(fast_read_timeouts):
    hub = tc.TabControlHub()
    targets = ["gemini_web", "buffy_web", "agent_web:hermes", "agent_web:agent-zero"]
    host = RestoreHost(hub, targets)
    hub.attach_host(host)
    res = hub.restore_tabs(targets, gemini_app_name="MyDefrostr")
    assert res["status"] == "success", res
    assert res["connector_app"] == "MyDefrostr"
    assert [t for t, _ in host.prepared] == targets
    assert all(sw is False for _, sw in host.prepared)  # never steals the visible tab
    assert host.reloaded == []  # freshly opened tabs were not open before, so no extra reload
    assert host.submitted == [] and host.inserted == []
    gem = res["results"]["gemini_web"]
    assert gem["ok"] is True and gem["connector"]["ok"] is True
    assert gem["connector"]["action"] == ["select_app", "sync_schema"]
    for target in ("buffy_web", "agent_web:hermes", "agent_web:agent-zero"):
        assert res["results"][target]["ok"] is True
        assert "connector" not in res["results"][target]
    assert all(t == "gemini_web" for t, _ in host.commands if _.get("op") == "connector")
    assert host.connector_apps == ["MyDefrostr"]


def test_restore_tabs_reloads_previously_open_tab_once(fast_read_timeouts):
    hub = tc.TabControlHub()
    targets = ["gemini_web", "agent_web:hermes"]
    host = RestoreHost(hub, targets, opened={"agent_web:hermes": True})
    hub.attach_host(host)
    res = hub.restore_tabs(targets)
    assert res["status"] == "success", res
    assert host.reloaded == ["agent_web:hermes"]
    assert all(r.get("ok") for r in res["results"].values())
    assert host.submitted == [] and host.inserted == []


def test_restore_tabs_reports_unavailable_target_and_keeps_going(fast_read_timeouts):
    hub = tc.TabControlHub()
    host = RestoreHost(hub, ["gemini_web", "agent_web:hermes"])
    hub.attach_host(host)
    res = hub.restore_tabs(["agent_web:missing", "gemini_web"])
    assert res["results"]["agent_web:missing"]["ok"] is False
    assert res["results"]["gemini_web"]["ok"] is True
    assert res["status"] == "success"


def test_bridge_script_contains_gemini_connector_recovery_markers():
    script = tc.build_bridge_script({}, origin="https://gemini.google.com/devmode?hl=en")
    for marker in ("op === 'connector'", "choose an app", "tool schemas", "sync schema", "ev: 'connector'", "select_app", "sync_schema"):
        assert marker in script, marker
    assert "window.top !== window" in script


# ---------------------------------------------------------------------------
# Startup task targets + stale task cards
# ---------------------------------------------------------------------------

def _workspace_cfg():
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["modules"]["tab_control"]["enabled"] = True
    cfg["agent_hub"] = {
        "enabled": True,
        "active": "hermes",
        "agents": [
            {"id": "hermes", "type": "agent", "name": "Hermes", "url": "http://127.0.0.1:9120", "enabled": True},
            {"id": "agent-zero", "type": "agent", "name": "Agent Zero", "url": "http://192.168.1.10:8766/", "enabled": True},
        ],
    }
    return cfg


def test_startup_restore_targets_include_gemini_and_workspace_agents():
    app = gui.DefrostrControlCenter.__new__(gui.DefrostrControlCenter)
    app.config_data = _workspace_cfg()
    targets = app._startup_restore_targets()
    assert targets == ["gemini_web", "buffy_web", "agent_web:hermes", "agent_web:agent-zero"]
    app.config_data["modules"]["tab_control"]["enabled"] = False
    assert app._startup_restore_targets() == []


def test_discard_stale_chat_tasks_only_removes_old_auto_chat_cards(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    monkeypatch.setattr(kanban, "notify_changed", lambda: None)
    kanban.task_create(title="Manual running", status="in_progress", source="mcp")
    kanban.record_chat_task_started(target="gemini_web", prompt="Old running", source="tab_control",
                                    request_id="r-old-run", status="in_progress")
    kanban.record_chat_task_started(target="agent_web:hermes", prompt="Old queued", source="tab_control",
                                    request_id="r-old-queue", status="todo")
    kanban.record_chat_task_started(target="gemini_web", prompt="Old blocked", source="tab_control",
                                    request_id="r-old-blocked", status="blocked")
    kanban.record_chat_task_started(target="gemini_web", prompt="Old done", source="tab_control",
                                    request_id="r-old-done", status="todo")
    kanban.record_chat_task_finished(request_id="r-old-done", status="done", target="gemini_web",
                                     prompt="Old done", answer_text="Finished", source="tab_control")
    removed = kanban.discard_stale_chat_tasks()
    assert removed == 2
    rows = kanban.task_list(limit=50)
    by_req = {str(t.get("request_id") or ""): t for t in rows}
    assert any(t["title"] == "Manual running" and t["status"] == "in_progress" for t in rows)
    assert "r-old-run" not in by_req and "r-old-queue" not in by_req
    assert by_req["r-old-blocked"]["status"] == "blocked"
    assert by_req["r-old-done"]["status"] == "done"
    assert kanban.discard_stale_chat_tasks() == 0


# ---------------------------------------------------------------------------
# Endpoint / token / DevMode app persistence
# ---------------------------------------------------------------------------

def test_mcp_endpoint_token_and_devmode_app_persist_across_config_reload(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_file)
    cfg = _workspace_cfg()
    cfg["server"]["api_token"] = "mc_persist_test_token_1234567890"
    app = gui.DefrostrControlCenter.__new__(gui.DefrostrControlCenter)
    app.config_data = cfg
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    config.save_config(cfg)
    assert app._persist_public_mcp_url("https://example-node.tail00000.ts.net/mcp") == "https://example-node.tail00000.ts.net/mcp"
    assert app._persist_public_mcp_url("http://127.0.0.1:8000/mcp") == ""
    app._remember_gemini_devmode_app("MyDefrostr")
    # Reload from disk: same API token, same public endpoint, same DevMode app name.
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    loaded = config.load_config()
    assert loaded["server"]["api_token"] == "mc_persist_test_token_1234567890"
    assert loaded["server"]["public_mcp_url"] == "https://example-node.tail00000.ts.net/mcp"
    assert loaded["gemini_browser"]["devmode_app_name"] == "MyDefrostr"
    disk = json.loads(cfg_file.read_text(encoding="utf-8"))
    assert disk["server"]["api_token"].startswith("dpapi:")  # still encrypted at rest


def test_connector_url_resolver_falls_back_to_persisted_public_url(monkeypatch):
    app = gui.DefrostrControlCenter.__new__(gui.DefrostrControlCenter)
    app.config_data = _workspace_cfg()
    app.dynamic_tunnel_url = None
    app._funnel_active = False
    app.config_data["server"]["public_mcp_url"] = "https://example-node.tail00000.ts.net/mcp"
    monkeypatch.setattr("modules.claude_code.resolve_public_tunnel_url", lambda endpoint_path="/mcp": None)
    monkeypatch.setattr("modules.claude_code.resolve_active_server_url", lambda target_cloud=True, endpoint_path="/mcp": "http://127.0.0.1:8000/mcp")
    monkeypatch.setattr("modules.claude_code.get_active_tunnel_info", lambda: {"tunnel_url": None, "tunnel_mode": ""})
    url, _live = app._resolve_connector_mcp_url()
    assert url == "https://example-node.tail00000.ts.net/mcp"


# ---------------------------------------------------------------------------
# Workspace send auto-recovery
# ---------------------------------------------------------------------------

class _WsApp:
    APP_VERSION = "v0.9.8"
    is_server_running = False
    server_start_time = None
    _cockpit_log_ring = []
    _modern_active_tab = "workspace"
    _modern_rail_collapsed = False
    zen_mode_active = False

    def __init__(self, cfg):
        self.config_data = cfg
        self._BUILTIN_WEB_APPS = {"Buffy": ("buffy", "https://freebuff.com/?mode=buffy")}
        self._log = lambda *a, **k: None

    def _hidden_shortcuts(self):
        return set()

    def _prepare_workspace_chat_tab(self, target):
        return True, ""

    def _load_hosts_file(self):
        return {}


class _WsHub:
    def __init__(self):
        self.host = object()
        self.sent = []
        self.send_results = []
        self.recover_calls = []
        self.latest = None

    def tabs_list(self):
        return {"status": "success", "tabs": [{"target": "agent_web:hermes", "state": "error",
                                               "detail": "tab_fenced", "queued": 0, "in_flight": None, "fenced": ""}]}

    def heal_tab(self, target, force=False, reload=False):
        return {"status": "success", "target": target, "cleared": "", "reloaded": bool(reload)}

    def auto_recover_tab(self, target):
        self.recover_calls.append(target)
        return {"status": "success", "target": target, "cleared": "fence", "reloaded": True}

    def tab_send(self, target, prompt, wait=False, switch_tab=True, request_id=None):
        self.sent.append({"target": target, "prompt": prompt})
        res = self.send_results.pop(0) if self.send_results else {"status": "pending", "request_id": "r-ok", "target": target}
        return dict(res)

    def tab_transcript(self, target, last_n=12):
        return {"status": "success", "target": target, "busy": False, "turns": []}


def _isolate_ws_cfg(tmp_path, monkeypatch):
    cfg = _workspace_cfg()
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_file)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    config.save_config(cfg)
    return cfg


def test_workspace_send_ignores_stale_tab_fenced_cache_and_sends(tmp_path, monkeypatch):
    cfg = _isolate_ws_cfg(tmp_path, monkeypatch)
    hub = _WsHub()
    hub.latest = {"status": "error", "error_code": "tab_fenced", "fetched_at": int(time.time())}
    monkeypatch.setattr(tc, "get_hub", lambda: hub)
    monkeypatch.setattr(kanban, "task_list", lambda limit=200: [])
    bridge = cb.CockpitBridge(_WsApp(cfg))
    bridge._ws_reader_state("agent_web:hermes")["latest"] = dict(hub.latest)
    resp = bridge.handle_message({"id": 1, "action": "workspace_chat_send",
                                  "params": {"target": "agent_web:hermes", "prompt": "Fresh message"}})
    assert resp["ok"] is True and resp["data"]["sent"] is True
    assert hub.sent == [{"target": "agent_web:hermes", "prompt": "Fresh message"}]
    assert hub.recover_calls == []


def test_workspace_send_auto_reloads_once_when_fenced_and_retry_succeeds(tmp_path, monkeypatch):
    cfg = _isolate_ws_cfg(tmp_path, monkeypatch)
    hub = _WsHub()
    hub.send_results = [
        {"status": "error", "error_code": "tab_fenced", "delivery": "not_sent", "error": "unconfirmed earlier submission"},
        {"status": "pending", "request_id": "r-retry", "target": "agent_web:hermes"},
    ]
    monkeypatch.setattr(tc, "get_hub", lambda: hub)
    monkeypatch.setattr(kanban, "task_list", lambda limit=200: [])
    bridge = cb.CockpitBridge(_WsApp(cfg))
    resp = bridge.handle_message({"id": 2, "action": "workspace_chat_send",
                                  "params": {"target": "agent_web:hermes", "prompt": "Try once"}})
    assert resp["ok"] is True, resp
    data = resp["data"]
    assert data["sent"] is True and data["auto_recovered"] is True
    assert data["request_id"] == "r-retry"
    assert hub.recover_calls == ["agent_web:hermes"]
    # Two attempts only: the failed fresh attempt (nothing sent) plus one retry after reload.
    assert len(hub.sent) == 2 and all(s["prompt"] == "Try once" for s in hub.sent)


def test_workspace_send_does_not_retry_after_possibly_sent_delivery(tmp_path, monkeypatch):
    cfg = _isolate_ws_cfg(tmp_path, monkeypatch)
    hub = _WsHub()
    hub.send_results = [
        {"status": "error", "error_code": "navigated", "delivery": "possibly_sent", "error": "may have been sent"},
    ]
    monkeypatch.setattr(tc, "get_hub", lambda: hub)
    monkeypatch.setattr(kanban, "task_list", lambda limit=200: [])
    bridge = cb.CockpitBridge(_WsApp(cfg))
    resp = bridge.handle_message({"id": 3, "action": "workspace_chat_send",
                                  "params": {"target": "agent_web:hermes", "prompt": "Do not duplicate"}})
    assert resp["ok"] is True
    assert resp["data"]["sent"] is False and resp["data"]["needs_reload"] is True
    assert hub.recover_calls == []
    assert len(hub.sent) == 1


def test_startup_restore_is_hooked_into_server_startup_source():
    gui_src = (SRC_DIR / "gui.py").read_text(encoding="utf-8")
    for marker in ("_schedule_startup_tab_restore", "restore_tabs", "discard_stale_chat_tasks",
                   "devmode_app_name", "public_mcp_url"):
        assert marker in gui_src, marker


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
