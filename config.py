import copy
import ipaddress
import json
import logging
import os
import re
import secrets
import socket
import sys
import threading
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("config")

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent.resolve()
else:
    BASE_DIR = Path(__file__).parent.resolve()

CONFIG_FILE = BASE_DIR / "config.json"
CONFIG_EXAMPLE_FILE = BASE_DIR / "config.example.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "server": {
        "host": "127.0.0.1",
        "port": 8742,
        "tunnel_mode": "Tailscale Funnel",  # Options: "Tailscale Funnel", "Cloudflare Tunnel", "ngrok", "Direct / LAN IP", "Custom Domain"
        "endpoint_path": "/sse",           # Options: "/sse", "/mcp", "/messages", "/"
        "auto_tunnel": False,              # Safe by Default: Opt-in for public exposure
        "auto_start_server": True,         # Default in v0.4.0: Native MCP server active on launch
        "api_token": "",                   # Generated securely on initial run
        "enforce_auth": True,              # Secure by Default: Require Bearer token
        "allowed_origins": [
            "https://mammouth.ai",
            "https://app.mammouth.ai",
            "https://chatgpt.com",
            "https://chat.openai.com",
            "https://platform.openai.com",
            "https://openai.com",
            "https://claude.ai",
            "https://code.claude.ai",
            "https://app.claude.ai",
            "https://claude.com",
            "https://www.claude.com",
            "https://console.anthropic.com",
            "https://gemini.google.com",
            "https://oauth-redirect.googleusercontent.com",
            "https://oauth-redirect-sandbox.googleusercontent.com",
            "https://oauth-redirect-test.googleusercontent.com",
            "https://vertexaisearch.cloud.google.com",
            "https://chat.qwen.ai",
            "https://qwen.ai",
            "https://chat.mistral.ai",
            "https://grok.com",
            "https://huggingface.co",
            "http://localhost",
            "http://127.0.0.1"
        ],
        "extra_oauth_redirect_hosts": [],  # Additional exact HTTPS OAuth redirect hostnames (no wildcards)
        "workspace_root": "./workspace",
        "enforce_workspace_sandbox": True, # Secure by Default: Sandboxed to workspace
        "protect_secret_files": True,      # Secure by Default: file_read/file_search_text skip .env, tokens, credentials, oauth.db
        "expose_tool_annotations": False,  # Advertise MCP tool annotations (readOnlyHint/destructiveHint); enable for Claude connectors
        "tailscale_path": "",
        "cloudflared_path": "cloudflared",
        "ngrok_path": "ngrok",
        "custom_public_url": "",
        "cloudflare_custom_url": "",
        "ngrok_custom_url": "",
        "public_mcp_url": "",             # Last known public /mcp endpoint, reused across restarts so connectors stay valid
        "appearance_mode": "Dark",         # Options: "System", "Dark", "Light"
        "modern_ui": True,                 # v0.9.7: Modern WebView2 Cockpit Shell (False = classic Tkinter UI)
        "allow_admin_shell": False,        # Secure by Default: Read-Only shell commands only
        "allow_shell_downloads": False,    # Secure by Default: Block shell HTTP/download commands (irm, iwr, curl, wget)
        "enable_tls": False,               # Opt-in for LAN HTTPS
        "registration_token": "",          # Optional: If set, only clients with this token in Authorization header can register OAuth clients
        "ssl_certfile": "",
        "ssl_keyfile": "",
        "auto_check_updates": True,        # Automatically check for updates on startup (once a day)
        "last_update_check_time": 0.0,     # Timestamp of the last update check to limit to 1x daily        # Automatically check for updates on startup
        "start_in_web_tab": False,         # Chat-First Mode: Auto switch to Mammouth AI tab on startup
        "global_hotkey_enabled": True,     # Global hotkey (Ctrl+Shift+M) to summon/toggle Defrostr
        "global_hotkey": "Ctrl+Shift+M",
        "screen_copilot_hotkey_enabled": True, # Global hotkey (Ctrl+Shift+Space) for active window multimodal capture
        "screen_copilot_hotkey": "Ctrl+Shift+Space",
        "smart_clipboard_hotkey_enabled": True, # Global hotkey (Ctrl+Shift+K) for smart clipboard quick actions
        "smart_clipboard_hotkey": "Ctrl+Shift+K",
        "tool_profile": "mammouth_safe",        # Active Tool Profile: "mammouth_safe", "developer", "web_vision", "automation", "all", "custom"
        "tool_allowlist": None,  # None uses profile defaults; [] disables all MCP tools.
        "max_result_chars": 20000,              # v0.9.6: tool answers above this are cut with an explicit truncated marker (0 = no cap)
        "structured_content": False,            # v0.9.6: also send MCP structuredContent (duplicates the JSON text; off saves ~50% of every dict answer)
        "tool_listing": "compact",              # "full" | "compact" (default) | "lazy" | "hub" (task_board + knowledge_hub + catalog + execute + opt. shell)
        "hub_include_shell": True               # In 'hub' mode, keep powershell_exec advertised separately for granular approval popups
    },
    "modules": {

        "memory": {
            "enabled": True,
            "user_char_limit": 1375,
            "memory_char_limit": 2200,
            "core_memory_dir": "./data/memory",
            "name": "Persistent Long-Term Memory",
            "description": "Hermes-style bounded USER.md/MEMORY.md plus searchable SQLite archive."
        },
        "skills": {
            "enabled": True,
            "mirror_markdown": True,
            "dir": "./data/skills",
            "name": "Shared Agent Skills (Hermes-style)",
            "description": "Reusable SKILL.md procedures with progressive disclosure shared across all harnesses."
        },
        "tasks_kanban": {
            "enabled": True,
            "auto_track_chat_tasks": True,
            "name": "Task & Kanban Board",
            "description": "Persistent task tracking and project management (todo, in_progress, done, blocked)."
        },
        "task_scheduler": {
            "enabled": True,
            "name": "Automated Task Scheduler & Triggers",
            "description": "Scheduled & recurring prompt automation in ChatGPT Web, Claude Web, Mammouth Web, Code CLI, and system."
        },
        "file_ops": {
            "enabled": True,
            "name": "File & Code Operations (Sandboxed)",
            "description": "Read, write, search files within workspace, replace code chunks, and directory trees."
        },
        "shell_processes": {
            "enabled": False,  # Disabled by default for security
            "name": "PowerShell & Background Daemons",
            "description": "Execute synchronous commands and manage long-running background tasks. (High Privilege)"
        },
        "putty_ssh": {
            "enabled": False,  # Disabled by default for security
            "name": "PuTTY & SSH Host Manager (DPAPI Encrypted)",
            "description": "Remote shell execution, PuTTY GUI launch, SCP file transfers, and host manager."
        },
        "system_monitor": {
            "enabled": True,
            "name": "System & Hardware Diagnostics",
            "description": "Hardware specs (CPU, RAM, Disks), GPU info, process listing, and Windows Event Logs."
        },
        "web_tools": {
            "enabled": False,  # Disabled by default for security (SSRF prevention)
            "name": "Web Scraper & URL Tools",
            "description": "Fetch and extract clean markdown/text from webpages, and check endpoint status."
        },
        "screen_capture": {
            "enabled": True,
            "name": "Desktop Vision & Screen Capture",
            "require_consent": True,
            "description": "Multi-monitor screenshot capture, downscaling for multimodal LLMs, and workspace saving."
        },
        "mammouth_code": {
            "enabled": False,  # Disabled by default for security
            "name": "Mammouth Code CLI Agent",
            "description": "Terminal coding agent integration: 1-click install, interactive launcher, headless task execution, and dual-bridge MCP sync."
        },
        "desktop_input": {
            "enabled": True,
            "name": "Desktop Mouse & Keyboard Automation",
            "description": "Mouse clicks, movement, drag, scroll, keyboard typing, and hotkeys for browser and desktop automation."
        },
        "google_drive": {
            "enabled": True,
            "name": "Google Drive Cloud Storage",
            "description": "Browse, search, read, download, and upload files to Google Drive with OAuth2/Service Account auth."
        },
        "browser_agent": {
            "enabled": True,
            "name": "Playwright Browser Automation Agent",
            "description": "Full automated browser control via Playwright (Edge/Chrome): navigate, click, fill, snapshots, tabs, and JS execution."
        },
        "workspace_memory": {
            "enabled": True,
            "name": "Sovereign Workspace Memory & Code Search (FTS5 RAG)",
            "description": "Fast SQLite FTS5 code search, AST symbol indexer (functions, classes), and local codebase RAG without external API dependencies."
        },
        "smart_clipboard": {
            "enabled": True,
            "name": "Smart Clipboard AI & Quick-Actions",
            "description": "Unicode clipboard bridge, global hotkey (Ctrl+Shift+K), and AI quick-actions (explain, fix bug, translate, git commit, summarize)."
        },
        "claude_code": {
            "enabled": True,
            "name": "Claude Code CLI & Cloud Sessions",
            "description": "Claude Code CLI agent & cloud sessions: .mcp.json sync, public tunnel bridge, terminal launcher, and cloud execution."
        },
        "unreal_viewport": {
            "enabled": True,
            "name": "Unreal Engine Viewport Awareness",
            "description": "Camera, crosshair target, selection, visible actors, warnings and screenshot of the running Unreal Editor (ViewportContext plugin, 127.0.0.1 only)."
        },
        "tab_control": {
            "enabled": False,  # Opt-in: lets MCP clients type into and read the signed-in embedded chat tabs
            "name": "Chat Tab Control",
            "description": "Send prompts to the embedded web chat tabs (ChatGPT, Claude, Gemini, Mammouth, Agent Hub) and read their answers back."
        },
    },
    "browser_agent": {
        "channel": "msedge",
        "headless": False,
        "viewport_width": 1280,
        "viewport_height": 800,
        "timeout_seconds": 30,
        "user_data_dir": "./data/agent_browser_profile"
    },
    "mammouth_code": {
        "binary_path": "",
        "api_key": "",
        "auto_sync_mcp": True,
        "default_terminal": "wt",          # "wt" (Windows Terminal) or "powershell"
        "headless_timeout_seconds": 180
    },
    "claude_code": {
        "binary_path": "",
        "use_env_var": False,
        "default_cloud": True,
        "default_terminal": "powershell"
    },
    "embedded_browser": {
        "enabled": True,
        "mammouth_enabled": True,
        "start_page": "https://mammouth.ai",
        "default_chat_tab": "chatgpt",
        "startup_tab": "agent_hub",  # Tab selected on launch: "agent_hub" (falls back when the hub is off), "default_chat", "dashboard"
        "auto_open_on_server_start": True,
        "user_data_dir": "./data/browser_profile",
        "quota_sidebar_enabled": True,
        "quota_refresh_interval_seconds": 300,
        "zen_mode": False
    },
    "chatgpt_browser": {
        "enabled": True,
        "start_page": "https://chatgpt.com",
        "user_data_dir": "./data/chatgpt_browser_profile"
    },
    "claude_browser": {
        "enabled": True,
        "start_page": "https://claude.ai",
        "user_data_dir": "./data/claude_browser_profile"
    },
    "gemini_browser": {
        "enabled": True,
        "start_page": "https://gemini.google.com/devmode?hl=en",
        "language": "en-US",
        "user_data_dir": "./data/gemini_browser_profile",
        "devmode_app_name": ""        # Saved DevMode custom app name, re-selected automatically after restart
    },
    # Agent Hub: embed any self-hosted agent web UI (one isolated WebView2 profile per agent).
    # Entry shape: {"id", "name", "url", "enabled", "user_data_dir", "sign_in_command" (argv list,
    # no shell), "composer_selector", "send_selector"}. Shipped with no agents and hidden.
    "agent_hub": {
        "enabled": False,
        "active": "",
        "agents": []
    },
    # ComfyUI workspace link + auto-discovery (v0.9.8, no version bump)
    "comfyui": {
        "url": "http://127.0.0.1:8188"
    },
    # Workspace UI preferences (agent chat panel + manager pixel figure)
    "workspace_ui": {
        "selected_agent": "",
        "agents": ["buffy", "hermes", "agent-zero"],
        "figures": {
            "buffy": True,
            "hermes": True,
            "agent_zero": True,
        },
        "done_retention_days": 30,
        "manager_agent": ""
    }
}


TOOL_PROFILES: dict[str, dict[str, Any]] = {
    "mammouth_safe": {
        "id": "mammouth_safe",
        "name": "Web Chat Safe",
        "label": "🛡️ Web Chat Safe (22 Tools - Recommended)",
        "description": "Recommended lean default for web chats. Core files, shell, browser, desktop vision/input, memory & scheduler (~2,330 tokens).",
        "icon": "🛡️",
        "token_estimate": 2330,
        "tools": [
            "defroster_catalog",
            "defroster_health_check",
            "defroster_execute_tool",
            "directory_list",
            "file_read",
            "file_write",
            "powershell_exec",
            "desktop_open",
            "screen_capture",
            "screen_windows",
            "desktop_get_screen_info",
            "desktop_mouse",
            "desktop_keyboard",
            "browser_navigate",
            "browser_inspect",
            "browser_interact",
            "memory_save",
            "memory_recall",
            "system_get_specs",
            "clipboard_manage",
            "task_schedule_create",
            "task_schedule_manage",
        ]
    },
    "developer": {
        "id": "developer",
        "name": "Developer & Scripting",
        "label": "💻 Developer & Scripting (20 Tools)",
        "description": "File editing & grep, local RAG code search, shell/background processes, vision, diagnostics, and CLI agents (~2,040 tokens).",
        "icon": "💻",
        "token_estimate": 2040,
        "tools": [
            "defroster_catalog",
            "defroster_health_check",
            "defroster_execute_tool",
            "file_read",
            "file_write",
            "file_replace_chunk",
            "file_search_text",
            "directory_list",
            "workspace_code_search",
            "powershell_exec",
            "process_manage",
            "desktop_open",
            "screen_capture",
            "system_get_specs",
            "system_get_processes",
            "memory_save",
            "memory_recall",
            "clipboard_manage",
            "claude_code",
            "mammouth_code",
        ]
    },
    "web_vision": {
        "id": "web_vision",
        "name": "Web & Vision",
        "label": "👁️ Web & Vision (12 Tools)",
        "description": "Consolidated Playwright browser control, desktop screen capture, mouse/keyboard input, and memory (~1,520 tokens).",
        "icon": "👁️",
        "token_estimate": 1520,
        "tools": [
            "defroster_catalog",
            "defroster_execute_tool",
            "browser_navigate",
            "browser_inspect",
            "browser_interact",
            "browser_session",
            "screen_capture",
            "screen_windows",
            "desktop_get_screen_info",
            "desktop_mouse",
            "desktop_keyboard",
            "memory_save",
        ]
    },
    "automation": {
        "id": "automation",
        "name": "Tasks & Automation",
        "label": "⏱️ Tasks & Automation (15 Tools)",
        "description": "Scheduled recurring triggers, chat tab control, Kanban board, local shell, and persistent memory (~1,480 tokens).",
        "icon": "⏱️",
        "token_estimate": 1480,
        "tools": [
            "defroster_catalog",
            "defroster_execute_tool",
            "task_board",
            "task_schedule_create",
            "task_schedule_manage",
            "powershell_exec",
            "desktop_open",
            "memory_save",
            "memory_recall",
            "tabs_list",
            "tab_send",
            "tab_wait_response",
            "tab_read",
            "broadcast",
            "relay",
        ]
    },
    "all": {
        "id": "all",
        "name": "Full Defrostr (All Enabled Modules)",
        "label": "⚡ Full Defrostr (All 49 Tools)",
        "description": "Exposes all active streamlined tools across all enabled modules (~5,240 tokens with every module on; ~620 with server.tool_listing 'lazy').",
        "icon": "⚡",
        "token_estimate": 5240,
        "tools": []
    },
    "custom": {
        "id": "custom",
        "name": "Custom Module Selection",
        "label": "⚙️ Custom Module Selection",
        "description": "Advertise only tools belonging to modules explicitly toggled Active in the GUI below.",
        "icon": "⚙️",
        "token_estimate": 0,
        "tools": []
    }
}


_DNS_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def normalize_extra_oauth_redirect_hosts(raw: Any) -> tuple[list[str], list[str]]:
    """Parse and fail-close validate custom HTTPS OAuth redirect hostnames.

    Accepts a sequence or comma/whitespace-separated string of exact DNS
    hostnames (no wildcards, schemes, paths, ports, or raw IP literals).
    Returns ``(valid_hosts, invalid_entries)`` deduplicated in input order.
    """
    if raw is None:
        return [], []
    if isinstance(raw, str):
        tokens = [tok for tok in re.split(r"[\s,;]+", raw.strip()) if tok]
    elif isinstance(raw, (list, tuple, set)):
        tokens = []
        invalid_non_str: list[str] = []
        for item in raw:
            if isinstance(item, str):
                cleaned = item.strip()
                if cleaned:
                    tokens.append(cleaned)
            elif item is not None:
                invalid_non_str.append(str(item))
        if invalid_non_str and not tokens:
            return [], invalid_non_str
    else:
        return [], [str(raw)]

    valid: list[str] = []
    invalid: list[str] = list(invalid_non_str) if isinstance(raw, (list, tuple, set)) else []
    seen: set[str] = set()

    for token in tokens:
        host = token.strip().lower().rstrip(".")
        if (
            not host
            or len(host) > 253
            or any(ch in host for ch in ("*", "/", "\\", "?", "#", "@", ":", " "))
            or "." not in host
        ):
            invalid.append(token)
            continue
        try:
            ipaddress.ip_address(host.strip("[]"))
            invalid.append(token)
            continue
        except ValueError:
            pass
        labels = host.split(".")
        tld = labels[-1]
        if not all(_DNS_LABEL_RE.match(lbl) for lbl in labels) or not (tld.isalpha() and len(tld) >= 2 or tld.startswith("xn--")):
            invalid.append(token)
            continue
        if host not in seen:
            seen.add(host)
            valid.append(host)

    return valid, invalid


def get_tool_profile(profile_id: str | None = None) -> dict[str, Any]:
    """Retrieve metadata for a specific tool profile (defaults to 'mammouth_safe')."""
    p_id = str(profile_id or '').strip().lower()
    return TOOL_PROFILES.get(p_id, TOOL_PROFILES['mammouth_safe'])


import base64

try:
    import win32crypt
    HAS_DPAPI = True
except ImportError:
    HAS_DPAPI = False


def _encrypt_dpapi(data_str: str) -> str:
    """Encrypt a string using Windows DPAPI and return a 'dpapi:' prefixed base64 string."""
    if not data_str:
        return ""
    if data_str.startswith("dpapi:"):
        return data_str
    if not HAS_DPAPI:
        raise RuntimeError("DPAPI is unavailable. Plaintext fallback is strictly prohibited.")
    try:
        data_bytes = data_str.encode('utf-8')
        encrypted = win32crypt.CryptProtectData(data_bytes, "Defrostr_Token", None, None, None, 0)
        return "dpapi:" + base64.b64encode(encrypted).decode('ascii')
    except Exception as ex:
        raise RuntimeError(f"DPAPI encryption failed: {ex}") from ex


def _decrypt_dpapi(encrypted_str: str) -> str:
    """Decrypt a 'dpapi:' prefixed string using Windows DPAPI."""
    if not encrypted_str:
        return ""
    if not encrypted_str.startswith("dpapi:"):
        return encrypted_str
    if not HAS_DPAPI:
        raise RuntimeError("DPAPI is unavailable. Plaintext fallback is strictly prohibited.")
    try:
        raw_b64 = encrypted_str[6:]
        raw_bytes = base64.b64decode(raw_b64.encode('ascii'))
        decrypted = win32crypt.CryptUnprotectData(raw_bytes, None, None, None, 0)[1]
        return decrypted.decode('utf-8')
    except Exception as ex:
        raise RuntimeError(f"DPAPI decryption failed: {ex}") from ex


def generate_secure_token() -> str:
    """Generate a cryptographically secure 256-bit (64-hex-char) authentication token."""
    return "mc_" + secrets.token_hex(32)


def get_lan_ip() -> str:
    """Detect local network LAN IP (e.g. 192.168.x.x or 10.x.x.x)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception as ex:
        logger.debug(f"Local LAN IP auto-detection fallback to 127.0.0.1: {ex}")
        return "127.0.0.1"


# In-memory cache: load_config() is called on every MCP tool call, so re-reading the file and
# DPAPI-decrypting secrets each time is wasteful. The cache is invalidated by the file's mtime/size.
_config_lock = threading.RLock()
_config_cache: dict[str, Any] | None = None
_config_cache_stamp: tuple | None = None

# Top-level sections that are merged key-by-key from config.json over DEFAULT_CONFIG.
_MERGED_SECTIONS = ("server", "browser_agent", "mammouth_code", "embedded_browser", "chatgpt_browser", "claude_browser", "gemini_browser", "agent_hub", "workspace_ui", "comfyui")


def _config_file_stamp() -> tuple | None:
    try:
        st = CONFIG_FILE.stat()
        return (str(CONFIG_FILE), st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _read_config_from_disk() -> dict[str, Any]:
    """Build the effective configuration from defaults + config.json. Raises on unreadable JSON."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    token_was_present = False
    needs_save = False
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, encoding="utf-8") as f:
            user_cfg = json.load(f)
        for section in _MERGED_SECTIONS:
            if isinstance(user_cfg.get(section), dict):
                cfg[section].update(user_cfg[section])
        # Keep unknown top-level sections (e.g. written by newer/older versions) instead of dropping them
        for key, val in user_cfg.items():
            if key not in cfg:
                cfg[key] = val

        raw_token = cfg["server"].get("api_token", "")
        if raw_token:
            token_was_present = True
            if raw_token.startswith("dpapi:"):
                try:
                    cfg["server"]["api_token"] = _decrypt_dpapi(raw_token)
                except Exception as ex:
                    logger.error(f"Failed to decrypt token, generating a new one: {ex}")
                    cfg["server"]["api_token"] = generate_secure_token()
                    needs_save = True
            else:
                # Manually set plaintext token: keep it but persist encrypted
                needs_save = True

        if isinstance(user_cfg.get("modules"), dict):
            for mod_key, mod_val in user_cfg["modules"].items():
                if mod_key == "unreal_engine":
                    continue  # Retired in v0.5.0
                if mod_key in cfg["modules"] and isinstance(mod_val, dict):
                    cfg["modules"][mod_key].update(mod_val)
                else:
                    cfg["modules"][mod_key] = mod_val

        raw_mc_key = cfg["mammouth_code"].get("api_key", "")
        if raw_mc_key:
            if raw_mc_key.startswith("dpapi:"):
                try:
                    cfg["mammouth_code"]["api_key"] = _decrypt_dpapi(raw_mc_key)
                except Exception as ex:
                    logger.error(f"Failed to decrypt mammouth_code api_key: {ex}")
                    cfg["mammouth_code"]["api_key"] = ""
            else:
                needs_save = True

    # Ensure retired modules are clean
    cfg["modules"].pop("unreal_engine", None)
    valid_extra_hosts, _ = normalize_extra_oauth_redirect_hosts(cfg["server"].get("extra_oauth_redirect_hosts"))
    cfg["server"]["extra_oauth_redirect_hosts"] = valid_extra_hosts

    # Only generate a token if explicitly empty / missing on disk
    if not cfg["server"].get("api_token") and not token_was_present:
        cfg["server"]["api_token"] = generate_secure_token()
        needs_save = True

    if needs_save:
        save_config(cfg)
    return cfg


def load_config() -> dict[str, Any]:
    """Load configuration from config.json, merging with defaults if keys are missing.

    Returns a private deep copy (callers may mutate it). A config.json that cannot be parsed —
    e.g. read while another thread/process is mid-write — never triggers a save: the last good
    configuration is returned instead, so a transient read error can no longer reset the user's
    config (and API token) to defaults.
    """
    global _config_cache, _config_cache_stamp
    with _config_lock:
        stamp = _config_file_stamp()
        if _config_cache is not None and stamp == _config_cache_stamp:
            return copy.deepcopy(_config_cache)
        try:
            cfg = _read_config_from_disk()
        except Exception as ex:
            logger.error(f"Failed to read/parse configuration from {CONFIG_FILE}: {ex}")
            if _config_cache is not None:
                return copy.deepcopy(_config_cache)
            # First load and the file is unreadable: run on defaults in memory, but do NOT overwrite it
            cfg = copy.deepcopy(DEFAULT_CONFIG)
            cfg["server"]["api_token"] = generate_secure_token()
            return cfg
        _config_cache = cfg
        _config_cache_stamp = _config_file_stamp()
        return copy.deepcopy(cfg)


def save_config(config_data: dict[str, Any]) -> bool:
    """Save configuration to config.json atomically (temp file + os.replace), secrets DPAPI-encrypted."""
    global _config_cache, _config_cache_stamp
    try:
        disk_cfg = copy.deepcopy(config_data)
        # Never write retired unreal_engine module to disk
        if "modules" in disk_cfg and "unreal_engine" in disk_cfg["modules"]:
            disk_cfg["modules"].pop("unreal_engine", None)

        raw_tok = disk_cfg.get("server", {}).get("api_token", "")
        if raw_tok and not raw_tok.startswith("dpapi:"):
            encrypted = _encrypt_dpapi(raw_tok)
            if not encrypted.startswith("dpapi:"):
                raise RuntimeError("DPAPI encryption unavailable or failed. Plaintext fallback is strictly prohibited.")
            disk_cfg["server"]["api_token"] = encrypted

        raw_mc_key = disk_cfg.get("mammouth_code", {}).get("api_key", "")
        if raw_mc_key and not raw_mc_key.startswith("dpapi:"):
            encrypted_mc = _encrypt_dpapi(raw_mc_key)
            if not encrypted_mc.startswith("dpapi:"):
                raise RuntimeError("DPAPI encryption unavailable or failed. Plaintext fallback is strictly prohibited.")
            disk_cfg["mammouth_code"]["api_key"] = encrypted_mc

        with _config_lock:
            tmp_path = CONFIG_FILE.with_name(f"{CONFIG_FILE.name}.{os.getpid()}.{threading.get_ident()}.tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(disk_cfg, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            # os.replace is atomic on NTFS: readers see either the old or the new file, never a partial one
            for attempt in range(5):
                try:
                    os.replace(tmp_path, CONFIG_FILE)
                    break
                except PermissionError:
                    # Windows: target briefly locked by a concurrent reader / AV scanner
                    if attempt == 4:
                        raise
                    time.sleep(0.05 * (attempt + 1))
            _config_cache = None
            _config_cache_stamp = None
        return True
    except Exception as e:
        logger.error(f"Failed to save configuration to {CONFIG_FILE}: {e}")
        try:
            if "tmp_path" in locals() and tmp_path.exists():
                tmp_path.unlink()
        except Exception:
            pass
        return False
