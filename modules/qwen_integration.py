"""Defrostr - Qwen Desktop & Qwen Code CLI MCP/OAuth integration helpers."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

try:
    from config import load_config
    from modules.claude_code import _strip_jsonc, resolve_active_server_url
except ImportError:
    from config import load_config
    from claude_code import _strip_jsonc, resolve_active_server_url

logger = logging.getLogger("qwen_integration")

SERVER_NAME = "defrostr"
LEGACY_SERVER_NAMES = ("mammouth-defroster-9000", "MammouthDefroster9000")


def default_qwen_desktop_config_path() -> Path:
    appdata = os.environ.get("APPDATA", "").strip()
    if appdata:
        return Path(appdata) / "Qwen" / "settings.json"
    return Path.home() / "AppData" / "Roaming" / "Qwen" / "settings.json"


def default_qwen_cli_config_path() -> Path:
    return Path.home() / ".qwen" / "settings.json"


def normalize_mcp_http_url(url: str) -> str:
    """Normalize a Defrostr base or /sse URL to its Streamable HTTP /mcp endpoint."""
    raw = str(url or "").strip()
    if not raw:
        raw = resolve_active_server_url(target_cloud=True, endpoint_path="/mcp")
    if raw.endswith("/sse"):
        return raw[:-4] + "/mcp"
    if raw.endswith("/mcp"):
        return raw
    return raw.rstrip("/") + "/mcp"


def get_qwen_executable() -> str | None:
    """Locate the Qwen Code CLI executable on PATH or common npm/bun locations."""
    found = shutil.which("qwen")
    if found:
        return found
    if os.name == "nt":
        candidates = [
            Path(os.environ.get("APPDATA", "")) / "npm" / "qwen.cmd",
            Path(os.environ.get("NVM_SYMLINK", "")) / "qwen.cmd",
            Path.home() / ".bun" / "bin" / "qwen.exe",
            Path.home() / ".local" / "bin" / "qwen.exe",
        ]
        for cand in candidates:
            try:
                if cand and cand.is_file():
                    return str(cand)
            except OSError:
                continue
    return None


def _read_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    raw = path.read_text(encoding="utf-8-sig")
    if not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        cleaned = _strip_jsonc(raw)
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}


def _write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        bak_path = path.with_name(f"{path.name}.bak")
        try:
            bak_path.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
        except Exception:
            pass
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass


def build_qwen_desktop_snippet(server_url: str, api_token: str) -> dict[str, Any]:
    """Build Qwen Desktop settings.json mcp_config snippet."""
    http_url = normalize_mcp_http_url(server_url)
    return {
        "mcp_config": {
            SERVER_NAME: {
                "type": "streamable-http",
                "transportType": "httpStream",
                "url": http_url,
                "headers": {
                    "Authorization": f"Bearer {api_token}" if api_token else "",
                },
            }
        }
    }


def build_qwen_cli_snippet(server_url: str, api_token: str = "", *, use_oauth: bool = True) -> dict[str, Any]:
    """Build Qwen Code CLI ~/.qwen/settings.json mcpServers snippet."""
    http_url = normalize_mcp_http_url(server_url)
    entry: dict[str, Any] = {"httpUrl": http_url}
    if use_oauth:
        entry["oauth"] = {"enabled": True, "scopes": ["mcp"]}
    elif api_token:
        entry["headers"] = {"Authorization": f"Bearer {api_token}"}
    return {"mcpServers": {SERVER_NAME: entry}}


def get_qwen_status(
    desktop_config_path: Path | None = None,
    cli_config_path: Path | None = None,
) -> dict[str, Any]:
    """Inspect Qwen Desktop and Qwen Code CLI configuration state without exposing tokens."""
    d_path = Path(desktop_config_path) if desktop_config_path else default_qwen_desktop_config_path()
    c_path = Path(cli_config_path) if cli_config_path else default_qwen_cli_config_path()

    desktop_info: dict[str, Any] = {
        "installed": d_path.parent.exists(),
        "config_exists": d_path.is_file(),
        "config_path": str(d_path),
        "configured": False,
        "url": "",
        "has_bearer_prefix": False,
    }
    if d_path.is_file():
        try:
            d_data = _read_json_dict(d_path)
            mcp_cfg = d_data.get("mcp_config") if isinstance(d_data.get("mcp_config"), dict) else {}
            entry = mcp_cfg.get(SERVER_NAME)
            if not isinstance(entry, dict):
                for legacy_name in LEGACY_SERVER_NAMES:
                    if isinstance(mcp_cfg.get(legacy_name), dict):
                        entry = mcp_cfg.get(legacy_name)
                        break
            if not isinstance(entry, dict):
                # Also recognize legacy custom entries pointing at a Defrostr /mcp endpoint.
                for _, cand in mcp_cfg.items():
                    if isinstance(cand, dict) and str(cand.get("url", "")).rstrip("/").endswith("/mcp"):
                        entry = cand
                        break
            if isinstance(entry, dict):
                auth_val = str((entry.get("headers") or {}).get("Authorization") or "")
                desktop_info["configured"] = True
                desktop_info["url"] = str(entry.get("url") or "")
                desktop_info["has_bearer_prefix"] = auth_val.lower().startswith("bearer ")
        except Exception as ex:
            desktop_info["error"] = str(ex)

    qwen_bin = get_qwen_executable()
    cli_info: dict[str, Any] = {
        "installed": bool(qwen_bin),
        "executable": qwen_bin or "",
        "config_exists": c_path.is_file(),
        "config_path": str(c_path),
        "configured": False,
        "url": "",
        "auth_mode": "",
    }
    if c_path.is_file():
        try:
            c_data = _read_json_dict(c_path)
            servers = c_data.get("mcpServers") if isinstance(c_data.get("mcpServers"), dict) else {}
            entry = servers.get(SERVER_NAME)
            if not isinstance(entry, dict):
                for legacy_name in LEGACY_SERVER_NAMES:
                    if isinstance(servers.get(legacy_name), dict):
                        entry = servers.get(legacy_name)
                        break
            if isinstance(entry, dict):
                cli_info["configured"] = True
                cli_info["url"] = str(entry.get("httpUrl") or entry.get("url") or "")
                if isinstance(entry.get("oauth"), dict) and entry["oauth"].get("enabled", True):
                    cli_info["auth_mode"] = "oauth"
                elif (entry.get("headers") or {}).get("Authorization"):
                    cli_info["auth_mode"] = "bearer"
        except Exception as ex:
            cli_info["error"] = str(ex)

    return {"desktop": desktop_info, "cli": cli_info}


def sync_qwen_desktop_mcp(
    server_url: str | None = None,
    api_token: str | None = None,
    target_cloud: bool = True,
    desktop_config_path: Path | None = None,
    server_name: str = SERVER_NAME,
) -> dict[str, Any]:
    """Merge Defrostr Streamable HTTP config into Qwen Desktop settings.json."""
    cfg = load_config()
    srv_cfg = cfg.get("server", {})
    eff_token = str(api_token if api_token is not None else srv_cfg.get("api_token", "") or "").strip()
    raw_url = server_url or resolve_active_server_url(target_cloud=target_cloud, endpoint_path="/mcp")
    http_url = normalize_mcp_http_url(raw_url)
    target_path = Path(desktop_config_path) if desktop_config_path else default_qwen_desktop_config_path()

    data = _read_json_dict(target_path)
    mcp_cfg = data.setdefault("mcp_config", {})
    if not isinstance(mcp_cfg, dict):
        mcp_cfg = {}
        data["mcp_config"] = mcp_cfg

    entry: dict[str, Any] = {
        "type": "streamable-http",
        "transportType": "httpStream",
        "url": http_url,
    }
    if eff_token:
        entry["headers"] = {"Authorization": f"Bearer {eff_token}"}
    if server_name == SERVER_NAME:
        for legacy_name in LEGACY_SERVER_NAMES:
            mcp_cfg.pop(legacy_name, None)
    mcp_cfg[server_name] = entry
    _write_json_atomic(target_path, data)
    logger.info("Synced Qwen Desktop MCP config at %s -> %s", target_path, http_url)
    return {
        "status": "success",
        "config_path": str(target_path),
        "url": http_url,
        "server_name": server_name,
    }


def sync_qwen_cli_mcp(
    server_url: str | None = None,
    api_token: str | None = None,
    target_cloud: bool = True,
    use_oauth: bool = True,
    cli_config_path: Path | None = None,
    server_name: str = SERVER_NAME,
) -> dict[str, Any]:
    """Merge Defrostr Streamable HTTP + OAuth/Bearer config into ~/.qwen/settings.json."""
    cfg = load_config()
    srv_cfg = cfg.get("server", {})
    eff_token = str(api_token if api_token is not None else srv_cfg.get("api_token", "") or "").strip()
    raw_url = server_url or resolve_active_server_url(target_cloud=target_cloud, endpoint_path="/mcp")
    http_url = normalize_mcp_http_url(raw_url)
    target_path = Path(cli_config_path) if cli_config_path else default_qwen_cli_config_path()

    data = _read_json_dict(target_path)
    servers = data.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers

    entry: dict[str, Any] = {"httpUrl": http_url}
    if use_oauth:
        entry["oauth"] = {"enabled": True, "scopes": ["mcp"]}
    elif eff_token:
        entry["headers"] = {"Authorization": f"Bearer {eff_token}"}
    if server_name == SERVER_NAME:
        for legacy_name in LEGACY_SERVER_NAMES:
            servers.pop(legacy_name, None)
    servers[server_name] = entry
    _write_json_atomic(target_path, data)
    logger.info("Synced Qwen Code CLI MCP config (%s) at %s -> %s", "oauth" if use_oauth else "bearer", target_path, http_url)
    return {
        "status": "success",
        "config_path": str(target_path),
        "url": http_url,
        "auth_mode": "oauth" if use_oauth else "bearer",
        "server_name": server_name,
        "qwen_installed": bool(get_qwen_executable()),
    }


def launch_qwen_terminal(workspace_path: str | None = None) -> dict[str, Any]:
    """Open an interactive terminal running Qwen Code CLI in the configured workspace."""
    exe = get_qwen_executable()
    if not exe:
        return {
            "status": "not_installed",
            "message": "Qwen Code CLI (`qwen`) was not found on PATH. Install via: npm install -g @qwen-code/qwen-code",
        }
    ws = workspace_path or str(Path(load_config().get("server", {}).get("workspace_root", "./workspace")).resolve())
    Path(ws).mkdir(parents=True, exist_ok=True)
    wt = shutil.which("wt") or shutil.which("wt.exe")
    flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
    if wt:
        subprocess.Popen([wt, "-d", ws, exe], cwd=ws)
    elif os.name == "nt":
        pwsh = shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
        exe_ps = exe.replace("'", "''")
        subprocess.Popen([pwsh, "-NoExit", "-Command", f"& '{exe_ps}'"], cwd=ws, creationflags=flags)
    else:
        subprocess.Popen([exe], cwd=ws)
    return {"status": "launched", "executable": exe, "workspace": ws}
