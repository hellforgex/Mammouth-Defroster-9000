"""Defrostr - Modern WebView2 Cockpit Shell host frame (locked loopback capability server)."""

from __future__ import annotations

import http.server
import json
import logging
import os
import queue
import secrets
import sys
import threading
import tkinter as tk
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any

try:
    from modules.embedded_browser import (
        Control,
        HAS_WEBVIEW2,
        Window,
        _create_edge_chrome,
        user32,
    )
except ImportError:
    from embedded_browser import (
        Control,
        HAS_WEBVIEW2,
        Window,
        _create_edge_chrome,
        user32,
    )

logger = logging.getLogger("modern_cockpit")

COCKPIT_VIRTUAL_HOST = "cockpit.defrostr.local"
COCKPIT_ENTRY_URL = f"https://{COCKPIT_VIRTUAL_HOST}/index.html"

_ALLOWED_ASSETS: dict[str, tuple[str, str]] = {
    "index.html": ("index.html", "text/html; charset=utf-8"),
    "styles.css": ("styles.css", "text/css; charset=utf-8"),
    "app.js": ("app.js", "application/javascript; charset=utf-8"),
    "brand-icon.png": ("../icon.png", "image/png"),
}

if getattr(sys, "frozen", False):
    _BASE_DIR = Path(sys.executable).parent.resolve()
else:
    _BASE_DIR = Path(__file__).parent.parent.resolve()


def resolve_cockpit_ui_dir() -> Path | None:
    """Locate bundled assets/cockpit_ui across dev and frozen PyInstaller layouts."""
    candidates = [
        _BASE_DIR / "assets" / "cockpit_ui",
        _BASE_DIR / "_internal" / "assets" / "cockpit_ui",
        Path(getattr(sys, "_MEIPASS", _BASE_DIR)) / "assets" / "cockpit_ui",
        Path(__file__).resolve().parent.parent / "assets" / "cockpit_ui",
    ]
    for cand in candidates:
        if (cand / "index.html").is_file():
            return cand.resolve()
    return None


def is_trusted_cockpit_source(
    source_url: Any,
    *,
    loopback_port: int | None = None,
    nonce: str | None = None,
) -> bool:
    """Strictly allow WebMessage/Navigation only from our trusted Cockpit origin."""
    if not isinstance(source_url, str) or not source_url:
        return False
    try:
        parsed = urllib.parse.urlsplit(source_url)
    except Exception:
        return False
    if loopback_port is not None and nonce:
        return (
            parsed.scheme.lower() == "http"
            and (parsed.hostname or "").lower() == "127.0.0.1"
            and parsed.port == int(loopback_port)
            and parsed.path.startswith(f"/{nonce}/")
        )
    return (
        parsed.scheme.lower() == "https"
        and (parsed.hostname or "").lower() == COCKPIT_VIRTUAL_HOST
        and parsed.port is None
    )


def _start_cockpit_asset_server(
    ui_dir: Path,
) -> tuple[http.server.ThreadingHTTPServer, int, str, str]:
    """Serve assets/cockpit_ui strictly over 127.0.0.1:<ephemeral>/<nonce>/ with no dir listing."""
    nonce = secrets.token_urlsafe(18)
    prefix = f"/{nonce}/"

    class _CockpitAssetHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0].split("#", 1)[0]
            if path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
                return
            if not path.startswith(prefix):
                self.send_response(403)
                self.end_headers()
                return
            rel = path[len(prefix) :]
            spec = _ALLOWED_ASSETS.get(rel)
            if spec is None:
                self.send_response(404)
                self.end_headers()
                return
            filename, content_type = spec
            allowed_root = ui_dir.parent.resolve() if filename.startswith("../") else ui_dir.resolve()
            target = (ui_dir / filename).resolve()
            try:
                target.relative_to(allowed_root)
                data = target.read_bytes()
            except Exception:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'none'; frame-ancestors 'none';",
            )
            self.end_headers()
            self.wfile.write(data)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _CockpitAssetHandler)
    server.daemon_threads = True
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, name="CockpitAssetServer", daemon=True)
    thread.start()
    entry_url = f"http://127.0.0.1:{port}/{nonce}/index.html"
    return server, port, nonce, entry_url


class ModernCockpitFrame(tk.Frame):
    """WebView2 shell rendering Defrostr's modern Cockpit UI over locked loopback HTTP."""

    def __init__(
        self,
        master,
        bridge,
        profile_dir: str | None = None,
        log_cb: Callable[[str], None] | None = None,
        **kwargs,
    ):
        super().__init__(master, bg="#000000", borderwidth=0, highlightthickness=0, **kwargs)
        self.bridge = bridge
        self.log_cb = log_cb
        self.profile_dir = str(profile_dir or (_BASE_DIR / "data" / "cockpit_ui_profile"))
        self.edge = None
        self.control = None
        self.hwnd = None
        self.is_embedded = False
        self._ready = False
        self._ui_dir: Path | None = None
        self._pending_events: list[dict[str, Any]] = []
        self._ui_queue: queue.SimpleQueue[Callable[[], None]] = queue.SimpleQueue()
        self._ui_pump_after_id = None
        self._asset_server: http.server.ThreadingHTTPServer | None = None
        self._asset_port: int | None = None
        self._asset_nonce: str = ""
        self._entry_url: str = ""
        self._webview_handlers: list[Any] = []
        self._destroyed = False

        self.viewport = tk.Frame(self, bg="#000000", borderwidth=0, highlightthickness=0)
        self.viewport.pack(fill="both", expand=True)
        self.viewport.bind("<Configure>", self._on_viewport_resize)

    def _is_own_source(self, uri: Any) -> bool:
        return is_trusted_cockpit_source(
            uri,
            loopback_port=self._asset_port,
            nonce=self._asset_nonce,
        )

    def _enqueue_ui(self, fn: Callable[[], None]) -> None:
        """Pure-Python queue handoff from .NET COM/background threads without calling tk.after."""
        if not self._destroyed:
            self._ui_queue.put(fn)

    def _drain_ui_queue(self) -> None:
        if self._destroyed:
            return
        while True:
            try:
                fn = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn()
            except Exception as ex:
                logger.debug("ModernCockpitFrame UI callback notice: %s", ex)
        try:
            if not self._destroyed:
                self._ui_pump_after_id = self.after(25, self._drain_ui_queue)
        except Exception:
            self._ui_pump_after_id = None

    def ensure_initialized(self) -> bool:
        """Initialize the WebView2 control once the host window is mapped on desktop."""
        if self.is_embedded:
            return True
        if not HAS_WEBVIEW2 or os.environ.get("DEFROSTR_TEST_ISOLATION") == "1":
            return False
        ui_dir = resolve_cockpit_ui_dir()
        if ui_dir is None:
            if self.log_cb:
                self.log_cb("[MODERN UI] assets/cockpit_ui not found; staying on classic UI.")
            return False
        self._ui_dir = ui_dir

        try:
            self.update_idletasks()
            w = max(self.viewport.winfo_width(), self.master.winfo_width(), 900)
            h = max(self.viewport.winfo_height(), self.master.winfo_height(), 600)

            srv, port, nonce, entry_url = _start_cockpit_asset_server(ui_dir)
            self._asset_server = srv
            self._asset_port = port
            self._asset_nonce = nonce
            self._entry_url = entry_url

            control = Control()
            window = Window("Defrostr Cockpit", "Defrostr Cockpit", entry_url)
            window.real_url = entry_url
            window.html = ""
            window.background_color = "#000000"
            window.localization = {"windows.fileFilter.allFiles": "All Files"}

            self.edge = _create_edge_chrome(control, window, self.profile_dir)
            self.edge.on_download_starting = lambda sender, args: None

            try:
                self.edge.webview.WebMessageReceived -= self.edge.on_script_notify
            except Exception:
                pass

            self._webview_handlers = [
                self._on_web_message,
                self._on_nav_starting,
                self._on_nav_completed,
                self._setup_core_webview2,
                self._on_permission_requested,
                self._on_new_window_requested,
            ]

            self.edge.webview.WebMessageReceived += self._on_web_message
            self.edge.webview.NavigationStarting += self._on_nav_starting
            self.edge.webview.NavigationCompleted += self._on_nav_completed

            if getattr(self.edge.webview, "CoreWebView2", None) is not None:
                self._setup_core_webview2(self.edge.webview, None)
            else:
                self.edge.webview.CoreWebView2InitializationCompleted += self._setup_core_webview2

            self.control = control
            self.hwnd = int(str(control.Handle))
            parent_hwnd = self.viewport.winfo_id()
            user32.SetParent(self.hwnd, parent_hwnd)

            try:
                cur_style = user32.GetWindowLongW(parent_hwnd, -16)
                user32.SetWindowLongW(parent_hwnd, -16, cur_style | 0x02000000)
            except Exception:
                pass

            self._resize_hwnd(w, h)
            try:
                self.edge.load_url(entry_url)
            except Exception:
                pass

            self.is_embedded = True
            self._ui_pump_after_id = self.after(25, self._drain_ui_queue)
            return True
        except Exception as ex:
            logger.warning("ModernCockpitFrame init failed, falling back to classic UI: %s", ex)
            if self.log_cb:
                self.log_cb(f"[MODERN UI] Fallback to classic UI: {ex}")
            self._stop_asset_server()
            self.is_embedded = False
            return False

    def _setup_core_webview2(self, sender, _args) -> None:
        try:
            wv = sender if hasattr(sender, "CoreWebView2") else self.edge.webview
            core = getattr(wv, "CoreWebView2", None)
            if core is None:
                return
            core.Settings.AreBrowserAcceleratorKeysEnabled = True
            core.Settings.AreDefaultContextMenusEnabled = False
            core.Settings.AreDevToolsEnabled = False
            core.PermissionRequested += self._on_permission_requested
            core.NewWindowRequested += self._on_new_window_requested
        except Exception as ex:
            logger.warning("CoreWebView2 cockpit setup notice: %s", ex)

    def _on_permission_requested(self, _sender, args) -> None:
        try:
            from Microsoft.Web.WebView2.Core import (
                CoreWebView2PermissionKind,
                CoreWebView2PermissionState,
            )

            req_uri = str(getattr(args, "Uri", "") or "")
            kind = getattr(args, "PermissionKind", None)
            if self._is_own_source(req_uri) and kind == CoreWebView2PermissionKind.ClipboardRead:
                args.set_State(CoreWebView2PermissionState.Allow)
            else:
                args.set_State(CoreWebView2PermissionState.Deny)
        except Exception:
            pass

    def _on_new_window_requested(self, _sender, args) -> None:
        try:
            args.set_Handled(True)
        except Exception:
            pass

    def _on_nav_starting(self, _sender, args) -> None:
        try:
            uri = str(getattr(args, "Uri", "") or "")
            if uri and uri.lower() != "about:blank" and not self._is_own_source(uri):
                args.set_Cancel(True)
        except Exception:
            pass

    def _on_nav_completed(self, _sender, _args) -> None:
        try:
            src_uri = str(self.edge.webview.Source) if hasattr(self.edge.webview, "Source") else ""
            if self._is_own_source(src_uri):
                def _mark_ready() -> None:
                    self._ready = True
                    self._flush_pending_events()

                self._enqueue_ui(_mark_ready)
        except Exception:
            pass

    def _resize_hwnd(self, w: int, h: int) -> None:
        if not self.hwnd or w <= 10 or h <= 10:
            return
        user32.MoveWindow(self.hwnd, 0, 0, w, h, True)
        user32.SetWindowPos(self.hwnd, 0, 0, 0, w, h, 0x0040)
        user32.ShowWindow(self.hwnd, 5)

    def _on_viewport_resize(self, event) -> None:
        if self.hwnd and self.is_embedded:
            self._resize_hwnd(event.width, event.height)

    def sync_bounds(self) -> None:
        if not (self.hwnd and self.is_embedded):
            return
        try:
            self.update_idletasks()
            self._resize_hwnd(self.viewport.winfo_width(), self.viewport.winfo_height())
        except Exception:
            pass

    def _on_web_message(self, _sender, args) -> None:
        try:
            source = str(getattr(args, "Source", "") or "")
            if not self._is_own_source(source):
                return
            raw = str(args.get_WebMessageAsJson() or "")
            if not raw or len(raw) > 2_000_000:
                return
            payload = json.loads(raw)
            if isinstance(payload, str):
                payload = json.loads(payload)
            if not isinstance(payload, dict):
                return
        except Exception:
            return

        def _dispatch() -> None:
            resp = self.bridge.handle_message(payload)
            self.send_to_js({"type": "response", **resp})

        self._enqueue_ui(_dispatch)

    def _flush_pending_events(self) -> None:
        while self._pending_events and self._ready:
            ev = self._pending_events.pop(0)
            self.send_to_js(ev)

    def send_to_js(self, event: dict[str, Any]) -> None:
        if not self.is_embedded or self.edge is None or self._destroyed:
            return
        if not self._ready:
            if len(self._pending_events) < 64:
                self._pending_events.append(event)
            return
        encoded = json.dumps(event)

        def _exec() -> None:
            try:
                core = getattr(self.edge.webview, "CoreWebView2", None)
                if core is not None:
                    core.ExecuteScriptAsync(
                        f"window.__defrostrReceive && window.__defrostrReceive({encoded});"
                    )
            except Exception:
                pass

        self._enqueue_ui(_exec)

    def push_state(self, state: dict[str, Any]) -> None:
        self.send_to_js({"type": "state", "state": state})

    def push_log(self, line: str) -> None:
        self.send_to_js({"type": "log", "line": line})

    def set_mode(self, mode: str, active_tab: str, rail_collapsed: bool = False) -> None:
        self.send_to_js(
            {
                "type": "mode",
                "mode": mode,
                "active_tab": active_tab,
                "rail_collapsed": bool(rail_collapsed),
            }
        )

    def open_view(self, view: str, subtab: str | None = None) -> None:
        payload: dict[str, Any] = {"type": "open_view", "view": view}
        if subtab:
            payload["subtab"] = subtab
        self.send_to_js(payload)

    def _stop_asset_server(self) -> None:
        srv = self._asset_server
        self._asset_server = None
        if srv is not None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:
                pass

    def destroy(self) -> None:
        self._destroyed = True
        if self._ui_pump_after_id is not None:
            try:
                self.after_cancel(self._ui_pump_after_id)
            except Exception:
                pass
            self._ui_pump_after_id = None
        self._stop_asset_server()
        super().destroy()
