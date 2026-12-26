"""Tests for the Defrostr v0.9.4 UI changes and test isolation:
- tests never run against the developer's src/config.json (port / public tunnel isolation)
- dialogs, the sidebar navigation and settings scroll and fit the screen (small windows, high DPI)
- the Agent Hub is the first web tab and is selected on launch (embedded_browser.startup_tab)
- the cockpit attaches itself as chat tab control host; the page bridge follows the module switch
"""

import copy
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import customtkinter as ctk  # noqa: E402
import gui  # noqa: E402
import modules.agent_hub as ah  # noqa: E402
import modules.tab_control as tc  # noqa: E402
from modules.embedded_browser import MammouthBrowserFrame  # noqa: E402

HUB_CFG = {
    "enabled": True,
    "active": "alpha",
    "agents": [
        {"id": "alpha", "name": "Alpha", "url": "http://127.0.0.1:9555/", "enabled": True, "sign_in_command": []},
        {"id": "beta", "name": "Beta", "url": "http://127.0.0.1:9556/", "enabled": True, "sign_in_command": [],
         "response_selector": "div.answer"},
    ],
}
DASH = "📊 Dashboard & Live Console"


class TestIsolation(unittest.TestCase):
    def test_tests_never_use_src_config_json(self):
        self.assertNotEqual(Path(config.CONFIG_FILE).resolve(), (SRC_DIR / "config.json").resolve())
        cfg = config.load_config()
        srv = cfg["server"]
        self.assertNotEqual(int(srv["port"]), 8000)
        self.assertFalse(srv["auto_tunnel"])
        self.assertNotEqual(srv["tunnel_mode"], "Tailscale Funnel")
        self.assertIsNone(gui.find_tailscale_binary(""))  # no real tunnel binary during tests


class TestFitWindowToScreen(unittest.TestCase):
    def _win(self, screen_w, screen_h, scaling):
        calls = {}
        win = SimpleNamespace(
            winfo_screenwidth=lambda: screen_w,
            winfo_screenheight=lambda: screen_h,
            _get_window_scaling=lambda: scaling,
            geometry=lambda g: calls.__setitem__("geometry", g),
            minsize=lambda w, h: calls.__setitem__("minsize", (w, h)),
            resizable=lambda a, b: calls.__setitem__("resizable", (a, b)),
        )
        return win, calls

    def test_clamps_to_small_high_dpi_screen(self):
        win, calls = self._win(1366, 768, 1.25)
        w, h = gui.fit_window_to_screen(win, 560, 610, min_width=420, min_height=300)
        self.assertEqual(w, 560)
        self.assertLessEqual(h * 1.25, 768 - 60)  # fits the physical screen incl. taskbar room
        self.assertLess(h, 610)
        self.assertEqual(calls["resizable"], (True, True))
        self.assertLessEqual(calls["minsize"][1], h)
        geo = calls["geometry"]
        self.assertTrue(geo.startswith(f"{w}x{h}+"))
        x, y = (int(v) for v in geo.split("+")[1:3])
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)

    def test_keeps_requested_size_on_large_screen(self):
        win, calls = self._win(3840, 2160, 1.5)
        self.assertEqual(gui.fit_window_to_screen(win, 640, 580), (640, 580))
        self.assertEqual(calls["resizable"], (True, True))

    def test_main_window_minsize_never_exceeds_screen(self):
        win, calls = self._win(1280, 720, 1.5)
        w, h = gui.fit_window_to_screen(win, 1160, 840, min_width=1060, min_height=740, margin=40)
        self.assertLessEqual(calls["minsize"][0], w)
        self.assertLessEqual(calls["minsize"][1], h)
        self.assertLessEqual(w * 1.5, 1280)
        self.assertLessEqual(h * 1.5, 720)


class _AppTestBase(unittest.TestCase):
    @classmethod
    def _make_app(cls, test):
        import tempfile
        tmp_base = tempfile.TemporaryDirectory()
        test.addCleanup(tmp_base.cleanup)
        for p in (
            patch.object(gui, "BASE_DIR", Path(tmp_base.name)),
            patch.object(gui.MammouthControlCenter, "_start_server", lambda self: None),
            patch.object(MammouthBrowserFrame, "ensure_initialized", lambda self: None),
            patch.object(ctk.CTkToplevel, "grab_set", lambda self: None),
        ):
            p.start()
            test.addCleanup(p.stop)
        app = gui.MammouthControlCenter()
        test.addCleanup(lambda: (app.cancel_scheduled_afters() if hasattr(app, "cancel_scheduled_afters") else None, app.destroy()))
        test.addCleanup(tc.get_hub().reset)
        return app


class TestDialogsScroll(_AppTestBase):
    def test_dialogs_have_scrollable_bodies_and_are_resizable(self):
        app = self._make_app(self)
        for dlg in (gui.HostDialog(app), gui.MemoryDialog(app)):
            try:
                self.assertIsInstance(dlg.body, ctk.CTkScrollableFrame)
                self.assertEqual(tuple(bool(v) for v in dlg.resizable()), (True, True))
            finally:
                dlg.destroy()
        app.config_data["agent_hub"] = copy.deepcopy(HUB_CFG)
        editor = app._open_agent_hub_editor("beta")
        try:
            self.assertIsInstance(editor.body, ctk.CTkScrollableFrame)
            self.assertEqual(tuple(bool(v) for v in editor.resizable()), (True, True))
        finally:
            editor.destroy()
        app._show_new_task_dialog()
        task_dlg = app.new_task_dialog
        try:
            self.assertIsInstance(task_dlg.body, ctk.CTkScrollableFrame)
            self.assertEqual(tuple(bool(v) for v in task_dlg.resizable()), (True, True))
        finally:
            task_dlg.destroy()

    def test_sidebar_navigation_scrolls_and_lists_agent_hub_first(self):
        app = self._make_app(self)
        self.assertIsInstance(app.sidebar_nav, ctk.CTkScrollableFrame)
        app.config_data["agent_hub"] = copy.deepcopy(HUB_CFG)
        app._refresh_agent_hub_selector()
        app._apply_provider_tab_visibility()
        order = [k for k, b in app._nav_buttons.items() if b in app.sidebar_nav.pack_slaves()]
        packed = app.sidebar_nav.pack_slaves()
        idx = {k: packed.index(b) for k, b in app._nav_buttons.items() if b in packed}
        self.assertLess(idx[ah.AGENT_HUB_TAB_KEY], idx["🤖 ChatGPT Web"])
        for key in ("🟠 Claude Web", "✨ Gemini Web", "💬 Mammouth AI Web"):
            self.assertLess(idx[ah.AGENT_HUB_TAB_KEY], idx[key])
        self.assertIn(ah.AGENT_HUB_TAB_KEY, order)
        # settings / security / tasks pages scroll as well
        for attr in ("tasks_scroll", "hosts_scroll", "scroll_skills", "memory_scroll"):
            self.assertIsInstance(getattr(app, attr), ctk.CTkScrollableFrame, attr)


class TestTabOrderAndStartup(_AppTestBase):
    def test_agent_hub_is_first_web_tab(self):
        app = self._make_app(self)
        names = list(app.tabview._tab_dict.keys())
        hub_i = names.index(ah.AGENT_HUB_TAB_KEY)
        for key in ("🤖 ChatGPT Web", "🟠 Claude Web", "✨ Gemini Web", "💬 Mammouth AI Web"):
            self.assertLess(hub_i, names.index(key))
        self.assertEqual(app._provider_specs()[0][0], "agent_hub")
        self.assertEqual(app.opt_default_chat_tab.cget("values")[0] if app._is_provider_tab_enabled("agent_hub") else "Agent Hub", "Agent Hub")

    def test_startup_tab_defaults_to_agent_hub(self):
        self.assertEqual(config.DEFAULT_CONFIG["embedded_browser"]["startup_tab"], "agent_hub")
        app = self._make_app(self)
        # hub off (shipped default) -> classic behaviour
        app.config_data["agent_hub"] = {"enabled": False, "active": "", "agents": []}
        self.assertIsNone(app._resolve_startup_tab_key())
        app.config_data["agent_hub"] = copy.deepcopy(HUB_CFG)
        app._refresh_agent_hub_selector()
        self.assertEqual(app._resolve_startup_tab_key(), ah.AGENT_HUB_TAB_KEY)
        with patch.object(app, "_switch_to_agent_hub_tab") as sw, patch.object(app, "_switch_to_active_chat_tab") as act:
            app._schedule_startup_tab(0)
            self.assertGreater(app._startup_view_lock_until, time.time())  # first server auto-open will not override it
            app._open_startup_tab(ah.AGENT_HUB_TAB_KEY)
            sw.assert_called_once()
            act.assert_not_called()
        app.config_data["embedded_browser"]["startup_tab"] = "dashboard"
        self.assertEqual(app._resolve_startup_tab_key(), DASH)
        app.config_data["embedded_browser"]["startup_tab"] = "default_chat"
        self.assertIsNone(app._resolve_startup_tab_key())
        with patch.object(app, "_switch_to_active_chat_tab") as act:
            app._open_startup_tab(None)
            act.assert_called_once()
        app.config_data["embedded_browser"]["startup_tab"] = "bogus"
        self.assertEqual(app._startup_tab_setting(), "agent_hub")

    def test_startup_tab_setting_is_saved(self):
        app = self._make_app(self)
        self.assertEqual(list(app.opt_startup_tab.cget("values")), ["Agent Hub", "Default Chat Tab", "Dashboard"])
        app.opt_startup_tab.set("Dashboard")
        with patch("gui.save_config") as mock_save, patch("tkinter.messagebox.showinfo"), \
                patch("tkinter.messagebox.showerror"), patch("tkinter.messagebox.showwarning"):
            app._save_settings()
        self.assertEqual(app.config_data["embedded_browser"]["startup_tab"], "dashboard")
        self.assertTrue(mock_save.called)


class TestTabControlHostWiring(_AppTestBase):
    def test_host_attached_and_bridge_follows_module_switch(self):
        app = self._make_app(self)
        self.assertIs(tc.get_hub().host, app._tab_host)
        app.config_data["agent_hub"] = copy.deepcopy(HUB_CFG)
        app._refresh_agent_hub_selector()
        host = app._tab_host
        self.assertEqual(host.resolve_target("agent_web"), ("agent_web:alpha", ""))
        self.assertEqual(host.resolve_target("agent_web:beta"), ("agent_web:beta", ""))
        self.assertIsNone(host.resolve_target("agent_web:nope")[0])
        tabs = host.describe_tabs()
        self.assertEqual(tabs[0]["target"], "agent_web:alpha")
        self.assertTrue(tabs[0]["active_agent"])
        self.assertIn("chatgpt_web", [t["target"] for t in tabs])

        alpha = app._get_agent_hub_browser("alpha", create=True)
        self.assertFalse(alpha.tab_bridge_enabled)  # module off by default: no bridge, events ignored
        beta = app._get_agent_hub_browser("beta", create=True)
        self.assertEqual(beta.response_selector, "div.answer")
        app.config_data["modules"]["tab_control"]["enabled"] = True
        app._refresh_tab_bridges()
        self.assertTrue(alpha.tab_bridge_enabled)
        self.assertTrue(app.chatgpt_browser.tab_bridge_enabled)
        # bridge events from the frame land in the hub channel of that tab
        alpha.tab_event_cb({"type": "df_tab", "v": 1, "doc": "abcdef0123456789", "ev": "ready", "busy": False, "login": False, "composer": True, "title": "T"})
        listing = {t["target"]: t for t in tc.get_hub().tabs_list()["tabs"]}
        self.assertEqual(listing["agent_web:alpha"]["state"], "idle")
        app.config_data["agent_hub"]["enabled"] = False
        self.assertIsNone(host.resolve_target("agent_web")[0])
        self.assertIsNone(host.resolve_target("agent_web:alpha")[0])

    def test_close_detaches_host(self):
        app = self._make_app(self)
        host = app._tab_host
        with patch("tkinter.messagebox.askyesno", return_value=True), patch("os._exit"), \
                patch.object(app, "_stop_server"), patch.object(app, "destroy"):
            try:
                app._on_close(force=True)
            except SystemExit:
                pass
        self.assertIsNot(tc.get_hub().host, host)


class TestVersionAlignmentV093(unittest.TestCase):
    def test_version_alignment_v093(self):
        import server
        self.assertEqual(gui.APP_VERSION, "v0.9.9-beta")
        self.assertIn("Defrostr (v0.9.9-beta)", server.mcp.instructions or "")
        self.assertIn('version = "0.9.9-beta"', (SRC_DIR / "pyproject.toml").read_text(encoding="utf-8"))
        build_bat = (SRC_DIR / "build.bat").read_text(encoding="utf-8")
        self.assertIn("Defrostr-v0.9.9-beta-windows-x64.zip", build_bat)
        self.assertIn("DEFROSTR_KEEP_RUNNING", build_bat)
        spec = (SRC_DIR / "Defrostr.spec").read_text(encoding="utf-8")
        self.assertIn("'modules.tab_control'", spec)
        changelog = (SRC_DIR / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertLess(changelog.index("## [0.9.3]"), changelog.index("## [0.9.2]"))
        self.assertTrue((SRC_DIR / "RELEASE_BODY_v0.9.6.md").exists())

    def test_seamless_tabview_hides_top_strip_completely(self):
        import customtkinter as ctk
        root = ctk.CTk()
        root.attributes("-alpha", 0.0)
        try:
            tv = gui._SeamlessTabview(root, border_width=0, corner_radius=0, fg_color=gui.THEME_BG)
            tv.add("tab1")
            tv.insert(0, "tab0")
            tv._set_scaling(1.25, 1.25)
            tv.configure(fg_color=gui.THEME_BG)
            for row in (0, 1, 2):
                self.assertEqual(tv.grid_rowconfigure(row)["minsize"], 0)
            self.assertFalse(bool(tv._segmented_button.winfo_manager()))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
