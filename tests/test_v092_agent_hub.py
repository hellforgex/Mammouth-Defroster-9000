"""Unit and integration tests for Defrostr v0.9.2 Agent Hub:
- agent_hub config defaults (config.py + config.example.json ship hidden, with no agents)
- agent entry validation (ids, http/https URLs, credentials in URLs, non-loopback http warning)
- sign-in command parsing, loopback sign-in link host check, and no link logging
- graceful failure paths (missing command, timeout, no link, host mismatch)
- 'agent_web' and 'agent_web:<id>' scheduler targets (validation + handler resolution)
- server.py auto-target mapping and GUI wiring (tab, dropdown, settings editor, dispatch)
"""

import json
import logging
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import gui  # noqa: E402
import server  # noqa: E402
import modules.agent_hub as ah  # noqa: E402
from modules.embedded_browser import MammouthBrowserFrame  # noqa: E402
from modules.task_scheduler import (  # noqa: E402
    VALID_TARGETS,
    TaskSchedulerEngine,
    scheduler_create_task,
    scheduler_delete_task,
    scheduler_update_task,
)

SECRET_LINK = "http://127.0.0.1:9120/webapp/abc#tok_SUPERSECRET_0123456789"
HUB_CFG = {
    "enabled": True,
    "active": "hermes",
    "agents": [
        {
            "id": "hermes",
            "name": "Hermes",
            "url": "http://127.0.0.1:9120/",
            "enabled": True,
            "user_data_dir": "./data/agent_profiles/hermes",
            "sign_in_command": ["hermes", "webapp", "--no-open", "--skip-build"],
            "composer_selector": "",
            "send_selector": "",
        },
        {
            "id": "lab",
            "name": "Lab Agent",
            "url": "http://localhost:3000/",
            "enabled": True,
            "sign_in_command": [],
            "composer_selector": "textarea#prompt",
            "send_selector": "button#send",
        },
    ],
}


class _FakeStdout:
    def __init__(self, lines, block_event=None):
        self._lines = list(lines)
        self._block = block_event

    def __iter__(self):
        for ln in self._lines:
            yield ln
        if self._block is not None:
            self._block.wait(5)


class _FakeProc:
    def __init__(self, lines, block=False):
        self._ev = threading.Event() if block else None
        self.stdout = _FakeStdout(lines, self._ev)
        self.killed = False
        self._done = not block

    def wait(self, timeout=None):
        if not self._done:
            if self._ev is not None and self._ev.wait(timeout or 0):
                self._done = True
                return 0
            raise subprocess.TimeoutExpired("fake", timeout)
        return 0

    def poll(self):
        return 0 if self._done else None

    def kill(self):
        self.killed = True
        self._done = True
        if self._ev is not None:
            self._ev.set()


def _fake_popen(lines, block=False, record=None):
    def _popen(argv, **kwargs):
        if record is not None:
            record.append((argv, kwargs))
        return _FakeProc(lines, block=block)
    return _popen


class TestAgentHubV092(unittest.TestCase):

    def test_version_alignment_v092(self):
        self.assertEqual(gui.APP_VERSION, "v0.9.9-beta")
        self.assertIn("Defrostr (v0.9.9-beta)", server.mcp.instructions or "")
        self.assertIn('version = "0.9.9-beta"', (SRC_DIR / "pyproject.toml").read_text(encoding="utf-8"))
        build_bat = (SRC_DIR / "build.bat").read_text(encoding="utf-8")
        self.assertIn("Defrostr-v0.9.9-beta-windows-x64.zip", build_bat)
        self.assertIn("Defrostr-v0.9.9-beta", build_bat)
        changelog = (SRC_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertLess(changelog.index("## [0.9.2]"), changelog.index("## [0.9.1]"))
        self.assertTrue((SRC_DIR / "RELEASE_BODY_v0.9.2.md").exists())

    def test_config_defaults_ship_disabled_hub_without_agents(self):
        self.assertEqual(config.DEFAULT_CONFIG["agent_hub"], {"enabled": False, "active": "", "agents": []})
        self.assertIn("agent_hub", config._MERGED_SECTIONS)
        ex = json.loads((SRC_DIR / "config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(ex["agent_hub"], {"enabled": False, "active": "", "agents": []})
        self.assertEqual(ah.default_agent_hub_config(), {"enabled": False, "active": "", "agents": []})

    def test_agent_url_validation(self):
        for good in ("http://127.0.0.1:9120/", "http://localhost:3000", "https://agents.example.com/ui", "http://[::1]:8080/"):
            with self.subTest(good=good):
                ok, err, warnings = ah.validate_agent_url(good)
                self.assertTrue(ok, err)
                self.assertEqual(warnings, [])
        ok, _, warnings = ah.validate_agent_url("http://192.168.1.20:8080/")
        self.assertTrue(ok)
        self.assertEqual(len(warnings), 1)
        self.assertIn("non-loopback", warnings[0])
        for bad in ("", "ftp://127.0.0.1/", "file:///C:/x.html", "javascript:alert(1)", "http://", "127.0.0.1:9120",
                    "http://user:pw@127.0.0.1/", "http://127.0.0.1:99999/", "http://exa mple.com/"):
            with self.subTest(bad=bad):
                ok, err, _ = ah.validate_agent_url(bad)
                self.assertFalse(ok)
                self.assertTrue(err)

    def test_agent_entry_validation_and_hub_normalization(self):
        clean, err, _ = ah.normalize_agent({"name": "My Agent!", "url": "http://127.0.0.1:8080/"})
        self.assertEqual(err, "")
        self.assertEqual(clean["id"], "my-agent")
        self.assertEqual(clean["user_data_dir"], "./data/agent_profiles/my-agent")
        self.assertEqual(clean["sign_in_command"], [])
        self.assertTrue(clean["enabled"])
        self.assertIsNone(ah.normalize_agent({"id": "Bad Id", "url": "http://127.0.0.1/"})[0])
        self.assertIsNone(ah.normalize_agent({"id": "../evil", "url": "http://127.0.0.1/"})[0])
        self.assertIsNone(ah.normalize_agent({"id": "x", "url": "ftp://127.0.0.1/"})[0])
        self.assertIsNone(ah.normalize_agent("nope")[0])

        hub = ah.normalize_agent_hub({
            "enabled": True,
            "active": "ghost",
            "agents": [
                {"id": "a", "name": "A", "url": "http://127.0.0.1:1/"},
                {"id": "a", "name": "dup", "url": "http://127.0.0.1:2/"},
                {"id": "b", "name": "B", "url": "javascript:alert(1)"},
                {"id": "c", "name": "C", "url": "http://127.0.0.1:3/", "enabled": False},
            ],
        })
        self.assertEqual([a["id"] for a in hub["agents"]], ["a", "c"])
        self.assertEqual(hub["active"], "")
        self.assertEqual(ah.get_active_agent(hub)["id"], "a")
        self.assertEqual(ah.get_active_agent(HUB_CFG)["id"], "hermes")
        self.assertIsNone(ah.get_active_agent({"agents": []}))
        self.assertEqual(ah.get_agent(HUB_CFG, "LAB")["name"], "Lab Agent")

        new_hub, err, _ = ah.upsert_agent(HUB_CFG, {"id": "lab", "name": "Dup", "url": "http://127.0.0.1:5/"})
        self.assertIsNone(new_hub)
        self.assertIn("already exists", err)
        new_hub, err, _ = ah.upsert_agent(HUB_CFG, {"id": "lab2", "name": "Lab", "url": "http://127.0.0.1:5/"}, original_id="lab")
        self.assertEqual(err, "")
        self.assertEqual([a["id"] for a in new_hub["agents"]], ["hermes", "lab2"])
        removed = ah.remove_agent(HUB_CFG, "hermes")
        self.assertEqual(removed["active"], "lab")

    def test_sign_in_command_parsing(self):
        self.assertEqual(ah.parse_sign_in_command(["hermes", "webapp"]), ["hermes", "webapp"])
        self.assertEqual(ah.parse_sign_in_command("hermes webapp --no-open --skip-build"),
                         ["hermes", "webapp", "--no-open", "--skip-build"])
        self.assertEqual(ah.parse_sign_in_command('"C:\\Program Files\\Tool\\tool.exe" login'),
                         ["C:\\Program Files\\Tool\\tool.exe", "login"])
        self.assertEqual(ah.parse_sign_in_command('["tool", "a b"]'), ["tool", "a b"])
        self.assertEqual(ah.parse_sign_in_command(""), [])
        self.assertEqual(ah.parse_sign_in_command(None), [])
        with self.assertRaises(ValueError):
            ah.parse_sign_in_command('["unterminated"')
        with self.assertRaises(ValueError):
            ah.parse_sign_in_command(42)
        self.assertEqual(ah.format_sign_in_command(["tool", "a b"]), 'tool "a b"')

    def test_sign_in_url_host_check(self):
        agent_url = "http://127.0.0.1:9120/"
        self.assertTrue(ah.is_sign_in_url_allowed(SECRET_LINK, agent_url))
        self.assertTrue(ah.is_sign_in_url_allowed("https://127.0.0.1:9999/x", agent_url))
        for bad in ("http://localhost:9120/webapp#t", "http://evil.example/webapp#t", "http://127.0.0.1.evil.example/x",
                    "javascript:alert(1)", "file:///C:/x", "http://user@127.0.0.1:9120/x", ""):
            with self.subTest(bad=bad):
                self.assertFalse(ah.is_sign_in_url_allowed(bad, agent_url))
        self.assertEqual(ah.extract_first_url("\x1b[32mOpen:\x1b[0m http://127.0.0.1:9120/a#b)."), "http://127.0.0.1:9120/a#b")
        self.assertIsNone(ah.extract_first_url("no link here"))

    def test_run_sign_in_command_success_never_logs_link(self):
        out = [
            "  -> Reusing Hermes Webapp renderer (--skip-build)\n",
            "  Open the Webapp with this one-use link (valid for 60 seconds):\n",
            f"    {SECRET_LINK}\n",
        ]
        calls = []
        with self.assertLogs("agent_hub", level=logging.DEBUG) as logs:
            res = ah.run_sign_in_command(
                ["hermes", "webapp", "--no-open", "--skip-build"],
                "http://127.0.0.1:9120/",
                popen=_fake_popen(out, record=calls),
                which=lambda name: "C:/bin/hermes.exe",
            )
        self.assertTrue(res["ok"])
        self.assertEqual(res["reason"], "ok")
        self.assertEqual(res["url"], SECRET_LINK)
        self.assertNotIn("SUPERSECRET", res["message"])
        joined = "\n".join(logs.output)
        self.assertIn("sign-in link obtained", joined)
        self.assertNotIn("SUPERSECRET", joined)
        self.assertNotIn("9120/webapp", joined)
        argv, kwargs = calls[0]
        self.assertEqual(argv, ["C:/bin/hermes.exe", "webapp", "--no-open", "--skip-build"])
        self.assertFalse(kwargs["shell"])
        self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
        if sys.platform == "win32":
            self.assertTrue(kwargs["creationflags"] & subprocess.CREATE_NO_WINDOW)

    def test_run_sign_in_command_failure_paths(self):
        url = "http://127.0.0.1:9120/"
        res = ah.run_sign_in_command([], url)
        self.assertEqual((res["ok"], res["reason"]), (False, "not_configured"))

        res = ah.run_sign_in_command(["does-not-exist-xyz"], url, which=lambda n: None)
        self.assertEqual(res["reason"], "command_not_found")
        self.assertIsNone(res["url"])

        res = ah.run_sign_in_command(["tool"], "ftp://127.0.0.1/", which=lambda n: "tool.exe")
        self.assertEqual(res["reason"], "invalid_agent_url")

        def _boom(*a, **kw):
            raise PermissionError("denied")
        res = ah.run_sign_in_command(["tool"], url, popen=_boom, which=lambda n: "tool.exe")
        self.assertEqual(res["reason"], "start_failed")
        self.assertIn("PermissionError", res["message"])

        res = ah.run_sign_in_command(["tool"], url, popen=_fake_popen(["done, nothing to see\n"]), which=lambda n: "tool.exe")
        self.assertEqual(res["reason"], "no_link")

        with self.assertLogs("agent_hub", level=logging.DEBUG) as logs:
            res = ah.run_sign_in_command(
                ["tool"], url, popen=_fake_popen(["http://evil.example/login#tok_SUPERSECRET\n"]), which=lambda n: "tool.exe"
            )
        self.assertEqual(res["reason"], "host_mismatch")
        self.assertIsNone(res["url"])
        self.assertNotIn("evil.example", "\n".join(logs.output) + res["message"])

        holder = []

        def _blocking_popen(argv, **kw):
            p = _FakeProc(["starting...\n"], block=True)
            holder.append(p)
            return p
        res = ah.run_sign_in_command(["tool"], url, timeout=1.0, popen=_blocking_popen, which=lambda n: "tool.exe")
        self.assertEqual(res["reason"], "timeout")
        self.assertTrue(holder[0].killed)

        res = ah.run_sign_in_command('["broken"', url)
        self.assertEqual(res["reason"], "invalid_command")

    def test_agent_targets_validation_and_handler_resolution(self):
        self.assertIn("agent_web", VALID_TARGETS)
        self.assertEqual(ah.parse_agent_target("agent_web:Hermes"), ("agent_web", "hermes"))
        self.assertEqual(ah.parse_agent_target("chatgpt_web"), ("chatgpt_web", None))
        self.assertEqual(ah.validate_agent_target("agent_web", {}), ("agent_web", ""))
        self.assertEqual(ah.validate_agent_target("agent_web:hermes", HUB_CFG), ("agent_web:hermes", ""))
        self.assertIsNone(ah.validate_agent_target("agent_web:ghost", HUB_CFG)[0])
        self.assertIsNone(ah.validate_agent_target("agent_web:../x", HUB_CFG)[0])

        import modules.task_scheduler as ts
        tmp_db = SRC_DIR / "tests" / "_tmp_agent_hub_tasks.db"
        cfg = {"agent_hub": HUB_CFG, "modules": {}}
        with patch.object(ts, "DB_PATH", tmp_db), patch("config.load_config", return_value=cfg):
            try:
                t1 = scheduler_create_task(name="Hub", prompt="Ping", interval_seconds=300, target="agent_web")
                self.assertEqual(t1["target"], "agent_web")
                t2 = scheduler_create_task(name="Pinned", prompt="Ping", interval_seconds=300, target="AGENT_WEB:hermes")
                self.assertEqual(t2["target"], "agent_web:hermes")
                bad = scheduler_create_task(name="Ghost", prompt="Ping", interval_seconds=300, target="agent_web:ghost")
                self.assertIn("error", bad)
                self.assertIn("ghost", bad["error"])
                upd = scheduler_update_task(t1["id"], target="agent_web:ghost")
                self.assertIn("error", upd)
                upd = scheduler_update_task(t1["id"], target="agent_web:lab")
                self.assertEqual(upd["target"], "agent_web:lab")
                scheduler_delete_task(t1["id"])
                scheduler_delete_task(t2["id"])

                with patch("server.load_config", return_value={"embedded_browser": {"default_chat_tab": "agent_hub"}, "modules": {}}):
                    t3 = server.task_schedule_create(name="Auto", prompt="Ping", interval_minutes=5)
                self.assertEqual(t3["target"], "agent_web")
                scheduler_delete_task(t3["id"])
            finally:
                if tmp_db.exists():
                    tmp_db.unlink()

        engine = TaskSchedulerEngine()
        handler = MagicMock(return_value="ok")
        engine.register_handler("agent_web", handler)
        self.assertIs(engine.get_handler("agent_web"), handler)
        self.assertIs(engine.get_handler("agent_web:hermes"), handler)
        self.assertIsNone(engine.get_handler("chatgpt_web"))
        self.assertIsNone(engine.get_handler("unknown:x"))

    def test_server_docs_and_catalog_mention_agent_targets(self):
        doc = server.task_schedule_create.__doc__ or ""
        self.assertIn("'agent_web'", doc)
        self.assertIn("'agent_web:<id>'", doc)
        src = (SRC_DIR / "server.py").read_text(encoding="utf-8")
        self.assertIn("'agent_web'|'agent_web:<id>'", src)
        self.assertIn('default_tab == "agent_hub"', src)

    def test_browser_frame_custom_selectors_and_navigate(self):
        frame = MammouthBrowserFrame.__new__(MammouthBrowserFrame)
        frame.hwnd = 12345
        frame.is_embedded = True
        frame.brand_name = "Lab Agent (Agent Hub)"
        frame.start_url = "http://localhost:3000/"
        frame.composer_selector = "textarea#prompt"
        frame.send_selector = "button#send"
        frame.winfo_toplevel = MagicMock()
        frame.winfo_toplevel.return_value.winfo_id.return_value = 999
        frame.edge = MagicMock()
        frame.edge.webview.CoreWebView2 = MagicMock()
        scheduled = []
        frame.after = lambda ms, fn: scheduled.append((ms, fn)) or "aid"
        with patch("modules.embedded_browser.HAS_WEBVIEW2", True), patch("modules.embedded_browser.user32"):
            self.assertTrue(frame.send_chat_prompt("Hi agent", auto_submit=True, delay_ms=100))
            scheduled[0][1]()
            js_code = frame.edge.webview.CoreWebView2.ExecuteScriptAsync.call_args[0][0]
            self.assertIn('"textarea#prompt"', js_code)
            self.assertIn('"button#send"', js_code)
            self.assertIn("customComposer", js_code)

            self.assertTrue(frame.navigate(SECRET_LINK))
            frame.edge.load_url.assert_called_with(SECRET_LINK)
            self.assertEqual(frame.start_url, "http://localhost:3000/")
            self.assertFalse(frame.navigate(""))

        plain = MammouthBrowserFrame.__new__(MammouthBrowserFrame)
        plain.hwnd = 1
        plain.is_embedded = True
        plain.brand_name = "ChatGPT"
        plain.winfo_toplevel = MagicMock()
        plain.edge = MagicMock()
        plain.edge.webview.CoreWebView2 = MagicMock()
        sched2 = []
        plain.after = lambda ms, fn: sched2.append((ms, fn)) or "aid"
        with patch("modules.embedded_browser.HAS_WEBVIEW2", True), patch("modules.embedded_browser.user32"):
            plain.send_chat_prompt("Hi", auto_submit=False, delay_ms=50)
            sched2[0][1]()
            js_plain = plain.edge.webview.CoreWebView2.ExecuteScriptAsync.call_args[0][0]
            self.assertIn('var customComposer = "";', js_plain)

    @patch.object(gui.MammouthControlCenter, "_start_server", lambda self: None)
    @patch.object(MammouthBrowserFrame, "ensure_initialized", lambda self: None)
    def test_gui_agent_hub_tab_dropdown_dispatch_sign_in_and_settings(self):
        import tempfile
        tmp_base = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_base.cleanup)
        base_patch = patch.object(gui, "BASE_DIR", Path(tmp_base.name))
        base_patch.start()
        self.addCleanup(base_patch.stop)
        app = gui.MammouthControlCenter()
        try:
            hub_key = ah.AGENT_HUB_TAB_KEY
            self.assertTrue(hasattr(app, "tab_agent_hub"))
            self.assertIn(hub_key, app._nav_buttons)
            self.assertIn("agent_web", TaskSchedulerEngine.get_instance()._handlers)
            self.assertTrue(hasattr(app, "btn_open_agent_hub"))
            self.assertTrue(hasattr(app, "btn_open_agent_hub_dash"))
            self.assertTrue(hasattr(app, "var_show_agent_hub_tab"))
            self.assertIn("agent_hub", [s[0] for s in app._provider_specs()])

            # Configure the hub in memory (save_config patched: never touch the real config.json)
            import copy as _copy
            app.config_data["agent_hub"] = _copy.deepcopy(HUB_CFG)
            app.var_show_agent_hub_tab.set(True)
            app._refresh_agent_hub_selector()
            app._apply_provider_tab_visibility()
            self.assertIn("Agent Hub", app.opt_default_chat_tab.cget("values"))
            self.assertEqual(app.agent_hub_current_id, "hermes")
            self.assertEqual(list(app._agent_hub_label_map().keys()), ["Hermes", "Lab Agent"])
            hermes_br = app.agent_hub_browsers["hermes"]
            self.assertEqual(hermes_br.start_url, "http://127.0.0.1:9120/")
            self.assertTrue(hermes_br.profile_dir.replace("\\", "/").endswith("data/agent_profiles/hermes"))
            self.assertTrue(hermes_br.profile_dir.startswith(str(Path(tmp_base.name))))
            self.assertNotIn("lab", app.agent_hub_browsers)  # lazily created

            with patch("gui.save_config") as mock_save:
                app._on_agent_hub_agent_selected("Lab Agent")
                mock_save.assert_called_once()
            self.assertEqual(app.config_data["agent_hub"]["active"], "lab")
            lab_br = app.agent_hub_browsers["lab"]
            self.assertEqual(lab_br.composer_selector, "textarea#prompt")
            self.assertNotEqual(lab_br.profile_dir, hermes_br.profile_dir)

            app._switch_to_agent_hub_tab("hermes")
            self.assertEqual(app._get_active_chat_tab_key(), hub_key)
            self.assertIs(app._get_active_chat_browser(), hermes_br)

            # Scheduler dispatch: active agent, pinned agent, and fail-closed paths
            task = {"name": "Hub Ping", "prompt": "Hello", "runs_done": 0, "switch_tab": True, "auto_submit": True}
            self.assertEqual(app._on_trigger_agent_web_task(dict(task, target="agent_web")), "Dispatched to Agent Hub (Hermes)")
            self.assertEqual(app._on_trigger_agent_web_task(dict(task, target="agent_web:lab")), "Dispatched to Agent Hub (Lab Agent)")
            self.assertTrue(app._on_trigger_agent_web_task(dict(task, target="agent_web:ghost")).startswith("Error:"))
            app.config_data["agent_hub"]["enabled"] = False
            self.assertEqual(app._on_trigger_agent_web_task(dict(task, target="agent_web")), "Error: Agent Hub is disabled in Settings.")
            app.config_data["agent_hub"]["enabled"] = True

            # Sign-in completion: link is navigated once and never logged
            logged = []
            orig_log = app._log
            app._log = lambda msg, *a, **kw: logged.append(str(msg)) or orig_log(msg, *a, **kw)
            with patch.object(MammouthBrowserFrame, "navigate", return_value=True) as mock_nav:
                app._finish_agent_hub_sign_in("hermes", {"ok": True, "reason": "ok", "message": "Sign-in link obtained.", "url": SECRET_LINK})
                mock_nav.assert_called_once_with(SECRET_LINK)
            app._finish_agent_hub_sign_in("hermes", {"ok": False, "reason": "timeout", "message": "Sign-in command timed out.", "url": None})
            hint = app.lbl_agent_hub_hint.cget("text")
            self.assertIn("timed out", hint)
            self.assertFalse(any("SUPERSECRET" in m for m in logged))
            self.assertFalse(any("SUPERSECRET" in str(app.lbl_agent_hub_hint.cget("text")) for _ in [0]))
            app._log = orig_log

            # Sign-in without a configured command shows a hint instead of crashing
            app._show_agent_hub_agent("lab", persist=False)
            app._agent_hub_sign_in()
            self.assertIn("No sign-in command", app.lbl_agent_hub_hint.cget("text"))

            # Settings editor: add / validate / remove
            with patch("gui.save_config"):
                ok, err, warnings = app._save_agent_hub_entry({"name": "Bad", "url": "ftp://x/"})
                self.assertFalse(ok)
                self.assertIn("http", err)
                ok, err, warnings = app._save_agent_hub_entry({"name": "LAN Agent", "url": "http://192.168.1.9:8080/",
                                                               "sign_in_command": "tool login --print"})
                self.assertTrue(ok, err)
                self.assertEqual(len(warnings), 1)
                saved = ah.get_agent(app.config_data["agent_hub"], "lan-agent")
                self.assertEqual(saved["sign_in_command"], ["tool", "login", "--print"])
                self.assertEqual(saved["user_data_dir"], "./data/agent_profiles/lan-agent")
                self.assertTrue(app._remove_agent_hub_entry("lan-agent"))
                self.assertIsNone(ah.get_agent(app.config_data["agent_hub"], "lan-agent"))

            # Default chat tab + visibility toggle round-trip through _save_settings
            app.opt_default_chat_tab.set("Agent Hub")
            with patch("gui.save_config"), patch("tkinter.messagebox.showinfo"):
                app._save_settings()
            self.assertEqual(app.config_data["embedded_browser"]["default_chat_tab"], "agent_hub")
            self.assertTrue(app.config_data["agent_hub"]["enabled"])
            self.assertEqual(app.active_chat_tab_key, hub_key)

            app.var_show_agent_hub_tab.set(False)
            with patch("gui.save_config"), patch("tkinter.messagebox.showinfo"):
                app._save_settings()
            self.assertFalse(app.config_data["agent_hub"]["enabled"])
            self.assertNotIn("Agent Hub", app.opt_default_chat_tab.cget("values"))
            self.assertEqual(app._nav_buttons[hub_key].winfo_manager(), "pack")
        finally:
            app.destroy()


if __name__ == "__main__":
    unittest.main()
