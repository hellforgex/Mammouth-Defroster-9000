"""Defrostr - GUI-agnostic controller and JSON bridge for the Modern WebView2 Cockpit."""

from __future__ import annotations

import copy
import json
import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

from config import (
    DEFAULT_CONFIG,
    TOOL_PROFILES,
    generate_secure_token,
    load_config,
    normalize_extra_oauth_redirect_hosts,
    save_config,
)

logger = logging.getLogger("cockpit_bridge")

if getattr(sys, "frozen", False):
    _BASE_DIR = Path(sys.executable).parent.resolve()
else:
    _BASE_DIR = Path(__file__).parent.parent.resolve()

DEFAULT_PROMPTS: list[dict[str, str]] = [
    {
        "title": "Screen Inspection & OCR",
        "category": "Vision",
        "description": "Captures your screen to inspect menus, errors, and visible UI.",
        "prompt": "Use the screen_capture tool (target='fullscreen', monitor=1) to take a screenshot of my screen and analyze currently visible windows, error messages, and contents.",
    },
    {
        "title": "System Diagnostics & Top Processes",
        "category": "System",
        "description": "Queries active processes and memory/CPU utilization.",
        "prompt": "Perform system diagnostics using system_get_processes and show me the top 5 processes by memory and CPU usage in a clear table.",
    },
    {
        "title": "Workspace Project Scaffolding",
        "category": "Files",
        "description": "Creates a structured script inside the sandboxed workspace.",
        "prompt": "Create a new Python file 'pipeline.py' in the local workspace using file_write. Implement a clean pipeline with proper error handling and documentation.",
    },
    {
        "title": "Mammouth Code CLI Task",
        "category": "Coding Agent",
        "description": "Launches an interactive or headless task with Mammouth Code CLI.",
        "prompt": "Use mammouth_code (action='run_task') to start a task: 'Analyze the current project and scaffold a modular REST API with tests'.",
    },
    {
        "title": "Google Drive File Search",
        "category": "Cloud",
        "description": "Searches connected Google Drive documents for keywords.",
        "prompt": "Use gdrive_list to search for recent documents and summarize file names, links, and last modified dates in a table.",
    },
    {
        "title": "SSH Linux Server Health Check",
        "category": "Remote",
        "description": "Runs diagnostics on a saved PuTTY/SSH host profile.",
        "prompt": "Use ssh_exec_command on my saved Linux host to run 'uptime && df -h && free -m' and summarize the server health status.",
    },
]

_WEB_TAB_KEYS = (
    "🤖 ChatGPT Web",
    "🟠 Claude Web",
    "✨ Gemini Web",
    "💬 Mammouth AI Web",
    "🧭 Agent Hub",
    "Qwen Chat",
    "Mistral Vibe Code Web",
    "Grok",
    "HuggingChat",
    "Buffy",
)


def _mask_secret(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "•" * len(s)
    return f"{s[:4]}{'•' * 12}{s[-4:]}"


# ---------------------------------------------------------------------------
# Workspace agent chat + manager figure helpers
# ---------------------------------------------------------------------------

_BUILTIN_CHAT_AGENTS: tuple[tuple[str, str, str], ...] = (("Buffy", "buffy_web", "buffy"),)
FIGURE_KEYS: tuple[str, ...] = ("buffy", "hermes", "agent_zero")
FIGURE_LABELS: dict[str, str] = {
    "buffy": "Buffy",
    "hermes": "Hermes",
    "agent_zero": "Agent Zero",
}
WORKSPACE_AGENT_IDS: tuple[str, ...] = ("buffy", "hermes", "agent-zero")
_WORKSPACE_RELOAD_CODES = (
    "unsupported_page", "stale_in_flight", "timeout", "bridge_not_ready",
    "tab_unavailable", "tab_fenced", "composer_not_found", "navigated",
)
# Leftover states that the next send reconciles automatically (at most one reload, never a resend).
_WORKSPACE_AUTO_RECOVER_CODES = (
    "stale_in_flight", "tab_fenced", "navigated", "timeout", "bridge_not_ready", "tab_unavailable",
)
_AGENT_COLORS: dict[str, str] = {
    "buffy": "#f472b6",
    "hermes": "#f59e0b",
    "agent-zero": "#38bdf8",
    "agent_zero": "#38bdf8",
    "agentzero": "#38bdf8",
    "agent zero": "#38bdf8",
}
_AGENT_COLOR_FALLBACKS = ("#a78bfa", "#34d399", "#fb7185", "#60a5fa", "#facc15", "#2dd4bf")

_APPROVAL_HINTS = (
    "approv", "allow", "confirm", "permission", "consent", "authoriz", "allow access", "grant access",
    "erlauben", "genehmig", "zulass", "bestätig", "zustimm", "zugriff gewähren",
    "needs you", "needs a decision", "needs decision", "needs the user", "needs user", "user input",
    "user action", "waiting on you", "waiting for you", "dialog",
)
_LOGIN_HINTS = (
    "sign in", "signed in", "sign-in", "login", "log in", "not_logged_in", "login_required",
    "captcha", "2fa", "verification", "composer_not_empty", "draft", "tab_fenced", "tab_busy",
)
_LLM_GONE_HINTS = (
    "llm unavailable", "llm is gone", "llm gone", "llm not available", "llm not responding",
    "llm_unavailable", "llm_gone", "no llm", "model unavailable", "model is unavailable",
    "model not available", "model gone",
)
_MCP_UNAVAILABLE_HINTS = (
    "mcp unavailable", "mcp is unavailable", "mcp not available", "mcp server unavailable",
    "mcp server not available", "mcp_unavailable", "mcp disconnected", "mcp connection",
    "mcp is down", "mcp down",
)


def _agent_color(agent_id: str, name: str = "") -> str:
    for key in (str(agent_id or "").strip().lower(), str(name or "").strip().lower()):
        if key in _AGENT_COLORS:
            return _AGENT_COLORS[key]
    seed = sum(ord(ch) for ch in f"{agent_id}:{name}")
    return _AGENT_COLOR_FALLBACKS[seed % len(_AGENT_COLOR_FALLBACKS)]


def figure_key_for_agent(agent_id: str = "", name: str = "") -> str:
    raw = f"{agent_id or ''} {name or ''}".strip().lower()
    if "buffy" in raw:
        return "buffy"
    if "hermes" in raw:
        return "hermes"
    if any(tag in raw for tag in ("agent-zero", "agent_zero", "agentzero", "agent zero")):
        return "agent_zero"
    return ""


def normalize_figure_flags(ws_cfg: dict[str, Any] | None) -> dict[str, bool]:
    """Per-figure visibility flags for the three Workspace agents (Buffy, Hermes, Agent Zero)."""
    cfg = ws_cfg if isinstance(ws_cfg, dict) else {}
    flags = {key: True for key in FIGURE_KEYS}
    stored = cfg.get("figures") if isinstance(cfg.get("figures"), dict) else {}
    for key in FIGURE_KEYS:
        if key in stored:
            flags[key] = bool(stored[key])
    return flags


def workspace_chat_reload_hint(target: str, code: str = "") -> str:
    label = "Buffy" if target == "buffy_web" else (
        target.split(":", 1)[1].replace("-", " ").replace("_", " ").title() if ":" in target else target
    )
    if code == "unsupported_page":
        return f"The {label} page is not readable (unsupported page). Reload the tab to recover, then send again."
    if code == "stale_in_flight":
        return f"{label} was stuck on an old request. The stale state was cleared. Reload the tab if the page does not answer."
    if code in ("timeout", "tab_busy"):
        return f"{label} stayed busy. Reload the tab if the page does not answer."
    return f"The {label} tab is not responding. Reload the tab to recover."


def classify_blocked_summary(summary: str) -> str:
    """Classify a stalled card: 'failed' only for a gone LLM / unavailable MCP, 'blocked' only for
    a confirmation/approval request, 'waiting' for sign-in or other user action, and 'blocked'
    for a manual card without a summary."""
    text = str(summary or "").strip().lower()
    if not text:
        return "blocked"
    if any(hint in text for hint in _LLM_GONE_HINTS) or any(hint in text for hint in _MCP_UNAVAILABLE_HINTS):
        return "failed"
    if any(hint in text for hint in _APPROVAL_HINTS):
        return "blocked"
    if any(hint in text for hint in _LOGIN_HINTS):
        return "waiting"
    return "waiting"


def _workspace_agents_from_cfg(cfg: dict[str, Any], app: Any = None) -> list[dict[str, Any]]:
    from modules.agent_hub import normalize_agent_hub

    hidden: set[str] = set()
    if app is not None and hasattr(app, "_hidden_shortcuts"):
        try:
            hidden = set(app._hidden_shortcuts())
        except Exception:
            hidden = set()
    builtin_apps = getattr(app, "_BUILTIN_WEB_APPS", None) if app is not None else None
    if not isinstance(builtin_apps, dict):
        builtin_apps = {"Buffy": ("buffy", "https://freebuff.com/?mode=buffy")}
    agents: list[dict[str, Any]] = []
    for label, target, slug in _BUILTIN_CHAT_AGENTS:
        # Buffy is a fixed Workspace agent (config list: workspace_ui.agents).
        if slug != "buffy" or slug not in WORKSPACE_AGENT_IDS:
            continue
        if label in builtin_apps and label not in hidden:
            meta = builtin_apps.get(label)
            url = str(meta[1]) if isinstance(meta, (tuple, list)) and len(meta) > 1 else ""
            agents.append({
                "target": target,
                "label": label,
                "id": slug,
                "kind": "builtin",
                "color": _agent_color(slug, label),
                "figure": figure_key_for_agent(slug, label),
                "url": url,
            })
    hub = normalize_agent_hub(cfg.get("agent_hub"))
    if hub.get("enabled"):
        for ag in hub.get("agents") or []:
            if ag.get("type") != "agent" or not ag.get("enabled", True):
                continue
            aid = str(ag.get("id") or "").strip()
            aid_norm = aid.lower().replace("_", "-")
            if not aid or aid_norm not in WORKSPACE_AGENT_IDS or aid_norm == "buffy":
                continue  # only Hermes and Agent Zero stay in the Workspace (Buffy is built in)
            name = str(ag.get("name") or aid).strip() or aid
            agents.append({
                "target": f"agent_web:{aid}",
                "label": name,
                "id": aid,
                "kind": "agent",
                "color": _agent_color(aid, name),
                "figure": figure_key_for_agent(aid, name),
                "url": str(ag.get("url") or ""),
            })
    return agents


def _pick_workspace_manager(agents: list[dict[str, Any]], cfg: dict[str, Any]) -> dict[str, Any] | None:
    if not agents:
        return None
    ws_cfg = cfg.get("workspace_ui") if isinstance(cfg.get("workspace_ui"), dict) else {}
    pref = str(ws_cfg.get("manager_agent") or "").strip().lower()
    hub_active = str((cfg.get("agent_hub") or {}).get("active") or "").strip().lower()

    def _matches(agent: dict[str, Any], key: str) -> bool:
        return bool(key) and key in (agent["id"].lower(), agent["target"].lower(), agent["label"].lower())

    if pref:
        for agent in agents:
            if _matches(agent, pref):
                return agent
    if hub_active:
        for agent in agents:
            if _matches(agent, hub_active):
                return agent
    agent_kind = [a for a in agents if a["kind"] == "agent"]
    for agent in agent_kind:
        if "hermes" in agent["id"].lower() or "hermes" in agent["label"].lower():
            return agent
    if agent_kind:
        return agent_kind[0]
    return agents[0]


def _merge_agent_runtime(agents: list[dict[str, Any]], tab_states: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    by_target = {
        str(t.get("target") or ""): t for t in (tab_states or []) if isinstance(t, dict)
    }
    out: list[dict[str, Any]] = []
    for agent in agents:
        tab = by_target.get(agent["target"]) or {}
        state = str(tab.get("state") or "unknown")
        entry = dict(agent)
        if not entry.get("figure"):
            entry["figure"] = figure_key_for_agent(str(agent.get("id") or ""), str(agent.get("label") or ""))
        entry.update({
            "opened": bool(tab.get("opened", False)),
            "state": state,
            "busy": state == "busy" or bool(tab.get("in_flight")),
            "blocked": bool(tab.get("blocked")),
            "queued": int(tab.get("queued") or 0),
            "fenced": str(tab.get("fenced") or ""),
            "detail": str(tab.get("detail") or ""),
            "chat_title": str(tab.get("title") or ""),
        })
        out.append(entry)
    return out


def _active_workspace_target(agents: list[dict[str, Any]], cfg: dict[str, Any]) -> str:
    hub_active = str((cfg.get("agent_hub") or {}).get("active") or "").strip().lower()
    if hub_active:
        for agent in agents:
            if hub_active in (agent["id"].lower(), agent["target"].lower(), agent["label"].lower()):
                return agent["target"]
    mgr = _pick_workspace_manager(agents, cfg)
    return str(mgr["target"]) if mgr else ""


def _build_manager_state(
    manager: dict[str, Any] | None,
    cfg: dict[str, Any],
    tab_states: list[dict[str, Any]] | None,
    tasks: list[dict[str, Any]] | None,
) -> dict[str, Any] | None:
    if manager is None:
        return None
    target = manager["target"]
    aid = manager["id"].lower()
    label = manager["label"].lower()
    active_target = _active_workspace_target(_workspace_agents_from_cfg(cfg), cfg)
    tab = next((t for t in (tab_states or []) if isinstance(t, dict) and str(t.get("target") or "") == target), None) or {}
    tab_state = str(tab.get("state") or "")
    busy = tab_state == "busy" or bool(tab.get("in_flight"))
    status = "working" if busy else "idle"
    reason = "Answering in chat" if busy else ""

    def _targets_manager(task: dict[str, Any]) -> bool:
        raw = str(task.get("target") or "").strip().lower()
        if not raw:
            return False
        if raw in (aid, target.lower(), label):
            return True
        if raw == "agent_web" and active_target == target:
            return True
        return False

    running_task = None
    waiting_task = None
    queued_task = None
    for task in tasks or []:
        if not isinstance(task, dict) or not _targets_manager(task):
            continue
        st = str(task.get("status") or "").strip().lower()
        summary = str(task.get("result_summary") or "").strip()
        if st == "in_progress":
            if summary.lower().startswith("queued"):
                queued_task = queued_task or task
            else:
                running_task = running_task or task
        elif st == "blocked":
            if classify_blocked_summary(summary) in ("blocked", "waiting"):
                waiting_task = waiting_task or task
        elif st == "todo":
            queued_task = queued_task or task

    if running_task is not None:
        busy = True
        status = "working"
        reason = f"Task #{running_task.get('id')} running"
    elif not busy:
        if tab.get("blocked"):
            status = "waiting"
            reason = "Needs your confirmation"
        elif tab_state == "not_logged_in":
            status = "waiting"
            reason = "Needs sign-in"
        elif tab.get("fenced"):
            status = "waiting"
            reason = "Check the chat page"
        elif waiting_task is not None:
            status = "waiting"
            reason = f"Task #{waiting_task.get('id')} needs you"
        elif int(tab.get("queued") or 0) > 0:
            status = "queued"
            reason = f"{int(tab.get('queued') or 0)} queued"
        elif queued_task is not None:
            status = "queued"
            reason = f"Task #{queued_task.get('id')} queued"
        else:
            status = "idle"
            reason = ""
    return {
        "target": target,
        "id": manager["id"],
        "label": manager["label"],
        "color": manager["color"],
        "busy": bool(busy),
        "status": status,
        "reason": reason,
    }


class CockpitBridge:
    """Thread-safe dispatcher translating Modern WebView2 UI actions into Defrostr backend calls."""

    def __init__(self, app: Any):
        self.app = app
        self._ws_readers: dict[str, dict[str, Any]] = {}
        self._handlers: dict[str, Any] = {
            "get_state": self._act_get_state,
            "get_telemetry": self._act_get_telemetry,
            "reveal_token": self._act_reveal_token,
            "navigate": self._act_navigate,
            "toggle_server": self._act_toggle_server,
            "refresh_url": self._act_refresh_url,
            "toggle_rail": self._act_toggle_rail,
            "toggle_zen": self._act_toggle_zen,
            "copy_connector": self._act_copy_connector,
            "sync_qwen_desktop": self._act_sync_qwen_desktop,
            "sync_qwen_cli": self._act_sync_qwen_cli,
            "launch_qwen_cli": self._act_launch_qwen_cli,
            "sync_claude_code": self._act_sync_claude_code,
            "launch_claude_code": self._act_launch_claude_code,
            "save_mammouth_code": self._act_save_mammouth_code,
            "launch_mammouth_code": self._act_launch_mammouth_code,
            "set_tool_profile": self._act_set_tool_profile,
            "set_tool_listing": self._act_set_tool_listing,
            "set_module_enabled": self._act_set_module_enabled,
            "set_tool_allowlist": self._act_set_tool_allowlist,
            "save_security": self._act_save_security,
            "generate_token": self._act_generate_token,
            "save_network_ui": self._act_save_network_ui,
            "agent_hub_save": self._act_agent_hub_save,
            "agent_hub_remove": self._act_agent_hub_remove,
            "agent_hub_sign_in": self._act_agent_hub_sign_in,
            "kanban_create": self._act_kanban_create,
            "kanban_get": self._act_kanban_get,
            "kanban_update": self._act_kanban_update,
            "kanban_delete": self._act_kanban_delete,
            "kanban_handoff": self._act_kanban_handoff,
            "kanban_send_to_chat": self._act_kanban_send_to_chat,
            "kanban_save_to_memory": self._act_kanban_save_to_memory,
            "kanban_cleanup_preview": self._act_kanban_cleanup_preview,
            "kanban_cleanup_delete": self._act_kanban_cleanup_delete,
            "tab_dispatch": self._act_tab_dispatch,
            "workspace_chat_read": self._act_workspace_chat_read,
            "workspace_chat_send": self._act_workspace_chat_send,
            "workspace_chat_open": self._act_workspace_chat_open,
            "workspace_chat_reload": self._act_workspace_chat_reload,
            "workspace_ui_save": self._act_workspace_ui_save,
            "scheduler_create": self._act_scheduler_create,
            "scheduler_toggle": self._act_scheduler_toggle,
            "scheduler_run_now": self._act_scheduler_run_now,
            "scheduler_delete": self._act_scheduler_delete,
            "memory_save": self._act_memory_save,
            "memory_delete": self._act_memory_delete,
            "core_memory_save": self._act_core_memory_save,
            "skill_save": self._act_skill_save,
            "skill_delete": self._act_skill_delete,
            "skills_open_folder": self._act_skills_open_folder,
            "prompt_copy": self._act_prompt_copy,
            "prompt_send": self._act_prompt_send,
            "ssh_save": self._act_ssh_save,
            "ssh_delete": self._act_ssh_delete,
            "ssh_open": self._act_ssh_open,
            "clear_logs": self._act_clear_logs,
            "take_screenshot": self._act_take_screenshot,
            "grant_screen_consent": self._act_grant_screen_consent,
            "pick_workspace_folder": self._act_pick_workspace_folder,
            "open_external_url": self._act_open_external_url,
            "comfyui_open": self._act_comfyui_open,
            "comfyui_check": self._act_comfyui_check,
            "check_updates": self._act_check_updates,
            "open_quickstart": self._act_open_quickstart,
        }

    # ------------------------------------------------------------------
    # State snapshot
    # ------------------------------------------------------------------

    def _cfg(self) -> dict[str, Any]:
        cfg = getattr(self.app, "config_data", None)
        return cfg if isinstance(cfg, dict) else load_config()

    def _copy_text(self, text: str) -> None:
        if hasattr(self.app, "clipboard_clear") and hasattr(self.app, "clipboard_append"):
            try:
                self.app.clipboard_clear()
                self.app.clipboard_append(text)
                return
            except Exception:
                pass
        import pyperclip
        pyperclip.copy(text)

    def _endpoint_urls(self) -> tuple[str, bool, str]:
        if hasattr(self.app, "_resolve_connector_mcp_url"):
            try:
                conn_url, tunnel_live = self.app._resolve_connector_mcp_url()
            except Exception:
                conn_url, tunnel_live = "http://127.0.0.1:8742/mcp", False
        else:
            conn_url, tunnel_live = "http://127.0.0.1:8742/mcp", False
        if hasattr(self.app, "_calculate_active_endpoint_url"):
            try:
                active_url = self.app._calculate_active_endpoint_url()
            except Exception:
                active_url = conn_url
        else:
            active_url = conn_url
        return active_url, bool(tunnel_live), conn_url

    def _collect_tools_info(self, cfg: dict[str, Any]) -> dict[str, Any]:
        import server

        srv = cfg.get("server", {})
        mods = cfg.get("modules", {})
        prof_id = str(srv.get("tool_profile", "mammouth_safe")).strip().lower()
        selected = server._selected_tools(cfg)
        items_out = []
        for name, mod in server.get_tool_picker_items():
            enabled = name in selected if selected is not None else server._selection_allows_tool(
                name, {**cfg, "server": {**srv, "tool_allowlist": [name]}}
            )
            items_out.append({"name": name, "module": mod, "selected": bool(enabled)})

        try:
            tok_est = server.runtime_token_estimate(prof_id)
        except Exception:
            tok_est = TOOL_PROFILES.get(prof_id, {}).get("token_estimate", 0)

        modules_meta = {
            k: {
                "enabled": bool(v.get("enabled", True)) if isinstance(v, dict) else True,
                "name": str(v.get("name", k)) if isinstance(v, dict) else k,
                "description": str(v.get("description", "")) if isinstance(v, dict) else "",
            }
            for k, v in mods.items()
        }
        return {
            "profile_id": prof_id,
            "listing_mode": srv.get("tool_listing", "compact"),
            "token_estimate": tok_est,
            "custom_allowlist": list(selected) if selected is not None else None,
            "profiles": [
                {
                    "id": pid,
                    "name": p.get("name", pid),
                    "label": p.get("label", pid),
                    "description": p.get("description", ""),
                    "token_estimate": p.get("token_estimate", 0),
                }
                for pid, p in TOOL_PROFILES.items()
            ],
            "modules": modules_meta,
            "items": items_out,
        }

    def build_state_snapshot(self, *, reveal_token: bool = False) -> dict[str, Any]:
        cfg = self._cfg()
        srv = cfg.get("server", {})
        eb = cfg.get("embedded_browser", {})
        raw_token = str(srv.get("api_token", "") or "")
        active_url, tunnel_live, connector_url = self._endpoint_urls()

        from modules.agent_hub import normalize_agent_hub
        from modules.qwen_integration import get_qwen_status
        from modules.claude_code import get_claude_code_status
        from modules.mammouth_code import get_mammouth_code_status
        from modules.tasks_kanban import task_list
        from modules.task_scheduler import scheduler_list_tasks
        from modules.memory import memory_get_all

        try:
            tasks_raw = task_list(limit=200)
        except Exception:
            tasks_raw = []
        try:
            sched_raw = scheduler_list_tasks()
        except Exception:
            sched_raw = []
        try:
            mem_raw = memory_get_all(limit=200)
        except Exception:
            mem_raw = []

        hosts_raw: dict[str, Any] = {}
        try:
            if hasattr(self.app, "_load_hosts_file"):
                hosts_raw = self.app._load_hosts_file() or {}
        except Exception:
            hosts_raw = {}
        hosts_safe = [
            {
                "alias": alias,
                "host": str(info.get("host", "")),
                "username": str(info.get("username", "root")),
                "port": int(info.get("port", 22) or 22),
                "has_password": bool(str(info.get("password", "")).strip()),
                "private_key_path": str(info.get("private_key_path", "")),
                "description": str(info.get("description", "")),
            }
            for alias, info in hosts_raw.items()
            if isinstance(info, dict)
        ]

        extra_hosts, _ = normalize_extra_oauth_redirect_hosts(srv.get("extra_oauth_redirect_hosts", []))
        hidden_shortcuts = sorted(self.app._hidden_shortcuts()) if hasattr(self.app, "_hidden_shortcuts") else []
        builtin_apps = [
            {"label": lbl, "slug": meta[0], "url": meta[1]}
            for lbl, meta in getattr(self.app, "_BUILTIN_WEB_APPS", {}).items()
        ]
        hub = normalize_agent_hub(cfg.get("agent_hub"))

        start_ts = getattr(self.app, "server_start_time", None)
        uptime_sec = int(max(0, time.time() - start_ts)) if (getattr(self.app, "is_server_running", False) and start_ts) else 0

        try:
            qwen_stat = get_qwen_status()
        except Exception:
            qwen_stat = {"desktop": {}, "cli": {}}
        try:
            claude_stat = get_claude_code_status()
        except Exception:
            claude_stat = {}
        try:
            mc_stat = get_mammouth_code_status()
        except Exception:
            mc_stat = {}

        log_ring = getattr(self.app, "_cockpit_log_ring", None)
        logs = list(log_ring)[-300:] if log_ring is not None else []

        active_tab = getattr(self.app, "_modern_active_tab", None)
        if not active_tab and hasattr(self.app, "tabview"):
            try:
                active_tab = self.app.tabview.get()
            except Exception:
                active_tab = "overview"

        auth_block: dict[str, Any] = {
            "enforce_auth": bool(srv.get("enforce_auth", True)),
            "allow_query_token": bool(srv.get("allow_query_token", False)),
            "has_token": bool(raw_token),
            "token_masked": _mask_secret(raw_token),
            "extra_oauth_redirect_hosts": extra_hosts,
        }
        if reveal_token:
            auth_block["token_plain"] = raw_token

        tools_info = self._collect_tools_info(cfg)
        telemetry = self._collect_runtime_telemetry(tools_info, tasks_raw)

        tab_states: list[dict[str, Any]] = []
        try:
            from modules.tab_control import get_hub as get_tab_hub

            thub = get_tab_hub()
            if thub.host is not None:
                tab_states = thub.tabs_list().get("tabs", [])
        except Exception:
            tab_states = []

        workspace_chat = self._build_workspace_chat(cfg, tab_states, tasks_raw)
        comfyui_state = self._comfyui_state(cfg, discover=False, save=False, timeout=0.25)
        try:
            from modules.memory import core_memory_read
            core_mem = core_memory_read("both")
        except Exception:
            core_mem = {"user": "", "user_chars": 0, "user_limit": 1375, "memory": "", "memory_chars": 0, "memory_limit": 2200}
        try:
            from modules import skills_store
            skills_raw = skills_store.skill_get_all(limit=200)
            skills_info = skills_store.skills_stats()
        except Exception:
            skills_raw = []
            skills_info = {"total": 0, "uses": 0, "successes": 0, "failures": 0, "dir": ""}

        return {
            "version": str(getattr(self.app, "APP_VERSION", "v0.9.9-beta")),
            "server": {
                "running": bool(getattr(self.app, "is_server_running", False)),
                "uptime_sec": uptime_sec,
                "active_url": active_url,
                "connector_url": connector_url,
                "tunnel_live": tunnel_live,
                "host": str(srv.get("host", "127.0.0.1")),
                "port": int(srv.get("port", 8742) or 8742),
                "tunnel_mode": str(srv.get("tunnel_mode", "Tailscale Funnel")),
                "endpoint_path": str(srv.get("endpoint_path", "/mcp")),
                "auto_tunnel": bool(srv.get("auto_tunnel", False)),
                "auto_start_server": bool(srv.get("auto_start_server", True)),
                "tailscale_path": str(srv.get("tailscale_path", "")),
                "cloudflared_path": str(srv.get("cloudflared_path", "cloudflared")),
                "ngrok_path": str(srv.get("ngrok_path", "ngrok")),
                "custom_public_url": str(srv.get("custom_public_url", "")),
            },
            "auth": auth_block,
            "security": {
                "enforce_workspace_sandbox": bool(srv.get("enforce_workspace_sandbox", True)),
                "protect_secret_files": bool(srv.get("protect_secret_files", True)),
                "workspace_root": str(srv.get("workspace_root", "./workspace")),
                "allow_admin_shell": bool(srv.get("allow_admin_shell", False)),
                "allow_shell_downloads": bool(srv.get("allow_shell_downloads", False)),
                "require_screen_consent": bool(cfg.get("modules", {}).get("screen_capture", {}).get("require_consent", True)),
                "enable_tls": bool(srv.get("enable_tls", False)),
                "expose_tool_annotations": bool(srv.get("expose_tool_annotations", False)),
                "appearance_mode": str(srv.get("appearance_mode", "Dark")),
                "modern_ui": bool(srv.get("modern_ui", True)),
                "auto_track_chat_tasks": bool(cfg.get("modules", {}).get("tasks_kanban", {}).get("auto_track_chat_tasks", True)),
            },
            "ui": {
                "active_tab": active_tab or "overview",
                "rail_collapsed": bool(getattr(self.app, "_modern_rail_collapsed", False)),
                "zen_mode": bool(getattr(self.app, "zen_mode_active", False)),
                "tab_control_enabled": bool(cfg.get("modules", {}).get("tab_control", {}).get("enabled", False)),
                "provider_tabs": {
                    "chatgpt": bool(cfg.get("chatgpt_browser", {}).get("enabled", True)),
                    "claude": bool(cfg.get("claude_browser", {}).get("enabled", True)),
                    "gemini": bool(cfg.get("gemini_browser", {}).get("enabled", True)),
                    "mammouth": bool(eb.get("mammouth_enabled", True)),
                    "agent_hub": bool(hub.get("enabled", False)),
                },
                "default_chat_tab": str(eb.get("default_chat_tab", "chatgpt")),
                "startup_tab": str(eb.get("startup_tab", "agent_hub")),
                "builtin_web_apps": builtin_apps,
                "hidden_shortcuts": hidden_shortcuts,
                "hotkeys": {
                    "global_hotkey_enabled": bool(srv.get("global_hotkey_enabled", True)),
                    "global_hotkey": str(srv.get("global_hotkey", "Ctrl+Shift+M")),
                    "screen_copilot_hotkey_enabled": bool(srv.get("screen_copilot_hotkey_enabled", True)),
                    "screen_copilot_hotkey": str(srv.get("screen_copilot_hotkey", "Ctrl+Shift+Space")),
                    "smart_clipboard_hotkey_enabled": bool(srv.get("smart_clipboard_hotkey_enabled", True)),
                    "smart_clipboard_hotkey": str(srv.get("smart_clipboard_hotkey", "Ctrl+Shift+K")),
                },
            },
            "agent_hub": hub,
            "tools": tools_info,
            "telemetry": telemetry,
            "kanban": tasks_raw,
            "scheduler": sched_raw,
            "memory": mem_raw,
            "core_memory": core_mem,
            "skills": skills_raw,
            "skills_stats": skills_info,
            "tab_states": tab_states,
            "workspace_chat": workspace_chat,
            "comfyui": comfyui_state,
            "prompts": DEFAULT_PROMPTS,
            "hosts": hosts_safe,
            "clients": {
                "qwen": qwen_stat,
                "claude_code": claude_stat,
                "mammouth_code": {
                    "installed": bool(mc_stat.get("installed", False)),
                    "model": str(cfg.get("mammouth_code", {}).get("model", "")),
                    "has_api_key": bool(str(cfg.get("mammouth_code", {}).get("api_key", "")).strip()),
                },
            },
            "logs": logs,
        }

    # ------------------------------------------------------------------
    # Message dispatch
    # ------------------------------------------------------------------

    def handle_message(self, payload: dict[str, Any]) -> dict[str, Any]:
        req_id = payload.get("id")
        action = str(payload.get("action") or "").strip()
        params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
        handler = self._handlers.get(action)
        if handler is None:
            return {"ok": False, "id": req_id, "error": f"Unknown cockpit action: {action}"}
        try:
            data = handler(params)
            return {"ok": True, "id": req_id, "data": data}
        except Exception as ex:
            logger.warning("Cockpit action %s failed: %s", action, ex)
            return {"ok": False, "id": req_id, "error": str(ex)}

    def _collect_runtime_telemetry(
        self,
        tools_info: dict[str, Any] | None = None,
        tasks_raw: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Collect lightweight, non-sensitive CPU/RAM, tool-count, and task telemetry for the Cockpit UI."""
        cpu_pct = 0.0
        ram_pct = 0.0
        try:
            import psutil

            cpu_pct = round(float(psutil.cpu_percent(interval=None)), 1)
            ram_pct = round(float(psutil.virtual_memory().percent), 1)
        except Exception:
            pass

        items = (tools_info or {}).get("items") or []
        mods = (tools_info or {}).get("modules") or {}
        if tasks_raw is None:
            try:
                from modules.tasks_kanban import task_list

                tasks_raw = task_list(limit=200)
            except Exception:
                tasks_raw = []
        open_tasks = sum(1 for t in tasks_raw if t.get("status") in ("todo", "in_progress", "blocked"))
        in_progress_tasks = sum(1 for t in tasks_raw if t.get("status") == "in_progress")
        return {
            "cpu_percent": cpu_pct,
            "ram_percent": ram_pct,
            "tools_active": sum(1 for it in items if it.get("selected")),
            "tools_total": len(items),
            "modules_enabled": sum(1 for m in mods.values() if isinstance(m, dict) and m.get("enabled")),
            "modules_total": len(mods),
            "open_tasks_count": open_tasks,
            "in_progress_count": in_progress_tasks,
        }

    def _act_get_state(self, params: dict[str, Any]) -> dict[str, Any]:
        return self.build_state_snapshot(reveal_token=bool(params.get("reveal_token", False)))

    def _act_get_telemetry(self, _params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        tools_info = self._collect_tools_info(cfg)
        start_ts = getattr(self.app, "server_start_time", None)
        uptime_sec = int(max(0, time.time() - start_ts)) if (getattr(self.app, "is_server_running", False) and start_ts) else 0
        return {
            "uptime_sec": uptime_sec,
            **self._collect_runtime_telemetry(tools_info),
        }

    def _act_reveal_token(self, _params: dict[str, Any]) -> dict[str, Any]:
        tok = str(self._cfg().get("server", {}).get("api_token", "") or "")
        return {"token": tok}

    def _act_navigate(self, params: dict[str, Any]) -> dict[str, Any]:
        target = str(params.get("target") or "overview").strip()
        self.app._modern_active_tab = target
        if target.startswith("agent_hub:") and hasattr(self.app, "_open_agent_hub_sidebar_app"):
            agent_id = target.split(":", 1)[1]
            self.app._open_agent_hub_sidebar_app(agent_id)
        elif target in _WEB_TAB_KEYS and hasattr(self.app, "_select_nav_tab"):
            self.app._select_nav_tab(target)
        elif hasattr(self.app, "_sync_modern_layout"):
            self.app._sync_modern_layout()
        return {"active_tab": target, "state": self.build_state_snapshot()}

    def _act_toggle_server(self, _params: dict[str, Any]) -> dict[str, Any]:
        self.app.toggle_server()
        return {"state": self.build_state_snapshot()}

    def _act_refresh_url(self, _params: dict[str, Any]) -> dict[str, Any]:
        if hasattr(self.app, "_refresh_all_endpoint_labels"):
            self.app._refresh_all_endpoint_labels()
        return {"state": self.build_state_snapshot()}

    def _act_toggle_rail(self, params: dict[str, Any]) -> dict[str, Any]:
        if "collapsed" in params:
            self.app._modern_rail_collapsed = bool(params["collapsed"])
        else:
            self.app._modern_rail_collapsed = not bool(getattr(self.app, "_modern_rail_collapsed", False))
        if hasattr(self.app, "_sync_modern_layout"):
            self.app._sync_modern_layout()
        return {"rail_collapsed": self.app._modern_rail_collapsed}

    def _act_toggle_zen(self, params: dict[str, Any]) -> dict[str, Any]:
        enable = params.get("enable")
        self.app.toggle_zen_mode(None if enable is None else bool(enable))
        if hasattr(self.app, "_sync_modern_layout"):
            self.app._sync_modern_layout()
        return {"zen_mode": bool(getattr(self.app, "zen_mode_active", False))}

    def _act_copy_connector(self, params: dict[str, Any]) -> dict[str, Any]:
        kind = str(params.get("client") or "url").strip().lower()
        cfg = self._cfg()
        token = str(cfg.get("server", {}).get("api_token", "") or "")
        active_url, tunnel_live, conn_url = self._endpoint_urls()
        from modules.qwen_integration import build_qwen_cli_snippet, build_qwen_desktop_snippet, normalize_mcp_http_url

        http_url = normalize_mcp_http_url(conn_url)
        hint = ""
        if kind == "token":
            copied = token
            title = "Bearer API Token copied"
        elif kind == "qwen_desktop":
            copied = json.dumps(build_qwen_desktop_snippet(http_url, token), indent=2)
            title = "Qwen Desktop httpStream config copied"
            hint = "Paste into %APPDATA%\\Qwen\\settings.json or click 'Sync Qwen Desktop' to apply automatically."
        elif kind == "qwen_cli_oauth":
            copied = json.dumps(build_qwen_cli_snippet(http_url, use_oauth=True), indent=2)
            title = "Qwen Code CLI OAuth config copied"
            hint = "Add to ~/.qwen/settings.json (or click 'Sync Qwen CLI'), then run /mcp auth inside qwen."
        elif kind == "mcp_json":
            copied = json.dumps(
                {"mcpServers": {"defrostr": {"type": "http", "url": http_url, "headers": {"Authorization": f"Bearer {token}"}}}},
                indent=2,
            )
            title = "MCP JSON snippet copied"
        elif kind in ("gemini", "chatgpt", "claude", "mammouth"):
            copied = conn_url
            title = f"{kind.capitalize()} MCP URL copied"
            if kind == "gemini":
                hint = "In Gemini DevMode (?hl=en): '+ Create new' -> paste URL -> leave OAuth Client ID/Secret blank -> paste Bearer key on consent."
            elif kind in ("chatgpt", "claude"):
                hint = "Add Custom Connector -> paste URL -> leave OAuth ID/Secret blank -> authorize with your Defrostr Bearer key."
            if not tunnel_live:
                hint = ("No live public HTTPS tunnel detected (enable Tailscale Funnel or Cloudflare first). " + hint).strip()
        else:
            copied = active_url
            title = "Endpoint URL copied"
        self._copy_text(copied)
        if hasattr(self.app, "_log"):
            self.app._log(f"[CLIPBOARD] {title}")
        return {"title": title, "hint": hint, "preview": copied if kind != "token" else _mask_secret(copied)}

    def _act_sync_qwen_desktop(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.qwen_integration import sync_qwen_desktop_mcp
        target_cloud = bool(params.get("cloud", True))
        url, _, _ = self._endpoint_urls()
        res = sync_qwen_desktop_mcp(
            server_url=url if target_cloud else None,
            api_token=str(self._cfg().get("server", {}).get("api_token", "")),
            target_cloud=target_cloud,
        )
        if hasattr(self.app, "_log"):
            self.app._log(f"[QWEN] Synced Qwen Desktop MCP config -> {res['url']}")
        return {"result": res, "state": self.build_state_snapshot()}

    def _act_sync_qwen_cli(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.qwen_integration import sync_qwen_cli_mcp
        use_oauth = bool(params.get("use_oauth", True))
        target_cloud = bool(params.get("cloud", True))
        res = sync_qwen_cli_mcp(
            api_token=str(self._cfg().get("server", {}).get("api_token", "")),
            target_cloud=target_cloud,
            use_oauth=use_oauth,
        )
        if hasattr(self.app, "_log"):
            self.app._log(f"[QWEN CLI] Synced ~/.qwen/settings.json ({res['auth_mode']}) -> {res['url']}")
        return {"result": res, "state": self.build_state_snapshot()}

    def _act_launch_qwen_cli(self, _params: dict[str, Any]) -> dict[str, Any]:
        from modules.qwen_integration import launch_qwen_terminal
        return launch_qwen_terminal()

    def _act_sync_claude_code(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.claude_code import sync_claude_code_mcp
        res = sync_claude_code_mcp(
            target_cloud=bool(params.get("cloud", True)),
            use_oauth=bool(params.get("use_oauth", False)),
            api_token=str(self._cfg().get("server", {}).get("api_token", "")),
        )
        return {"result": res, "state": self.build_state_snapshot()}

    def _act_launch_claude_code(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.claude_code import launch_claude_terminal
        return launch_claude_terminal(cloud=bool(params.get("cloud", True)))

    def _act_save_mammouth_code(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        mc = cfg.setdefault("mammouth_code", {})
        if "model" in params:
            mc["model"] = str(params["model"]).strip()
        if params.get("api_key"):
            mc["api_key"] = str(params["api_key"]).strip()
        save_config(cfg)
        return {"state": self.build_state_snapshot()}

    def _act_launch_mammouth_code(self, _params: dict[str, Any]) -> dict[str, Any]:
        from modules.mammouth_code import launch_mammouth_terminal
        return launch_mammouth_terminal()

    def _act_set_tool_profile(self, params: dict[str, Any]) -> dict[str, Any]:
        prof_id = str(params.get("profile_id") or "mammouth_safe").strip().lower()
        if prof_id not in TOOL_PROFILES:
            raise ValueError(f"Unknown tool profile: {prof_id}")
        cfg = self._cfg()
        cfg.setdefault("server", {})["tool_profile"] = prof_id
        save_config(cfg)
        if hasattr(self.app, "curr_tool_profile_id"):
            self.app.curr_tool_profile_id = prof_id
        if hasattr(self.app, "var_tool_profile") and prof_id in getattr(self.app, "_profile_label_by_id", {}):
            self.app.var_tool_profile.set(self.app._profile_label_by_id[prof_id])
        import server
        server.register_active_tools()
        server.broadcast_tool_list_changed()
        return {"state": self.build_state_snapshot()}

    def _act_set_tool_listing(self, params: dict[str, Any]) -> dict[str, Any]:
        mode = str(params.get("mode") or "compact").strip().lower()
        if mode not in ("compact", "lazy", "hub", "full"):
            raise ValueError(f"Unknown tool listing mode: {mode}")
        cfg = self._cfg()
        cfg.setdefault("server", {})["tool_listing"] = mode
        save_config(cfg)
        if isinstance(getattr(self.app, "config_data", None), dict):
            self.app.config_data.setdefault("server", {})["tool_listing"] = mode
        try:
            import server
            server.broadcast_tool_list_changed()
        except Exception:
            pass
        return {"mode": mode, "state": self.build_state_snapshot()}

    def _act_set_module_enabled(self, params: dict[str, Any]) -> dict[str, Any]:
        mod = str(params.get("module") or "").strip()
        enabled = bool(params.get("enabled", True))
        cfg = self._cfg()
        mods = cfg.setdefault("modules", {})
        if mod not in mods or not isinstance(mods[mod], dict):
            raise ValueError(f"Unknown module: {mod}")
        mods[mod]["enabled"] = enabled
        save_config(cfg)
        if mod == "tab_control" and hasattr(self.app, "_refresh_tab_bridges"):
            try:
                self.app._refresh_tab_bridges()
            except Exception:
                pass
        import server
        server.register_active_tools()
        server.broadcast_tool_list_changed()
        return {"state": self.build_state_snapshot()}

    def _act_set_tool_allowlist(self, params: dict[str, Any]) -> dict[str, Any]:
        allowlist = params.get("allowlist")
        if allowlist is not None:
            if not isinstance(allowlist, list) or not all(isinstance(x, str) and x for x in allowlist):
                raise ValueError("allowlist must be a list of tool names or null")
        cfg = self._cfg()
        cfg.setdefault("server", {})["tool_allowlist"] = allowlist
        save_config(cfg)
        import server
        server.register_active_tools()
        server.broadcast_tool_list_changed()
        return {"state": self.build_state_snapshot()}

    def _act_save_security(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        srv = cfg.setdefault("server", {})
        valid_hosts, invalid_hosts = normalize_extra_oauth_redirect_hosts(params.get("extra_oauth_redirect_hosts", []))

        for key in (
            "enforce_auth",
            "allow_query_token",
            "enforce_workspace_sandbox",
            "protect_secret_files",
            "allow_admin_shell",
            "allow_shell_downloads",
            "enable_tls",
            "expose_tool_annotations",
        ):
            if key in params:
                srv[key] = bool(params[key])

        if "workspace_root" in params:
            srv["workspace_root"] = str(params["workspace_root"]).strip() or "./workspace"
        if params.get("api_token"):
            srv["api_token"] = str(params["api_token"]).strip()
        srv["extra_oauth_redirect_hosts"] = valid_hosts

        if "require_screen_consent" in params:
            cfg.setdefault("modules", {}).setdefault("screen_capture", {})["require_consent"] = bool(
                params["require_screen_consent"]
            )
        if "auto_track_chat_tasks" in params:
            cfg.setdefault("modules", {}).setdefault("tasks_kanban", {})["auto_track_chat_tasks"] = bool(
                params["auto_track_chat_tasks"]
            )

        self._sync_tk_security_vars(cfg)
        save_config(cfg)
        if hasattr(self.app, "_refresh_all_endpoint_labels"):
            self.app._refresh_all_endpoint_labels()
        if hasattr(self.app, "_update_workspace_button_labels"):
            self.app._update_workspace_button_labels()
        return {"invalid_hosts": invalid_hosts, "state": self.build_state_snapshot()}

    def _sync_tk_security_vars(self, cfg: dict[str, Any]) -> None:
        srv = cfg.get("server", {})
        mapping = {
            "var_enforce_auth": srv.get("enforce_auth", True),
            "var_allow_query_token": srv.get("allow_query_token", False),
            "var_sandbox": srv.get("enforce_workspace_sandbox", True),
            "var_protect_secret_files": srv.get("protect_secret_files", True),
            "var_admin_shell": srv.get("allow_admin_shell", False),
            "var_shell_downloads": srv.get("allow_shell_downloads", False),
            "var_enable_tls": srv.get("enable_tls", False),
            "var_expose_tool_annotations": srv.get("expose_tool_annotations", False),
            "var_screen_req_consent": cfg.get("modules", {}).get("screen_capture", {}).get("require_consent", True),
        }
        for attr, val in mapping.items():
            var = getattr(self.app, attr, None)
            if var is not None and hasattr(var, "set"):
                try:
                    var.set(bool(val))
                except Exception:
                    pass
        if hasattr(self.app, "entry_extra_oauth_hosts"):
            try:
                hosts_str = ", ".join(srv.get("extra_oauth_redirect_hosts", []))
                self.app.entry_extra_oauth_hosts.delete(0, "end")
                if hosts_str:
                    self.app.entry_extra_oauth_hosts.insert(0, hosts_str)
            except Exception:
                pass
        if hasattr(self.app, "entry_workspace"):
            try:
                self.app.entry_workspace.delete(0, "end")
                self.app.entry_workspace.insert(0, str(srv.get("workspace_root", "./workspace")))
            except Exception:
                pass
        if hasattr(self.app, "entry_token") and srv.get("api_token"):
            try:
                self.app.entry_token.delete(0, "end")
                self.app.entry_token.insert(0, str(srv["api_token"]))
            except Exception:
                pass

    def _act_generate_token(self, _params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        tok = generate_secure_token()
        cfg.setdefault("server", {})["api_token"] = tok
        self._sync_tk_security_vars(cfg)
        save_config(cfg)
        if hasattr(self.app, "_log"):
            self.app._log("[SECURITY] Generated new Bearer API token.")
        return {"token": tok, "state": self.build_state_snapshot(reveal_token=True)}

    def _act_save_network_ui(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        srv = cfg.setdefault("server", {})
        eb = cfg.setdefault("embedded_browser", {})

        if "host" in params:
            srv["host"] = str(params["host"]).strip() or "127.0.0.1"
        if "port" in params:
            try:
                srv["port"] = max(1, min(65535, int(params["port"])))
            except (TypeError, ValueError):
                pass
        if "endpoint_path" in params:
            srv["endpoint_path"] = str(params["endpoint_path"]).strip() or "/mcp"
        if "tunnel_mode" in params:
            srv["tunnel_mode"] = str(params["tunnel_mode"]).strip() or "Tailscale Funnel"
        for bkey in ("auto_tunnel", "auto_start_server", "modern_ui"):
            if bkey in params:
                srv[bkey] = bool(params[bkey])
        for skey in ("tailscale_path", "cloudflared_path", "ngrok_path", "custom_public_url"):
            if skey in params:
                srv[skey] = str(params[skey]).strip()
        if "appearance_mode" in params and params["appearance_mode"] in ("Dark", "Light", "System"):
            srv["appearance_mode"] = params["appearance_mode"]
            try:
                import customtkinter as ctk
                ctk.set_appearance_mode(srv["appearance_mode"])
            except Exception:
                pass
        if isinstance(params.get("hotkeys"), dict):
            hk = params["hotkeys"]
            for k in (
                "global_hotkey_enabled",
                "global_hotkey",
                "screen_copilot_hotkey_enabled",
                "screen_copilot_hotkey",
                "smart_clipboard_hotkey_enabled",
                "smart_clipboard_hotkey",
            ):
                if k in hk:
                    srv[k] = hk[k]
        if isinstance(params.get("provider_tabs"), dict):
            pt = params["provider_tabs"]
            if "chatgpt" in pt:
                cfg.setdefault("chatgpt_browser", {})["enabled"] = bool(pt["chatgpt"])
            if "claude" in pt:
                cfg.setdefault("claude_browser", {})["enabled"] = bool(pt["claude"])
            if "gemini" in pt:
                cfg.setdefault("gemini_browser", {})["enabled"] = bool(pt["gemini"])
            if "mammouth" in pt:
                eb["mammouth_enabled"] = bool(pt["mammouth"])
            if "agent_hub" in pt:
                cfg.setdefault("agent_hub", copy.deepcopy(DEFAULT_CONFIG["agent_hub"]))["enabled"] = bool(pt["agent_hub"])
        if "hidden_shortcuts" in params and isinstance(params["hidden_shortcuts"], list):
            eb["hidden_shortcuts"] = [str(x) for x in params["hidden_shortcuts"] if isinstance(x, str)]
        if "default_chat_tab" in params:
            eb["default_chat_tab"] = str(params["default_chat_tab"])
        if "startup_tab" in params:
            eb["startup_tab"] = str(params["startup_tab"])

        save_config(cfg)
        if hasattr(self.app, "_apply_provider_tab_visibility"):
            self.app._apply_provider_tab_visibility()
        if hasattr(self.app, "_apply_section_shortcuts"):
            self.app._apply_section_shortcuts()
        if hasattr(self.app, "_refresh_all_endpoint_labels"):
            self.app._refresh_all_endpoint_labels()
        if hasattr(self.app, "_sync_modern_layout"):
            self.app._sync_modern_layout()
        return {"state": self.build_state_snapshot()}

    def _act_agent_hub_save(self, params: dict[str, Any]) -> dict[str, Any]:
        entry = params.get("entry") if isinstance(params.get("entry"), dict) else params
        original_id = params.get("original_id")
        ok, err, warnings = self.app._save_agent_hub_entry(entry, original_id=original_id)
        if not ok:
            raise ValueError(err or "Could not save Agent Hub entry.")
        return {"warnings": warnings, "state": self.build_state_snapshot()}

    def _act_agent_hub_remove(self, params: dict[str, Any]) -> dict[str, Any]:
        agent_id = str(params.get("id") or "").strip()
        if not self.app._remove_agent_hub_entry(agent_id):
            raise ValueError(f"Unknown or removable agent failed: {agent_id}")
        return {"state": self.build_state_snapshot()}

    def _act_agent_hub_sign_in(self, params: dict[str, Any]) -> dict[str, Any]:
        agent_id = str(params.get("id") or "").strip()
        if hasattr(self.app, "_trigger_agent_hub_sign_in"):
            self.app._trigger_agent_hub_sign_in(agent_id)
        return {"started": True}

    def _act_kanban_create(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.tasks_kanban import task_create
        res = task_create(
            title=str(params.get("title") or "").strip(),
            description=str(params.get("description") or "").strip(),
            priority=str(params.get("priority") or "medium").strip(),
            status=str(params.get("status") or "todo").strip(),
            source=str(params.get("source") or "manual").strip(),
            target=str(params.get("target") or "").strip(),
        )
        return {"task": res, "state": self.build_state_snapshot()}

    def _act_kanban_get(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.tasks_kanban import task_get
        return {"task": task_get(task_id=int(params["id"]))}

    def _act_kanban_update(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.tasks_kanban import task_update
        res = task_update(
            task_id=int(params["id"]),
            status=params.get("status"),
            title=params.get("title"),
            description=params.get("description"),
            priority=params.get("priority"),
            target=params.get("target"),
            result_summary=params.get("result_summary"),
            artifact_path=params.get("artifact_path"),
        )
        return {"task": res, "state": self.build_state_snapshot()}

    def _act_kanban_delete(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.tasks_kanban import task_delete
        msg = task_delete(task_id=int(params["id"]))
        return {"message": msg, "state": self.build_state_snapshot()}

    def _act_kanban_handoff(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.tasks_kanban import format_handoff, task_list
        include_desc = bool(params.get("include_description", False))
        task_id = params.get("id")
        tasks = task_list(limit=200)
        if task_id is not None:
            tasks = [t for t in tasks if str(t.get("id")) == str(task_id)]
        draft = "\n".join(format_handoff(t, include_description=include_desc) for t in tasks)
        return {"draft": draft}

    def _act_kanban_save_to_memory(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.memory import memory_save_clean
        from modules.tasks_kanban import task_get, task_update

        tid = int(params["id"])
        card = task_get(task_id=tid)
        if "error" in card:
            raise ValueError(card["error"])
        key = str(params.get("key") or f"task_{tid}_{card.get('target') or 'note'}").strip()[:256]
        category = str(params.get("category") or "task_output").strip() or "task_output"
        content = str(params.get("content") or "").strip()
        if not content:
            parts = [f"Task #{tid}: {card.get('title', '')}"]
            if card.get("target"):
                parts.append(f"Target: {card['target']}")
            if card.get("result_summary"):
                parts.append(f"Summary: {card['result_summary']}")
            if card.get("description"):
                parts.append(f"\n{card['description']}")
            content = "\n".join(parts).strip()
        msg = memory_save_clean(key=key, content=content, category=category)
        if msg.lower().startswith("error"):
            raise ValueError(msg)
        task_update(task_id=tid, artifact_path=f"memory:{key}")
        return {"message": msg, "key": key, "state": self.build_state_snapshot()}

    def _resolve_dispatch_target(self, raw_target: str) -> str:
        t = str(raw_target or "").strip()
        tab_map = {
            "🤖 ChatGPT Web": "chatgpt_web",
            "🟠 Claude Web": "claude_web",
            "✨ Gemini Web": "gemini_web",
            "💬 Mammouth AI Web": "mammouth_web",
            "🧭 Agent Hub": "agent_web",
            "chatgpt": "chatgpt_web",
            "claude": "claude_web",
            "gemini": "gemini_web",
            "mammouth": "mammouth_web",
            "agent_hub": "agent_web",
            "Buffy": "buffy_web",
            "buffy": "buffy_web",
            "buffy_web": "buffy_web",
        }
        if not t or t.lower() == "active":
            active_key = self.app._get_active_chat_tab_key() if hasattr(self.app, "_get_active_chat_tab_key") else ""
            if active_key in tab_map:
                return tab_map[active_key]
            if active_key:
                return active_key
            cfg = self._cfg()
            default_tab = str(cfg.get("embedded_browser", {}).get("default_chat_tab", "chatgpt")).strip().lower()
            return tab_map.get(default_tab, "chatgpt_web")
        return tab_map.get(t, t)

    def _dispatch_to_chat_window(
        self,
        *,
        target: str,
        prompt: str,
        task_id: int | None = None,
        title: str = "",
        source: str = "cockpit",
    ) -> dict[str, Any]:
        import uuid
        from modules.tab_control import AGENT_TARGET, FIXED_TARGETS, get_hub as get_tab_hub
        from modules.tasks_kanban import record_chat_task_started, task_update

        clean_prompt = str(prompt or "").strip()
        if not clean_prompt:
            raise ValueError("Prompt cannot be empty.")

        resolved = self._resolve_dispatch_target(target)
        cfg = self._cfg()
        tab_ctrl_on = bool(cfg.get("modules", {}).get("tab_control", {}).get("enabled", False))
        kanban_on = bool(cfg.get("modules", {}).get("tasks_kanban", {}).get("enabled", True))
        auto_track = bool(cfg.get("modules", {}).get("tasks_kanban", {}).get("auto_track_chat_tasks", True))
        hub = get_tab_hub()

        is_tab_ctrl_target = (
            resolved in FIXED_TARGETS
            or resolved == AGENT_TARGET
            or resolved.startswith(f"{AGENT_TARGET}:")
        )
        req_id = f"kb-{task_id}-{uuid.uuid4().hex[:8]}" if task_id is not None else f"ui-{uuid.uuid4().hex[:10]}"

        if tab_ctrl_on and hub.host is not None and is_tab_ctrl_target:
            if task_id is not None:
                task_update(
                    task_id=task_id,
                    status="in_progress",
                    source=source,
                    target=resolved,
                    request_id=req_id,
                    result_summary="Queued for chat tab dispatch…",
                )
            elif kanban_on and auto_track:
                record_chat_task_started(
                    target=resolved,
                    prompt=clean_prompt,
                    source=source,
                    request_id=req_id,
                    status="in_progress",
                    title=title,
                    result_summary="Sending to chat tab…",
                )
            res = hub.tab_send(resolved, clean_prompt, wait=False, request_id=req_id)
            if res.get("status") == "error":
                err_msg = str(res.get("error") or "Dispatch failed.")
                if task_id is not None:
                    task_update(task_id=task_id, status="blocked", result_summary=err_msg)
                return {"sent": False, "mode": "tab_control", "error": err_msg, "state": self.build_state_snapshot()}
            return {
                "sent": True,
                "mode": "tab_control",
                "target": res.get("target", resolved),
                "request_id": res.get("request_id", req_id),
                "state": self.build_state_snapshot(),
            }

        # Fallback: classic browser tab switch + send_chat_prompt
        target_to_tab = {
            "chatgpt_web": "🤖 ChatGPT Web",
            "claude_web": "🟠 Claude Web",
            "gemini_web": "✨ Gemini Web",
            "mammouth_web": "💬 Mammouth AI Web",
            "buffy_web": "Buffy",
        }
        br = None
        if resolved in target_to_tab and hasattr(self.app, "_switch_to_chat_tab"):
            self.app._switch_to_chat_tab(target_to_tab[resolved])
            br = self.app._get_active_chat_browser() if hasattr(self.app, "_get_active_chat_browser") else None
        elif resolved == "agent_web" or resolved.startswith("agent_web:"):
            aid = resolved.split(":", 1)[1] if ":" in resolved else None
            if hasattr(self.app, "_switch_to_agent_hub_tab"):
                self.app._switch_to_agent_hub_tab(aid)
            if hasattr(self.app, "_get_agent_hub_browser"):
                eff_id = aid or getattr(self.app, "agent_hub_current_id", None)
                if eff_id:
                    br = self.app._get_agent_hub_browser(eff_id, create=True)
        elif hasattr(self.app, "_select_nav_tab") and resolved in getattr(self.app, "_BUILTIN_WEB_APPS", {}):
            self.app._select_nav_tab(resolved)
            br = self.app._get_active_chat_browser() if hasattr(self.app, "_get_active_chat_browser") else None
        else:
            br = self.app._get_active_chat_browser() if hasattr(self.app, "_get_active_chat_browser") else None

        sender = getattr(br, "send_chat_prompt", None) or getattr(br, "send_prompt", None)
        if br is None or getattr(br, "embedded_only", False) or not callable(sender):
            self._copy_text(clean_prompt)
            return {
                "sent": False,
                "copied": True,
                "message": "Copied to clipboard (target chat browser unavailable).",
                "state": self.build_state_snapshot(),
            }
        if hasattr(br, "ensure_initialized") and not getattr(br, "is_embedded", False):
            try:
                br.ensure_initialized()
            except Exception:
                pass
        sender(clean_prompt)
        summary_msg = "Dispatched to chat window (enable Chat Tab Control in Tools for auto-Done capture)"
        if task_id is not None:
            task_update(
                task_id=task_id,
                status="in_progress",
                source=source,
                target=resolved,
                request_id=req_id,
                result_summary=summary_msg,
            )
        elif kanban_on and auto_track:
            record_chat_task_started(
                target=resolved,
                prompt=clean_prompt,
                source=source,
                request_id=req_id,
                status="in_progress",
                title=title,
                result_summary=summary_msg,
            )
        return {"sent": True, "mode": "send_chat_prompt", "target": resolved, "state": self.build_state_snapshot()}

    def _act_kanban_send_to_chat(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.tasks_kanban import task_get

        tid = int(params["id"])
        card = task_get(task_id=tid)
        if "error" in card:
            raise ValueError(card["error"])
        prompt = str(params.get("prompt") or "").strip()
        if not prompt:
            desc = str(card.get("description") or "").strip()
            if "\n\n--- Output ---\n" in desc:
                desc = desc.split("\n\n--- Output ---\n", 1)[0].strip()
            prompt = desc or str(card.get("title") or "").strip()
        target = str(params.get("target") or card.get("target") or "active")
        return self._dispatch_to_chat_window(
            target=target,
            prompt=prompt,
            task_id=tid,
            title=str(card.get("title") or ""),
            source="kanban_dispatch",
        )

    def _act_tab_dispatch(self, params: dict[str, Any]) -> dict[str, Any]:
        return self._dispatch_to_chat_window(
            target=str(params.get("target") or "active"),
            prompt=str(params.get("prompt") or ""),
            title=str(params.get("title") or ""),
            source="cockpit_dispatch",
        )

    # ------------------------------------------------------------------
    # Workspace agent chat + manager figure
    # ------------------------------------------------------------------

    def _build_workspace_chat(
        self,
        cfg: dict[str, Any],
        tab_states: list[dict[str, Any]] | None,
        tasks: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        agents = _workspace_agents_from_cfg(cfg, self.app)
        runtime = _merge_agent_runtime(agents, tab_states)
        manager = _pick_workspace_manager(agents, cfg)
        manager_state = _build_manager_state(manager, cfg, tab_states, tasks)
        ws_cfg = cfg.get("workspace_ui") if isinstance(cfg.get("workspace_ui"), dict) else {}
        figures = normalize_figure_flags(ws_cfg)
        try:
            from modules.tasks_kanban import normalize_done_retention_days

            retention_days = normalize_done_retention_days(ws_cfg.get("done_retention_days"))
        except Exception:
            retention_days = 30
        return {
            "agents": runtime,
            "manager": manager_state,
            "selected": str(ws_cfg.get("selected_agent") or ""),
            "figures": figures,
            "done_retention_days": retention_days,
            "tab_control_enabled": bool(((cfg.get("modules") or {}).get("tab_control") or {}).get("enabled", False)),
            "active_agent_target": _active_workspace_target(agents, cfg),
        }

    def _workspace_chat_runtime_info(self, cfg: dict[str, Any]) -> dict[str, Any]:
        tab_states: list[dict[str, Any]] = []
        try:
            from modules.tab_control import get_hub as get_tab_hub

            thub = get_tab_hub()
            if thub.host is not None:
                tab_states = thub.tabs_list().get("tabs", [])
        except Exception:
            tab_states = []
        try:
            from modules.tasks_kanban import task_list

            tasks_raw = task_list(limit=200)
        except Exception:
            tasks_raw = []
        return self._build_workspace_chat(cfg, tab_states, tasks_raw)

    def _normalize_workspace_target(self, raw: Any) -> str | None:
        target = str(raw or "").strip().lower()
        if not target or target in ("active", "manager"):
            target = "agent_web"
        cfg = self._cfg()
        agents = _workspace_agents_from_cfg(cfg, self.app)
        if target == "agent_web":
            active = _active_workspace_target(agents, cfg)
            return active or None
        for agent in agents:
            if target in (agent["target"].lower(), agent["id"].lower(), agent["label"].lower()):
                return agent["target"]
        return None

    def _ensure_workspace_chat_tab(self, target: str) -> tuple[bool, str]:
        app = self.app
        prepare = getattr(app, "_prepare_workspace_chat_tab", None)
        if callable(prepare):
            try:
                ok, err = prepare(target)
                return bool(ok), str(err or "")
            except Exception as ex:
                return False, f"The chat tab could not be opened ({type(ex).__name__})."
        frame = None
        if target == "buffy_web":
            getter = getattr(app, "_get_builtin_web_app_browser", None)
            if callable(getter):
                frame = getter("Buffy", create=True)
        elif target.startswith("agent_web:"):
            aid = target.split(":", 1)[1]
            getter = getattr(app, "_get_agent_hub_browser", None)
            if callable(getter):
                frame = getter(aid, create=True)
        if frame is None:
            return False, "The chat tab is not available."
        wire = getattr(app, "_wire_tab_bridge", None)
        if callable(wire):
            wire(frame, target)
        if hasattr(frame, "ensure_initialized") and not getattr(frame, "is_embedded", False):
            try:
                frame.ensure_initialized()
            except Exception as ex:
                return False, f"The chat tab could not start ({type(ex).__name__})."
        if not getattr(frame, "is_embedded", False):
            return False, "The embedded browser could not be initialized."
        return True, ""

    def _ws_reader_state(self, target: str) -> dict[str, Any]:
        state = self._ws_readers.get(target)
        if state is None:
            state = {"latest": None, "reading": False, "started": 0.0, "finished": 0.0, "thread": None}
            self._ws_readers[target] = state
        return state

    def _start_ws_reader(self, target: str) -> dict[str, Any]:
        state = self._ws_reader_state(target)
        now = time.monotonic()
        if state["reading"]:
            return state
        if state["finished"] and (now - state["finished"]) < 0.75:
            return state
        state["reading"] = True
        state["started"] = now

        def _work() -> None:
            try:
                from modules.tab_control import get_hub as get_tab_hub

                res = get_tab_hub().tab_transcript(target, last_n=14)
            except Exception as ex:
                res = {
                    "status": "error",
                    "error_code": "read_failed",
                    "error": f"Could not read the chat: {type(ex).__name__}.",
                    "target": target,
                }
            if isinstance(res, dict):
                res["fetched_at"] = int(time.time())
            state["latest"] = res
            state["finished"] = time.monotonic()
            state["reading"] = False

        thread = threading.Thread(target=_work, daemon=True, name=f"WorkspaceChatRead-{target}")
        state["thread"] = thread
        thread.start()
        return state

    def _act_workspace_chat_read(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        target = self._normalize_workspace_target(params.get("target"))
        runtime = self._workspace_chat_runtime_info(cfg)
        if not target:
            return {
                "target": "",
                "reading": False,
                "chat": {"status": "error", "error_code": "unknown_target", "error": "This agent chat is not available."},
                "workspace_chat": runtime,
            }
        tab_control_on = bool(((cfg.get("modules") or {}).get("tab_control") or {}).get("enabled", False))
        if not tab_control_on:
            return {
                "target": target,
                "reading": False,
                "chat": {
                    "status": "error",
                    "error_code": "tab_control_disabled",
                    "error": "Chat Tab Control is off. Turn it on in Tools to show live chat here.",
                    "target": target,
                },
                "workspace_chat": runtime,
            }
        ok, err = self._ensure_workspace_chat_tab(target)
        if not ok:
            return {
                "target": target,
                "reading": False,
                "chat": {"status": "error", "error_code": "tab_unavailable", "error": err or "The chat tab is not available.", "target": target, "needs_reload": True, "hint": workspace_chat_reload_hint(target, "tab_unavailable")},
                "workspace_chat": runtime,
            }
        cleared = ""
        try:
            from modules.tab_control import get_hub as get_tab_hub

            healed = get_tab_hub().heal_tab(target, force=False, reload=False) or {}
            cleared = str(healed.get("cleared") or "")
        except Exception:
            cleared = ""
        state = self._start_ws_reader(target)
        chat = state["latest"]
        if not isinstance(chat, dict):
            chat = {"status": "pending", "target": target, "detail": "Connecting to the chat tab…"}
        chat = dict(chat)
        code = str(chat.get("error_code") or "")
        if code in _WORKSPACE_RELOAD_CODES:
            chat["needs_reload"] = True
            chat["hint"] = workspace_chat_reload_hint(target, code)
        elif cleared and chat.get("status") not in ("ok", "success"):
            chat["needs_reload"] = True
            chat["hint"] = workspace_chat_reload_hint(target, "stale_in_flight")
        if cleared:
            chat["stale_cleared"] = cleared
        return {
            "target": target,
            "reading": bool(state["reading"]),
            "chat": chat,
            "workspace_chat": runtime,
        }

    def _act_workspace_chat_send(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        target = self._normalize_workspace_target(params.get("target"))
        if not target:
            raise ValueError("This agent chat is not available.")
        prompt = str(params.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("Message is empty.")
        if len(prompt) > 32000:
            raise ValueError("Message is too long.")
        tab_control_on = bool(((cfg.get("modules") or {}).get("tab_control") or {}).get("enabled", False))
        if not tab_control_on:
            res = self._dispatch_to_chat_window(target=target, prompt=prompt, source="workspace_chat")
            res["workspace_chat"] = self._workspace_chat_runtime_info(cfg)
            return res
        ok, err = self._ensure_workspace_chat_tab(target)
        if not ok:
            raise ValueError(err or "The chat tab is not available.")
        from modules.tab_control import get_hub as get_tab_hub

        hub = get_tab_hub()
        try:
            hub.heal_tab(target, force=False, reload=False)
        except Exception:
            pass
        runtime = self._workspace_chat_runtime_info(cfg)
        latest = self._ws_reader_state(target).get("latest")
        if isinstance(latest, dict):
            code = str(latest.get("error_code") or "")
            fresh = (int(time.time()) - int(latest.get("fetched_at") or 0)) < 120
            if fresh and code in _WORKSPACE_RELOAD_CODES and code not in _WORKSPACE_AUTO_RECOVER_CODES:
                return {
                    "sent": False, "queued": False, "needs_reload": True, "error_code": code,
                    "hint": workspace_chat_reload_hint(target, code), "target": target,
                    "workspace_chat": runtime,
                }
        try:
            tabs = hub.tabs_list().get("tabs", [])
        except Exception:
            tabs = []
        for tab in tabs:
            if isinstance(tab, dict) and tab.get("target") == target and tab.get("state") == "error":
                code = str(tab.get("detail") or "")
                if code in _WORKSPACE_RELOAD_CODES and code not in _WORKSPACE_AUTO_RECOVER_CODES:
                    return {
                        "sent": False, "queued": False, "needs_reload": True, "error_code": code,
                        "hint": workspace_chat_reload_hint(target, code), "target": target,
                        "workspace_chat": runtime,
                    }
        def _send_once():
            try:
                return hub.tab_send(target, prompt, wait=False, switch_tab=False, origin="workspace_chat")
            except TypeError:
                return hub.tab_send(target, prompt, wait=False, switch_tab=False)

        res = _send_once()
        auto_recovered = False
        if res.get("status") == "error":
            code = str(res.get("error_code") or "")
            recover = getattr(hub, "auto_recover_tab", None)
            # Only states where this fresh prompt was NOT handed to the page may reload and retry once.
            if (code in _WORKSPACE_AUTO_RECOVER_CODES and callable(recover)
                    and res.get("delivery") in (None, "", "not_sent")):
                try:
                    rec = recover(target) or {}
                except Exception:
                    rec = {}
                if rec.get("status") == "success" and rec.get("reloaded"):
                    res = _send_once()
                    auto_recovered = res.get("status") != "error"
                    if res.get("status") == "error":
                        code = str(res.get("error_code") or code)
        if res.get("status") == "error":
            code = str(res.get("error_code") or "")
            if code in _WORKSPACE_RELOAD_CODES:
                return {
                    "sent": False, "queued": False, "needs_reload": True, "error_code": code,
                    "hint": workspace_chat_reload_hint(target, code), "target": target,
                    "workspace_chat": runtime,
                }
            raise ValueError(str(res.get("error") or res.get("error_code") or "Could not send the message."))
        runtime = self._workspace_chat_runtime_info(cfg)
        out = {
            "sent": True,
            "queued": bool(res.get("queued")),
            "queue_position": int(res.get("queue_position") or 0),
            "mode": "tab_control",
            "target": target,
            "request_id": str(res.get("request_id") or ""),
            "workspace_chat": runtime,
        }
        if auto_recovered:
            out["auto_recovered"] = True
            state = self._ws_reader_state(target)
            state["latest"] = None
            state["finished"] = 0.0
        return out

    def _act_workspace_chat_open(self, params: dict[str, Any]) -> dict[str, Any]:
        target = self._normalize_workspace_target(params.get("target"))
        if not target:
            raise ValueError("This agent chat is not available.")
        app = self.app
        if target == "buffy_web":
            if hasattr(app, "_select_nav_tab"):
                app._select_nav_tab("Buffy")
        elif target.startswith("agent_web:"):
            aid = target.split(":", 1)[1]
            if hasattr(app, "_open_agent_hub_sidebar_app"):
                app._open_agent_hub_sidebar_app(aid)
            elif hasattr(app, "_switch_to_agent_hub_tab"):
                app._switch_to_agent_hub_tab(aid)
        return {"target": target, "state": self.build_state_snapshot()}

    def _act_workspace_chat_reload(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        target = self._normalize_workspace_target(params.get("target"))
        if not target:
            raise ValueError("This agent chat is not available.")
        from modules.tab_control import get_hub as get_tab_hub

        res: dict[str, Any] = {}
        try:
            res = get_tab_hub().heal_tab(target, force=True, reload=True) or {}
        except Exception as ex:
            raise ValueError(f"The tab could not be reloaded ({type(ex).__name__}).")
        if res.get("status") == "error":
            raise ValueError(str(res.get("error") or "The tab could not be reloaded."))
        state = self._ws_reader_state(target)
        state["latest"] = None
        state["reading"] = False
        state["started"] = 0.0
        state["finished"] = 0.0
        state["thread"] = None
        ok, err = self._ensure_workspace_chat_tab(target)
        return {
            "reloaded": bool(res.get("reloaded")),
            "cleared": str(res.get("cleared") or ""),
            "target": target,
            "ok": bool(ok),
            "error": err,
            "workspace_chat": self._workspace_chat_runtime_info(cfg),
        }

    def _act_workspace_ui_save(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        ws_cfg = cfg.setdefault("workspace_ui", {})
        if not isinstance(ws_cfg, dict):
            ws_cfg = {}
            cfg["workspace_ui"] = ws_cfg
        if "selected_agent" in params:
            raw = str(params.get("selected_agent") or "").strip()
            ws_cfg["selected_agent"] = (self._normalize_workspace_target(raw) or "") if raw else ""
        flags = normalize_figure_flags(ws_cfg)
        if isinstance(params.get("figures"), dict):
            for key, value in params["figures"].items():
                if key in flags:
                    flags[key] = bool(value)
        figure = str(params.get("figure") or "").strip().lower()
        if figure in flags and "visible" in params:
            flags[figure] = bool(params["visible"])
        ws_cfg["figures"] = flags
        if "done_retention_days" in params:
            from modules.tasks_kanban import normalize_done_retention_days

            ws_cfg["done_retention_days"] = normalize_done_retention_days(params.get("done_retention_days"))
        ws_cfg.pop("manager_figure", None)
        save_config(cfg)
        app = self.app
        if isinstance(getattr(app, "config_data", None), dict):
            app.config_data["workspace_ui"] = dict(ws_cfg)
        return {"workspace_chat": self._workspace_chat_runtime_info(cfg), "state": self.build_state_snapshot()}

    def _act_kanban_cleanup_preview(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.tasks_kanban import preview_completed_cleanup
        days = int(params.get("days", 30))
        rows = preview_completed_cleanup(days)
        return {"days": days, "rows": rows}

    def _act_kanban_cleanup_delete(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.tasks_kanban import delete_previewed_completed, preview_completed_cleanup
        days = int(params.get("days", 30))
        rows = params.get("rows")
        if not isinstance(rows, list):
            rows = preview_completed_cleanup(days)
        deleted = delete_previewed_completed(days, rows)
        return {"deleted": deleted, "state": self.build_state_snapshot()}

    def _act_scheduler_create(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.task_scheduler import scheduler_create_task
        res = scheduler_create_task(
            name=str(params.get("name") or "Scheduled Task").strip(),
            prompt=str(params.get("prompt") or "").strip(),
            interval_seconds=int(params.get("interval_seconds", 300)),
            repeat_count=int(params.get("repeat_count", 0)),
            target=str(params.get("target") or "mammouth_web"),
            auto_submit=bool(params.get("auto_submit", True)),
            switch_tab=bool(params.get("switch_tab", True)),
        )
        return {"task": res, "state": self.build_state_snapshot()}

    def _act_scheduler_toggle(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.task_scheduler import scheduler_pause_task, scheduler_resume_task
        tid = int(params["id"])
        active = bool(params.get("active", True))
        res = scheduler_resume_task(tid) if active else scheduler_pause_task(tid)
        return {"task": res, "state": self.build_state_snapshot()}

    def _act_scheduler_run_now(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.task_scheduler import scheduler_trigger_task_now
        res = scheduler_trigger_task_now(int(params["id"]))
        return {"result": res, "state": self.build_state_snapshot()}

    def _act_scheduler_delete(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.task_scheduler import scheduler_delete_task
        msg = scheduler_delete_task(int(params["id"]))
        return {"message": msg, "state": self.build_state_snapshot()}

    def _act_memory_save(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.memory import memory_save_clean
        msg = memory_save_clean(
            key=str(params.get("key") or "").strip(),
            content=str(params.get("content") or ""),
            category=str(params.get("category") or "general").strip() or "general",
        )
        return {"message": msg, "state": self.build_state_snapshot()}

    def _act_memory_delete(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.memory import memory_delete_clean
        msg = memory_delete_clean(str(params.get("key") or "").strip())
        return {"message": msg, "state": self.build_state_snapshot()}

    def _act_core_memory_save(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.memory import core_memory_update
        slot = str(params.get("slot") or "memory").strip().lower()
        res = core_memory_update(slot, str(params.get("content") or ""), mode="replace")
        if res.get("status") != "saved":
            raise ValueError(str(res.get("error") or "Could not save core memory."))
        return {"result": res, "state": self.build_state_snapshot()}

    def _act_skill_save(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules import skills_store
        res = skills_store.skill_save(
            name=str(params.get("name") or "").strip(),
            description=str(params.get("description") or "").strip(),
            body=str(params.get("body") or ""),
            slug=str(params.get("slug") or "").strip(),
            tags=str(params.get("tags") or "").strip(),
            triggers=str(params.get("triggers") or "").strip(),
            source_agent=str(params.get("source_agent") or "user").strip(),
        )
        if res.get("status") != "saved":
            raise ValueError(str(res.get("error") or "Could not save skill."))
        return {"result": res, "state": self.build_state_snapshot()}

    def _act_skill_delete(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules import skills_store
        res = skills_store.skill_delete(str(params.get("slug") or "").strip())
        if res.get("status") != "deleted":
            raise ValueError(str(res.get("error") or "Could not delete skill."))
        return {"result": res, "state": self.build_state_snapshot()}

    def _act_skills_open_folder(self, _params: dict[str, Any]) -> dict[str, Any]:
        from modules import skills_store
        folder = skills_store.resolve_skills_dir()
        folder.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(folder))
        return {"opened": str(folder)}

    def _act_prompt_copy(self, params: dict[str, Any]) -> dict[str, Any]:
        text = str(params.get("prompt") or "")
        self._copy_text(text)
        return {"copied": True}

    def _act_prompt_send(self, params: dict[str, Any]) -> dict[str, Any]:
        text = str(params.get("prompt") or "")
        br = self.app._get_active_chat_browser() if hasattr(self.app, "_get_active_chat_browser") else None
        sender = getattr(br, "send_chat_prompt", None) or getattr(br, "send_prompt", None)
        if br is None or getattr(br, "embedded_only", False) or not callable(sender):
            self._copy_text(text)
            return {"sent": False, "copied": True, "message": "Copied to clipboard (no active automated chat browser ready)."}
        if hasattr(br, "ensure_initialized") and not getattr(br, "is_embedded", False):
            try:
                br.ensure_initialized()
            except Exception:
                pass
        sender(text)
        if os.environ.get("DEFROSTR_TEST_ISOLATION") != "1" and hasattr(self.app, "_auto_track_chat_tasks_enabled") and self.app._auto_track_chat_tasks_enabled():
            try:
                from modules.tasks_kanban import record_chat_task_started
                tgt = self._resolve_dispatch_target(str(params.get("target") or "active"))
                record_chat_task_started(
                    target=tgt,
                    prompt=text,
                    source="prompt_catalog",
                    status="in_progress",
                    result_summary="Prompt injected into active chat window",
                )
            except Exception:
                pass
        return {"sent": True}

    def _act_ssh_save(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.putty_ssh import ssh_save_host
        msg = ssh_save_host(
            alias=str(params.get("alias") or "").strip(),
            host=str(params.get("host") or "").strip(),
            username=str(params.get("username") or "root").strip() or "root",
            password=params.get("password") or None,
            private_key_path=params.get("private_key_path") or None,
            port=int(params.get("port", 22) or 22),
            description=params.get("description") or None,
        )
        if hasattr(self.app, "_refresh_hosts_list"):
            self.app._refresh_hosts_list()
        return {"message": msg, "state": self.build_state_snapshot()}

    def _act_ssh_delete(self, params: dict[str, Any]) -> dict[str, Any]:
        alias = str(params.get("alias") or "").strip()
        hosts = self.app._load_hosts_file() if hasattr(self.app, "_load_hosts_file") else {}
        if alias in hosts:
            hosts.pop(alias, None)
            self.app._save_hosts_file(hosts)
            if hasattr(self.app, "_refresh_hosts_list"):
                self.app._refresh_hosts_list()
        return {"state": self.build_state_snapshot()}

    def _act_ssh_open(self, params: dict[str, Any]) -> dict[str, Any]:
        from modules.putty_ssh import ssh_open_putty_window
        return ssh_open_putty_window(str(params.get("alias") or "").strip())

    def _act_clear_logs(self, _params: dict[str, Any]) -> dict[str, Any]:
        ring = getattr(self.app, "_cockpit_log_ring", None)
        if ring is not None:
            ring.clear()
        if hasattr(self.app, "_clear_logs"):
            self.app._clear_logs()
        return {"state": self.build_state_snapshot()}

    def _act_take_screenshot(self, _params: dict[str, Any]) -> dict[str, Any]:
        path = self.app._take_and_copy_screenshot() if hasattr(self.app, "_take_and_copy_screenshot") else None
        return {"path": path}

    def _act_grant_screen_consent(self, _params: dict[str, Any]) -> dict[str, Any]:
        if hasattr(self.app, "_on_ui_grant_session_consent"):
            self.app._on_ui_grant_session_consent()
        return {"state": self.build_state_snapshot()}

    def _act_pick_workspace_folder(self, _params: dict[str, Any]) -> dict[str, Any]:
        from tkinter import filedialog
        chosen = filedialog.askdirectory(parent=self.app, title="Select Workspace Folder")
        if chosen:
            cfg = self._cfg()
            cfg.setdefault("server", {})["workspace_root"] = chosen
            save_config(cfg)
            self._sync_tk_security_vars(cfg)
            if hasattr(self.app, "_update_workspace_button_labels"):
                self.app._update_workspace_button_labels()
        return {"workspace_root": chosen or "", "state": self.build_state_snapshot()}

    def _act_open_external_url(self, params: dict[str, Any]) -> dict[str, Any]:
        url = str(params.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            raise ValueError("Only http(s) URLs may be opened externally.")
        webbrowser.open_new_tab(url)
        return {"opened": url}

    def _act_check_updates(self, _params: dict[str, Any]) -> dict[str, Any]:
        if hasattr(self.app, "_check_updates_async"):
            self.app._check_updates_async(manual=True)
        return {"started": True}

    # ------------------------------------------------------------------
    # ComfyUI workspace link + auto-discovery
    # ------------------------------------------------------------------

    def _comfyui_state(
        self,
        cfg: dict[str, Any],
        *,
        force: bool = False,
        discover: bool = True,
        save: bool = True,
        timeout: float | None = None,
    ) -> dict[str, Any]:
        from modules import comfyui as comfyui_mod

        kwargs: dict[str, Any] = {"force": force, "discover": discover, "save": save}
        if timeout is not None:
            kwargs["timeout"] = timeout
        res = comfyui_mod.check_comfyui(cfg, **kwargs)
        if res.get("changed") and res.get("saved"):
            app = self.app
            if isinstance(getattr(app, "config_data", None), dict):
                section = app.config_data.setdefault("comfyui", {})
                if isinstance(section, dict):
                    section["url"] = str(res.get("url") or "")
            log = getattr(app, "_log", None)
            if callable(log):
                try:
                    log(f"[COMFYUI] {res.get('status_text', '')} (saved comfyui.url)")
                except Exception:
                    pass
        return res

    def _act_comfyui_check(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        res = self._comfyui_state(cfg, force=bool(params.get("force", True)), discover=True)
        return {"comfyui": res, "state": self.build_state_snapshot()}

    def _act_comfyui_open(self, params: dict[str, Any]) -> dict[str, Any]:
        cfg = self._cfg()
        res = self._comfyui_state(cfg, force=bool(params.get("force", False)), discover=True)
        url = str(res.get("url") or "")
        if not url.lower().startswith(("http://", "https://")):
            raise ValueError("ComfyUI URL is not a valid http(s) address.")
        webbrowser.open_new_tab(url)
        log = getattr(self.app, "_log", None)
        if callable(log):
            try:
                log(f"[COMFYUI] Opened {url} ({'online' if res.get('online') else 'offline'})")
            except Exception:
                pass
        return {
            "opened": url,
            "online": bool(res.get("online")),
            "comfyui": res,
            "state": self.build_state_snapshot(),
        }

    def start_comfyui_discovery_async(self) -> None:
        """Probe ComfyUI in the background on app startup (skipped in test isolation)."""
        if os.environ.get("DEFROSTR_TEST_ISOLATION") == "1":
            return
        thread = threading.Thread(
            target=self._comfyui_startup_check,
            daemon=True,
            name="ComfyUIDiscovery",
        )
        thread.start()

    def _comfyui_startup_check(self) -> None:
        try:
            cfg = self._cfg()
            res = self._comfyui_state(cfg, force=True, discover=True)
            log = getattr(self.app, "_log", None)
            if callable(log):
                try:
                    log(f"[COMFYUI] {res.get('status_text', '')}")
                except Exception:
                    pass
            push = getattr(self.app, "_push_modern_state", None)
            if callable(push):
                try:
                    push()
                except Exception:
                    pass
        except Exception as ex:
            logger.debug("ComfyUI startup discovery failed: %s", ex)

    def _act_open_quickstart(self, _params: dict[str, Any]) -> dict[str, Any]:
        cand = Path(getattr(sys, "_MEIPASS", _BASE_DIR)) / "assets" / "DEFROSTR_QUICKSTART.md"
        if not cand.is_file():
            cand = _BASE_DIR / "assets" / "DEFROSTR_QUICKSTART.md"
        content = cand.read_text(encoding="utf-8") if cand.is_file() else ""
        return {"content": content}
