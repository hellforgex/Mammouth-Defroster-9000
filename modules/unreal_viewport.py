"""Unreal Engine viewport awareness.

Talks to the ViewportContext editor plugin (integrations/unreal/ViewportContext), which serves the active
level viewport / PIE camera on a loopback-only HTTP endpoint. The host is fixed to 127.0.0.1; only the port
is configurable (config.json -> "unreal_viewport": {"port": 30180, "timeout_seconds": 8}).
"""
from __future__ import annotations

import json
from typing import Any, Literal

import httpx

try:
    from fastmcp.utilities.types import Image as FastMCPImage
except Exception:  # pragma: no cover - fastmcp is a hard dependency of the server, not of unit tests
    FastMCPImage = None

from config import load_config

DEFAULT_PORT = 30180
_HOST = "127.0.0.1"


def _settings() -> tuple[int, float]:
    try:
        section = load_config().get("unreal_viewport", {}) or {}
    except Exception:
        section = {}
    try:
        port = int(section.get("port", DEFAULT_PORT))
    except (TypeError, ValueError):
        port = DEFAULT_PORT
    if not 1024 <= port <= 65535:
        port = DEFAULT_PORT
    try:
        timeout = float(section.get("timeout_seconds", 8))
    except (TypeError, ValueError):
        timeout = 8.0
    return port, max(1.0, min(timeout, 60.0))


def _get(path: str, params: dict[str, Any]) -> httpx.Response:
    port, timeout = _settings()
    url = f"http://{_HOST}:{port}/viewport/{path}"
    # trust_env=False: never route loopback traffic through a system proxy
    return httpx.get(url, params=params, timeout=timeout, trust_env=False)


def _unreachable(err: Exception) -> dict[str, Any]:
    port, _ = _settings()
    return {
        "status": "error",
        "error": f"Unreal Editor not reachable on {_HOST}:{port} ({type(err).__name__}).",
        "hint": "Start the editor with the ViewportContext plugin enabled; port via -ViewportContextPort=<n> "
                "and config.json unreal_viewport.port.",
    }


def _context(max_actors: int, log_lines: int, max_distance_m: int) -> dict[str, Any]:
    resp = _get("context", {"actors": max_actors, "log": log_lines, "maxdist_m": max_distance_m})
    resp.raise_for_status()
    return resp.json()


def _screenshot(max_width: int, quality: int):
    resp = _get("screenshot", {"width": max_width, "format": "jpg", "quality": quality})
    if resp.status_code != 200:
        try:
            detail = resp.json()
        except Exception:
            detail = resp.text[:300]
        return None, {"status": "error", "error": f"Screenshot failed (HTTP {resp.status_code})", "detail": detail}
    if FastMCPImage is None:
        return None, {"status": "error", "error": "Image transport unavailable (fastmcp missing)."}
    return FastMCPImage(data=resp.content, format="jpeg"), None


def unreal_viewport(
    action: Literal["look", "context", "screenshot", "log", "status"] = "look",
    max_actors: int = 25,
    max_width: int = 1280,
    quality: int = 80,
    log_lines: int = 40,
    level: Literal["all", "warning", "error"] = "warning",
    max_distance_m: int = 300,
) -> Any:
    """See what the user sees in the running Unreal Editor (camera, crosshair target, selection, screenshot).

    Call this first when the user talks about "this", "here", "that thing", "what I'm looking at" in Unreal.

    Args:
        action: 'look' = context JSON + viewport screenshot (default); 'context' = JSON only (camera, look_at
            under the crosshair, cursor target, selected actors/assets, visible actors with screen region,
            recent warnings); 'screenshot' = image only; 'log' = output log tail; 'status' = plugin reachable.
        max_actors: Visible actors to list, largest on screen first (0-200).
        max_width: Screenshot width cap in px (token budget).
        quality: JPEG quality 10-100.
        log_lines: Lines for action='log' (warnings in 'context' are capped at 15).
        level: Log filter for action='log'.
        max_distance_m: Ignore actors farther away than this.
    """
    act = str(action or "look").strip().lower()
    max_actors = max(0, min(int(max_actors), 200))
    max_width = max(64, min(int(max_width), 3840))
    quality = max(10, min(int(quality), 100))
    log_lines = max(1, min(int(log_lines), 400))
    max_distance_m = max(1, min(int(max_distance_m), 100000))

    try:
        if act == "status":
            resp = _get("health", {})
            resp.raise_for_status()
            return {"status": "success", **resp.json()}

        if act == "log":
            resp = _get("log", {"lines": log_lines, "level": level})
            resp.raise_for_status()
            return {"status": "success", **resp.json()}

        if act == "screenshot":
            image, err = _screenshot(max_width, quality)
            return err if err else image

        ctx = _context(max_actors, min(log_lines, 15), max_distance_m)
        if act == "context":
            return ctx

        # look: context text + image in one answer
        image, err = _screenshot(max_width, quality)
        text = json.dumps(ctx, ensure_ascii=False, separators=(",", ":"))
        if err:
            ctx["screenshot_error"] = err.get("error")
            return ctx
        return [text, image]
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as err:
        return _unreachable(err)
    except httpx.HTTPStatusError as err:
        return {"status": "error", "error": f"Plugin answered HTTP {err.response.status_code}", "detail": err.response.text[:300]}
    except Exception as err:
        return {"status": "error", "error": f"{type(err).__name__}: {err}"}
