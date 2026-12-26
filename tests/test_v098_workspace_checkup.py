"""Focused tests for the Workspace agent-chat 300 s checkup loop (v0.9.8)."""

import copy
import sys
import threading
import time
from pathlib import Path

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


class CheckupHost:
    """Tab host whose page answers prepare/submit and a scripted checkup() callback."""

    def __init__(self, hub, target="agent_web:hermes"):
        self.hub = hub
        self.target = target
        self.doc = DOC
        self.commands = []
        self.checkup_fn = None
        self.checkups = []
        self.inserted = []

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
                    event = {"ev": "snapshot", "rid": rid}
                    event.update(result)
                    self._emit(event)
        return True

    def insert_text(self, target, text, timeout, gen=None, deadline=None):
        self.inserted.append(text)
        return True

    def current_url(self, target):
        return "http://127.0.0.1:9120/"


def _working(text="", activity_ms=100):
    return {"checkup": True, "busy": True, "supported": True, "new_assistant": False,
            "last_text": text, "activity_age_ms": activity_ms, "title": "Hermes"}


def _stopped(text="", activity_ms=600000):
    return {"checkup": True, "busy": False, "supported": True, "new_assistant": False,
            "last_text": text, "activity_age_ms": activity_ms, "title": "Hermes"}


def _answered(text):
    return {"checkup": True, "busy": False, "supported": True, "new_assistant": True,
            "last_text": text, "activity_age_ms": 10, "title": "Hermes"}


@pytest.fixture()
def fast_checkup(monkeypatch):
    monkeypatch.setattr(tc, "MIN_TIMEOUT_S", 0.05)
    monkeypatch.setattr(tc, "DEFAULT_TIMEOUT_S", 0.05)
    monkeypatch.setattr(tc, "READ_TIMEOUT_S", 0.25)
    monkeypatch.setattr(tc, "CHECKUP_INTERVAL_S", 0.12)
    monkeypatch.setattr(tc, "CHECKUP_CONFIRM_DELAY_S", 0.05)


def _hub_with_host():
    hub = tc.TabControlHub()
    host = CheckupHost(hub)
    hub.attach_host(host)
    return hub, host


def _task_card(request_id):
    rows = [t for t in kanban.task_list(limit=100) if t.get("request_id") == request_id]
    return rows[0] if rows else None


def test_checkup_defaults_stay_at_300_seconds():
    assert tc.DEFAULT_TIMEOUT_S == 300
    assert tc.CHECKUP_INTERVAL_S == 300.0


def test_short_explicit_timeout_keeps_old_deadline_behaviour(monkeypatch):
    monkeypatch.setattr(tc, "MIN_TIMEOUT_S", 0.05)
    monkeypatch.setattr(tc, "READ_TIMEOUT_S", 0.25)
    hub, host = _hub_with_host()
    host.checkup_fn = lambda n, cmd: _working("should not be asked")
    res = hub.tab_send(host.target, "Short wait", wait=True, timeout_s=1, origin="workspace_chat")
    assert res["status"] == "error"
    assert res["error_code"] == "timeout"
    assert "within 1 s" in res["error"]
    assert host.checkups == []


def test_checkup_keeps_working_request_running_and_repeats_every_300s(fast_checkup):
    hub, host = _hub_with_host()
    phases = []
    hub.set_task_observer(lambda phase, req: phases.append((phase, req.checkups, req.checkup_result)))

    def fn(n, _cmd):
        if n < 4:
            return _working(f"Working on step {n}")
        return _answered("Final report ready")

    host.checkup_fn = fn
    res = hub.tab_send(host.target, "Long task", wait=True, timeout_s=0.1, origin="workspace_chat")
    assert res["status"] == "success", res
    assert res["answer"]["text"] == "Final report ready"
    assert res["checkup_result"] == "done"
    assert res["checkups"] == 4
    working = [p for p in phases if p[0] == "checkup"]
    assert len(working) == 3
    assert all(p[2] == "working" for p in working)
    assert [p[1] for p in working] == [1, 2, 3]
    # The observer saw the request finish only at the end: it was never reported as failed while working.
    finished = [p for p in phases if p[0] == "finished"]
    assert len(finished) == 1
    first_finished = next(i for i, p in enumerate(phases) if p[0] == "finished")
    assert all(p[0] in ("in_progress", "checkup") for p in phases[:first_finished])
    assert host.checkups and all(c["op"] == "checkup" for c in host.checkups)
    assert all(c.get("base_rid") for c in host.checkups)


def test_checkup_keeps_running_when_only_recent_tab_activity_is_seen(fast_checkup):
    hub, host = _hub_with_host()

    def fn(n, _cmd):
        if n == 1:
            return _stopped("Thinking...", activity_ms=1500)  # no stop button, but the page is still active
        if n == 2:
            return _working("Almost there")
        return _answered("Done after activity")

    host.checkup_fn = fn
    res = hub.tab_send(host.target, "Long task", wait=True, timeout_s=0.1, origin="workspace_chat")
    assert res["status"] == "success", res
    assert res["answer"]["text"] == "Done after activity"
    assert res["checkup_result"] == "done"
    assert res["checkups"] == 3


def test_checkup_returns_answer_when_done_event_was_missed(fast_checkup):
    hub, host = _hub_with_host()
    host.checkup_fn = lambda n, cmd: _answered("Answer recovered by checkup")
    res = hub.tab_send(host.target, "Question", wait=True, timeout_s=0.1, origin="workspace_chat")
    assert res["status"] == "success", res
    assert res["answer"]["text"] == "Answer recovered by checkup"
    assert res["checkup_result"] == "done"
    assert res["checkups"] == 1
    assert any(c["op"] == "unwatch" for c in host.commands)


def test_checkup_marks_timeout_only_after_confirmed_stop_without_answer(fast_checkup):
    hub, host = _hub_with_host()
    phases = []
    hub.set_task_observer(lambda phase, req: phases.append((phase, req)))
    host.checkup_fn = lambda n, cmd: _stopped("Last thing I said before stalling")
    res = hub.tab_send(host.target, "Long task", wait=True, timeout_s=0.1, origin="workspace_chat")
    assert res["status"] == "error"
    assert res["error_code"] == "timeout"
    assert res["checkup_result"] == "stopped"
    assert res["checkups"] == 1
    assert "no longer working" in res["error"]
    assert "prompt was sent" in res["error"]
    # A stop verdict needs two probes (second one confirms the agent is really no longer working).
    assert len(host.checkups) == 2
    # A timeout is neither a confirmation block nor an LLM/MCP failure.
    assert cb.classify_blocked_summary(res["error"]) == "waiting"
    assert all(p[0] != "checkup" for p in phases)
    assert phases[-1][0] == "finished" and phases[-1][1].status == "timeout"
    assert any(c["op"] == "unwatch" for c in host.commands)


def test_checkup_marks_timeout_when_tab_is_genuinely_hung(fast_checkup):
    hub, host = _hub_with_host()
    host.checkup_fn = None  # the page never answers a checkup
    t0 = time.monotonic()
    res = hub.tab_send(host.target, "Long task", wait=True, timeout_s=0.1, origin="workspace_chat")
    elapsed = time.monotonic() - t0
    assert res["status"] == "error"
    assert res["error_code"] == "timeout"
    assert res["checkup_result"] == "hung"
    assert "hung" in res["error"].lower()
    assert len(host.checkups) == 1
    assert elapsed < 2.0
    assert any(c["op"] == "unwatch" for c in host.commands)


def test_checkup_alive_request_is_not_healed_as_stale_in_flight(fast_checkup):
    hub, host = _hub_with_host()
    ch = hub.channel(host.target)
    req = tc.TabRequest("r-alive", host.target, "work", 300, False, origin="workspace_chat")
    req.created_mono = time.monotonic() - (tc.STALE_IN_FLIGHT_S + 30)
    req.keep_alive = True
    req.checkups = 2
    req.checkup_result = "working"
    ch.current = req
    ch.state = "busy"
    assert ch.stale_reason() == ""
    healed = hub.heal_tab(host.target, force=False, reload=False)
    assert healed["cleared"] == ""
    assert ch.current is req and not req.done.is_set()
    tab = next(t for t in hub.tabs_list()["tabs"] if t["target"] == host.target)
    assert tab["in_flight"] == "r-alive"
    assert tab.get("checkup_alive") is True
    assert tab.get("checkups") == 2
    assert "stale_in_flight" not in tab
    # A request that was never checkup-confirmed is still healed as stale.
    req2 = tc.TabRequest("r-old", host.target, "old", 300, False, origin="workspace_chat")
    req2.created_mono = time.monotonic() - (tc.STALE_IN_FLIGHT_S + 30)
    ch.current = req2
    assert ch.stale_reason() == "in_flight"


def test_queue_behaviour_kept_while_tab_busy(fast_checkup):
    hub, host = _hub_with_host()

    def fn(n, _cmd):
        if n == 1:
            return _working("First task in progress")
        if n == 2:
            return _answered("First answer")
        return _answered("Second answer")

    host.checkup_fn = fn
    first = hub.tab_send(host.target, "First", wait=False, timeout_s=0.1, origin="workspace_chat")
    second = hub.tab_send(host.target, "Second", wait=False, timeout_s=3, origin="workspace_chat")
    assert first["status"] == "pending"
    assert second["status"] == "pending" and second["queued"] is True
    assert second["queue_position"] >= 2
    done_first = hub.tab_wait_response(request_id=first["request_id"], timeout_s=3)
    done_second = hub.tab_wait_response(request_id=second["request_id"], timeout_s=3)
    assert done_first["status"] == "success", done_first
    assert done_first["answer"]["text"] == "First answer"
    assert done_second["status"] == "success", done_second
    assert done_second["answer"]["text"] == "Second answer"
    assert host.inserted == ["First", "Second"]


def test_workspace_observer_keeps_card_running_on_checkup(tmp_path, monkeypatch):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    app = gui.DefrostrControlCenter.__new__(gui.DefrostrControlCenter)
    app.config_data = copy.deepcopy(config.DEFAULT_CONFIG)
    app._allow_kanban_track_in_tests = True
    req = tc.TabRequest("r-ws-check", "agent_web:hermes", "Long task", 300, False, origin="workspace_chat")
    app._on_tab_control_task_event("queued", req)
    card = _task_card("r-ws-check")
    assert card and card["status"] == "todo"
    assert "Queued" in card["result_summary"]
    app._on_tab_control_task_event("in_progress", req)
    card = _task_card("r-ws-check")
    assert card and card["status"] == "in_progress"
    req.checkups = 1
    req.checkup_result = "working"
    req.keep_alive = True
    req.last_said = "Checking the repository now"
    app._on_tab_control_task_event("checkup", req)
    card = _task_card("r-ws-check")
    assert card["status"] == "in_progress"
    assert "Still working" in card["result_summary"]
    assert "checkup #1" in card["result_summary"]
    assert "Checking the repository" in card["result_summary"]
    assert not any(t["status"] == "blocked" for t in kanban.task_list(limit=100))
    req.finish("done", answer={"text": "All done", "chars": 7})
    app._on_tab_control_task_event("finished", req)
    card = _task_card("r-ws-check")
    assert card["status"] == "done"


def test_kanban_task_is_blocked_only_after_confirmed_checkup_stop(tmp_path, monkeypatch, fast_checkup):
    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))
    app = gui.DefrostrControlCenter.__new__(gui.DefrostrControlCenter)
    app.config_data = copy.deepcopy(config.DEFAULT_CONFIG)
    app._allow_kanban_track_in_tests = True
    hub, host = _hub_with_host()
    timeline = []

    def observer(phase, req):
        app._on_tab_control_task_event(phase, req)
        card = _task_card("r-kb-check")
        timeline.append((phase, card["status"] if card else None, card["result_summary"] if card else ""))

    hub.set_task_observer(observer)
    host.checkup_fn = lambda n, cmd: _working("Still working on it") if n == 1 else _stopped("Stalled")
    res = hub.tab_send(host.target, "Kanban task", wait=True, timeout_s=0.1, request_id="r-kb-check")
    assert res["error_code"] == "timeout"
    checkups = [t for t in timeline if t[0] == "checkup"]
    assert checkups and checkups[0][1] == "in_progress"
    assert "Still working" in checkups[0][2]
    # No blocked row existed before the final confirmed-stop phase.
    before_finish = [t for t in timeline if t[0] != "finished"]
    assert all(status != "blocked" for _phase, status, _summary in before_finish)
    deadline = time.monotonic() + 2.0
    card = _task_card("r-kb-check")
    while time.monotonic() < deadline and (card is None or card["status"] != "blocked"):
        time.sleep(0.02)
        card = _task_card("r-kb-check")
    assert card["status"] == "blocked"
    assert "no longer working" in card["result_summary"]
    # Timeout on a stopped agent is not the 'failed' category (that is only LLM gone / MCP unavailable).
    assert cb.classify_blocked_summary(card["result_summary"]) == "waiting"


def test_checkup_bridge_script_and_workspace_ui_markers():
    script = tc.build_bridge_script({}, origin="http://127.0.0.1:9120")
    for marker in ("op === 'checkup'", "baselines[c.base_rid || rid]", "new_assistant", "needs_confirmation", "approvalNeeded", "activity_age_ms", "last_text", "lastActivityAt", "noteChatActivity", "delete baselines[rid]"):
        assert marker in script, marker
    app_js = (SRC_DIR / "assets" / "cockpit_ui" / "app.js").read_text(encoding="utf-8")
    for marker in ("stillActive", r"working\u2026", "ws-reload-tab", "Reload tab", "workspace_chat_read"):
        assert marker in app_js, marker
    gui_src = (SRC_DIR / "gui.py").read_text(encoding="utf-8")
    assert 'phase == "checkup"' in gui_src
    assert "Still working (checkup #" in gui_src


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
