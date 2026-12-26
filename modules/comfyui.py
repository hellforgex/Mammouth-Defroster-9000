"""Defrostr - ComfyUI link, status probe and local auto-discovery.

ComfyUI usually listens on http://127.0.0.1:8188, but Desktop installs and manual
launches can move the port or bind another local address. This module probes the
configured URL (``comfyui.url`` in config.json), then common local hosts and ports
when it does not answer, and saves the first URL that looks like ComfyUI.
"""

from __future__ import annotations

import concurrent.futures
import json
import logging
import threading
import time
import urllib.parse
import urllib.request
from typing import Any, Callable

logger = logging.getLogger("comfyui")

DEFAULT_COMFYUI_URL = "http://127.0.0.1:8188"
# 8188 is the ComfyUI default; the others are common nearby Desktop/manual choices.
COMFYUI_PORTS: tuple[int, ...] = (8188, 8189, 8190, 8187, 8191)
PROBE_TIMEOUT_S = 0.5
STATUS_TTL_S = 8.0

_STATUS_LOCK = threading.RLock()
_CHECK_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {}


def normalize_comfyui_url(raw: Any) -> str:
    """Return a clean http(s) base URL, falling back to the default when invalid."""
    text = str(raw or "").strip()
    if not text:
        return DEFAULT_COMFYUI_URL
    if "://" not in text:
        text = "http://" + text
    try:
        parsed = urllib.parse.urlsplit(text)
    except Exception:
        return DEFAULT_COMFYUI_URL
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https") or not parsed.hostname:
        return DEFAULT_COMFYUI_URL
    path = parsed.path.rstrip("/")
    return urllib.parse.urlunsplit((scheme, parsed.netloc, path, "", ""))


def comfyui_url_from_config(cfg: dict[str, Any] | None) -> str:
    section = (cfg or {}).get("comfyui")
    if isinstance(section, dict):
        return normalize_comfyui_url(section.get("url"))
    return DEFAULT_COMFYUI_URL


def _candidate_hosts(lan_ip: str | None = None) -> list[str]:
    hosts = ["127.0.0.1", "localhost"]
    if lan_ip is None:
        try:
            from config import get_lan_ip

            lan_ip = get_lan_ip()
        except Exception:
            lan_ip = ""
    lan = str(lan_ip or "").strip()
    if lan and lan not in hosts and lan != "0.0.0.0":
        hosts.append(lan)
    return hosts


def candidate_urls(
    configured_url: str,
    *,
    lan_ip: str | None = None,
    ports: tuple[int, ...] = COMFYUI_PORTS,
) -> list[str]:
    """Configured URL first, then local hosts/ports in a stable priority order."""
    configured = normalize_comfyui_url(configured_url)
    scheme = urllib.parse.urlsplit(configured).scheme or "http"
    out = [configured]
    seen = {configured.lower()}
    for host in _candidate_hosts(lan_ip):
        for port in ports:
            cand = f"{scheme}://{host}:{int(port)}"
            if cand.lower() not in seen:
                seen.add(cand.lower())
                out.append(cand)
    return out


def _http_get_json(url: str, timeout: float) -> Any:
    # Explicitly bypass system/env proxies: these are local ComfyUI endpoints.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "Defrostr-ComfyUI-Probe"},
    )
    with opener.open(req, timeout=timeout) as resp:
        status = int(getattr(resp, "status", None) or resp.getcode())
        if status != 200:
            return None
        raw = resp.read(131072)
    return json.loads(raw.decode("utf-8", errors="replace"))


def probe_comfyui(url: str, timeout: float = PROBE_TIMEOUT_S) -> bool:
    """Return True when the URL answers like a ComfyUI server (/system_stats or /queue)."""
    base = normalize_comfyui_url(url)
    try:
        stats = _http_get_json(f"{base}/system_stats", timeout)
        if isinstance(stats, dict) and ("system" in stats or "devices" in stats):
            return True
    except Exception:
        pass
    try:
        queue = _http_get_json(f"{base}/queue", timeout)
        if isinstance(queue, dict) and "queue_running" in queue and "queue_pending" in queue:
            return True
    except Exception:
        pass
    return False


def _safe_probe(probe: Callable[[str, float], Any], url: str, timeout: float) -> bool:
    try:
        return bool(probe(url, timeout))
    except Exception:
        return False


def _probe_first(urls: list[str], timeout: float, probe: Callable[[str, float], Any]) -> str:
    if not urls:
        return ""
    workers = min(16, len(urls))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ComfyProbe") as ex:
        futures = [(u, ex.submit(_safe_probe, probe, u, timeout)) for u in urls]
        concurrent.futures.wait([f for _, f in futures], timeout=timeout + 1.0)
        for url, fut in futures:
            if fut.done():
                try:
                    if fut.result():
                        return url
                except Exception:
                    pass
    return ""


def clear_cache() -> None:
    with _STATUS_LOCK:
        _CACHE.clear()


def _cache_get(configured: str, *, require_discovered: bool = False) -> dict[str, Any] | None:
    with _STATUS_LOCK:
        if not _CACHE or _CACHE.get("configured_url") != configured:
            return None
        if require_discovered and not _CACHE.get("_discovered", False):
            return None
        return dict(_CACHE)


def _make_result(
    *,
    url: str,
    configured: str,
    status: str,
    changed: bool,
    saved: bool,
    candidates_checked: int,
    checked_ts: float,
) -> dict[str, Any]:
    if status == "running":
        label = "Running"
        text = f"Running at {url}"
    elif status == "found":
        label = "Found"
        text = f"Found at {url}"
    else:
        label = "Offline"
        text = f"Offline at {configured}"
    return {
        "url": url,
        "configured_url": configured,
        "status": status,
        "online": status != "offline",
        "label": label,
        "status_text": text,
        "changed": bool(changed),
        "saved": bool(saved),
        "candidates_checked": int(candidates_checked),
        "checked_at": int(checked_ts),
    }


def check_comfyui(
    cfg: dict[str, Any],
    *,
    discover: bool = True,
    force: bool = False,
    timeout: float = PROBE_TIMEOUT_S,
    save: bool = True,
    probe_fn: Callable[[str, float], Any] | None = None,
    save_fn: Callable[[dict[str, Any]], Any] | None = None,
    lan_ip: str | None = None,
) -> dict[str, Any]:
    """Probe the configured ComfyUI URL; if it fails, discover and save a local one.

    Returns a status dict with ``status`` in ``running`` / ``found`` / ``offline``
    and a short ``status_text``. Results are cached briefly so state snapshots
    do not probe the network repeatedly.
    """
    configured = comfyui_url_from_config(cfg)
    if not force:
        cached = _cache_get(configured, require_discovered=discover)
        if cached and (time.time() - float(cached.get("checked_at_ts") or 0)) < STATUS_TTL_S:
            cached.pop("checked_at_ts", None)
            cached.pop("_discovered", None)
            return cached
    with _CHECK_LOCK:
        if not force:
            cached = _cache_get(configured, require_discovered=discover)
            if cached and (time.time() - float(cached.get("checked_at_ts") or 0)) < STATUS_TTL_S:
                cached.pop("checked_at_ts", None)
                cached.pop("_discovered", None)
                return cached
        now = time.time()
        probe = probe_fn or probe_comfyui
        url = configured
        status = "offline"
        changed = False
        candidates_checked = 1
        if _safe_probe(probe, configured, timeout):
            status = "running"
        elif discover:
            urls = candidate_urls(configured, lan_ip=lan_ip)
            others = [u for u in urls if u != configured]
            candidates_checked = len(urls)
            found = _probe_first(others, timeout, probe)
            if found:
                url = found
                status = "found"
                changed = found.lower() != configured.lower()
        saved = False
        if changed and save:
            try:
                section = cfg.get("comfyui")
                if not isinstance(section, dict):
                    section = {}
                    cfg["comfyui"] = section
                section["url"] = url
                if save_fn is not None:
                    save_fn(cfg)
                else:
                    import config as defrostr_config

                    if defrostr_config.save_config(cfg) is False:
                        raise RuntimeError("save_config returned False")
                saved = True
            except Exception as ex:
                logger.warning("Could not save discovered ComfyUI URL %s: %s", url, ex)
        result = _make_result(
            url=url,
            configured=url if (changed and saved) else configured,
            status=status,
            changed=changed,
            saved=saved,
            candidates_checked=candidates_checked,
            checked_ts=now,
        )
        with _STATUS_LOCK:
            _CACHE.clear()
            _CACHE.update({**result, "checked_at_ts": now, "_discovered": bool(discover or status == "running")})
        return dict(result)
