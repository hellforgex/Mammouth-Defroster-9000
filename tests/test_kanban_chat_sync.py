"""Regression tests for token-lean Kanban chat-task tracking and refined CockpitBridge workspace actions."""

import copy
import json
import sqlite3
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import gui  # noqa: E402
from modules import cockpit_bridge, memory, tab_control as tc, tasks_kanban as kanban  # noqa: E402


def test_legacy_tasks_table_migrates_and_board_stays_compact(tmp_path, monkeypatch):
    db_path = tmp_path / "tasks.db"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        conn.execute(
            """
            CREATE TABLE tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT DEFAULT '',
                status TEXT DEFAULT 'todo',
                priority TEXT DEFAULT 'medium',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "INSERT INTO tasks (title, description, status, priority, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("Legacy card", "L" * 8000, "todo", "high", "2026-12-01T10:00:00", "2026-12-01T10:00:00"),
        )

    monkeypatch.setattr(kanban, "DB_PATH", db_path)
    kanban._schema_ready_paths.discard(str(db_path))

    for i in range(25):
        kanban.task_create(f"Bulk item {i}", description=("Big payload " * 600), priority="medium")

    compact_list = kanban.task_board(action="list", limit=50)
    assert len(compact_list) == 26
    wire_bytes = len(json.dumps(compact_list, separators=(",", ":")).encode("utf-8"))
    assert wire_bytes < 8000, f"Compact Kanban list unexpectedly large: {wire_bytes} bytes"
    assert "description" not in compact_list[0]
    assert compact_list[0]["desc_chars"] > 140

    legacy_row = next(r for r in compact_list if r["title"] == "Legacy card")
    full_legacy = kanban.task_board(action="get", task_id=legacy_row["id"])
    assert full_legacy["description"] == "L" * 8000
    assert full_legacy["source"] == "manual"


def test_chat_task_lifecycle_deduplicates_and_tracks_done_and_blocked(tmp_path, monkeypatch):
    db_path = tmp_path / "tasks.db"
    monkeypatch.setattr(kanban, "DB_PATH", db_path)
    kanban._schema_ready_paths.discard(str(db_path))

    events = []
    listener = lambda: events.append(1)
    kanban.register_listener(listener)
    try:
        queued = kanban.record_chat_task_started(
            "chatgpt_web",
            "Analyze architecture and summarize risks",
            source="tab_control",
            request_id="req-101",
            status="todo",
        )
        running = kanban.record_chat_task_started(
            "chatgpt_web",
            "Analyze architecture and summarize risks",
            source="tab_control",
            request_id="req-101",
            status="in_progress",
            result_summary="Running in chat window…",
        )
        assert running["id"] == queued["id"]
        assert running["status"] == "in_progress"

        done_card = kanban.record_chat_task_finished(
            request_id="req-101",
            status="done",
            target="chatgpt_web",
            answer_text="All 3 checks passed without regressions.",
        )
        assert done_card["id"] == queued["id"]
        assert done_card["status"] == "done"
        assert "All 3 checks passed" in done_card["result_summary"]
        assert "--- Output ---" in done_card["description"]

        err_card = kanban.record_chat_task_finished(
            request_id="req-err-1",
            status="blocked",
            target="claude_web",
            prompt="Check production logs",
            error_text="Tab 'claude_web' is not signed in.",
        )
        assert err_card["status"] == "blocked"
        assert "not signed in" in err_card["result_summary"]
        assert "--- Error ---" in err_card["description"]
        assert len(events) >= 4
    finally:
        kanban.unregister_listener(listener)


class _DummyTabHost:
    def __init__(self, hub: tc.TabControlHub):
        self.hub = hub

    def describe_tabs(self):
        return [{"target": "chatgpt_web", "provider": "ChatGPT", "enabled": True, "opened": True}]

    def resolve_target(self, target: str):
        return (target, "") if target == "chatgpt_web" else (None, "unknown")

    def prepare_tab(self, target: str, switch_tab: bool, timeout: float):
        ch = self.hub.channel(target)
        if not ch.ready:
            ch.handle_event({"type": "df_tab", "v": 1, "doc": "a1b2c3d4", "ev": "ready", "busy": False, "login": False, "composer": True})
        return True, ""

    def nav_generation(self, target: str):
        return 1

    def bridge_command(self, target: str, command: dict, gen=None, deadline=None):
        op = command.get("op")
        rid = command.get("rid", "")
        doc = command.get("doc", "a1b2c3d4")

        def _emit():
            if op == "prepare":
                self.hub.on_bridge_event(target, {"type": "df_tab", "v": 1, "doc": doc, "ev": "prepared", "rid": rid, "ok": True})
            elif op == "submit":
                self.hub.on_bridge_event(target, {"type": "df_tab", "v": 1, "doc": doc, "ev": "submitted", "rid": rid, "ok": True, "confirmed": True})
                time.sleep(0.02)
                self.hub.on_bridge_event(target, {"type": "df_tab", "v": 1, "doc": doc, "ev": "done", "rid": rid, "text": "Verified output from ChatGPT"})

        threading.Thread(target=_emit, daemon=True).start()
        return True

    def insert_text(self, target: str, text: str, timeout: float, gen=None, deadline=None):
        return True

    def current_url(self, target: str):
        return "https://chatgpt.com/"


def test_tab_control_hub_auto_updates_kanban_when_observer_attached(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))

    hub = tc.TabControlHub()
    dummy_app = gui.DefrostrControlCenter.__new__(gui.DefrostrControlCenter)
    dummy_app.config_data = copy.deepcopy(config.DEFAULT_CONFIG)
    dummy_app._allow_kanban_track_in_tests = True

    hub.attach_host(_DummyTabHost(hub))
    hub.set_task_observer(dummy_app._on_tab_control_task_event)
    try:
        res = hub.tab_send("chatgpt_web", "Summarize latest test run", wait=True, timeout_s=5, request_id="obs-1")
        assert res["status"] == "success"
        # Wait briefly for worker's finally notification to write completion
        deadline = time.monotonic() + 2.0
        cards = []
        while time.monotonic() < deadline:
            cards = kanban.task_list()
            if cards and cards[0]["status"] == "done":
                break
            time.sleep(0.02)
        assert len(cards) == 1
        assert cards[0]["status"] == "done"
        assert cards[0]["request_id"] == "obs-1"
        assert cards[0]["target"] == "chatgpt_web"
        assert "Verified output from ChatGPT" in cards[0]["result_summary"]
    finally:
        hub.reset()


def test_cockpit_bridge_memory_content_and_kanban_dispatch(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    monkeypatch.setattr(memory, "DB_PATH", tmp_path / "memory.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    memory._schema_ready_paths.discard(str(tmp_path / "memory.db"))

    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["server"]["api_token"] = "mc_test_1234567890abcdef"
    cfg["modules"]["tab_control"]["enabled"] = False
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(cfg), encoding="utf-8")
    monkeypatch.setattr(config, "CONFIG_FILE", cfg_path)
    with config._config_lock:
        config._config_cache = None
        config._config_cache_stamp = None

    memory.memory_save_clean("arch_note", "Full multi-line architectural context", category="design")
    card = kanban.task_create("Run check", description="Verify auth endpoints", priority="high", target="chatgpt_web")

    fake_br = MagicMock()
    fake_br.is_embedded = True
    fake_br.embedded_only = False
    fake_br.send_chat_prompt.return_value = True

    fake_app = SimpleNamespace(
        APP_VERSION="v0.9.7",
        config_data=cfg,
        is_server_running=False,
        server_start_time=None,
        _cockpit_log_ring=[],
        _modern_active_tab="workspace",
        _modern_rail_collapsed=False,
        zen_mode_active=False,
        _resolve_connector_mcp_url=lambda: ("http://127.0.0.1:8742/mcp", False),
        _calculate_active_endpoint_url=lambda: "http://127.0.0.1:8742/mcp",
        _hidden_shortcuts=lambda: set(),
        _BUILTIN_WEB_APPS={},
        _get_active_chat_browser=lambda: fake_br,
        _get_active_chat_tab_key=lambda: "🤖 ChatGPT Web",
        _switch_to_chat_tab=Mock(),
        _refresh_tab_bridges=Mock(),
        _refresh_all_endpoint_labels=Mock(),
        _update_workspace_button_labels=Mock(),
        _load_hosts_file=lambda: {},
        _log=Mock(),
    )
    bridge = cockpit_bridge.CockpitBridge(fake_app)

    snap = bridge.build_state_snapshot()
    assert snap["memory"][0]["content"] == "Full multi-line architectural context"
    assert snap["security"]["auto_track_chat_tasks"] is True
    assert snap["telemetry"]["open_tasks_count"] == 1

    sent = bridge.handle_message({"id": 1, "action": "kanban_send_to_chat", "params": {"id": card["id"]}})
    assert sent["ok"] is True
    assert sent["data"]["sent"] is True
    fake_br.send_chat_prompt.assert_called_once_with("Verify auth endpoints")
    assert kanban.task_get(card["id"])["status"] == "in_progress"

    saved_mem = bridge.handle_message({"id": 2, "action": "kanban_save_to_memory", "params": {"id": card["id"], "key": "task_auth_check"}})
    assert saved_mem["ok"] is True
    assert kanban.task_get(card["id"])["artifact_path"] == "memory:task_auth_check"
    assert "Verify auth endpoints" in memory.memory_recall_clean(key="task_auth_check")["content"]

    mod_toggle = bridge.handle_message({"id": 3, "action": "set_module_enabled", "params": {"module": "tab_control", "enabled": True}})
    assert mod_toggle["ok"] is True
    fake_app._refresh_tab_bridges.assert_called_once()
