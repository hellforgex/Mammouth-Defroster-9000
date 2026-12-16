import copy
from types import SimpleNamespace
from unittest.mock import Mock

import config
import gui
import modules.agent_hub as ah
from modules.agent_hub import AGENT_HUB_TAB_KEY
from modules.embedded_browser import MammouthBrowserFrame, _is_trusted_browser_origin


class HubHarness:
    _provider_specs = gui.MammouthControlCenter._provider_specs
    _is_provider_tab_enabled = gui.MammouthControlCenter._is_provider_tab_enabled
    _agent_hub_config = gui.MammouthControlCenter._agent_hub_config
    _get_agent_hub_current_agent = gui.MammouthControlCenter._get_agent_hub_current_agent
    _BUILTIN_WEB_APPS = gui.MammouthControlCenter._BUILTIN_WEB_APPS

    def __init__(self):
        self.config_data = {"agent_hub": {"enabled": False, "agents": []}}
        self._switch_to_chat_tab = Mock()
        self._select_nav_tab = Mock()
        self._refresh_agent_hub_settings_list = Mock()
        self._refresh_agent_hub_selector = Mock()
        self._apply_provider_tab_visibility = Mock()
        self._log = Mock()
        self._hidden_shortcuts = lambda: {AGENT_HUB_TAB_KEY}


def test_chat_menu_keeps_hub_and_opens_builtin_apps_internally(monkeypatch):
    external = Mock(side_effect=AssertionError("Built-in shortcuts must open internally"))
    monkeypatch.setattr(gui.webbrowser, "open", external)
    monkeypatch.setattr(gui.webbrowser, "open_new_tab", external)
    app = HubHarness()
    menu = Mock()
    gui.MammouthControlCenter._chat_apps_menu(app, menu)
    commands = {call.kwargs["label"]: call.kwargs["command"] for call in menu.add_command.call_args_list}
    commands["Agent Hub"]()
    app._switch_to_chat_tab.assert_called_once_with(AGENT_HUB_TAB_KEY)
    assert {"ChatGPT Web", "Claude Web", "Gemini Web", "Mammouth AI Web"} <= commands.keys()
    for label in ("Qwen Chat", "Mistral Vibe Code Web", "Grok", "HuggingChat"):
        assert label in commands
        assert f"{label} (browser)" not in commands
        commands[label]()
        app._select_nav_tab.assert_called_with(label)
    external.assert_not_called()


def test_agent_and_web_app_types_backwards_compat_and_automation_isolation():
    legacy, err, _ = ah.normalize_agent({"name": "Legacy Agent", "url": "https://example.test/legacy",
                                         "sign_in_command": "tool login", "composer_selector": "textarea"})
    assert err == "" and legacy["type"] == "agent"
    assert legacy["sign_in_command"] == ["tool", "login"]
    assert legacy["composer_selector"] == "textarea"

    legacy_blank, err, _ = ah.normalize_agent({"name": "Blank Type", "url": "https://example.test/blank", "type": ""})
    assert err == "" and legacy_blank["type"] == "agent"

    bad_type, err, _ = ah.normalize_agent({"name": "Bad", "url": "https://example.test/x", "type": "other"})
    assert bad_type is None and "Agent or Web App" in err

    webapp, err, _ = ah.normalize_agent({
        "name": "My Web Chat", "url": "https://example.test/web", "type": "web_app",
        "sign_in_command": "tool login", "composer_selector": "textarea", "send_selector": "button", "response_selector": "div",
    })
    assert err == "" and webapp["type"] == "web_app"
    assert webapp["sign_in_command"] == []
    assert webapp["composer_selector"] == "" and webapp["send_selector"] == "" and webapp["response_selector"] == ""

    hub_cfg = {"enabled": True, "active": "my-web-chat", "agents": [webapp, legacy]}
    assert [a["id"] for a in ah.enabled_agents(hub_cfg)] == ["legacy-agent"]
    assert [a["id"] for a in ah.enabled_agents(hub_cfg, include_web_apps=True)] == ["my-web-chat", "legacy-agent"]
    assert ah.get_active_agent(hub_cfg)["id"] == "legacy-agent"
    assert ah.get_active_agent(hub_cfg, include_web_apps=True)["id"] == "my-web-chat"
    assert ah.validate_agent_target("agent_web:my-web-chat", hub_cfg)[0] is None
    assert ah.validate_agent_target("agent_web:legacy-agent", hub_cfg) == ("agent_web:legacy-agent", "")


def test_saving_first_custom_url_does_not_enable_hub(monkeypatch):
    app = HubHarness()
    save = Mock(return_value=True)
    monkeypatch.setattr(gui, "save_config", save)
    method = gui.MammouthControlCenter._save_agent_hub_entry
    ok, err, warnings = method(app, {"name": "My Chat", "url": "https://example.test/a/chat", "type": "web_app"})
    assert ok, err
    assert not warnings
    hub = save.call_args.args[0]["agent_hub"]
    assert hub["enabled"] is False
    assert hub["agents"][0]["type"] == "web_app"
    assert hub["agents"][0]["url"] == "https://example.test/a/chat"
    assert hub["agents"][0]["sign_in_command"] == []
    save.reset_mock()
    ok, err, _ = method(app, {"name": "Not a web app", "url": "file:///example", "type": "web_app"})
    assert not ok and "http" in err
    save.assert_not_called()


def test_hub_off_and_web_app_block_remote_targets_and_browser():
    app = HubHarness()
    app.config_data["agent_hub"]["agents"] = [
        {"id": "my-chat", "name": "My Chat", "url": "https://example.test/chat", "type": "web_app"}
    ]
    app.agent_hub_browsers = {"my-chat": Mock()}
    app.agent_hub_current_id = "my-chat"
    app.agent_hub_frame = SimpleNamespace()
    assert gui.MammouthControlCenter._get_agent_hub_browser(app, "my-chat", create=True) is None
    gui.MammouthControlCenter._update_agent_hub_visibility(app, True)
    app.agent_hub_browsers["my-chat"].ensure_initialized.assert_not_called()
    app.btn_agent_hub_sign_in = Mock()
    result = {"ok": True, "url": "https://example.test/one-use"}
    gui.MammouthControlCenter._finish_agent_hub_sign_in(app, "my-chat", result)
    assert result["url"] is None
    app.agent_hub_browsers["my-chat"].navigate.assert_not_called()
    host = gui.CockpitTabHost(app)
    assert host.resolve_target("agent_web:my-chat")[0] is None
    assert not any(tab["target"].startswith("agent_web:") for tab in host.describe_tabs())

    app.config_data["agent_hub"]["enabled"] = True
    assert host.resolve_target("agent_web:my-chat")[0] is None
    assert host.resolve_target("agent_web")[0] is None
    assert not any(tab["target"].startswith("agent_web:") for tab in host.describe_tabs())
    assert gui.MammouthControlCenter._on_trigger_agent_web_task(app, {"name": "Test", "target": "agent_web:my-chat"}).startswith("Error:")


def test_embedded_only_security_and_no_external_browser(monkeypatch):
    external = Mock(side_effect=AssertionError("embedded_only must never open external browser"))
    monkeypatch.setattr(MammouthBrowserFrame, "_build_ui", lambda self: None)
    monkeypatch.setattr(gui.webbrowser, "open", external)
    frame = MammouthBrowserFrame.__new__(MammouthBrowserFrame)
    frame.embedded_only = True
    frame.brand_name = "Qwen Chat"
    frame._maybe_mark_gemini_auth = lambda uri: False

    args = Mock()
    args.Uri = "file:///C:/Windows/win.ini"
    frame._on_new_window_requested(None, args)
    args.set_Handled.assert_called_once_with(True)
    external.assert_not_called()

    assert not _is_trusted_browser_origin("https://chat.qwen.ai/")
    assert not _is_trusted_browser_origin("https://grok.com/")
    assert not _is_trusted_browser_origin("https://example.test/")
    assert _is_trusted_browser_origin("https://mammouth.ai/")
    assert _is_trusted_browser_origin("http://127.0.0.1:8742/")


def test_hub_widgets_builtin_apps_typed_editor_and_persistence(monkeypatch, tmp_path):
    class WidgetHarness(gui.MammouthControlCenter):
        def __init__(self):
            gui.ctk.CTk.__init__(self)
            self.withdraw()
            self.geometry("800x450")
            self.config_data = config.load_config()
            self.sidebar_visible = True
            self.zen_mode_active = False
            self.tabview = gui.ctk.CTkTabview(self)
            self.tabview.pack(fill="both", expand=True)
            self._settings_tab_key = "Settings"
            self.tab_agent_hub = self.tabview.add(AGENT_HUB_TAB_KEY)
            settings = self.tabview.add(self._settings_tab_key)
            scroll = gui.ctk.CTkScrollableFrame(settings)
            scroll.pack(fill="both", expand=True)
            self._setup_agent_hub_settings_group(scroll)
            self._setup_agent_hub_tab()
            self._setup_builtin_web_app_tabs()
            nav_items = [(tab, label) for _, tab, label, *_ in self._provider_specs()]
            nav_items.extend((label, label) for label in self._BUILTIN_WEB_APPS)
            self._cockpit_nav_items = dict(nav_items)
            self._nav_buttons = {}
            for key, label in self._cockpit_nav_items.items():
                button = gui.ctk.CTkButton(self, text=label, command=lambda k=key: self._select_nav_tab(k))
                button.pack()
                self._nav_buttons[key] = button
            self._setup_agent_hub_sidebar(self)
            self._log = Mock()
            self._calculate_active_endpoint_url = Mock(return_value="http://127.0.0.1:8742/sse")
            self._take_and_copy_screenshot = Mock(return_value=None)
            self._refresh_agent_hub_selector()

        def close(self):
            for callback in self.tk.splitlist(self.tk.call("after", "info")):
                self.tk.call("after", "cancel", callback)
            gui.ctk.CTk.destroy(self)

    class EmbeddedFrame(gui.ctk.CTkFrame):
        def __init__(self, parent, *, start_url, profile_dir, embedded_only=False, zen_toggle_cb=None, screenshot_cb=None, **kwargs):
            super().__init__(parent)
            self.start_url = start_url
            self.profile_dir = profile_dir
            self.embedded_only = embedded_only
            self.zen_toggle_cb = zen_toggle_cb
            self.screenshot_cb = screenshot_cb
            self.ensure_initialized = Mock()
            self.set_tab_visible = Mock()
            self.set_zen_state = Mock()

    monkeypatch.setattr(gui, "BASE_DIR", tmp_path)
    monkeypatch.setattr(gui, "DefrostrBrowserFrame", EmbeddedFrame)
    external = Mock(side_effect=AssertionError("Sidebar apps must not open an external browser"))
    monkeypatch.setattr(gui.webbrowser, "open", external)
    monkeypatch.setattr(gui.webbrowser, "open_new_tab", external)
    monkeypatch.setattr(config, "CONFIG_FILE", tmp_path / "config.json")
    seed = {"agent_hub": {"enabled": False, "agents": []},
            "cockpit_navigation": {"hidden_shortcuts": [AGENT_HUB_TAB_KEY]},
            "gemini_browser": {"enabled": False}}
    assert config.save_config(seed)
    windows = WidgetHarness()
    try:
        windows._apply_section_shortcuts()
        windows._apply_provider_tab_visibility()
        assert windows._nav_buttons[AGENT_HUB_TAB_KEY].winfo_manager() == "pack"
        provider_tabs = {key: tab for key, tab, *_ in windows._provider_specs()}
        assert windows._nav_buttons[provider_tabs["chatgpt"]].winfo_manager() == "pack"
        assert windows._nav_buttons[provider_tabs["gemini"]].winfo_manager() == ""

        for label, (slug, url) in windows._BUILTIN_WEB_APPS.items():
            btn = windows._nav_buttons[label]
            assert btn.winfo_manager() == "pack"
            btn.invoke()
            assert windows.tabview.get() == label
            frame = windows._builtin_web_app_frames[label]
            assert frame.start_url == url
            assert frame.embedded_only is True
            assert frame.zen_toggle_cb == windows.toggle_zen_mode
            assert frame.profile_dir.replace("\\", "/").endswith(f"data/web_app_profiles/{slug}")
            frame.ensure_initialized.assert_called()
            frame.set_tab_visible.assert_called_with(True)
        windows._nav_buttons["Qwen Chat"].invoke()
        assert windows._builtin_web_app_frames["HuggingChat"].set_tab_visible.call_args.args == (False,)
        assert windows._get_active_chat_tab_key() == "Qwen Chat"
        windows.toggle_zen_mode(True)
        windows._builtin_web_app_frames["Qwen Chat"].set_zen_state.assert_called_with(True)
        windows.toggle_zen_mode(False)
        windows._builtin_web_app_frames["Qwen Chat"].set_zen_state.assert_called_with(False)

        qwen_var = Mock()
        qwen_var.get.return_value = False
        windows._set_shortcut_visible("Qwen Chat", qwen_var)
        assert windows._nav_buttons["Qwen Chat"].winfo_manager() == ""
        assert windows.tabview.get() == AGENT_HUB_TAB_KEY
        windows._select_nav_tab("Qwen Chat")
        assert windows.tabview.get() == AGENT_HUB_TAB_KEY
        qwen_var.get.return_value = True
        windows._set_shortcut_visible("Qwen Chat", qwen_var)
        assert windows._nav_buttons["Qwen Chat"].winfo_manager() == "pack"

        windows._nav_buttons[AGENT_HUB_TAB_KEY].invoke()
        assert windows.tabview.get() == AGENT_HUB_TAB_KEY
        assert windows.lbl_agent_hub_empty_title.cget("text") == "Agent Hub is off"
        assert windows.btn_agent_hub_reload.cget("state") == "disabled"
        assert windows.opt_agent_hub_agent.cget("state") == "disabled"
        windows.config_data["agent_hub"]["enabled"] = True
        windows._refresh_agent_hub_selector()
        assert windows.lbl_agent_hub_empty_title.cget("text") == "No chat web apps yet"
        windows.config_data["agent_hub"]["enabled"] = False
        windows._refresh_agent_hub_selector()

        windows.btn_agent_hub_add_app.invoke()
        editor = windows.agent_hub_editor_dialog
        assert editor.title() == "Add Agent or Web App"
        entries = [child for child in editor.body.winfo_children() if isinstance(child, gui.ctk.CTkEntry)]
        kind_picker = next(child for child in editor.body.winfo_children() if isinstance(child, gui.ctk.CTkOptionMenu))
        assert kind_picker.get() == "Web App"
        for agent_only in entries[3:]:
            assert agent_only.cget("state") == "disabled"
        entries[0].insert(0, "My Chat")
        entries[1].insert(0, "https://example.test/own-chat")
        actions = next(child for child in editor.body.winfo_children() if isinstance(child, gui.ctk.CTkFrame))
        submit = next(child for child in actions.winfo_children() if child.cget("text").endswith("Save"))
        submit.invoke()
        assert not editor.winfo_exists()
        assert windows.config_data["agent_hub"]["enabled"] is False
        saved_web = windows.config_data["agent_hub"]["agents"][0]
        assert saved_web["type"] == "web_app" and saved_web["url"] == "https://example.test/own-chat"
        button = windows._agent_hub_sidebar_buttons["my-chat"]
        assert button.winfo_manager() == "pack"
        assert button.cget("text").strip() == "My Chat - Web App"
        assert button.cget("state") == "disabled"
        button.invoke()
        windows._open_agent_hub_sidebar_app("my-chat")
        assert not windows.agent_hub_browsers
        windows.btn_agent_hub_manage.invoke()
        assert windows.tabview.get() == windows._settings_tab_key
        assert windows.agent_hub_settings_group.winfo_exists()

        windows.config_data["agent_hub"]["enabled"] = True
        assert config.save_config(windows.config_data)
        windows._refresh_agent_hub_selector()
        assert button.cget("state") == "normal"

        windows.btn_agent_hub_add_app.invoke()
        editor2 = windows.agent_hub_editor_dialog
        entries2 = [child for child in editor2.body.winfo_children() if isinstance(child, gui.ctk.CTkEntry)]
        kind_picker2 = next(child for child in editor2.body.winfo_children() if isinstance(child, gui.ctk.CTkOptionMenu))
        kind_picker2.set("Agent")
        kind_picker2._command("Agent")
        for agent_only in entries2[3:]:
            assert agent_only.cget("state") == "normal"
        entries2[0].insert(0, "Another Agent")
        entries2[1].insert(0, "https://example.test/another")
        entries2[4].insert(0, "textarea#msg")
        actions2 = next(child for child in editor2.body.winfo_children() if isinstance(child, gui.ctk.CTkFrame))
        submit2 = next(child for child in actions2.winfo_children() if child.cget("text").endswith("Save"))
        submit2.invoke()

        second_button = windows._agent_hub_sidebar_buttons["another-agent"]
        assert second_button.cget("text").strip() == "Another Agent - Agent"
        assert windows._agent_hub_sidebar.pack_slaves() == [second_button, button]
        second_button.invoke()
        assert windows.tabview.get() == AGENT_HUB_TAB_KEY
        assert windows.agent_hub_current_id == "another-agent"
        frame = windows.agent_hub_browsers["another-agent"]
        assert frame.master is windows.agent_hub_container
        assert frame.embedded_only is True
        assert frame.start_url == "https://example.test/another"
        assert frame.winfo_manager() == "pack"
        frame.ensure_initialized.assert_called()
        frame.set_tab_visible.assert_called_with(True)
        assert second_button.cget("fg_color") == gui.THEME_ACCENT

        button.invoke()
        assert windows.agent_hub_current_id == "my-chat"
        assert windows.agent_hub_browsers["my-chat"].start_url == "https://example.test/own-chat"
        assert button.cget("fg_color") == gui.THEME_ACCENT

        renamed = {"id": "renamed", "name": "Renamed Chat", "url": "https://example.test/renamed", "type": "web_app"}
        assert windows._save_agent_hub_entry(renamed, original_id="another-agent")[0]
        assert "another-agent" not in windows._agent_hub_sidebar_buttons
        assert not frame.winfo_exists()
        assert windows._agent_hub_sidebar_buttons["renamed"].cget("text").strip() == "Renamed Chat - Web App"
        windows._agent_hub_sidebar_buttons["renamed"].invoke()
        assert windows.agent_hub_browsers["renamed"].start_url == renamed["url"]
        assert config.load_config()["agent_hub"]["active"] == "renamed"
        with monkeypatch.context() as failed_save:
            failed_save.setattr(gui, "save_config", lambda cfg: False)
            assert not windows._remove_agent_hub_entry("my-chat")
            assert "my-chat" in windows._agent_hub_sidebar_buttons
        assert windows._remove_agent_hub_entry("my-chat")
        assert not button.winfo_exists()
    finally:
        windows.close()

    monkeypatch.setattr(config, "_config_cache", None)
    monkeypatch.setattr(config, "_config_cache_stamp", None)
    restarted = WidgetHarness()
    try:
        assert list(restarted._agent_hub_sidebar_buttons) == ["renamed"]
        assert restarted._agent_hub_sidebar_buttons["renamed"].cget("text").strip() == "Renamed Chat - Web App"
        assert restarted._nav_buttons["Qwen Chat"].winfo_manager() == "pack"
        restarted._agent_hub_sidebar_buttons["renamed"].invoke()
        assert restarted.agent_hub_current_id == "renamed"
        assert restarted.agent_hub_browsers["renamed"].start_url == renamed["url"]
        assert restarted._remove_agent_hub_entry("renamed")
        assert not restarted._agent_hub_sidebar_buttons
        assert not restarted.agent_hub_browsers
        assert restarted.lbl_agent_hub_empty_title.cget("text") == "No chat web apps yet"
        assert not config.load_config()["agent_hub"]["agents"]
    finally:
        restarted.close()
    external.assert_not_called()
