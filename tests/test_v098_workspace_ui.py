"""Focused tests for the Workspace agent chat panel, manager figure state and board status helpers (v0.9.8)."""

import copy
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
import modules.tab_control as tc  # noqa: E402
from modules import cockpit_bridge as cb  # noqa: E402


def _workspace_cfg():
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["server"]["port"] = 8742
    cfg["server"]["api_token"] = "mc_workspace_test_token_1234567890"
    cfg["server"]["modern_ui"] = True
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


@pytest.fixture()
def isolated_ws_cfg(tmp_path, monkeypatch):
    cfg = _workspace_cfg()
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_path)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    config.save_config(cfg)
    return cfg, cfg_path


class FakeWorkspaceApp:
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
        self.prepared = []
        self.opened_agents = []
        self.selected_tabs = []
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

    def _update_workspace_button_labels(self):
        pass

    def _prepare_workspace_chat_tab(self, target):
        self.prepared.append(target)
        return True, ""

    def _open_agent_hub_sidebar_app(self, agent_id):
        self.opened_agents.append(agent_id)

    def _select_nav_tab(self, label):
        self.selected_tabs.append(label)


class FakeHub:
    def __init__(self):
        self.host = object()
        self.sent = []
        self.transcript_calls = []
        self.heal_calls = []
        self.heal_clear = ""
        self.transcript_result = {
            "status": "success",
            "target": "agent_web:hermes",
            "busy": False,
            "turns": [
                {"role": "user", "text": "Status?", "chars": 7},
                {"role": "assistant", "text": "All tasks queued.", "chars": 18},
            ],
        }
        self.send_result = {"status": "pending", "request_id": "r-1", "target": "agent_web:hermes"}

    def tabs_list(self):
        return {
            "status": "success",
            "tabs": [
                {
                    "target": "agent_web:hermes",
                    "provider": "Agent Hub: Hermes",
                    "opened": True,
                    "state": "busy",
                    "queued": 0,
                    "in_flight": None,
                    "fenced": "",
                }
            ],
        }

    def tab_send(self, target, prompt, wait=False, switch_tab=True, request_id=None):
        self.sent.append({"target": target, "prompt": prompt, "wait": wait, "switch_tab": switch_tab})
        return dict(self.send_result)

    def tab_transcript(self, target, last_n=12):
        self.transcript_calls.append({"target": target, "last_n": last_n})
        return dict(self.transcript_result)

    def heal_tab(self, target, force=False, reload=False):
        self.heal_calls.append({"target": target, "force": force, "reload": reload})
        return {"status": "success", "target": target, "cleared": self.heal_clear, "reloaded": bool(reload)}


# ---------------------------------------------------------------------------
# Pure helpers: agents, manager, statuses
# ---------------------------------------------------------------------------

def test_workspace_agents_include_buffy_hermes_and_agent_zero():
    app = FakeWorkspaceApp(_workspace_cfg())
    agents = cb._workspace_agents_from_cfg(app.config_data, app)
    labels = [a["label"] for a in agents]
    targets = [a["target"] for a in agents]
    assert labels == ["Buffy", "Hermes", "Agent Zero"]
    assert targets == ["buffy_web", "agent_web:hermes", "agent_web:agent-zero"]
    colors = {a["label"]: a["color"] for a in agents}
    assert colors["Buffy"] == "#f472b6"
    assert colors["Hermes"] == "#f59e0b"
    assert colors["Agent Zero"] == "#38bdf8"
    manager = cb._pick_workspace_manager(agents, app.config_data)
    assert manager["label"] == "Hermes"  # configured active Agent Hub agent


def test_manager_state_working_waiting_queued_idle():
    cfg = _workspace_cfg()
    agents = cb._workspace_agents_from_cfg(cfg, FakeWorkspaceApp(cfg))
    manager = cb._pick_workspace_manager(agents, cfg)
    working = cb._build_manager_state(
        manager, cfg,
        [{"target": "agent_web:hermes", "state": "busy", "in_flight": None}],
        [],
    )
    assert working["busy"] is True and working["status"] == "working"
    by_task = cb._build_manager_state(
        manager, cfg, [],
        [{"id": 7, "status": "in_progress", "target": "agent_web:hermes", "result_summary": "Running in chat window…"}],
    )
    assert by_task["busy"] is True and by_task["status"] == "working" and "Task #7" in by_task["reason"]
    waiting = cb._build_manager_state(
        manager, cfg, [],
        [{"id": 8, "status": "blocked", "target": "agent_web:hermes", "result_summary": "Login required: sign in first"}],
    )
    assert waiting["busy"] is False and waiting["status"] == "waiting"
    queued = cb._build_manager_state(
        manager, cfg, [],
        [{"id": 9, "status": "todo", "target": "agent_web:hermes", "result_summary": ""}],
    )
    assert queued["busy"] is False and queued["status"] == "queued"
    idle = cb._build_manager_state(manager, cfg, [{"target": "agent_web:hermes", "state": "idle"}], [])
    assert idle["busy"] is False and idle["status"] == "idle"


def test_classify_blocked_summary_distinguishes_blocked_failed_and_waiting():
    # Blocked only when the agent asks the user for a confirmation/approval.
    assert cb.classify_blocked_summary("Needs your confirmation/approval in the agent chat") == "blocked"
    assert cb.classify_blocked_summary("Needs a decision from the user") == "blocked"
    assert cb.classify_blocked_summary("Permission dialog is open in the tab") == "blocked"
    # Failed only when the LLM is gone or the MCP is unavailable.
    assert cb.classify_blocked_summary("LLM unavailable: the model is gone") == "failed"
    assert cb.classify_blocked_summary("MCP is unavailable (connection refused)") == "failed"
    # Sign-in, drafts, timeouts and page errors are neither blocked nor failed.
    assert cb.classify_blocked_summary("Tab 'agent_web:hermes' is not signed in (sign-in page).") == "waiting"
    assert cb.classify_blocked_summary("composer_not_empty: composer already has a draft") == "waiting"
    assert cb.classify_blocked_summary("timeout: no complete answer within 300 s") == "waiting"
    assert cb.classify_blocked_summary("bridge_not_ready: page loading") == "waiting"
    assert cb.classify_blocked_summary("") == "blocked"


# ---------------------------------------------------------------------------
# Bridge actions
# ---------------------------------------------------------------------------

def test_snapshot_contains_workspace_chat_block(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    app = FakeWorkspaceApp(cfg)
    fake_hub = FakeHub()
    monkeypatch.setattr(tc, "get_hub", lambda: fake_hub)
    bridge = cb.CockpitBridge(app)
    snap = bridge.build_state_snapshot()
    ws = snap["workspace_chat"]
    assert [a["label"] for a in ws["agents"]] == ["Buffy", "Hermes", "Agent Zero"]
    assert ws["manager"]["label"] == "Hermes"
    assert ws["manager"]["busy"] is True and ws["manager"]["status"] == "working"
    assert ws["active_agent_target"] == "agent_web:hermes"
    assert "manager_figure" not in ws
    assert ws["tab_control_enabled"] is True
    assert ws["done_retention_days"] == 30
    hermes = next(a for a in ws["agents"] if a["label"] == "Hermes")
    assert hermes["busy"] is True and hermes["opened"] is True
    assert {a["label"]: a["figure"] for a in ws["agents"]} == {
        "Buffy": "buffy", "Hermes": "hermes", "Agent Zero": "agent_zero",
    }
    assert ws["figures"] == {"buffy": True, "hermes": True, "agent_zero": True}


def test_workspace_chat_send_uses_tab_control_without_switching(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    app = FakeWorkspaceApp(cfg)
    fake_hub = FakeHub()
    monkeypatch.setattr(tc, "get_hub", lambda: fake_hub)
    bridge = cb.CockpitBridge(app)
    resp = bridge.handle_message({
        "id": 1,
        "action": "workspace_chat_send",
        "params": {"target": "agent_web:hermes", "prompt": "Check the board"},
    })
    assert resp["ok"] is True
    assert resp["data"]["sent"] is True
    assert resp["data"]["mode"] == "tab_control"
    assert "state" not in resp["data"]
    assert resp["data"]["workspace_chat"]["manager"]["label"] == "Hermes"
    assert app.prepared == ["agent_web:hermes"]
    assert fake_hub.sent == [{"target": "agent_web:hermes", "prompt": "Check the board", "wait": False, "switch_tab": False}]

    fake_hub.send_result = {"status": "error", "error": "Tab 'agent_web:hermes' is not signed in."}
    bad = bridge.handle_message({
        "id": 2,
        "action": "workspace_chat_send",
        "params": {"target": "hermes", "prompt": "Hello"},
    })
    assert bad["ok"] is False
    assert "not signed in" in bad["error"]


def test_workspace_chat_read_returns_live_turns_and_workspace_state(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    app = FakeWorkspaceApp(cfg)
    fake_hub = FakeHub()
    monkeypatch.setattr(tc, "get_hub", lambda: fake_hub)
    bridge = cb.CockpitBridge(app)
    deadline = time.monotonic() + 2.0
    last = None
    while time.monotonic() < deadline:
        resp = bridge.handle_message({
            "id": 3,
            "action": "workspace_chat_read",
            "params": {"target": "agent_web:hermes", "last_n": 6},
        })
        assert resp["ok"] is True
        last = resp["data"]
        if last["chat"].get("status") == "success":
            break
        time.sleep(0.05)
    assert last is not None
    assert last["chat"]["status"] == "success"
    assert [(t["role"], t["text"]) for t in last["chat"]["turns"]] == [
        ("user", "Status?"),
        ("assistant", "All tasks queued."),
    ]
    assert last["workspace_chat"]["manager"]["label"] == "Hermes"
    assert fake_hub.transcript_calls
    assert fake_hub.transcript_calls[-1]["target"] == "agent_web:hermes"


def test_workspace_chat_read_fails_cleanly_when_tab_control_disabled(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    cfg["modules"]["tab_control"]["enabled"] = False
    app = FakeWorkspaceApp(cfg)
    fake_hub = FakeHub()
    monkeypatch.setattr(tc, "get_hub", lambda: fake_hub)
    bridge = cb.CockpitBridge(app)
    resp = bridge.handle_message({
        "id": 4,
        "action": "workspace_chat_read",
        "params": {"target": "agent_web:hermes"},
    })
    assert resp["ok"] is True
    assert resp["data"]["chat"]["error_code"] == "tab_control_disabled"
    assert fake_hub.transcript_calls == []


def test_workspace_ui_save_persists_figure_toggle_and_agent(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    app = FakeWorkspaceApp(cfg)
    fake_hub = FakeHub()
    monkeypatch.setattr(tc, "get_hub", lambda: fake_hub)
    bridge = cb.CockpitBridge(app)
    resp = bridge.handle_message({
        "id": 5,
        "action": "workspace_ui_save",
        "params": {"figure": "hermes", "visible": False, "selected_agent": "agent-zero"},
    })
    assert resp["ok"] is True
    ws = resp["data"]["state"]["workspace_chat"]
    assert ws["figures"]["hermes"] is False
    assert "manager_figure" not in ws
    assert ws["selected"] == "agent_web:agent-zero"
    saved = config.load_config()
    assert "manager_figure" not in saved["workspace_ui"]
    assert saved["workspace_ui"]["figures"]["hermes"] is False
    assert saved["workspace_ui"]["selected_agent"] == "agent_web:agent-zero"


def test_workspace_ui_save_per_figure_toggles(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    app = FakeWorkspaceApp(cfg)
    monkeypatch.setattr(tc, "get_hub", lambda: FakeHub())
    bridge = cb.CockpitBridge(app)
    resp = bridge.handle_message({
        "id": 51,
        "action": "workspace_ui_save",
        "params": {"figure": "buffy", "visible": False},
    })
    assert resp["ok"] is True
    ws = resp["data"]["state"]["workspace_chat"]
    assert ws["figures"] == {"buffy": False, "hermes": True, "agent_zero": True}
    resp2 = bridge.handle_message({
        "id": 52,
        "action": "workspace_ui_save",
        "params": {"figure": "agent_zero", "visible": False},
    })
    ws2 = resp2["data"]["state"]["workspace_chat"]
    assert ws2["figures"] == {"buffy": False, "hermes": True, "agent_zero": False}
    saved = config.load_config()
    assert saved["workspace_ui"]["figures"] == {"buffy": False, "hermes": True, "agent_zero": False}


def test_workspace_chat_send_detects_unsupported_page_and_reload_recovers(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    app = FakeWorkspaceApp(cfg)
    fake_hub = FakeHub()
    fake_hub.heal_clear = "in_flight"
    monkeypatch.setattr(tc, "get_hub", lambda: fake_hub)
    bridge = cb.CockpitBridge(app)
    bridge._ws_reader_state("agent_web:hermes")["latest"] = {
        "status": "unknown", "error_code": "unsupported_page",
        "error": "The page layout is not supported.", "fetched_at": int(time.time()),
    }
    resp = bridge.handle_message({
        "id": 53,
        "action": "workspace_chat_send",
        "params": {"target": "agent_web:hermes", "prompt": "Are you there?"},
    })
    assert resp["ok"] is True
    data = resp["data"]
    assert data["sent"] is False and data["queued"] is False
    assert data["needs_reload"] is True
    assert "Reload the tab" in data["hint"]
    assert fake_hub.sent == []
    reload_resp = bridge.handle_message({
        "id": 54,
        "action": "workspace_chat_reload",
        "params": {"target": "agent_web:hermes"},
    })
    assert reload_resp["ok"] is True
    assert reload_resp["data"]["reloaded"] is True
    assert fake_hub.heal_calls[-1] == {"target": "agent_web:hermes", "force": True, "reload": True}
    assert bridge._ws_reader_state("agent_web:hermes")["latest"] is None


def test_workspace_chat_open_switches_to_agent_or_buffy_tab(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    app = FakeWorkspaceApp(cfg)
    bridge = cb.CockpitBridge(app)
    monkeypatch.setattr(tc, "get_hub", lambda: FakeHub())
    resp = bridge.handle_message({
        "id": 6,
        "action": "workspace_chat_open",
        "params": {"target": "hermes"},
    })
    assert resp["ok"] is True
    assert app.opened_agents == ["hermes"]
    resp2 = bridge.handle_message({
        "id": 7,
        "action": "workspace_chat_open",
        "params": {"target": "buffy_web"},
    })
    assert resp2["ok"] is True
    assert app.selected_tabs == ["Buffy"]


# ---------------------------------------------------------------------------
# Tab control transcript bridge
# ---------------------------------------------------------------------------

class _TranscriptHost:
    def __init__(self, hub, *, supported=True):
        self.hub = hub
        self.doc = "a1b2c3d4e5f60708"
        self.supported = supported
        self.commands = []
        self.target = "agent_web:hermes"

    def describe_tabs(self):
        return [{"target": self.target, "provider": "Agent Hub: Hermes", "enabled": True, "opened": True}]

    def resolve_target(self, target):
        if target == self.target:
            return target, ""
        return None, "Tab not configured."

    def prepare_tab(self, target, switch_tab, timeout):
        return True, ""

    def nav_generation(self, target):
        return 1

    def insert_text(self, target, text, timeout, gen=None, deadline=None):
        return True

    def current_url(self, target):
        return "http://127.0.0.1:9120/"

    def _emit(self, event, delay=0.01):
        event = dict(event, type="df_tab", v=1, doc=self.doc)
        timer = threading.Timer(delay, self.hub.on_bridge_event, (self.target, event))
        timer.daemon = True
        timer.start()

    def bridge_command(self, target, command, gen=None, deadline=None):
        self.commands.append(dict(command))
        op, rid = command.get("op"), command.get("rid")
        if op == "ping":
            self._emit({"ev": "state", "busy": False, "login": False, "composer": True})
        elif op == "transcript":
            self._emit({
                "ev": "snapshot",
                "rid": rid,
                "turns": [{"role": "user", "text": "hi\x00 there\u202e"}, {"role": "assistant", "text": "hello"}],
                "supported": self.supported,
                "busy": False,
                "title": "Workspace chat",
                "assistant_count": 1,
                "user_count": 1,
            })
        return True


def test_tab_transcript_reads_user_and_assistant_turns(monkeypatch):
    for name, val in (("READY_TIMEOUT_S", 2.0), ("READ_TIMEOUT_S", 1.5), ("STEP_TIMEOUT_S", 2.0)):
        monkeypatch.setattr(tc, name, val)
    hub = tc.TabControlHub()
    host = _TranscriptHost(hub)
    hub.attach_host(host)
    res = hub.tab_transcript("agent_web:hermes", last_n=5)
    assert res["status"] == "success"
    assert [t["role"] for t in res["turns"]] == ["user", "assistant"]
    assert res["turns"][0]["text"] == "hi there"
    assert res["turns"][0]["untrusted"] is True
    transcript_cmds = [c for c in host.commands if c.get("op") == "transcript"]
    assert transcript_cmds and transcript_cmds[-1]["n"] == 5
    assert transcript_cmds[-1]["doc"] == host.doc


def test_tab_send_queues_while_busy_and_heals_stale_state(monkeypatch):
    hub = tc.TabControlHub()
    host = _TranscriptHost(hub)
    reloads = []
    host.reload_tab = lambda target: reloads.append(target) or True
    hub.attach_host(host)
    ch = hub.channel("agent_web:hermes")
    ch.state = "busy"
    ch.ready = True
    submitted = []
    ch.submit = lambda req: submitted.append(req)
    res = hub.tab_send("agent_web:hermes", "wait for me", wait=False, switch_tab=False, origin="workspace_chat")
    assert res["status"] == "pending"
    assert res["queued"] is True
    assert res["queue_position"] >= 1
    assert submitted and submitted[0].origin == "workspace_chat"

    # Stale in-flight request (older than STALE_IN_FLIGHT_S) is cleared by tabs_list.
    stale_req = tc.TabRequest("r-stale", "agent_web:hermes", "old", 60, False, origin="workspace_chat")
    stale_req.created_mono = time.monotonic() - (tc.STALE_IN_FLIGHT_S + 5)
    ch.current = stale_req
    tabs = hub.tabs_list()["tabs"]
    assert ch.current is None
    assert ch.state == "idle"
    assert stale_req.done.is_set() and stale_req.error_code == "stale_in_flight"
    assert "stale_in_flight" not in tabs[0]
    # Orphaned busy state with a stale last_activity is also cleared.
    ch2 = hub.channel("agent_web:hermes")
    ch2.state = "busy"
    ch2.current = None
    ch2.last_activity = time.time() - (tc.STALE_BUSY_S + 5)
    hub.tabs_list()
    assert ch2.state == "idle"
    # Reload clears the current request and asks the host to reload the tab.
    req = tc.TabRequest("r-live", "agent_web:hermes", "working", 60, False, origin="workspace_chat")
    ch.current = req
    healed = hub.heal_tab("agent_web:hermes", force=True, reload=True)
    assert healed["reloaded"] is True
    assert reloads == ["agent_web:hermes"]
    assert ch.current is None and req.error_code == "stale_in_flight"
    assert req.done.is_set()


def test_tab_transcript_unsupported_page_returns_unknown(monkeypatch):
    for name, val in (("READY_TIMEOUT_S", 2.0), ("READ_TIMEOUT_S", 1.5), ("STEP_TIMEOUT_S", 2.0)):
        monkeypatch.setattr(tc, name, val)
    hub = tc.TabControlHub()
    host = _TranscriptHost(hub, supported=False)
    hub.attach_host(host)
    res = hub.tab_transcript("agent_web:hermes", last_n=5)
    assert res["status"] == "unknown"
    assert res["error_code"] == "unsupported_page"


def test_kanban_move_action_updates_status(isolated_ws_cfg, monkeypatch):
    cfg, _ = isolated_ws_cfg
    app = FakeWorkspaceApp(cfg)
    import modules.tasks_kanban as tk

    calls = []

    def fake_update(**kwargs):
        calls.append(kwargs)
        return {"id": kwargs.get("task_id"), "status": kwargs.get("status")}

    monkeypatch.setattr(tk, "task_update", fake_update)
    monkeypatch.setattr(tk, "task_list", lambda limit=200: [])
    monkeypatch.setattr(tc, "get_hub", lambda: FakeHub())
    bridge = cb.CockpitBridge(app)
    for new_status in ("in_progress", "blocked", "done", "todo"):
        resp = bridge.handle_message({
            "id": 20,
            "action": "kanban_update",
            "params": {"id": 12, "status": new_status},
        })
        assert resp["ok"] is True
        assert calls[-1] == {
            "task_id": 12,
            "status": new_status,
            "title": None,
            "description": None,
            "priority": None,
            "target": None,
            "result_summary": None,
            "artifact_path": None,
        }
    assert [c["status"] for c in calls] == ["in_progress", "blocked", "done", "todo"]


def test_discard_chat_task_removes_unfinished_workspace_card(tmp_path, monkeypatch):
    import modules.tasks_kanban as tk

    monkeypatch.setattr(tk, "DB_PATH", tmp_path / "tasks.db")
    tk._schema_ready_paths.clear()
    monkeypatch.setattr(tk, "notify_changed", lambda: None)
    task = tk.record_chat_task_started(
        target="agent_web:hermes", prompt="Hello", source="tab_control",
        request_id="r-ws-1", status="in_progress", result_summary="Running in chat window…",
    )
    assert tk.discard_chat_task("r-ws-1") is True
    rows = [t for t in tk.task_list(limit=50) if t.get("request_id") == "r-ws-1"]
    assert rows == []
    done = tk.record_chat_task_started(
        target="agent_web:hermes", prompt="Done", source="tab_control",
        request_id="r-ws-done", status="todo", result_summary="",
    )
    tk.record_chat_task_finished(request_id="r-ws-done", status="done", target="agent_web:hermes",
                                 prompt="Done", answer_text="Finished", source="tab_control")
    assert tk.discard_chat_task("r-ws-done") is False
    rows2 = [t for t in tk.task_list(limit=50) if t.get("request_id") == "r-ws-done"]
    assert rows2 and rows2[0]["status"] == "done"


def test_bridge_script_has_transcript_op_and_workspace_ui_assets():
    script = tc.build_bridge_script({}, origin="http://127.0.0.1:9120")
    assert "op === 'transcript'" in script
    assert "collectTurns" in script
    assert "turns: tout" in script
    app_js = (SRC_DIR / "assets" / "cockpit_ui" / "app.js").read_text(encoding="utf-8")
    css = (SRC_DIR / "assets" / "cockpit_ui" / "styles.css").read_text(encoding="utf-8")
    for marker in (
        "workspace_chat_read",
        "workspace_chat_send",
        "workspace_chat_open",
        "workspace_chat_reload",
        "ws-chat-agent",
        "drawPixelBuffy",
        "drawPixelHermes",
        "drawPixelAgentZero",
        "drawPixelFigure",
        "figureKeyForAgent",
        "isFigureOn",
        "ws-figure-toggles",
        "ws-reload-hint",
        "ws-reload-tab",
        "Reload tab",
        "needs_reload",
        "queued\\u2026",
        "ws-figure-toggle",
        "renderWorkspaceChatPanel",
        "kb-open-chat",
        "kb-drag-handle",
        "kb-drag-ghost",
        "beginTaskDrag",
        "updateTaskDrag",
        "finishTaskDrag",
        "moveTaskToColumn",
        '"kanban_update"',
        "is-drop-target",
        "describeTaskForBoard",
        "task-${esc(info.key)}",
        "status-badge st-${esc(info.key)}",
        "const FIGURE_ORDER = [\"buffy\", \"hermes\", \"agent_zero\"]",
        'label: "Working"',
        'label: "Queued"',
        'key: "blocked"',
        'key: "failed"',
        "DONE_PAGE_SIZE = 10",
        "kb-done-prev",
        "kb-done-next",
        "kb-done-retention",
        "data-action=\"kb-move\" data-id=\"${t.id}\" data-status=\"in_progress\">${c.id === \"blocked\" ? \"Working\" : \"Doing\"}",
    ):
        assert marker in app_js, marker
    assert "drawPixelManager" not in app_js
    assert "border-left-color:${esc(ag.color)}" not in app_js
    assert "ws-figure-wrap" not in app_js
    assert "Mammoth <span class=\"ws-figure-tag\">Manager" not in app_js
    assert "manager_figure" not in app_js
    assert 'value: "mammouth_web"' not in app_js.split("function chatTargetOptions", 1)[1].split("function splitCardPromptAndOutput", 1)[0]
    for marker in (
        ".workspace-layout",
        ".ws-chat",
        ".ws-pixel-figure",
        ".agent-badge",
        ".status-badge.st-working",
        ".status-badge.st-waiting",
        ".status-badge.st-blocked",
        ".status-badge.st-failed",
        ".kanban-card.task-working",
        ".kanban-card.task-blocked",
        ".board-legend",
        ".kb-drag-ghost",
        ".kanban-col.is-drop-target",
        "#view-container:has(.workspace-layout)",
        ".ws-agent-figure",
        ".ws-figure-toggles",
        ".ws-figure-chip",
        ".ws-reload-hint",
        ".agent-figure-mini",
        ".ws-card-figure",
        ".kb-pager",
        ".kb-retention-select",
    ):
        assert marker in css, marker
    gui_src = (SRC_DIR / "gui.py").read_text(encoding="utf-8")
    assert "discard_chat_task" in gui_src
    assert 'origin == "workspace_chat"' in gui_src
    assert "def reload_tab" in gui_src


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
