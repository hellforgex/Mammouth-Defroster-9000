"""
Defrostr - Agent Hub helpers.

The Agent Hub tab embeds arbitrary self-hosted agent web UIs (each in its own isolated
WebView2 profile). This module holds the GUI-independent logic so it can be unit tested:

- config normalization / validation of the ``agent_hub`` section and its agent entries
- URL validation (http/https only, warning on non-loopback plain http)
- the optional loopback sign-in command runner
- parsing of the ``agent_web`` / ``agent_web:<id>`` scheduler targets

Security notes:
- A sign-in command is an argv list executed WITHOUT a shell, with a hard timeout.
- The sign-in link it prints is a credential. It is returned in memory only and is never
  logged, persisted or displayed by this module. Only the outcome ("sign-in link obtained")
  or an error class is reported.
- The link is only accepted when its host equals the configured agent URL's host.
"""

from __future__ import annotations

import copy
import ipaddress
import json
import logging
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
from typing import Any
from collections.abc import Callable

logger = logging.getLogger("agent_hub")

AGENT_HUB_TAB_KEY = "🧭 Agent Hub"
AGENT_WEB_TARGET = "agent_web"
AGENT_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
AGENT_PROFILE_ROOT = "./data/agent_profiles"
SIGN_IN_TIMEOUT_SECONDS = 30.0
SIGN_IN_GRACE_SECONDS = 3.0
MAX_AGENT_NAME_LENGTH = 64
MAX_URL_LENGTH = 2048
MAX_SELECTOR_LENGTH = 512
MAX_COMMAND_ARGS = 32
MAX_COMMAND_ARG_LENGTH = 1024

_URL_IN_TEXT = re.compile(r"https?://[^\s'\"<>`]+", re.IGNORECASE)
_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
_TRAILING_PUNCT = ".,;:!?)]}>'\""


def default_agent_hub_config() -> dict[str, Any]:
    """Shipped defaults: hub hidden, no agents configured."""
    return {"enabled": False, "active": "", "agents": []}


def default_profile_dir(agent_id: str) -> str:
    return f"{AGENT_PROFILE_ROOT}/{agent_id}"


def slugify_agent_id(name: Any) -> str:
    """Derive a safe agent id (lowercase a-z0-9, '-', '_', max 32 chars) from a display name."""
    raw = str(name or "").strip().lower()
    slug = re.sub(r"[^a-z0-9_-]+", "-", raw).strip("-_")
    slug = re.sub(r"-{2,}", "-", slug)[:32].strip("-_")
    return slug or "agent"


def is_valid_agent_id(agent_id: Any) -> bool:
    return isinstance(agent_id, str) and bool(AGENT_ID_PATTERN.match(agent_id))


def is_loopback_host(host: Any) -> bool:
    h = str(host or "").strip().lower().strip("[]")
    if not h:
        return False
    if h == "localhost" or h.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def validate_agent_url(url: Any) -> tuple[bool, str, list[str]]:
    """Validate an agent web UI URL.

    Returns (ok, error_message, warnings). Only http/https URLs with a host are accepted;
    plain http to a non-loopback host is allowed but produces a warning.
    """
    if not isinstance(url, str) or not url.strip():
        return False, "URL is required.", []
    clean = url.strip()
    if len(clean) > MAX_URL_LENGTH:
        return False, "URL is too long.", []
    if any(ch.isspace() for ch in clean):
        return False, "URL must not contain whitespace.", []
    try:
        parts = urllib.parse.urlsplit(clean)
        host = parts.hostname or ""
        _ = parts.port  # raises ValueError on an invalid port
    except ValueError:
        return False, "URL is malformed (invalid host or port).", []
    scheme = (parts.scheme or "").lower()
    if scheme not in ("http", "https"):
        return False, "Only http:// and https:// URLs are allowed.", []
    if not host:
        return False, "URL must include a host.", []
    if parts.username or parts.password:
        return False, "URL must not embed credentials (user:password@host).", []
    warnings: list[str] = []
    if scheme == "http" and not is_loopback_host(host):
        warnings.append(
            "Plain http:// to a non-loopback host is unencrypted; prefer https:// or a loopback address."
        )
    return True, "", warnings


def parse_sign_in_command(value: Any) -> list[str]:
    """Normalize a sign-in command into an argv list (no shell).

    Accepts a list of strings, a JSON array string, or a command line string
    (split with Windows-friendly rules; surrounding quotes are stripped).
    Raises ValueError on invalid input.
    """
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        argv = [str(a) for a in value]
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                loaded = json.loads(text)
            except json.JSONDecodeError as ex:
                raise ValueError(f"Sign-in command JSON array is invalid: {ex.msg}") from None
            if not isinstance(loaded, list):
                raise ValueError("Sign-in command JSON must be an array of strings.")
            argv = [str(a) for a in loaded]
        else:
            try:
                tokens = shlex.split(text, posix=False)
            except ValueError as ex:
                raise ValueError(f"Sign-in command could not be parsed: {ex}") from None
            argv = []
            for tok in tokens:
                if len(tok) >= 2 and tok[0] == tok[-1] and tok[0] in ("'", '"'):
                    tok = tok[1:-1]
                argv.append(tok)
    else:
        raise ValueError("Sign-in command must be a list of strings.")
    argv = [a for a in (s.strip() for s in argv) if a]
    if len(argv) > MAX_COMMAND_ARGS:
        raise ValueError(f"Sign-in command has too many arguments (max {MAX_COMMAND_ARGS}).")
    if any(len(a) > MAX_COMMAND_ARG_LENGTH or "\x00" in a for a in argv):
        raise ValueError("Sign-in command contains an invalid argument.")
    return argv


def format_sign_in_command(argv: Any) -> str:
    """Render an argv list as a single editable command line."""
    try:
        items = parse_sign_in_command(argv)
    except ValueError:
        return ""
    out = []
    for a in items:
        out.append(f'"{a}"' if (not a or any(ch.isspace() for ch in a)) else a)
    return " ".join(out)


def normalize_agent(entry: Any) -> tuple[dict[str, Any] | None, str, list[str]]:
    """Validate one agent entry. Returns (clean_entry | None, error, warnings)."""
    if not isinstance(entry, dict):
        return None, "Agent entry must be an object.", []
    name = str(entry.get("name") or "").strip()[:MAX_AGENT_NAME_LENGTH]
    agent_id = str(entry.get("id") or "").strip().lower() or slugify_agent_id(name)
    if not is_valid_agent_id(agent_id):
        return None, "Agent id must be 1-32 chars of a-z, 0-9, '-' or '_' (starting with a letter or digit).", []
    if not name:
        name = agent_id
    url = str(entry.get("url") or "").strip()
    ok, err, warnings = validate_agent_url(url)
    if not ok:
        return None, f"Agent '{agent_id}': {err}", []
    raw_kind = entry.get("type")
    kind = "agent" if raw_kind is None or not str(raw_kind).strip() else str(raw_kind).strip().lower()
    if kind not in ("agent", "web_app"):
        return None, "Entry type must be Agent or Web App.", []
    try:
        cmd = parse_sign_in_command(entry.get("sign_in_command") or []) if kind == "agent" else []
    except ValueError as ex:
        return None, f"Agent '{agent_id}': {ex}", []
    user_data_dir = str(entry.get("user_data_dir") or "").strip() or default_profile_dir(agent_id)
    clean = {
        "id": agent_id,
        "type": kind,
        "name": name,
        "url": url,
        "enabled": bool(entry.get("enabled", True)),
        "user_data_dir": user_data_dir,
        "sign_in_command": cmd,
        **{key: (str(entry.get(key) or "").strip()[:MAX_SELECTOR_LENGTH] if kind == "agent" else "")
           for key in ("composer_selector", "send_selector", "response_selector")},
    }
    return clean, "", warnings


def normalize_agent_hub(section: Any) -> dict[str, Any]:
    """Return a sanitized copy of the agent_hub section (invalid/duplicate agents are dropped)."""
    hub = default_agent_hub_config()
    if not isinstance(section, dict):
        return hub
    hub["enabled"] = bool(section.get("enabled", False))
    seen: set[str] = set()
    agents: list[dict[str, Any]] = []
    raw_agents = section.get("agents")
    if isinstance(raw_agents, list):
        for raw in raw_agents:
            clean, err, _ = normalize_agent(raw)
            if clean is None:
                logger.debug("Agent Hub: skipping invalid agent entry (%s)", err)
                continue
            if clean["id"] in seen:
                logger.debug("Agent Hub: skipping duplicate agent id '%s'", clean["id"])
                continue
            seen.add(clean["id"])
            agents.append(clean)
    hub["agents"] = agents
    active = str(section.get("active") or "").strip().lower()
    hub["active"] = active if active in seen else ""
    return hub


def get_agent(hub_cfg: Any, agent_id: Any) -> dict[str, Any] | None:
    aid = str(agent_id or "").strip().lower()
    if not aid or not isinstance(hub_cfg, dict):
        return None
    for agent in normalize_agent_hub(hub_cfg)["agents"]:
        if agent["id"] == aid:
            return agent
    return None


def enabled_agents(hub_cfg: Any, *, include_web_apps: bool = False) -> list[dict[str, Any]]:
    return [a for a in normalize_agent_hub(hub_cfg)["agents"]
            if a["enabled"] and (include_web_apps or a["type"] == "agent")]


def get_active_agent(hub_cfg: Any, *, include_web_apps: bool = False) -> dict[str, Any] | None:
    """Return the active eligible entry, or the first enabled eligible entry."""
    hub = normalize_agent_hub(hub_cfg)
    agents = [a for a in hub["agents"] if a["enabled"] and (include_web_apps or a["type"] == "agent")]
    for a in agents:
        if a["id"] == hub["active"]:
            return a
    return agents[0] if agents else None


def parse_agent_target(target: Any) -> tuple[str, str | None]:
    """Split a scheduler target into (base, agent_id). 'agent_web:hermes' -> ('agent_web', 'hermes')."""
    clean = str(target or "").strip().lower()
    if clean.startswith(AGENT_WEB_TARGET + ":"):
        return AGENT_WEB_TARGET, clean.split(":", 1)[1].strip()
    return clean, None


def validate_agent_target(target: Any, hub_cfg: Any) -> tuple[str | None, str]:
    """Validate an agent_web target. Returns (clean_target | None, error)."""
    base, agent_id = parse_agent_target(target)
    if base != AGENT_WEB_TARGET:
        return None, f"Not an agent target: '{target}'."
    if agent_id is None:
        return AGENT_WEB_TARGET, ""
    if not is_valid_agent_id(agent_id):
        return None, f"Invalid agent id in target '{target}'."
    agent = get_agent(hub_cfg, agent_id)
    if agent is None or agent["type"] != "agent":
        return None, f"Unknown Agent Hub agent '{agent_id}'. Configure it in Settings → Agent Hub first."
    return f"{AGENT_WEB_TARGET}:{agent_id}", ""


def _strip_ansi(text: str) -> str:
    return _ANSI_ESCAPE.sub("", text or "")


def extract_urls(text: Any) -> list[str]:
    """All http(s) URLs found in text (ANSI codes and trailing punctuation removed)."""
    found = []
    for m in _URL_IN_TEXT.finditer(_strip_ansi(str(text or ""))):
        url = m.group(0).rstrip(_TRAILING_PUNCT)
        if url:
            found.append(url)
    return found


def extract_first_url(text: Any) -> str | None:
    urls = extract_urls(text)
    return urls[0] if urls else None


def is_sign_in_url_allowed(link: Any, agent_url: Any) -> bool:
    """True only for an http(s) link whose host equals the configured agent URL's host."""
    if not isinstance(link, str) or not isinstance(agent_url, str):
        return False
    try:
        lp = urllib.parse.urlsplit(link.strip())
        ap = urllib.parse.urlsplit(agent_url.strip())
        l_host = (lp.hostname or "").lower()
        a_host = (ap.hostname or "").lower()
    except ValueError:
        return False
    if lp.scheme.lower() not in ("http", "https") or not l_host or not a_host:
        return False
    if lp.username or lp.password:
        return False
    return l_host == a_host


def _sign_in_result(ok: bool, reason: str, message: str, url: str | None = None) -> dict[str, Any]:
    return {"ok": ok, "reason": reason, "message": message, "url": url}


def run_sign_in_command(
    sign_in_command: Any,
    agent_url: str,
    timeout: float = SIGN_IN_TIMEOUT_SECONDS,
    popen: Callable[..., Any] | None = None,
    which: Callable[[str], str | None] | None = None,
) -> dict[str, Any]:
    """Run an agent's optional sign-in command and return its one-use link (in memory only).

    The command is executed without a shell and without a console window. The first http(s)
    URL on stdout whose host equals the agent URL's host is returned in result["url"].
    The link is never logged; only result["reason"] / result["message"] are safe to show.
    """
    try:
        argv = parse_sign_in_command(sign_in_command)
    except ValueError as ex:
        logger.warning("Agent Hub sign-in: invalid command (%s)", type(ex).__name__)
        return _sign_in_result(False, "invalid_command", str(ex))
    if not argv:
        return _sign_in_result(False, "not_configured", "No sign-in command is configured for this agent.")
    ok, err, _ = validate_agent_url(agent_url)
    if not ok:
        return _sign_in_result(False, "invalid_agent_url", f"Agent URL is invalid: {err}")

    which_fn = which or shutil.which
    exe = which_fn(argv[0])
    if not exe and os.path.isfile(argv[0]):
        exe = argv[0]
    if not exe:
        logger.warning("Agent Hub sign-in: command not found")
        return _sign_in_result(
            False, "command_not_found",
            f"Sign-in command '{argv[0]}' was not found. Install it or add it to PATH, or sign in manually.",
        )

    popen_fn = popen or subprocess.Popen
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
    try:
        proc = popen_fn(
            [exe] + argv[1:],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            shell=False,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=creationflags,
        )
    except Exception as ex:
        logger.warning("Agent Hub sign-in: command failed to start (%s)", type(ex).__name__)
        return _sign_in_result(False, "start_failed", f"Sign-in command could not be started ({type(ex).__name__}).")

    lines: queue.Queue = queue.Queue()

    def _reader():
        try:
            stream = proc.stdout
            if stream is not None:
                for line in stream:
                    lines.put(line)
        except Exception:
            pass
        finally:
            lines.put(None)

    threading.Thread(target=_reader, daemon=True, name="AgentHubSignInReader").start()

    deadline = time.monotonic() + max(1.0, float(timeout))
    matching: list[str] = []
    saw_foreign_url = False
    eof = False
    strong_found_at: float | None = None
    while True:
        now = time.monotonic()
        if now >= deadline:
            break
        if strong_found_at is not None and now - strong_found_at >= SIGN_IN_GRACE_SECONDS:
            break
        try:
            line = lines.get(timeout=min(0.2, deadline - now))
        except queue.Empty:
            continue
        if line is None:
            eof = True
            break
        for url in extract_urls(line):
            if is_sign_in_url_allowed(url, agent_url):
                matching.append(url)
                parts = urllib.parse.urlsplit(url)
                if strong_found_at is None and (parts.query or parts.fragment or parts.path.strip("/")):
                    strong_found_at = time.monotonic()
            else:
                saw_foreign_url = True

    timed_out = not eof and strong_found_at is None and time.monotonic() >= deadline
    try:
        remaining = max(0.0, deadline - time.monotonic())
        proc.wait(timeout=min(remaining, SIGN_IN_GRACE_SECONDS) if not timed_out else 0.1)
    except Exception:
        pass
    try:
        if proc.poll() is None:
            proc.kill()
            try:
                proc.wait(timeout=2)
            except Exception:
                pass
    except Exception:
        pass

    if matching:
        # Prefer a link that carries a path/query/fragment (the one-use token), else the first match
        chosen = matching[0]
        for url in matching:
            parts = urllib.parse.urlsplit(url)
            if parts.query or parts.fragment or parts.path.strip("/"):
                chosen = url
                break
        logger.info("Agent Hub sign-in: sign-in link obtained")
        return _sign_in_result(True, "ok", "Sign-in link obtained.", url=chosen)
    if timed_out:
        logger.warning("Agent Hub sign-in: command timed out")
        return _sign_in_result(
            False, "timeout", f"Sign-in command timed out after {int(max(1.0, float(timeout)))} s without printing a sign-in link."
        )
    if saw_foreign_url:
        logger.warning("Agent Hub sign-in: link rejected (host mismatch)")
        return _sign_in_result(
            False, "host_mismatch",
            "The sign-in command printed a link for a different host than the agent URL; it was not opened.",
        )
    logger.warning("Agent Hub sign-in: no link in command output")
    return _sign_in_result(False, "no_link", "The sign-in command finished without printing an http(s) link.")


def resolve_profile_dir(agent: dict[str, Any], base_dir: Any) -> str:
    """Absolute WebView2 profile directory for an agent (relative paths resolve against base_dir)."""
    raw = str(agent.get("user_data_dir") or "").strip() or default_profile_dir(agent.get("id", "agent"))
    if os.path.isabs(raw):
        return os.path.normpath(raw)
    return os.path.normpath(os.path.join(str(base_dir), raw))


def upsert_agent(hub_cfg: Any, entry: dict[str, Any], original_id: str | None = None) -> tuple[dict[str, Any] | None, str, list[str]]:
    """Add or replace an agent in a copy of the hub config. Returns (new_hub, error, warnings)."""
    hub = normalize_agent_hub(copy.deepcopy(hub_cfg) if isinstance(hub_cfg, dict) else {})
    if isinstance(hub_cfg, dict):
        hub["enabled"] = bool(hub_cfg.get("enabled", hub["enabled"]))
    clean, err, warnings = normalize_agent(entry)
    if clean is None:
        return None, err, []
    orig = str(original_id or "").strip().lower()
    for a in hub["agents"]:
        if a["id"] == clean["id"] and a["id"] != orig:
            return None, f"An agent with id '{clean['id']}' already exists.", []
    replaced = False
    for i, a in enumerate(hub["agents"]):
        if orig and a["id"] == orig:
            hub["agents"][i] = clean
            replaced = True
            break
    if not replaced:
        hub["agents"].append(clean)
    if orig and hub["active"] == orig:
        hub["active"] = clean["id"]
    if not hub["active"]:
        hub["active"] = clean["id"]
    return hub, "", warnings


def remove_agent(hub_cfg: Any, agent_id: str) -> dict[str, Any]:
    hub = normalize_agent_hub(hub_cfg)
    aid = str(agent_id or "").strip().lower()
    hub["agents"] = [a for a in hub["agents"] if a["id"] != aid]
    if hub["active"] == aid:
        hub["active"] = hub["agents"][0]["id"] if hub["agents"] else ""
    return hub
