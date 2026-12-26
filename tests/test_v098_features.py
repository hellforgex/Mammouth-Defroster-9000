"""Tests for Defrostr v0.9.8: Agent Hub LAN-HTTP tab bridge and Buffy chat app."""
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import gui  # noqa: E402
from modules import cockpit_bridge as cb  # noqa: E402
from modules import embedded_browser as eb  # noqa: E402
from modules import tab_control as tc  # noqa: E402
from modules.task_scheduler import VALID_TARGETS  # noqa: E402


LAN_URL = "http://192.168.1.10:8766/"
LAN_PAGE = "http://192.168.1.10:8766/ui/index"


class TestAgentBridgeLanHttp(unittest.TestCase):
    def test_origin_requires_explicit_opt_in(self):
        self.assertEqual(tc._origin_of(LAN_URL), "")
        self.assertEqual(tc._origin_of(LAN_URL, allow_insecure_http=True), "http://192.168.1.10:8766")
        self.assertEqual(tc._origin_of("https://freebuff.com/?mode=buffy"), "https://freebuff.com")
        self.assertEqual(tc._origin_of("http://127.0.0.1:9120/"), "http://127.0.0.1:9120")

    def test_bridge_script_bakes_lan_origin_only_with_opt_in(self):
        script = tc.build_bridge_script({}, origin=LAN_URL, allow_insecure_http=True)
        self.assertIn('var ORIGIN = "http://192.168.1.10:8766";', script)
        inert = tc.build_bridge_script({}, origin=LAN_URL)
        self.assertIn('var ORIGIN = "";', inert)

    def test_origin_check_is_exact_for_opted_in_lan_origin(self):
        f = eb._is_tab_bridge_origin
        self.assertTrue(f(LAN_PAGE, LAN_URL, allow_insecure_http=True))
        self.assertFalse(f(LAN_PAGE, LAN_URL))
        self.assertFalse(f("http://192.168.1.10:8767/", LAN_URL, allow_insecure_http=True))
        self.assertFalse(f("http://192.168.1.11:8766/", LAN_URL, allow_insecure_http=True))
        self.assertFalse(f("https://192.168.1.10:8766/", LAN_URL, allow_insecure_http=True))
        self.assertFalse(f("http://evil.example/", LAN_URL, allow_insecure_http=True))

    def test_frame_commands_and_events_accept_opted_in_lan_origin(self):
        with patch.object(eb, "HAS_WEBVIEW2", True):
            frame = SimpleNamespace(
                is_embedded=True,
                edge=MagicMock(),
                tab_bridge_enabled=True,
                _nav_completed=True,
                _doc_generation=0,
                start_url=LAN_URL,
                allow_insecure_bridge_origin=True,
                composer_selector="",
                send_selector="",
                response_selector="",
                current_source=lambda: LAN_PAGE,
            )
            frame.tab_outbound_allowed = lambda gen=None: eb.MammouthBrowserFrame.tab_outbound_allowed(frame, gen)
            self.assertTrue(eb.MammouthBrowserFrame.tab_outbound_allowed(frame, 0))
            self.assertTrue(eb.MammouthBrowserFrame.tab_bridge_command(frame, {"op": "ping"}))
            script = eb.MammouthBrowserFrame._tab_bridge_script(frame)
            self.assertIn('var ORIGIN = "http://192.168.1.10:8766";', script)
            self.assertIn(".message-agent-response", script)
            self.assertIn(".message-user", script)
            self.assertIn("#send-button", script)

            frame.allow_insecure_bridge_origin = False
            self.assertFalse(eb.MammouthBrowserFrame.tab_outbound_allowed(frame, 0))

    def test_unified_message_accepts_lan_event_only_when_opted_in(self):
        cb_mock = MagicMock()
        fake = SimpleNamespace(
            tab_event_cb=cb_mock,
            tab_bridge_enabled=True,
            start_url=LAN_URL,
            allow_insecure_bridge_origin=True,
            quota_cb=None,
        )
        evt = {"type": "df_tab", "v": 1, "doc": "abcdef0123456789", "ev": "ready",
               "busy": False, "login": False, "composer": True}
        args = SimpleNamespace(get_WebMessageAsJson=lambda: json.dumps(evt), Source=LAN_PAGE)
        handler = eb.MammouthBrowserFrame._unified_web_message
        handler(fake, None, args)
        cb_mock.assert_called_once()

        cb_mock.reset_mock()
        fake.allow_insecure_bridge_origin = False
        handler(fake, None, args)
        cb_mock.assert_not_called()

    def test_agent_hub_frame_enables_insecure_bridge_origin(self):
        app = gui.MammouthControlCenter.__new__(gui.MammouthControlCenter)
        app.config_data = {
            "agent_hub": {
                "enabled": True,
                "active": "lan",
                "agents": [{"id": "lan", "type": "agent", "name": "LAN", "url": LAN_URL, "enabled": True}],
            }
        }
        app.agent_hub_browsers = {}
        app._agent_hub_frame_types = {}
        app.agent_hub_container = object()
        app._log = lambda msg: None
        captured = {}

        class FakeFrame:
            def __init__(self, *args, **kwargs):
                captured.update(kwargs)

        with patch.object(gui, "DefrostrBrowserFrame", FakeFrame):
            frame = gui.MammouthControlCenter._get_agent_hub_browser(app, "lan", create=True)
        self.assertIsInstance(frame, FakeFrame)
        self.assertTrue(captured.get("allow_insecure_bridge_origin"))


class TestTabBridgeChatProfiles(unittest.TestCase):
    def test_agent_zero_generic_profile_uses_chat_panel_and_real_selectors(self):
        script = tc.build_bridge_script({}, origin=LAN_URL, allow_insecure_http=True)
        self.assertIn("root: ['#right-panel', 'main', '[role=\"main\"]', 'body']", script)
        self.assertIn("#right-panel textarea", script)
        self.assertIn(".message-agent-response .msg-content", script)
        self.assertIn(".message-user .message-text", script)
        self.assertIn("#send-button.stop", script)
        self.assertIn('button[aria-label*="send" i]', script)
        # Agent Zero's send button must win over unrelated chat-button icons.
        self.assertLess(script.index("'#send-button'"), script.index("'button.chat-button'"))

    def test_mammouth_profile_matches_current_nuxt_dom(self):
        script = tc.build_bridge_script({}, origin="https://mammouth.ai/")
        self.assertIn("hostIs('mammouth.ai') ? 'mammouth'", script)
        self.assertIn('textarea[data-slot="base"]', script)
        self.assertIn("[data-index] .markdown-content", script)
        self.assertIn("[data-index] .user-content-span", script)
        self.assertIn('button[aria-label*="send" i]', script)

    def test_chatgpt_profile_has_current_composer_and_localized_send(self):
        script = tc.build_bridge_script({}, origin="https://chatgpt.com/")
        self.assertIn('form div[contenteditable="true"][role="textbox"]', script)
        self.assertIn('div.ProseMirror[contenteditable="true"]', script)
        self.assertIn('button[aria-label*="send" i]', script)
        self.assertIn('button[type="submit"]', script)

    def test_legacy_selectors_cover_agent_zero_mammouth_and_current_chatgpt(self):
        src = (SRC_DIR / "modules" / "embedded_browser.py").read_text(encoding="utf-8")
        self.assertIn("#right-panel #chat-input[contenteditable=\"true\"]", src)
        self.assertIn('textarea[data-slot="base"]', src)
        self.assertIn("#send-button", src.split("var p1List")[1].split(";")[0])


class TestBuffyChatApp(unittest.TestCase):
    def test_buffy_declared_and_addressable(self):
        self.assertEqual(gui.MammouthControlCenter._BUILTIN_WEB_APPS["Buffy"],
                         ("buffy", "https://freebuff.com/?mode=buffy"))
        self.assertIn("buffy_web", tc.FIXED_TARGETS)
        self.assertEqual(tc.normalize_target("buffy_web"), ("buffy_web", ""))
        self.assertIn("buffy_web", VALID_TARGETS)
        self.assertIn("Buffy", cb._WEB_TAB_KEYS)

        script = tc.build_bridge_script({}, origin="https://freebuff.com/?mode=buffy")
        self.assertIn('var ORIGIN = "https://freebuff.com";', script)
        self.assertIn("hostIs('freebuff.com') ? 'buffy'", script)
        self.assertIn("div.composer-input[contenteditable=\"true\"]", script)

    def test_tab_host_resolves_switches_and_lists_buffy(self):
        class AppStub:
            _BUILTIN_WEB_APPS = gui.MammouthControlCenter._BUILTIN_WEB_APPS
            _is_provider_tab_enabled = gui.MammouthControlCenter._is_provider_tab_enabled

            def __init__(self):
                self.config_data = {"agent_hub": {"enabled": False, "agents": []}}
                self._builtin_web_app_frames = {}
                self.selected = None
                self.frame_kwargs = None
                self._builtin_web_app_browser_requests = []

            def _hidden_shortcuts(self):
                return set()

            def _select_nav_tab(self, label):
                self.selected = label

            def _get_builtin_web_app_browser(self, label, create=False):
                self._builtin_web_app_browser_requests.append((label, create))
                if label != "Buffy" or not create:
                    return None
                return SimpleNamespace(is_embedded=True)

        app = AppStub()
        host = gui.CockpitTabHost(app)
        self.assertEqual(host.resolve_target("buffy_web"), ("buffy_web", ""))
        self.assertIsNotNone(host._frame("buffy_web", create=True))
        self.assertEqual(app._builtin_web_app_browser_requests[-1], ("Buffy", True))
        host._switch_to("buffy_web")
        self.assertEqual(app.selected, "Buffy")
        tabs = {t["target"]: t for t in host.describe_tabs()}
        self.assertIn("buffy_web", tabs)
        self.assertEqual(tabs["buffy_web"]["provider"], "Buffy")

    def test_modern_cockpit_dispatch_maps_buffy(self):
        bridge = cb.CockpitBridge(SimpleNamespace())
        self.assertEqual(bridge._resolve_dispatch_target("Buffy"), "buffy_web")
        self.assertEqual(bridge._resolve_dispatch_target("buffy"), "buffy_web")
        self.assertEqual(bridge._resolve_dispatch_target("buffy_web"), "buffy_web")


if __name__ == "__main__":
    unittest.main()
