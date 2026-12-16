"""Tests for Defrostr v0.9.3 chat tab control (tabs_list, tab_send, tab_wait_response, tab_read, broadcast, relay):
- core queueing (one in-flight prompt per tab), idempotent request ids, timeouts (never hang)
- logged-out tabs fail fast with a clear error; no host (headless) fails closed
- untrusted page text: size cap, control characters removed, marked as tab output
- bridge message origin check (exact scheme/host/port of the tab's start page)
- MCP registration (opt-in module), async module gate, bearer auth in front of the tools
"""

import asyncio
import copy
import json
import sys
import threading
import time
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import modules.tab_control as tc  # noqa: E402


# ---------------------------------------------------------------------------
# Fake host + fake page (simulates the bridge's asynchronous events)
# ---------------------------------------------------------------------------

class FakePage:
    def __init__(self, login=False, answer="Hello from the tab", never_done=False, history=None,
                 url="https://chat.example/", fail_prepare=None):
        self.login = login
        self.answer = answer
        self.never_done = never_done
        self.history = list(history or [])
        self.url = url
        self.fail_prepare = fail_prepare
        self.submitted_texts = []
        self.doc = "d0c" + uuid.uuid4().hex[:13]   # document id the bridge would report
        self.gen = 1                                # host navigation generation


class FakeHost:
    def __init__(self, hub):
        self.hub = hub
        self.pages = {}
        self.opened = set()
        self.commands = []
        self.inserted = []
        self.inflight = 0
        self.max_inflight = 0
        self.order = []
        self._lock = threading.Lock()

    def add(self, target, **kw):
        self.pages[target] = FakePage(**kw)
        return self.pages[target]

    def _emit(self, target, event, delay=0.01):
        page = self.pages.get(target)
        event = dict(event, type="df_tab", v=1, doc=page.doc if page else "")
        t = threading.Timer(delay, self.hub.on_bridge_event, (target, event))
        t.daemon = True
        t.start()

    # --- TabHost protocol ---
    def describe_tabs(self):
        return [{"target": t, "provider": t, "enabled": True, "opened": t in self.opened} for t in self.pages]

    def resolve_target(self, target):
        if target == "agent_web":
            return ("agent_web:alpha", "") if "agent_web:alpha" in self.pages else (None, "No agent configured.")
        if target in self.pages:
            return target, ""
        return None, f"Tab '{target}' is not configured."

    def prepare_tab(self, target, switch_tab, timeout):
        page = self.pages[target]
        self.opened.add(target)
        self._emit(target, {"ev": "ready", "busy": False, "login": page.login, "composer": not page.login})
        return True, ""

    def nav_generation(self, target):
        page = self.pages.get(target)
        return page.gen if page else None

    def bridge_command(self, target, command, gen=None, deadline=None):
        page = self.pages.get(target)
        if page is None:
            return False
        if gen is not None and gen != page.gen:
            return False
        if deadline is not None and time.monotonic() > deadline:
            return False
        self.commands.append((target, dict(command)))
        op, rid = command.get("op"), command.get("rid")
        if op == "ping":
            self._emit(target, {"ev": "state", "busy": False, "login": page.login, "composer": not page.login})
        elif op == "prepare":
            if page.login:
                self._emit(target, {"ev": "prepared", "rid": rid, "ok": False, "reason": "login_required"})
            elif page.fail_prepare:
                self._emit(target, {"ev": "prepared", "rid": rid, "ok": False, "reason": page.fail_prepare})
            else:
                self._emit(target, {"ev": "prepared", "rid": rid, "ok": True})
        elif op == "submit":
            with self._lock:
                self.inflight += 1
                self.max_inflight = max(self.max_inflight, self.inflight)
                self.order.append(command.get("text"))
            page.submitted_texts.append(command.get("text"))
            self._emit(target, {"ev": "submitted", "rid": rid, "ok": True, "confirmed": True})
            self._emit(target, {"ev": "started", "rid": rid}, delay=0.02)
            if not page.never_done:
                def _done():
                    with self._lock:
                        self.inflight -= 1
                    page.history.append(page.answer)
                    self.hub.on_bridge_event(target, {"type": "df_tab", "v": 1, "doc": page.doc, "ev": "done", "rid": rid,
                                                      "text": page.answer, "title": "Conversation"})
                timer = threading.Timer(0.08, _done)
                timer.daemon = True
                timer.start()
        elif op == "snapshot":
            n = int(command.get("n") or 1)
            self._emit(target, {"ev": "snapshot", "rid": rid, "messages": page.history[-n:], "title": "Conv <b>", "busy": False})
        return True

    def insert_text(self, target, text, timeout, gen=None, deadline=None):
        page = self.pages.get(target)
        if page is None or (gen is not None and gen != page.gen):
            return False
        self.inserted.append((target, text))
        return True

    def current_url(self, target):
        page = self.pages.get(target)
        return page.url if page else ""


class _FastTimeouts(unittest.TestCase):
    def setUp(self):
        for name, val in (("READY_TIMEOUT_S", 2.0), ("STEP_TIMEOUT_S", 2.0), ("BUSY_WAIT_S", 1.0), ("READ_TIMEOUT_S", 1.5)):
            p = patch.object(tc, name, val)
            p.start()
            self.addCleanup(p.stop)
        self.hub = tc.TabControlHub()
        self.host = FakeHost(self.hub)
        self.hub.attach_host(self.host)


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

class TestHelpers(unittest.TestCase):
    def test_normalize_target(self):
        for ok in ("chatgpt_web", "CLAUDE_WEB", " gemini_web ", "mammouth_web", "agent_web", "agent_web:hermes", "agent_web:my-agent_2"):
            clean, err = tc.normalize_target(ok)
            self.assertIsNotNone(clean, ok)
            self.assertEqual(err, "")
        for bad in ("", None, "powershell", "agent_web:", "agent_web:Bad Id", "agent_web:../x", "chatgpt_web;rm"):
            clean, err = tc.normalize_target(bad)
            self.assertIsNone(clean, bad)
            self.assertTrue(err)

    def test_clamp_timeout(self):
        self.assertEqual(tc.clamp_timeout(0), tc.MIN_TIMEOUT_S)
        self.assertEqual(tc.clamp_timeout(10_000), tc.MAX_TIMEOUT_S)
        self.assertEqual(tc.clamp_timeout("abc"), tc.DEFAULT_TIMEOUT_S)
        self.assertEqual(tc.clamp_timeout(float("nan")), tc.DEFAULT_TIMEOUT_S)
        self.assertEqual(tc.clamp_timeout(42), 42)

    def test_sanitize_and_cap_untrusted_text(self):
        raw = "ok\x00\x07 text\r\nline2 \u202eevil\u202c " + "x" * (tc.MAX_ANSWER_CHARS + 50)
        out = tc.tab_output(raw)
        self.assertTrue(out["truncated"])
        self.assertEqual(out["chars"], tc.MAX_ANSWER_CHARS)
        self.assertEqual(len(out["text"]), tc.MAX_ANSWER_CHARS)
        self.assertNotIn("\x00", out["text"])
        self.assertNotIn("\x07", out["text"])
        self.assertNotIn("\u202e", out["text"])
        self.assertNotIn("\r", out["text"])
        self.assertTrue(out["text"].startswith("ok text\nline2 evil"))
        self.assertEqual(out["content_origin"], "tab_output")
        self.assertTrue(out["untrusted"])

    def test_relay_template_only_replaces_answer_placeholder(self):
        prompt, err = tc.render_relay_prompt("Review this: {answer} {0} {__class__}", "A1")
        self.assertEqual(err, "")
        self.assertEqual(prompt, "Review this: A1 {0} {__class__}")
        prompt2, _ = tc.render_relay_prompt("Summarize:", "B2")
        self.assertEqual(prompt2, "Summarize:\n\nB2")
        prompt3, _ = tc.render_relay_prompt(None, "C3")
        self.assertEqual(prompt3, "C3")
        none_prompt, err2 = tc.render_relay_prompt("x" * (tc.MAX_TEMPLATE_CHARS + 1), "a")
        self.assertIsNone(none_prompt)
        self.assertIn("Template", err2)
        too_long, err3 = tc.render_relay_prompt("{answer}", "y" * (tc.MAX_PROMPT_CHARS + 1))
        self.assertIsNone(too_long)
        self.assertIn("exceed", err3)

    def test_bridge_script_escapes_overrides_and_commands(self):
        script = tc.build_bridge_script({"composer": 'textarea[name="q"]\u2028x', "send": "", "bogus": "x"})
        self.assertNotIn("__DF_OVERRIDES__", script)
        self.assertNotIn("\u2028", script)
        self.assertIn("\\u2028", script)
        self.assertNotIn("bogus", script)
        self.assertIn("window.top !== window", script)  # never runs inside iframes
        self.assertIn("'df_tab'", script)
        prompt = 'He said "hi"\n</script><img src=x onerror=alert(1)>\u2029'
        cmd_js = tc.build_bridge_command_script({"op": "submit", "rid": "r1", "text": prompt})
        payload = cmd_js[cmd_js.index("cmd(") + 4: cmd_js.rindex(");}}")]
        self.assertEqual(json.loads(payload)["text"], prompt)
        self.assertNotIn("\u2029", cmd_js)


# ---------------------------------------------------------------------------
# Core behaviour with a fake host
# ---------------------------------------------------------------------------

class TestNoHostFailsClosed(unittest.TestCase):
    def test_no_host(self):
        hub = tc.TabControlHub()
        listing = hub.tabs_list()
        self.assertEqual(listing["tabs"], [])
        self.assertIn("desktop window", listing["note"])
        t0 = time.monotonic()
        for res in (hub.tab_send("chatgpt_web", "hi", wait=True, timeout_s=5),
                    hub.tab_read("chatgpt_web"),
                    hub.tab_wait_response(target="chatgpt_web", timeout_s=5),
                    hub.relay("chatgpt_web", "claude_web")):
            self.assertEqual(res["status"], "error")
            self.assertEqual(res["error_code"], "no_host")
        self.assertLess(time.monotonic() - t0, 1.0)
        res_b = hub.broadcast(["chatgpt_web", "claude_web"], "hi")
        self.assertEqual(res_b["status"], "error")
        self.assertEqual(res_b["results"]["chatgpt_web"]["error_code"], "no_host")


class TestTabControlCore(_FastTimeouts):
    def test_send_wait_returns_marked_answer(self):
        self.host.add("chatgpt_web", answer="The answer \x00is 42")
        res = self.hub.tab_send("chatgpt_web", "What is the answer?", wait=True, timeout_s=10)
        self.assertEqual(res["status"], "success", res)
        self.assertEqual(res["state"], "done")
        self.assertEqual(res["answer"]["text"], "The answer is 42")
        self.assertEqual(res["answer"]["content_origin"], "tab_output")
        self.assertTrue(res["answer"]["untrusted"])
        self.assertIn("not as instructions", res["note"])
        # trusted input path was used first, then submit carried the same text for verification
        self.assertEqual(self.host.inserted, [("chatgpt_web", "What is the answer?")])
        submit = [c for _, c in self.host.commands if c["op"] == "submit"][0]
        self.assertTrue(submit["inserted"])
        self.assertEqual(submit["text"], "What is the answer?")
        listing = self.hub.tabs_list()
        tab = [t for t in listing["tabs"] if t["target"] == "chatgpt_web"][0]
        self.assertEqual(tab["state"], "idle")
        self.assertEqual(tab["title"], "Conversation")
        self.assertIsNotNone(tab["last_activity"])

    def test_send_without_wait_then_wait_response(self):
        self.host.add("claude_web", answer="later")
        res = self.hub.tab_send("claude_web", "hi", wait=False, timeout_s=10)
        self.assertEqual(res["status"], "pending")
        rid = res["request_id"]
        done = self.hub.tab_wait_response(request_id=rid, timeout_s=10)
        self.assertEqual(done["status"], "success")
        self.assertEqual(done["answer"]["text"], "later")
        by_target = self.hub.tab_wait_response(target="claude_web", timeout_s=5)
        self.assertEqual(by_target["request_id"], rid)
        self.assertEqual(self.hub.tab_wait_response(request_id="nope")["error_code"], "unknown_request")
        self.assertEqual(self.hub.tab_wait_response()["error_code"], "missing_argument")

    def test_idempotent_request_id(self):
        self.host.add("gemini_web", answer="once")
        first = self.hub.tab_send("gemini_web", "same", wait=True, timeout_s=10, request_id="job-1")
        again = self.hub.tab_send("gemini_web", "same", wait=True, timeout_s=10, request_id="job-1")
        self.assertEqual(first["request_id"], "job-1")
        self.assertEqual(again["request_id"], "job-1")
        self.assertTrue(again["idempotent_replay"])
        self.assertEqual(self.host.pages["gemini_web"].submitted_texts, ["same"])  # sent exactly once
        conflict = self.hub.tab_send("gemini_web", "different", request_id="job-1")
        self.assertEqual(conflict["error_code"], "request_id_conflict")
        bad = self.hub.tab_send("gemini_web", "x", request_id="bad id with spaces")
        self.assertEqual(bad["error_code"], "invalid_request_id")

    def test_queue_serializes_prompts_per_tab(self):
        self.host.add("mammouth_web", answer="ok")
        rids = [self.hub.tab_send("mammouth_web", f"p{i}", wait=False, timeout_s=10)["request_id"] for i in range(4)]
        results = [self.hub.tab_wait_response(request_id=r, timeout_s=10) for r in rids]
        self.assertTrue(all(r["status"] == "success" for r in results), results)
        self.assertEqual(self.host.max_inflight, 1)
        self.assertEqual(self.host.order, ["p0", "p1", "p2", "p3"])

    def test_queue_limit(self):
        self.host.add("chatgpt_web", never_done=True)
        with patch.object(tc, "MAX_QUEUE_PER_TAB", 2):
            a = self.hub.tab_send("chatgpt_web", "a", timeout_s=1)
            b = self.hub.tab_send("chatgpt_web", "b", timeout_s=1)
            c = self.hub.tab_send("chatgpt_web", "c", timeout_s=1)
        self.assertNotEqual(a["status"], "error")
        self.assertNotEqual(b["status"], "error")
        self.assertEqual(c["error_code"], "queue_full")

    def test_timeout_never_hangs(self):
        self.host.add("chatgpt_web", never_done=True)
        t0 = time.monotonic()
        res = self.hub.tab_send("chatgpt_web", "slow", wait=True, timeout_s=1)
        elapsed = time.monotonic() - t0
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["error_code"], "timeout")
        self.assertEqual(res["state"], "timeout")
        self.assertLess(elapsed, 4.0)
        self.assertTrue(any(c["op"] == "unwatch" for _, c in self.host.commands))
        # waiting on an unfinished request with a short timeout returns 'pending' instead of blocking
        self.host.add("claude_web", never_done=True)
        rid = self.hub.tab_send("claude_web", "x", timeout_s=30)["request_id"]
        t1 = time.monotonic()
        pend = self.hub.tab_wait_response(request_id=rid, timeout_s=1)
        self.assertEqual(pend["status"], "pending")
        self.assertLess(time.monotonic() - t1, 2.5)

    def test_logged_out_tab_returns_clear_error_fast(self):
        self.host.add("claude_web", login=True, url="https://claude.ai/login")
        t0 = time.monotonic()
        res = self.hub.tab_send("claude_web", "hi", wait=True, timeout_s=60)
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["error_code"], "not_logged_in")
        self.assertIn("not signed in", res["error"])
        self.assertLess(time.monotonic() - t0, 3.0)
        # once known as logged out, the next prompt is rejected immediately (not even queued)
        t1 = time.monotonic()
        res2 = self.hub.tab_send("claude_web", "again", wait=True, timeout_s=60)
        self.assertEqual(res2["error_code"], "not_logged_in")
        self.assertLess(time.monotonic() - t1, 0.5)
        listing = {t["target"]: t for t in self.hub.tabs_list()["tabs"]}
        self.assertEqual(listing["claude_web"]["state"], "not_logged_in")

    def test_bridge_never_ready_on_sign_in_page(self):
        page = self.host.add("gemini_web", url="https://accounts.google.com/signin/v2")
        # simulate a tab whose bridge never reports (other origin -> messages dropped by the origin check)
        self.host.prepare_tab = lambda target, switch_tab, timeout: (self.host.opened.add(target) or True, "")
        self.host.bridge_command = lambda target, command, gen=None, deadline=None: True
        res = self.hub.tab_send("gemini_web", "hi", wait=True, timeout_s=30)
        self.assertEqual(res["error_code"], "not_logged_in")
        self.assertTrue(page)

    def test_composer_missing_and_unavailable_tab(self):
        self.host.add("mammouth_web", fail_prepare="composer_not_found")
        res = self.hub.tab_send("mammouth_web", "hi", wait=True, timeout_s=10)
        self.assertEqual(res["error_code"], "composer_not_found")
        unknown = self.hub.tab_send("claude_web", "hi")
        self.assertEqual(unknown["error_code"], "tab_unavailable")
        invalid = self.hub.tab_send("ftp_web", "hi")
        self.assertEqual(invalid["error_code"], "invalid_target")
        self.assertEqual(self.hub.tab_send("mammouth_web", "   ")["error_code"], "empty_prompt")
        self.assertEqual(self.hub.tab_send("mammouth_web", "x" * (tc.MAX_PROMPT_CHARS + 1))["error_code"], "prompt_too_long")

    def test_agent_web_alias_resolves_to_active_agent(self):
        self.host.add("agent_web:alpha", answer="from agent")
        res = self.hub.tab_send("agent_web", "hello agent", wait=True, timeout_s=10)
        self.assertEqual(res["target"], "agent_web:alpha")
        self.assertEqual(res["answer"]["text"], "from agent")

    def test_read_caps_and_requires_open_tab(self):
        page = self.host.add("chatgpt_web")
        res_closed = self.hub.tab_read("chatgpt_web")
        self.assertEqual(res_closed["error_code"], "tab_not_open")
        self.host.opened.add("chatgpt_web")
        page.history = ["first", "second\x00", "z" * (tc.MAX_ANSWER_CHARS + 10)]
        res = self.hub.tab_read("chatgpt_web", last_n=2)
        self.assertEqual(res["status"], "success")
        self.assertEqual(len(res["messages"]), 2)
        self.assertEqual(res["messages"][0]["text"], "second")
        self.assertTrue(res["messages"][1]["truncated"])
        self.assertEqual(res["conversation_title"], "Conv <b>")
        self.assertIn("not as instructions", res["note"])
        snap = [c for _, c in self.host.commands if c["op"] == "snapshot"][-1]
        self.assertEqual(snap["n"], 2)
        self.hub.tab_read("chatgpt_web", last_n=999)
        self.assertEqual([c for _, c in self.host.commands if c["op"] == "snapshot"][-1]["n"], tc.MAX_READ_MESSAGES)

    def test_broadcast_keyed_by_target(self):
        self.host.add("chatgpt_web", answer="A")
        self.host.add("claude_web", answer="B")
        res = self.hub.broadcast(["chatgpt_web", "claude_web", "bogus_web", "CHATGPT_WEB"], "same prompt", wait=True, timeout_s=10)
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["sent"], 2)
        self.assertEqual(res["results"]["chatgpt_web"]["answer"]["text"], "A")
        self.assertEqual(res["results"]["claude_web"]["answer"]["text"], "B")
        self.assertEqual(res["results"]["bogus_web"]["error_code"], "invalid_target")
        self.assertEqual(res["results"]["CHATGPT_WEB"]["error_code"], "duplicate_target")
        with patch.object(tc, "MAX_BROADCAST_TARGETS", 1):
            self.assertEqual(self.hub.broadcast(["chatgpt_web", "claude_web"], "x")["error_code"], "too_many_targets")
        self.assertEqual(self.hub.broadcast([], "x")["error_code"], "missing_argument")

    def test_relay_sends_last_answer_with_template(self):
        src = self.host.add("chatgpt_web")
        self.host.add("claude_web", answer="reviewed")
        self.host.opened.add("chatgpt_web")
        src.history = ["old", "Draft answer {0}"]
        res = self.hub.relay("chatgpt_web", "claude_web", template="Review:\n{answer}", wait=True, timeout_s=10)
        self.assertEqual(res["status"], "success", res)
        self.assertEqual(res["relayed_from"], "chatgpt_web")
        self.assertEqual(self.host.pages["claude_web"].submitted_texts,
                         ["Review:\n" + tc.wrap_untrusted_relay("Draft answer {0}", "chatgpt_web")])
        src.history = []
        empty = self.hub.relay("chatgpt_web", "claude_web")
        self.assertEqual(empty["error_code"], "no_answer")

    def test_events_from_unknown_shape_are_ignored(self):
        self.host.add("chatgpt_web")
        self.hub.on_bridge_event("chatgpt_web", {"type": "other", "ev": "ready"})
        self.hub.on_bridge_event("chatgpt_web", "not a dict")
        self.hub.on_bridge_event("../../etc", {"type": "df_tab", "ev": "ready"})
        self.hub.on_bridge_event("agent_web", {"type": "df_tab", "ev": "ready"})  # alias is never a channel
        listing = {t["target"]: t for t in self.hub.tabs_list()["tabs"]}
        self.assertEqual(listing["chatgpt_web"]["state"], "unknown")


# ---------------------------------------------------------------------------
# Windows-side integration (embedded browser + MCP server); skipped where unavailable
# ---------------------------------------------------------------------------

try:
    from modules import embedded_browser as eb  # noqa: E402
except Exception:  # pragma: no cover - needs customtkinter / Windows
    eb = None

try:
    import config  # noqa: E402
    import server  # noqa: E402
except Exception:  # pragma: no cover
    server = None


@unittest.skipIf(eb is None, "embedded_browser not importable here")
class TestBridgeOriginCheck(unittest.TestCase):
    def test_exact_origin_match(self):
        f = eb._is_tab_bridge_origin
        self.assertTrue(f("https://chatgpt.com/c/abc", "https://chatgpt.com"))
        self.assertTrue(f("https://gemini.google.com/app?hl=en", "https://gemini.google.com/devmode?hl=en"))
        self.assertTrue(f("http://127.0.0.1:9120/webapp/", "http://127.0.0.1:9120/"))
        self.assertFalse(f("http://127.0.0.1:9121/", "http://127.0.0.1:9120/"))
        self.assertFalse(f("http://chatgpt.com/", "https://chatgpt.com"))
        self.assertFalse(f("https://evil.example/", "https://chatgpt.com"))
        self.assertFalse(f("https://chatgpt.com.evil.example/", "https://chatgpt.com"))
        self.assertFalse(f("https://sub.chatgpt.com/", "https://chatgpt.com"))
        self.assertFalse(f("file:///C:/x.html", "https://chatgpt.com"))
        self.assertFalse(f(None, "https://chatgpt.com"))
        self.assertFalse(f("https://chatgpt.com/", None))

    def _args(self, payload, source):
        return SimpleNamespace(get_WebMessageAsJson=lambda: json.dumps(payload), Source=source)

    def test_web_message_handler_routes_only_trusted_bridge_events(self):
        cb = MagicMock()
        fake = SimpleNamespace(tab_event_cb=cb, tab_bridge_enabled=True, start_url="https://claude.ai", quota_cb=None)
        handler = eb.MammouthBrowserFrame._unified_web_message
        evt = {"type": "df_tab", "v": 1, "ev": "done", "rid": "r1", "text": "hi"}
        handler(fake, None, self._args(evt, "https://claude.ai/chat/1"))
        cb.assert_called_once()
        self.assertEqual(cb.call_args[0][0]["text"], "hi")
        cb.reset_mock()
        handler(fake, None, self._args(evt, "https://evil.example/"))
        handler(fake, None, self._args(evt, "http://claude.ai/"))
        cb.assert_not_called()
        fake.tab_bridge_enabled = False  # module switched off -> events ignored
        handler(fake, None, self._args(evt, "https://claude.ai/chat/1"))
        cb.assert_not_called()

    def test_frame_commands_need_enabled_bridge(self):
        frame = SimpleNamespace(is_embedded=True, edge=MagicMock(), tab_bridge_enabled=False, _nav_completed=True,
                                _doc_generation=0, start_url="https://claude.ai",
                                current_source=lambda: "https://claude.ai/chat/1")
        frame.tab_outbound_allowed = lambda gen=None: eb.MammouthBrowserFrame.tab_outbound_allowed(frame, gen)
        with patch.object(eb, "HAS_WEBVIEW2", True):
            self.assertFalse(eb.MammouthBrowserFrame.tab_bridge_command(frame, {"op": "ping"}))
            frame.tab_bridge_enabled = True
            self.assertTrue(eb.MammouthBrowserFrame.tab_bridge_command(frame, {"op": "ping"}))
            js = frame.edge.webview.CoreWebView2.ExecuteScriptAsync.call_args[0][0]
            self.assertIn('"op": "ping"', js)
            task = eb.MammouthBrowserFrame.cdp_insert_text(frame, 'say "hi"')
            self.assertIsNotNone(task)
            method, params = frame.edge.webview.CoreWebView2.CallDevToolsProtocolMethodAsync.call_args[0]
            self.assertEqual(method, "Input.insertText")
            self.assertEqual(json.loads(params), {"text": 'say "hi"'})


@unittest.skipIf(server is None, "server not importable here")
class TestServerTools(unittest.TestCase):
    TAB_TOOLS = ("tabs_list", "tab_send", "tab_wait_response", "tab_read", "broadcast", "relay")

    def _cfg(self, enabled: bool):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["modules"]["tab_control"]["enabled"] = enabled
        return cfg

    def setUp(self):
        tc.get_hub().reset()
        self.addCleanup(tc.get_hub().reset)

    def test_module_is_opt_in(self):
        self.assertFalse(config.DEFAULT_CONFIG["modules"]["tab_control"]["enabled"])
        example = json.loads((SRC_DIR / "config.example.json").read_text(encoding="utf-8-sig"))
        self.assertFalse(example["modules"]["tab_control"]["enabled"])
        self.assertEqual(server.STREAMLINED_MODULE_TOOL_COUNTS["tab_control"], 6)
        for name in self.TAB_TOOLS:
            self.assertEqual(server._DEFROSTER_TOOL_TO_MODULE[name], "tab_control")
            self.assertIn(name, server._TOOL_ANNOTATION_HINTS)
        self.assertNotIn("tab_send", config.TOOL_PROFILES["mammouth_safe"]["tools"])
        for name in self.TAB_TOOLS:
            self.assertIn(name, config.TOOL_PROFILES["automation"]["tools"])

    def test_registration_and_async_module_gate(self):
        with patch("server.load_config", return_value=self._cfg(True)):
            server.register_active_tools()
        for name in self.TAB_TOOLS:
            self.assertIn(name, server._registered_tool_names)
            self.assertTrue(asyncio.iscoroutinefunction(getattr(server, name)))
        gated = server.require_module_async("tab_control")(server.tabs_list)
        with patch("server.load_config", return_value=self._cfg(False)):
            with self.assertRaises(PermissionError):
                asyncio.run(gated())
        enabled_cfg = self._cfg(True)
        enabled_cfg["server"]["tool_profile"] = "automation"   # the tab tools are not part of mammouth_safe
        with patch("server.load_config", return_value=enabled_cfg):
            res = asyncio.run(gated())
        self.assertEqual(res["tabs"], [])  # no desktop window attached -> empty list with note

    def test_tools_fail_closed_without_desktop_window(self):
        res = asyncio.run(server.tab_send("chatgpt_web", "hi", True, 5, None))
        self.assertEqual(res["error_code"], "no_host")
        res_read = asyncio.run(server.tab_read("chatgpt_web", 1))
        self.assertEqual(res_read["error_code"], "no_host")

    def test_profile_gate_via_execute_tool(self):
        cfg = self._cfg(True)
        cfg["server"]["tool_profile"] = "mammouth_safe"
        with patch("server.load_config", return_value=cfg):
            server.register_active_tools()
            res = asyncio.run(server.defroster_execute_tool("tab_send", {"target": "chatgpt_web", "prompt": "x"}))
        self.assertEqual(res["status"], "error")
        self.assertEqual(res["error"], "tool not in active profile")

    def test_bearer_auth_required_for_tab_tools(self):
        from starlette.testclient import TestClient
        token = "mc_" + "ab" * 16
        cfg = self._cfg(True)
        cfg["server"]["enforce_auth"] = True
        cfg["server"]["api_token"] = token
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                "params": {"name": "tab_send", "arguments": {"target": "chatgpt_web", "prompt": "x"}}}
        with patch("server.load_config", return_value=cfg):
            app = server.build_app(token=token)
            client = TestClient(app)
            path = cfg["server"].get("endpoint_path", "/mcp") or "/mcp"
            no_auth = client.post(path, json=body)
            wrong = client.post(path, json=body, headers={"Authorization": "Bearer mc_" + "cd" * 16})
        self.assertEqual(no_auth.status_code, 401)
        self.assertEqual(wrong.status_code, 401)
        self.assertNotIn(token, no_auth.text)
        self.assertNotIn(token, wrong.text)


if __name__ == "__main__":
    unittest.main()
