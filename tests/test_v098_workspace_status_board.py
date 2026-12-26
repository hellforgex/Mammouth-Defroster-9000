"""Focused tests for Workspace agent-list cleanup, working/queued/blocked/failed statuses,
done-card pagination and configurable done-card retention (v0.9.8)."""

import copy
import json
import sys
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import gui  # noqa: E402
import modules.tab_control as tc  # noqa: E402
from modules import cockpit_bridge as cb  # noqa: E402
from modules import tasks_kanban as kanban  # noqa: E402

DOC = "a1b2c3d4e5f60708"


class FakeApp:
    def __init__(self, cfg):
        self.config_data = cfg
        self._BUILTIN_WEB_APPS = {"Buffy": ("buffy", "https://freebuff.com/?mode=buffy")}
        self.server_start_time = None
        self.is_server_running = False
        self._log = lambda *a, **k: None

    def _hidden_shortcuts(self):
        return set()

    def _resolve_connector_mcp_url(self):
        return "http://127.0.0.1:8742/mcp", False

    def _calculate_active_endpoint_url(self):
        return "http://127.0.0.1:8742/mcp"

    def _load_hosts_file(self):
        return {}


def _cfg_with_agents(agent_hub_agents=None, *, enabled=True):
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["server"]["port"] = 8742
    cfg["server"]["api_token"] = "mc_status_test_token_1234567890"
    cfg["server"]["modern_ui"] = True
    cfg["modules"]["tab_control"]["enabled"] = True
    if agent_hub_agents is None:
        agent_hub_agents = [
            {"id": "hermes", "type": "agent", "name": "Hermes", "url": "http://127.0.0.1:9120", "enabled": True},
            {"id": "agent-zero", "type": "agent", "name": "Agent Zero", "url": "http://192.168.1.10:8766/", "enabled": True},
        ]
    cfg["agent_hub"] = {"enabled": enabled, "active": "hermes", "agents": agent_hub_agents}
    return cfg


# ---------------------------------------------------------------------------
# Workspace agent hub list: only Buffy, Hermes and Agent Zero
# ---------------------------------------------------------------------------

def test_workspace_agents_only_keep_buffy_hermes_and_agent_zero():
    cfg = _cfg_with_agents([
        {"id": "hermes", "type": "agent", "name": "Hermes", "url": "http://127.0.0.1:9120", "enabled": True},
        {"id": "agent-zero", "type": "agent", "name": "Agent Zero", "url": "http://192.168.1.10:8766/", "enabled": True},
        {"id": "mammouth", "type": "agent", "name": "Mammouth", "url": "http://127.0.0.1:9200", "enabled": True},
        {"id": "chatgpt", "type": "agent", "name": "ChatGPT", "url": "http://127.0.0.1:9201", "enabled": True},
        {"id": "gemini", "type": "agent", "name": "Gemini", "url": "http://127.0.0.1:9202", "enabled": True},
    ])
    agents = cb._workspace_agents_from_cfg(cfg, FakeApp(cfg))
    assert [a["label"] for a in agents] == ["Buffy", "Hermes", "Agent Zero"]
    assert [a["target"] for a in agents] == ["buffy_web", "agent_web:hermes", "agent_web:agent-zero"]
    # Mammouth and the other chat tabs stay as normal app tabs, not workspace agents.
    assert cb.figure_key_for_agent("mammouth", "Mammouth") == ""
    assert cb.figure_key_for_agent("chatgpt", "ChatGPT") == ""
    assert cb.figure_key_for_agent("gemini", "Gemini") == ""
    assert cb.WORKSPACE_AGENT_IDS == ("buffy", "hermes", "agent-zero")


def test_workspace_config_lists_buffy_and_only_three_figure_flags():
    ws = config.DEFAULT_CONFIG["workspace_ui"]
    assert ws["agents"] == ["buffy", "hermes", "agent-zero"]
    assert ws["figures"] == {"buffy": True, "hermes": True, "agent_zero": True}
    assert "mammoth" not in ws["figures"]
    assert "manager_figure" not in ws
    assert ws["done_retention_days"] == 30
    # Legacy live config keys are ignored and never re-created.
    flags = cb.normalize_figure_flags({
        "figures": {"mammoth": True, "buffy": False, "hermes": True, "agent_zero": True, "chatgpt": True, "gemini": True},
        "manager_figure": True,
    })
    assert flags == {"buffy": False, "hermes": True, "agent_zero": True}


def test_workspace_agents_show_buffy_even_when_hub_is_off():
    cfg = _cfg_with_agents([], enabled=False)
    agents = cb._workspace_agents_from_cfg(cfg, FakeApp(cfg))
    assert [a["label"] for a in agents] == ["Buffy"]
    assert agents[0]["target"] == "buffy_web"


# ---------------------------------------------------------------------------
# Checkup blocked -> working transition
# ---------------------------------------------------------------------------

class CheckupHost:
    def __init__(self, hub, target="agent_web:hermes"):
        self.hub = hub
        self.target = target
        self.doc = DOC
        self.commands = []
        self.checkups = []
        self.checkup_fn = None

    def _emit(self, event, delay=0.005):
        ev = dict(event, type="df_tab", v=1, doc=self.doc)
        timer = threading.Timer(delay, self.hub.on_bridge_event, (self.target, ev))
        timer.daemon = True
        timer.start()

    def describe_tabs(self):
        return [{"target": self.target, "provider": "Agent Hub: Hermes", "enabled": True, "opened": True}]

    def resolve_target(self, target):
        return (self.target, "") if target == self.target else (None, "Tab not configured.")

    def prepare_tab(self, target, switch_tab, timeout):
        self._emit({"ev": "ready", "busy": False, "login": False, "composer": True})
        return True, ""

    def nav_generation(self, target):
        return 1

    def bridge_command(self, target, command, gen=None, deadline=None):
        self.commands.append(dict(command))
        op, rid = command.get("op"), command.get("rid")
        if op == "ping":
            self._emit({"ev": "state", "busy": False, "login": False, "composer": True})
        elif op == "prepare":
            self._emit({"ev": "prepared", "rid": rid, "ok": True})
        elif op == "submit":
            self._emit({"ev": "submitted", "rid": rid, "ok": True, "confirmed": True})
            self._emit({"ev": "started", "rid": rid}, delay=0.01)
        elif op == "checkup":
            self.checkups.append(dict(command))
            if self.checkup_fn is not None:
                result = self.checkup_fn(len(self.checkups), command)
                if result is not None:
                    self._emit(dict({"ev": "snapshot", "rid": rid}, **result))
        return True

    def insert_text(self, target, text, timeout, gen=None, deadline=None):
        return True

    def current_url(self, target):
        return "http://127.0.0.1:9120/"


def _checkup_payload(*, busy=False, new_assistant=False, needs_confirmation=False, text="", activity_ms=10):
    return {
        "checkup": True,
        "busy": busy,
        "supported": True,
        "new_assistant": new_assistant,
        "needs_confirmation": needs_confirmation,
        "last_text": text,
        "activity_age_ms": activity_ms,
        "title": "Hermes",
    }


@pytest.fixture()
def fast_checkup(monkeypatch):
    monkeypatch.setattr(tc, "MIN_TIMEOUT_S", 0.05)
    monkeypatch.setattr(tc, "DEFAULT_TIMEOUT_S", 0.05)
    monkeypatch.setattr(tc, "READ_TIMEOUT_S", 0.25)
    monkeypatch.setattr(tc, "CHECKUP_INTERVAL_S", 0.08)
    monkeypatch.setattr(tc, "CHECKUP_BLOCKED_INTERVAL_S", 0.06)
    monkeypatch.setattr(tc, "CHECKUP_CONFIRM_DELAY_S", 0.04)


def _new_observer_app(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    app = gui.DefrostrControlCenter.__new__(gui.DefrostrControlCenter)
    app.config_data = copy.deepcopy(config.DEFAULT_CONFIG)
    app._allow_kanban_track_in_tests = True
    return app


def _task_card(request_id):
    rows = [t for t in kanban.task_list(limit=100) if t.get("request_id") == request_id]
    return rows[0] if rows else None


def test_checkup_confirmation_blocks_then_returns_to_working_and_done(tmp_path, monkeypatch, fast_checkup):
    app = _new_observer_app(tmp_path, monkeypatch)
    hub = tc.TabControlHub()
    host = CheckupHost(hub)
    hub.attach_host(host)
    timeline = []

    def observer(phase, req):
        app._on_tab_control_task_event(phase, req)
        card = _task_card("r-confirm")
        timeline.append((phase, card["status"] if card else None, card["result_summary"] if card else ""))

    hub.set_task_observer(observer)

    def checkups(n, _cmd):
        if n == 1:
            return _checkup_payload(busy=True, text="Starting")
        if n in (2, 3):
            return _checkup_payload(needs_confirmation=True, text="Approve the shell command?")
        if n == 4:
            return _checkup_payload(busy=True, text="Approved, running")
        return _checkup_payload(new_assistant=True, text="Ran the command.")

    host.checkup_fn = checkups
    res = hub.tab_send(host.target, "Run command", wait=True, timeout_s=0.1,
                       request_id="r-confirm", origin="workspace_chat")
    assert res["status"] == "success", res
    assert res["answer"]["text"] == "Ran the command."
    assert res["checkup_result"] == "done"
    blocked_steps = [i for i, (phase, _s, _sum) in enumerate(timeline) if phase == "blocked"]
    assert blocked_steps, timeline
    first_blocked = blocked_steps[0]
    # Blocked card exists only because of the confirmation/approval dialog.
    assert timeline[first_blocked][1] == "blocked"
    assert "confirmation" in timeline[first_blocked][2].lower()
    assert cb.classify_blocked_summary(timeline[first_blocked][2]) == "blocked"
    # After the confirmation is given the next checkup moves the card back to in_progress.
    resumed = [i for i in range(first_blocked + 1, len(timeline)) if timeline[i][0] == "checkup"]
    assert resumed, timeline
    assert timeline[resumed[0]][1] == "in_progress"
    assert "Still working" in timeline[resumed[0]][2]
    # Final phase records done (the finished notice runs just after the request wakes).
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and not any(step[0] == "finished" for step in timeline):
        time.sleep(0.01)
    assert any(step[0] == "finished" for step in timeline), timeline
    assert _task_card("r-confirm")["status"] == "done"


def test_blocked_card_can_be_pulled_back_to_in_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    task = kanban.task_create("Needs approval", status="blocked", target="agent_web:hermes",
                              result_summary="Needs your confirmation/approval in the agent chat")
    moved = kanban.task_update(task_id=task["id"], status="in_progress")
    assert moved["status"] == "in_progress"
    assert kanban.task_update(task_id=task["id"], status="blocked")["status"] == "blocked"
    assert kanban.task_update(task_id=task["id"], status="in_progress")["status"] == "in_progress"


def test_workspace_failure_is_failed_only_for_gone_llm_or_unavailable_mcp(tmp_path, monkeypatch):
    app = _new_observer_app(tmp_path, monkeypatch)
    req = SimpleNamespace(id="r-mcp", target="agent_web:hermes", prompt="Hello", origin="workspace_chat",
                          status="error", error_code="page_error",
                          error="MCP server unavailable: connection refused")
    app._on_tab_control_task_event("in_progress", req)
    app._on_tab_control_task_event("finished", req)
    card = _task_card("r-mcp")
    assert card is not None, "LLM/MCP failure must leave a visible failed card"
    assert "MCP server unavailable" in card["result_summary"]
    assert cb.classify_blocked_summary(card["result_summary"]) == "failed"

    req2 = SimpleNamespace(id="r-timeout", target="agent_web:hermes", prompt="Hello", origin="workspace_chat",
                           status="timeout", error_code="timeout",
                           error="Checkup timeout: tab is no longer working and no answer arrived.")
    app._on_tab_control_task_event("in_progress", req2)
    app._on_tab_control_task_event("finished", req2)
    assert _task_card("r-timeout") is None


# ---------------------------------------------------------------------------
# Done-card retention cleanup
# ---------------------------------------------------------------------------

def test_auto_cleanup_removes_only_old_done_cards(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    old_done = kanban.task_create("Old done", status="done")
    recent_done = kanban.task_create("Recent done", status="done")
    old_todo = kanban.task_create("Old todo", status="todo")
    old_blocked = kanban.task_create("Old blocked", status="blocked")
    old_ts = (datetime.now() - timedelta(days=40)).isoformat()
    with kanban._get_db() as conn:
        conn.execute("UPDATE tasks SET updated_at = ? WHERE id IN (?, ?, ?)",
                     (old_ts, old_done["id"], old_todo["id"], old_blocked["id"]))
    assert kanban.normalize_done_retention_days("never") == 0
    assert kanban.normalize_done_retention_days("30") == 30
    with pytest.raises(ValueError):
        kanban.normalize_done_retention_days("abc")
    assert kanban.auto_cleanup_completed(0) == 0
    assert {t["id"] for t in kanban.task_list(limit=50)} == {
        old_done["id"], recent_done["id"], old_todo["id"], old_blocked["id"],
    }
    assert kanban.auto_cleanup_completed(30) == 1
    remaining = {t["id"] for t in kanban.task_list(limit=50)}
    assert old_done["id"] not in remaining
    assert {recent_done["id"], old_todo["id"], old_blocked["id"]} <= remaining


def test_gui_auto_cleanup_uses_configured_retention(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    old_done = kanban.task_create("Old done", status="done")
    with kanban._get_db() as conn:
        conn.execute("UPDATE tasks SET updated_at = ? WHERE id = ?",
                     ((datetime.now() - timedelta(days=10)).isoformat(), old_done["id"]))
    app = gui.DefrostrControlCenter.__new__(gui.DefrostrControlCenter)
    app.config_data = copy.deepcopy(config.DEFAULT_CONFIG)
    app.config_data["workspace_ui"]["done_retention_days"] = 7
    assert app._auto_cleanup_done_cards() == 1
    assert _task_card("") is None
    assert all(t["id"] != old_done["id"] for t in kanban.task_list(limit=50))
    app.config_data["workspace_ui"]["done_retention_days"] = 0
    assert app._auto_cleanup_done_cards() == 0


def test_workspace_ui_save_persists_done_retention(tmp_path, monkeypatch):
    cfg = _cfg_with_agents()
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_path)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None
    bridge = cb.CockpitBridge.__new__(cb.CockpitBridge)
    bridge.app = FakeApp(cfg)
    bridge._cfg = lambda: copy.deepcopy(cfg)
    bridge._workspace_chat_runtime_info = lambda c: {"done_retention_days": c["workspace_ui"].get("done_retention_days")}
    bridge.build_state_snapshot = lambda: {"workspace_chat": bridge._workspace_chat_runtime_info(cfg)}
    res = bridge._act_workspace_ui_save({"done_retention_days": 14})
    assert res["workspace_chat"]["done_retention_days"] == 14
    saved = config.load_config()
    assert saved["workspace_ui"]["done_retention_days"] == 14
    res2 = bridge._act_workspace_ui_save({"done_retention_days": 0})
    assert res2["workspace_chat"]["done_retention_days"] == 0
    assert config.load_config()["workspace_ui"]["done_retention_days"] == 0


def test_done_pagination_and_retention_ui_markers():
    app_js = (SRC_DIR / "assets" / "cockpit_ui" / "app.js").read_text(encoding="utf-8")
    for marker in (
        "DONE_PAGE_SIZE = 10",
        "kbDonePage",
        "kb-done-prev",
        "kb-done-next",
        "newest first",
        "kb-done-retention",
        '[[0, "Never"], [7, "7 days"], [14, "14 days"], [30, "30 days"]]',
        'handleRpcAction("workspace_ui_save", { done_retention_days: days })',
        "const FIGURE_ORDER = [\"buffy\", \"hermes\", \"agent_zero\"]",
    ):
        assert marker in app_js, marker
    gui_src = (SRC_DIR / "gui.py").read_text(encoding="utf-8")
    for marker in ("_schedule_done_card_cleanup", "_auto_cleanup_done_cards", "_done_cleanup_tick",
                   "auto_cleanup_completed(self._done_retention_days())", "phase == \"blocked\""):
        assert marker in gui_src, marker


def test_buffy_label_atomic_chat_task_dedup_and_no_regression(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    assert kanban._format_target_label("buffy_web") == "Buffy"
    # Concurrent starts with the same request_id must create exactly one row.
    barrier = threading.Barrier(4)
    def _start():
        barrier.wait()
        kanban.record_chat_task_started("buffy_web", "Concurrent prompt", request_id="r-race", status="in_progress")
    threads = [threading.Thread(target=_start) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    rows = [t for t in kanban.task_list(limit=50) if t.get("request_id") == "r-race"]
    assert len(rows) == 1
    assert rows[0]["title"].startswith("[Buffy] ")
    # Out-of-order queued event must not regress in_progress -> todo.
    kanban.record_chat_task_started("buffy_web", "Concurrent prompt", request_id="r-race", status="todo", result_summary="Queued")
    card = _task_card("r-race")
    assert card["status"] == "in_progress"
    # Out-of-order queued/in_progress must not regress done -> todo/in_progress.
    kanban.record_chat_task_finished("r-race", status="done", target="buffy_web", answer_text="All set")
    kanban.record_chat_task_started("buffy_web", "Concurrent prompt", request_id="r-race", status="todo", result_summary="Late queue")
    kanban.record_chat_task_started("buffy_web", "Concurrent prompt", request_id="r-race", status="in_progress", result_summary="Late start")
    card = _task_card("r-race")
    assert card["status"] == "done"
    assert card["result_summary"] == "All set"


def test_german_approval_prompt_classifies_as_blocked():
    assert cb.classify_blocked_summary("MyDefrostr Gemini erlauben, powershell exec zu verwenden?") == "blocked"
    assert cb.classify_blocked_summary("Bitte genehmigen oder ablehnen") == "blocked"
    assert cb.classify_blocked_summary("Aktion bestätigen") == "blocked"


def test_inline_approval_text_detection_de_and_en():
    # Representative German and English inline approval prompts.
    gem_188 = (
        "MyDefrostr\n\nGemini erlauben, file replace chunk zu verwenden?\n\n"
        "Wähle aus, ob Gemini in dieser App ohne erneute Nachfrage Aktionen ausführen darf. "
        "Überprüfe die Berechtigungen\n\nNicht zulassen\nEinmal zulassen\nImmer zulassen"
    )
    gem_194 = (
        "MyDefrostr\n\nGemini erlauben, powershell exec zu verwenden?\n\n"
        "Wähle aus, ob Gemini in dieser App ohne erneute Nachfrage Aktionen ausführen darf. "
        "Überprüfe die Berechtigungen\n\nNicht zulassen\nEinmal zulassen\nImmer zulassen"
    )
    en_prompt = (
        "MyDefrostr\nAllow Gemini to use powershell_exec?\n"
        "Choose whether Gemini can take actions without asking.\nDon't allow\nAllow once\nAlways allow"
    )
    assert tc.is_inline_approval_text(gem_188) is True
    assert tc.is_inline_approval_text(gem_194) is True
    assert tc.is_inline_approval_text(en_prompt) is True
    # Normal assistant answers mentioning words like "erlauben" or "allow" must stay done.
    assert tc.is_inline_approval_text("Du kannst das in der Config erlauben und neu starten.") is False
    assert tc.is_inline_approval_text("Allow up to 30 seconds for the render to finish.") is False
    assert tc.is_inline_approval_text("Aktuell sind 2 von 12 Tasks fertig.") is False


def test_inline_approval_events_block_resume_and_finish_done(tmp_path, monkeypatch, fast_checkup):
    app = _new_observer_app(tmp_path, monkeypatch)
    hub = tc.TabControlHub()
    host = CheckupHost(hub, target="gemini_web")
    hub.attach_host(host)
    approval_txt = (
        "MyDefrostr\n\nGemini erlauben, powershell exec zu verwenden?\n\n"
        "Wähle aus, ob Gemini in dieser App ohne erneute Nachfrage Aktionen ausführen darf.\n\n"
        "Nicht zulassen\nEinmal zulassen\nImmer zulassen"
    )
    timeline = []

    def observer(phase, req):
        app._on_tab_control_task_event(phase, req)
        card = _task_card("r-inline-app")
        timeline.append((phase, card["status"] if card else None, card["result_summary"] if card else ""))

    hub.set_task_observer(observer)
    orig_bridge = host.bridge_command

    def bridge_with_approval(target, command, gen=None, deadline=None):
        ok = orig_bridge(target, command, gen=gen, deadline=deadline)
        if command.get("op") == "submit":
            rid = command["rid"]
            # Simulate Gemini showing inline approval card, then user clicking Allow, then final answer.
            host._emit({"ev": "blocked", "rid": rid, "text": approval_txt}, delay=0.02)
            host._emit({"ev": "resumed", "rid": rid}, delay=0.06)
            host._emit({"ev": "done", "rid": rid, "text": "Render läuft wieder (shot_01 fertig)."}, delay=0.10)
        return ok

    host.bridge_command = bridge_with_approval
    res = hub.tab_send("gemini_web", "Status?", wait=True, timeout_s=0.5, request_id="r-inline-app")
    assert res["status"] == "success", res
    assert res["answer"]["text"] == "Render läuft wieder (shot_01 fertig)."
    assert any(p == "blocked" and s == "blocked" for p, s, _ in timeline), timeline
    assert any(p == "in_progress" and s == "in_progress" for p, s, _ in timeline), timeline
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and not any(p == "finished" for p, _, _ in timeline):
        time.sleep(0.01)
    card = _task_card("r-inline-app")
    assert card["status"] == "done"
    assert "shot_01 fertig" in card["result_summary"]


def test_spoofed_done_with_inline_approval_text_stays_blocked(tmp_path, monkeypatch, fast_checkup):
    app = _new_observer_app(tmp_path, monkeypatch)
    hub = tc.TabControlHub()
    host = CheckupHost(hub, target="gemini_web")
    hub.attach_host(host)
    approval_txt = (
        "MyDefrostr\n\nGemini erlauben, file replace chunk zu verwenden?\n\n"
        "Überprüfe die Berechtigungen\n\nNicht zulassen\nEinmal zulassen\nImmer zulassen"
    )
    timeline = []

    def observer(phase, req):
        app._on_tab_control_task_event(phase, req)
        card = _task_card("r-spoof-done")
        timeline.append((phase, card["status"] if card else None))

    hub.set_task_observer(observer)
    orig_bridge = host.bridge_command

    def bridge_with_premature_done(target, command, gen=None, deadline=None):
        ok = orig_bridge(target, command, gen=gen, deadline=deadline)
        if command.get("op") == "submit":
            rid = command["rid"]
            # Even if an older bridge posts ev='done' containing the approval card, Python blocks instead of closing.
            host._emit({"ev": "done", "rid": rid, "text": approval_txt}, delay=0.02)
            host._emit({"ev": "done", "rid": rid, "text": "Patch angewendet."}, delay=0.08)
        return ok

    host.bridge_command = bridge_with_premature_done
    host.checkup_fn = lambda n, cmd: _checkup_payload(needs_confirmation=True, text=approval_txt)
    res = hub.tab_send("gemini_web", "Fix it", wait=True, timeout_s=0.5, request_id="r-spoof-done")
    assert res["status"] == "success", res
    assert res["answer"]["text"] == "Patch angewendet."
    assert any(p == "blocked" and s == "blocked" for p, s in timeline), timeline
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and not any(p == "finished" for p, _ in timeline):
        time.sleep(0.01)
    assert _task_card("r-spoof-done")["status"] == "done"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
