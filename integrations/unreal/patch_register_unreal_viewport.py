"""One-off, idempotent: registers the unreal_viewport tool in server.py / config.py / gui.py / tests."""
from pathlib import Path

SRC = Path(__file__).resolve().parents[2]


def patch(rel: str, pairs: list[tuple[str, str]]) -> None:
    path = SRC / rel
    text = path.read_text(encoding="utf-8")
    changed = False
    for old, new in pairs:
        if new in text:
            continue
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{rel}: anchor found {count}x: {old[:70]!r}")
        text = text.replace(old, new)
        changed = True
    if changed:
        path.write_text(text, encoding="utf-8", newline="")
    print(f"{rel}: {'patched' if changed else 'already up to date'}")


patch("server.py", [
    ("from modules.web_tools import web_fetch\n",
     "from modules.web_tools import web_fetch\nfrom modules.unreal_viewport import unreal_viewport\n"),
    ("Core capabilities (48 consolidated tools total across all 17 modules):",
     "Core capabilities (49 consolidated tools total across all 18 modules):"),
    ('''    "chat_tabs": {
        "module": "tab_control",''',
     '''    "unreal": {
        "module": "unreal_viewport",
        "title": "Unreal Engine Viewport Awareness",
        "description": "What the user sees in the running Unreal Editor (ViewportContext plugin, loopback only).",
        "tools": [
            {"name": "unreal_viewport", "desc": "Camera, crosshair target, selection, visible actors, warnings and viewport screenshot."}
        ]
    },
    "chat_tabs": {
        "module": "tab_control",'''),
    ('''    "tab_control": 6,
}
CORE_TOOL_COUNT = 3''',
     '''    "tab_control": 6,
    "unreal_viewport": 1,
}
CORE_TOOL_COUNT = 3'''),
    ("(45 module + 3 core = 48)", "(46 module + 3 core = 49)"),
    ('''        register()(require_module("web_tools")(web_fetch))
''',
     '''        register()(require_module("web_tools")(web_fetch))

    if mods.get("unreal_viewport", {}).get("enabled", True):
        register()(require_module("unreal_viewport")(unreal_viewport))
'''),
    ('''    "web_fetch": "web_tools", "web_fetch_url": "web_tools", "web_check_status": "web_tools",
''',
     '''    "web_fetch": "web_tools", "web_fetch_url": "web_tools", "web_check_status": "web_tools",
    "unreal_viewport": "unreal_viewport",
'''),
])

patch("config.py", [
    ('''        "tab_control": {
            "enabled": False,  # Opt-in''',
     '''        "unreal_viewport": {
            "enabled": True,
            "name": "Unreal Engine Viewport Awareness",
            "description": "Camera, crosshair target, selection, visible actors, warnings and screenshot of the running Unreal Editor (ViewportContext plugin, 127.0.0.1 only)."
        },
        "tab_control": {
            "enabled": False,  # Opt-in'''),
    ('"label": "⚡ Full Defroster (All 48 Tools)",', '"label": "⚡ Full Defrostr (All 49 Tools)",'),
])

patch("gui.py", [
    ('''            "tab_control": _fmt_cnt("tab_control", "Opt-in"),
''',
     '''            "tab_control": _fmt_cnt("tab_control", "Opt-in"),
            "unreal_viewport": _fmt_cnt("unreal_viewport", "UE Editor"),
'''),
    ('badge_text = f"⚠️ ~{est:,} tokens (48 max tools)"', 'badge_text = f"⚠️ ~{est:,} tokens (49 max tools)"'),
])
