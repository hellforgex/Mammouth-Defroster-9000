import os
import sys

# Ensure Windows COM ApartmentState is STA before Tkinter or WebView2 initialization
# and register explicit AppUserModelID so Windows Taskbar pins and displays the custom icon.
# Use ole32.CoInitializeEx(STA) first (~1 ms) so an instant pure-Tkinter boot splash can appear
# before the heavier .NET CLR / FastMCP / CustomTkinter imports run.
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("defrostr.app")
        ctypes.windll.ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED (STA)
    except Exception:
        pass

APP_VERSION = "v0.9.9-beta"

import re
import copy
import json
import time
import shutil
import socket
import logging
import queue
import threading
import subprocess
import webbrowser
from collections import deque
from datetime import datetime, timezone, timedelta, UTC  # noqa: F401
from pathlib import Path
from typing import Any
from collections.abc import Callable


# Ensure sys.stdout and sys.stderr are never None in frozen windowed binaries
class SafeStream:
    def __init__(self, target_path=None):
        self.target_path = target_path
    def write(self, s):
        if not s:
            return
        if self.target_path:
            try:
                with open(self.target_path, "a", encoding="utf-8", errors="replace") as f:
                    f.write(s)
            except Exception:
                pass
    def flush(self):
        pass
    def isatty(self):
        return False

if sys.stdout is None:
    sys.stdout = SafeStream()
if sys.stderr is None:
    sys.stderr = SafeStream()

# Add project directories to sys.path
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent.resolve()
else:
    BASE_DIR = Path(__file__).parent.resolve()

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
if (BASE_DIR / "mcpserv").exists() and str(BASE_DIR / "mcpserv") not in sys.path:
    sys.path.insert(0, str(BASE_DIR / "mcpserv"))
if (BASE_DIR / "modules").exists() and str(BASE_DIR / "modules") not in sys.path:
    sys.path.insert(0, str(BASE_DIR / "modules"))

# Detect dedicated server / CLI mode before creating any GUI splash window
is_server_binary = "server" in Path(sys.argv[0]).stem.lower()
_IS_CLI_SERVER_MODE = (
    is_server_binary
    or "--server-only" in sys.argv
    or "--cli" in sys.argv
    or "--headless" in sys.argv
)


class _EarlyBootSplash:
    """Zero-dependency pure-Tkinter splash shown in ~115 ms before heavy imports run."""

    def __init__(self, version: str = APP_VERSION):
        import tkinter as _tk

        self._tk = _tk
        self._closed = False
        self.root = _tk.Tk()
        self.root.title("Defrostr Loading...")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#000000")

        width, height = 540, 326
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2)
        self.root.geometry(f"{width}x{height}+{x}+{y}")

        outer = _tk.Frame(self.root, bg="#05070B", highlightbackground="#1D3354", highlightthickness=1, bd=0)
        outer.pack(fill="both", expand=True, padx=2, pady=2)

        bar = _tk.Canvas(outer, height=4, highlightthickness=0, bd=0, bg="#05070B")
        bar.pack(fill="x", padx=18, pady=(10, 0))
        stops = ((56, 189, 248), (129, 140, 248), (249, 115, 22))
        segs = 48
        seg_w = 500.0 / segs
        for i in range(segs):
            t = i / max(1, segs - 1)
            u, (c0, c1) = (t * 2.0, (stops[0], stops[1])) if t < 0.5 else ((t - 0.5) * 2.0, (stops[1], stops[2]))
            r = int(c0[0] + (c1[0] - c0[0]) * u)
            g = int(c0[1] + (c1[1] - c0[1]) * u)
            b = int(c0[2] + (c1[2] - c0[2]) * u)
            bar.create_rectangle(i * seg_w, 0, (i + 1) * seg_w + 1, 4, fill=f"#{r:02x}{g:02x}{b:02x}", outline="")

        top_row = _tk.Frame(outer, bg="#05070B")
        top_row.pack(fill="x", padx=22, pady=(14, 6))
        _tk.Label(
            top_row,
            text="  ●  CRYO-EMBER BRIDGE  ",
            font=("Segoe UI", 8, "bold"),
            fg="#38BDF8",
            bg="#08172B",
            highlightbackground="#1D4ED8",
            highlightthickness=1,
            bd=0,
        ).pack(side="left")
        _tk.Label(
            top_row,
            text=f"  {version}  ",
            font=("Segoe UI", 8, "bold"),
            fg="#FB923C",
            bg="#1C1006",
            highlightbackground="#9A3412",
            highlightthickness=1,
            bd=0,
        ).pack(side="right")

        hero = _tk.Frame(outer, bg="#05070B")
        hero.pack(fill="x", padx=24, pady=(12, 14))

        icon_box = _tk.Frame(hero, width=84, height=84, bg="#0A0D14", highlightbackground="#2563EB", highlightthickness=1, bd=0)
        icon_box.pack(side="left", padx=(0, 16))
        icon_box.pack_propagate(False)
        self._icon_ref = None
        icon_shown = False
        try:
            for cand in (
                BASE_DIR / "assets" / "icon.png",
                BASE_DIR / "_internal" / "assets" / "icon.png",
                Path(getattr(sys, "_MEIPASS", BASE_DIR)) / "assets" / "icon.png",
                Path(__file__).parent / "assets" / "icon.png",
            ):
                if cand.exists():
                    img = _tk.PhotoImage(file=str(cand))
                    sub = max(1, max(img.width(), img.height()) // 72)
                    if sub > 1:
                        img = img.subsample(sub, sub)
                    self._icon_ref = img
                    _tk.Label(icon_box, image=img, bg="#0A0D14", bd=0).place(relx=0.5, rely=0.5, anchor="center")
                    icon_shown = True
                    break
        except Exception:
            icon_shown = False
        if not icon_shown:
            _tk.Label(icon_box, text="D", font=("Segoe UI", 26, "bold"), fg="#38BDF8", bg="#0A0D14").place(relx=0.5, rely=0.5, anchor="center")

        title_col = _tk.Frame(hero, bg="#05070B")
        title_col.pack(side="left", fill="both", expand=True, pady=6)
        _tk.Label(title_col, text="DEFROSTR", font=("Segoe UI", 22, "bold"), fg="#F8FAFC", bg="#05070B", anchor="w").pack(anchor="w")
        _tk.Label(title_col, text="Every AI. One Local Bridge. Zero Lock-In.", font=("Segoe UI", 9), fg="#94A3B8", bg="#05070B", anchor="w").pack(anchor="w", pady=(2, 6))
        _tk.Label(title_col, text="ChatGPT  •  Claude  •  Gemini  •  Qwen  •  Agent Hub", font=("Segoe UI", 8, "bold"), fg="#7DD3FC", bg="#05070B", anchor="w").pack(anchor="w")

        prog_card = _tk.Frame(outer, bg="#0A0D14", highlightbackground="#162032", highlightthickness=1, bd=0)
        prog_card.pack(fill="x", padx=22, pady=(8, 12))

        status_row = _tk.Frame(prog_card, bg="#0A0D14")
        status_row.pack(fill="x", padx=14, pady=(12, 8))
        self._lbl_status = _tk.Label(
            status_row,
            text="Starting Defrostr runtime...",
            font=("Segoe UI", 9, "bold"),
            fg="#38BDF8",
            bg="#0A0D14",
            anchor="w",
        )
        self._lbl_status.pack(side="left", fill="x", expand=True)
        self._lbl_pct = _tk.Label(status_row, text="5%", font=("Segoe UI", 9, "bold"), fg="#FB923C", bg="#0A0D14", anchor="e")
        self._lbl_pct.pack(side="right", padx=(8, 0))

        self._prog_w = 464
        self._prog = _tk.Canvas(prog_card, width=self._prog_w, height=7, highlightthickness=0, bd=0, bg="#0F172A")
        self._prog.pack(fill="x", padx=14, pady=(0, 14))
        self._prog_rect = self._prog.create_rectangle(0, 0, int(self._prog_w * 0.05), 7, fill="#38BDF8", outline="")

        _tk.Label(
            outer,
            text="OAuth 2.1 + PKCE S256  •  DPAPI Encrypted Vault  •  Isolated WebView2 Profiles",
            font=("Segoe UI", 8),
            fg="#64748B",
            bg="#05070B",
        ).pack(side="bottom", pady=(0, 12))

        try:
            self.root.update()
        except Exception:
            pass

    def set_progress(self, val: float, message: str):
        if self._closed:
            return
        try:
            clamped = max(0.0, min(1.0, float(val)))
            self._lbl_status.configure(text=message)
            self._lbl_pct.configure(text=f"{int(round(clamped * 100))}%", fg="#10B981" if clamped >= 0.99 else "#FB923C")
            self._prog.coords(self._prog_rect, 0, 0, int(round(self._prog_w * clamped)), 7)
            self._prog.itemconfigure(self._prog_rect, fill="#10B981" if clamped >= 0.99 else "#38BDF8")
            self.root.update()
        except Exception:
            pass

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.root.attributes("-topmost", False)
        except Exception:
            pass
        try:
            self.root.withdraw()
            self.root.update_idletasks()
            self.root.destroy()
        except Exception:
            pass
        try:
            if self._tk._default_root is self.root:
                self._tk._default_root = None
        except Exception:
            pass


_EARLY_SPLASH: _EarlyBootSplash | None = None
if __name__ == "__main__" and not _IS_CLI_SERVER_MODE:
    try:
        _EARLY_SPLASH = _EarlyBootSplash(APP_VERSION)
    except Exception:
        _EARLY_SPLASH = None


def _boot_step(val: float, message: str):
    if _EARLY_SPLASH is not None:
        _EARLY_SPLASH.set_progress(val, message)


def _close_boot_splash():
    global _EARLY_SPLASH
    if _EARLY_SPLASH is not None:
        _EARLY_SPLASH.close()
        _EARLY_SPLASH = None


if sys.platform == "win32":
    _boot_step(0.10, "Loading .NET & WebView2 runtime...")
    try:
        import clr
        clr.AddReference("System.Threading")
        from System.Threading import Thread, ApartmentState
        Thread.CurrentThread.SetApartmentState(ApartmentState.STA)
    except Exception:
        pass

_boot_step(0.18, "Loading configuration & security modules...")
from config import (
    load_config,
    save_config,
    get_lan_ip,
    generate_secure_token,
    normalize_extra_oauth_redirect_hosts,
    _encrypt_dpapi,
    _decrypt_dpapi,
)
_boot_step(0.28, "Loading FastMCP server engine (first start takes longer)...")
from server import build_app
_boot_step(0.36, "Loading browser engine & cockpit modules...")
from modules.embedded_browser import DefrostrBrowserFrame, MammouthBrowserFrame
from modules.cockpit_bridge import CockpitBridge
from modules.modern_cockpit import ModernCockpitFrame
from modules.agent_hub import (
    AGENT_HUB_TAB_KEY,
    enabled_agents as agent_hub_enabled_agents,
    format_sign_in_command,
    get_active_agent,
    get_agent,
    normalize_agent_hub,
    parse_agent_target,
    remove_agent,
    resolve_profile_dir,
    run_sign_in_command,
    slugify_agent_id,
    upsert_agent,
    validate_agent_url,
)
from modules.updater import check_for_update, download_and_verify_update, apply_update_and_restart
from modules.tab_control import get_hub as get_tab_control_hub
from modules.task_scheduler import (
    scheduler_create_task,
    scheduler_list_tasks,
    scheduler_delete_task,
    scheduler_pause_task,
    scheduler_resume_task,
    scheduler_trigger_task_now,
    scheduler_get_presets,
    scheduler_update_run_result,
    TaskSchedulerEngine
)
from modules.memory import (
    memory_save,
    memory_delete,
    memory_get_all,
    memory_get_categories,
    memory_get_stats
)


def generate_self_signed_cert(cert_path: str, key_path: str, hostname: str = "localhost") -> bool:
    """Generate self-signed SSL certificate for local LAN development."""
    try:
        from cryptography import x509
        from cryptography.x509.oid import NameOID
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import serialization
        import ipaddress

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        subject = issuer = x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, hostname),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Defrostr Local TLS"),
        ])
        
        alt_names = [x509.DNSName(hostname), x509.DNSName("localhost"), x509.IPAddress(ipaddress.IPv4Address("127.0.0.1"))]
        try:
            ip_obj = ipaddress.ip_address(hostname)
            alt_names.append(x509.IPAddress(ip_obj))
        except ValueError:
            pass

        cert = (
            x509.CertificateBuilder()
            .subject_name(subject)
            .issuer_name(issuer)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(datetime.now(UTC))
            .not_valid_after(datetime.now(UTC) + timedelta(days=3650))
            .add_extension(x509.SubjectAlternativeName(alt_names), critical=False)
            .sign(key, hashes.SHA256())
        )

        with open(key_path, "wb") as f:
            f.write(key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption()
            ))

        with open(cert_path, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))

        return True
    except Exception as e:
        print(f"[TLS WARNING] Could not generate self-signed certificate: {e}")
        return False

# If spawned as dedicated server executable or with CLI / server-only flags, run headless server
is_server_binary = "server" in Path(sys.argv[0]).stem.lower()
if is_server_binary or "--server-only" in sys.argv or "--cli" in sys.argv or "--headless" in sys.argv:
    # Try attaching to Windows parent console so logs stream directly to the terminal
    if os.name == "nt":
        try:
            import ctypes
            if ctypes.windll.kernel32.AttachConsole(-1):
                sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace")
                sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace")
        except Exception:
            pass

    import uvicorn

    cfg = load_config()
    server_cfg = cfg.get("server", {})
    port = int(os.environ.get("PORT", server_cfg.get("port", 8742)))
    host = os.environ.get("HOST", server_cfg.get("host", "127.0.0.1"))
    enable_tls = bool(server_cfg.get("enable_tls", False))
    cert_file = server_cfg.get("ssl_certfile")
    key_file = server_cfg.get("ssl_keyfile")

    token = server_cfg.get("api_token", "").strip()

    if server_cfg.get("enforce_auth", True) and not token:
        token = generate_secure_token()
        cfg["server"]["api_token"] = token
        save_config(cfg)

    server_app = build_app(token=token)

    if enable_tls and (not cert_file or not os.path.exists(str(cert_file))):
        default_cert = str(BASE_DIR / "cert.pem")
        default_key = str(BASE_DIR / "key.pem")
        if not os.path.exists(default_cert):
            print("[TLS] Generating self-signed TLS certificate for local network security...")
            generate_self_signed_cert(default_cert, default_key, host)
        cert_file = default_cert
        key_file = default_key

    proto = "https" if enable_tls else "http"
    print("=======================================================")
    print("  Defrostr FastMCP Server (CLI Mode)")
    print(f"  Listening on: {proto}://{host}:{port}/sse")
    if token:
        print(f"  Bearer Auth: ENABLED (Token: {token[:6]}...{token[-4:]})")
    else:
        print("  Bearer Auth: DISABLED")
    print("  Press Ctrl+C in this terminal to stop.")
    print("=======================================================\n")

    uvicorn_kwargs = {
        "app": server_app,
        "host": host,
        "port": port,
        "log_level": "info",
        "use_colors": False,
        "log_config": None
    }
    if enable_tls and cert_file and os.path.exists(cert_file):
        uvicorn_kwargs["ssl_certfile"] = cert_file
        uvicorn_kwargs["ssl_keyfile"] = key_file

    uvicorn.run(**uvicorn_kwargs)
    sys.exit(0)

_boot_step(0.41, "Loading UI framework (CustomTkinter)...")
import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox, filedialog, simpledialog
import httpx
from PIL import Image as PILImage



from modules.putty_ssh import ssh_save_host, ssh_open_putty_window

# Appearance setup
INITIAL_CONFIG = load_config()
INITIAL_MODE = INITIAL_CONFIG.get("server", {}).get("appearance_mode", "Dark")
ctk.set_appearance_mode(INITIAL_MODE)
ctk.set_default_color_theme("dark-blue")

from modules.global_hotkey import register_global_hotkey, unregister_global_hotkey

# Defrostr OLED Cryo-Ember Design System & Unified Color Palette
THEME_BG = ("#F2F5FA", "#000000")                 # Light: Cryo Mist | Dark: True OLED Black (#000000)
THEME_HEADER_BG = ("#E9EFF7", "#05070B")          # Header & Navigation Rail
THEME_CARD_BG = ("#FFFFFF", "#0A0D14")            # Cards and panels
THEME_CARD_BORDER = ("#CBD5E1", "#1B2434")        # Subtle cryo-slate borders
THEME_CARD_BORDER_HOVER = ("#94A3B8", "#2B3A55")  # Border hover state
THEME_SUB_BG = ("#F8FAFD", "#0F141E")             # Sub-surfaces / elevated frames
THEME_INPUT_BG = ("#FFFFFF", "#030508")           # Text entries & inputs
THEME_INPUT_BORDER = ("#CBD5E1", "#1E293B")       # Input borders
THEME_BTN_SEC_BG = ("#F1F5F9", "#0D121B")         # Secondary button background
THEME_BTN_SEC_HOVER = ("#E2E8F0", "#162032")      # Secondary button hover
THEME_BTN_SEC_BORDER = ("#CBD5E1", "#24324A")     # Secondary button border
THEME_ACCENT = ("#0284C7", "#0EA5E9")             # Cryo Cyan Accent
THEME_ACCENT_HOVER = ("#0369A1", "#38BDF8")       # Cryo Cyan Hover
THEME_SUCCESS = ("#059669", "#10B981")            # Success emerald
THEME_SUCCESS_HOVER = ("#047857", "#059669")      # Success hover
THEME_TEXT_PRIMARY = ("#0F172A", "#F8FAFC")       # High-contrast primary text
THEME_TEXT_MUTED = ("#475569", "#94A3B8")         # Muted slate text
THEME_CONSOLE_BG = "#020305"                      # True OLED console background

HOSTS_FILE = BASE_DIR / "hosts.json"



def find_tailscale_binary(tailscale_path: str = "") -> str | None:
    """Find the Tailscale binary path across multiple standard Windows locations."""
    candidates = [
        tailscale_path,
        shutil.which("tailscale"),
        r"C:\Program Files\Tailscale\tailscale.exe",
        r"C:\Program Files\Tailscale\tailscale.EXE",
        r"C:\Program Files (x86)\Tailscale\tailscale.exe",
        os.path.expandvars(r"%PROGRAMFILES%\Tailscale\tailscale.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\Tailscale\tailscale.exe"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def find_cloudflared_binary(custom_path: str = "") -> str | None:
    """Find the cloudflared binary across custom config, app directories, siblings, and PATH."""
    candidates = [
        custom_path,
        str(BASE_DIR / "cloudflared.exe") if os.name == "nt" else str(BASE_DIR / "cloudflared"),
        str(BASE_DIR.parent / "cloudflared.exe") if os.name == "nt" else str(BASE_DIR.parent / "cloudflared"),
        shutil.which("cloudflared"),
        shutil.which("cloudflared.exe"),
    ]
    # Check parent directory for sibling release or extracted folders (e.g. Defrostr-*, MammouthDefroster9000-*)
    try:
        if BASE_DIR.parent.exists():
            for sibling in BASE_DIR.parent.glob("*"):
                if sibling.is_dir() and ("Defrostr" in sibling.name or "Mammouth" in sibling.name):
                    cand = sibling / ("cloudflared.exe" if os.name == "nt" else "cloudflared")
                    if cand.exists():
                        candidates.append(str(cand))
    except Exception:
        pass

    # Common Windows installation locations
    if os.name == "nt":
        candidates.extend([
            r"C:\Program Files\cloudflared\cloudflared.exe",
            r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\cloudflared\cloudflared.exe"),
            os.path.expandvars(r"%PROGRAMFILES%\cloudflared\cloudflared.exe"),
            os.path.expandvars(r"%USERPROFILE%\cloudflared.exe"),
            os.path.expandvars(r"%USERPROFILE%\bin\cloudflared.exe"),
            os.path.expandvars(r"%USERPROFILE%\scoop\shims\cloudflared.exe"),
            os.path.expandvars(r"%ProgramData%\chocolatey\bin\cloudflared.exe"),
            r"C:\cloudflared\cloudflared.exe",
            r"C:\bin\cloudflared.exe",
        ])

    for c in candidates:
        if c and os.path.exists(c) and os.path.isfile(c):
            return str(Path(c).resolve())
    return None




def get_tailscale_public_domain(tailscale_path: str = r"C:\Program Files\Tailscale\tailscale.exe") -> str | None:
    """Attempt to detect the machine's Tailscale domain name robustly."""
    ts_bin = find_tailscale_binary(tailscale_path)
    if not ts_bin:
        return None
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.run([ts_bin, "status", "--json"], capture_output=True, text=True, timeout=5, creationflags=flags)
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout)
            
            # 1. Check CertDomains
            cert_domains = data.get("CertDomains")
            if cert_domains and isinstance(cert_domains, list) and len(cert_domains) > 0:
                return f"https://{cert_domains[0]}"
            
            # 2. Check Self.DNSName
            self_node = data.get("Self", {})
            dns_name = self_node.get("DNSName", "").rstrip(".")
            if dns_name:
                return f"https://{dns_name}"
            
            # 3. Check MagicDNSSuffix + HostName
            magic = data.get("MagicDNSSuffix", "").rstrip(".")
            host = self_node.get("HostName", "").lower()
            if host and magic:
                return f"https://{host}.{magic}"
    except Exception:
        pass
    return None


_TS_DOMAIN_CACHE: dict[str, Any] = {"value": None, "fetched_at": 0.0, "refreshing": False}
_TS_DOMAIN_LOCK = threading.Lock()
_TS_DOMAIN_TTL = 300.0


def get_tailscale_public_domain_cached(tailscale_path: str = "", on_update: Callable[[], None] | None = None) -> str | None:
    """Non-blocking variant for UI code: returns the cached domain immediately and refreshes it
    in a background thread when stale (`tailscale status` can take up to 5s)."""
    with _TS_DOMAIN_LOCK:
        value = _TS_DOMAIN_CACHE["value"]
        stale = time.time() - _TS_DOMAIN_CACHE["fetched_at"] > _TS_DOMAIN_TTL
        if not stale or _TS_DOMAIN_CACHE["refreshing"]:
            return value
        _TS_DOMAIN_CACHE["refreshing"] = True

    def _refresh():
        new_value = get_tailscale_public_domain(tailscale_path) if tailscale_path else get_tailscale_public_domain()
        with _TS_DOMAIN_LOCK:
            changed = new_value != _TS_DOMAIN_CACHE["value"]
            _TS_DOMAIN_CACHE.update(value=new_value, fetched_at=time.time(), refreshing=False)
        if changed and on_update:
            try:
                on_update()
            except Exception:
                pass

    threading.Thread(target=_refresh, daemon=True, name="TailscaleDomainRefresh").start()
    return value


_REDACT_PATTERNS = (
    (re.compile(r"mcp_at_[A-Za-z0-9_\-.=]+"), "mcp_at_[REDACTED]"),
    (re.compile(r"mcp_rt_[A-Za-z0-9_\-.=]+"), "mcp_rt_[REDACTED]"),
    (re.compile(r"\bmc_[A-Za-z0-9_\-.=]{8,}"), "mc_[REDACTED]"),
    (re.compile(r"(?i)(refresh_token|access_token|id_token|api_token|api_key|token|code)=([^&\s\"']+)"), r"\1=[REDACTED]"),
    (re.compile(r"(?i)(Authorization:\s*Bearer\s+)(\S+)"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9_\-.=]{12,})"), r"\1[REDACTED]"),
)


def redact_secrets(text: str) -> str:
    """Mask OAuth tokens, auth codes and Bearer headers in log output."""
    if not text:
        return text
    out = str(text)
    for pattern, repl in _REDACT_PATTERNS:
        out = pattern.sub(repl, out)
    return out


class GuiLogHandler(logging.Handler):
    """Custom logging handler to route python/uvicorn logs directly to the GUI console."""
    def __init__(self, callback):
        super().__init__()
        self.callback = callback

    def emit(self, record):
        try:
            # Redaction happens once, inside the GUI's _log
            self.callback(self.format(record))
        except Exception:
            pass


def _window_scaling(win) -> float:
    """CustomTkinter window scaling factor (DPI scaling x user scaling); 1.0 if unknown."""
    for getter in (lambda: win._get_window_scaling(), lambda: ctk.ScalingTracker.get_window_scaling(win)):
        try:
            val = float(getter())
            if val > 0:
                return val
        except Exception:
            continue
    return 1.0


def fit_window_to_screen(win, width: int, height: int, min_width: int = 360, min_height: int = 260,
                         anchor=None, margin: int = 60) -> tuple[int, int]:
    """Size and center a window so it fits on the screen at any DPI scaling, and keep it resizable.

    width/height are CustomTkinter logical units (CTk multiplies them by the window scaling); the
    screen size is reported in physical pixels, so it is converted before clamping. Dialog content
    lives in a scrollable body, so a clamped window never hides fields or buttons."""
    scale = _window_scaling(win)
    try:
        phys_w, phys_h = int(win.winfo_screenwidth()), int(win.winfo_screenheight())
    except Exception:
        phys_w, phys_h = int(width * scale), int(height * scale)
    avail_w = max(240, int(phys_w / scale) - margin)
    avail_h = max(200, int(phys_h / scale) - margin - 40)  # taskbar + title bar
    w = max(1, min(int(width), avail_w))
    h = max(1, min(int(height), avail_h))
    x = y = None
    try:
        if anchor is not None and anchor.winfo_ismapped():
            x = anchor.winfo_rootx() + (anchor.winfo_width() - int(w * scale)) // 2
            y = anchor.winfo_rooty() + (anchor.winfo_height() - int(h * scale)) // 2
    except Exception:
        x = y = None
    if x is None or y is None:
        x = (phys_w - int(w * scale)) // 2
        y = (phys_h - int(h * scale)) // 2
    x = max(0, min(int(x), max(0, phys_w - int(w * scale))))
    y = max(0, min(int(y), max(0, phys_h - int(h * scale) - 40)))
    try:
        win.geometry(f"{w}x{h}+{x}+{y}")
    except Exception:
        win.geometry(f"{w}x{h}")
    try:
        win.minsize(min(int(min_width), w), min(int(min_height), h))
        win.resizable(True, True)
    except Exception:
        pass
    return w, h


def make_scroll_body(win, **pack_kwargs):
    """Vertical scrollable body for a dialog (scrollbar + mouse wheel)."""
    body = ctk.CTkScrollableFrame(win, fg_color="transparent", corner_radius=0)
    body.pack(fill="both", expand=True, **pack_kwargs)
    return body


class HScrollStrip(ctk.CTkFrame):
    """A single-row strip that scrolls horizontally only when its content does not fit.

    Put the widgets into ``strip.inner`` (pack ``side="left"`` / ``side="right"`` as usual). While the
    window is wide enough the inner frame is stretched to the strip width, so right-packed controls
    stay flush right exactly like in a plain frame. When the content is wider than the strip, a thin
    horizontal scrollbar appears below it and Shift+wheel / wheel scrolls the row, so no control is
    ever unreachable on small windows or at high DPI scaling.
    """

    def __init__(self, master, **kwargs):
        self._relayout_pending = False
        self._scrollbar_on = False
        self._bound_children: set[str] = set()
        super().__init__(master, **kwargs)
        self.grid_columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, highlightthickness=0, bd=0, height=1)
        self.canvas.grid(row=0, column=0, sticky="ew")
        self.scrollbar = ctk.CTkScrollbar(self, orientation="horizontal", height=12, command=self.canvas.xview)
        self.canvas.configure(xscrollcommand=self.scrollbar.set)
        # The canvas colour must be right BEFORE the inner frame is created: a transparent CTk child takes
        # its background from its master at creation time (a fresh canvas is system grey).
        self._sync_canvas_bg()
        # The inner frame carries the strip colour as a (light, dark) pair. A transparent frame inside a plain
        # tk canvas would hand its children a resolved colour string that stays stuck on the old appearance
        # mode, so the title / button blocks would keep a dark box in light mode.
        inner_bg = self._fg_color if self._fg_color != "transparent" else self._detect_color_of_master()
        self.inner = ctk.CTkFrame(self.canvas, fg_color=inner_bg, bg_color=inner_bg,
                                  corner_radius=0, border_width=0, width=1, height=1)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", self._schedule_relayout)
        self.inner.bind("<Configure>", self._schedule_relayout)
        self._sync_canvas_bg()
        self._schedule_relayout()

    def _sync_canvas_bg(self):
        try:
            fg = self._fg_color
            if fg == "transparent":
                fg = self._detect_color_of_master()
            self.canvas.configure(bg=self._apply_appearance_mode(fg))
        except Exception:
            pass

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        if hasattr(self, "canvas"):
            self._sync_canvas_bg()  # follows the appearance mode / fg_color changes

    def scrollbar_visible(self) -> bool:
        return self._scrollbar_on

    def _schedule_relayout(self, _event=None):
        if self._relayout_pending:
            return
        self._relayout_pending = True
        try:
            self.after_idle(self._relayout)
        except Exception:
            self._relayout_pending = False

    def _bind_inner_children(self):
        # Children packed at their natural size resize when their content changes; the inner frame itself
        # keeps the width we set, so listen to the children to notice a growing/shrinking row.
        for child in self.inner.winfo_children():
            key = str(child)
            if key not in self._bound_children:
                self._bound_children.add(key)
                child.bind("<Configure>", self._schedule_relayout, add="+")

    def _relayout(self):
        self._relayout_pending = False
        try:
            if not self.winfo_exists():
                return
            self._bind_inner_children()
            need_w = self.inner.winfo_reqwidth()
            need_h = max(1, self.inner.winfo_reqheight())
            avail = self.canvas.winfo_width()
            overflow = avail > 1 and need_w > avail + 1
            width = max(need_w, avail)
            self.canvas.itemconfigure(self._window, width=width, height=need_h)
            self.canvas.configure(scrollregion=(0, 0, width, need_h), height=need_h)
            if overflow and not self._scrollbar_on:
                self.scrollbar.grid(row=1, column=0, sticky="ew", padx=2, pady=(0, 2))
                self._scrollbar_on = True
            elif not overflow and self._scrollbar_on:
                self.scrollbar.grid_remove()
                self._scrollbar_on = False
                self.canvas.xview_moveto(0)
        except tk.TclError:
            pass  # widget destroyed while the idle callback was pending

    def scroll_by(self, units: int):
        """Scroll the row by ``units`` steps; a no-op while everything fits."""
        if self._scrollbar_on and units:
            self.canvas.xview_scroll(int(units), "units")

    def _on_wheel(self, event):
        delta = getattr(event, "delta", 0)
        if delta:
            self.scroll_by(-1 if delta > 0 else 1)
        return "break" if self._scrollbar_on else None

    def bind_wheel(self):
        """Make the mouse wheel scroll the row from anywhere on it. Call after the content is built."""
        def _walk(widget):
            widget.bind("<MouseWheel>", self._on_wheel, add="+")
            widget.bind("<Shift-MouseWheel>", self._on_wheel, add="+")
            for child in widget.winfo_children():
                _walk(child)
        _walk(self)


# Fixed chat tab targets for tab control: target -> (provider key, browser attribute, label, tab key)
_TAB_TARGET_SPECS: dict[str, tuple[str, str, str, str]] = {
    "chatgpt_web": ("chatgpt", "chatgpt_browser", "ChatGPT", "🤖 ChatGPT Web"),
    "claude_web": ("claude", "claude_browser", "Claude", "🟠 Claude Web"),
    "gemini_web": ("gemini", "gemini_browser", "Gemini", "✨ Gemini Web"),
    "mammouth_web": ("mammouth", "mammouth_browser", "Mammouth AI", "💬 Mammouth AI Web"),
}

# Built-in embedded chat apps that are addressable through chat tab control: target -> (app label, slug)
_BUILTIN_TAB_TARGETS: dict[str, tuple[str, str]] = {
    "buffy_web": ("Buffy", "buffy"),
}

STARTUP_TAB_VALUES = ("agent_hub", "default_chat", "dashboard")
STARTUP_TAB_LABELS = {"agent_hub": "Agent Hub", "default_chat": "Default Chat Tab", "dashboard": "Dashboard"}


class CockpitTabHost:
    """Connects the chat tab control core (modules.tab_control) to the cockpit's embedded browsers.

    Called from MCP worker threads; every widget/WebView2 access is marshalled onto the Tk thread."""

    UI_TIMEOUT_S = 10.0

    def __init__(self, app):
        self.app = app

    def _ui(self, fn, timeout: float | None = None):
        """Run fn on the Tk thread. If the UI thread does not pick it up in time, the queued callback is cancelled so it
        can never run late (a timed-out call must have had no side effect)."""
        if threading.current_thread() is threading.main_thread():
            return fn()
        box: dict[str, Any] = {}
        done = threading.Event()
        gate = threading.Lock()
        state = {"started": False, "cancelled": False}

        def _run():
            with gate:
                if state["cancelled"]:
                    return
                state["started"] = True
            try:
                box["value"] = fn()
            except Exception as ex:
                box["error"] = ex
            finally:
                done.set()

        self.app.after(0, _run)
        if not done.wait(self.UI_TIMEOUT_S if timeout is None else timeout):
            with gate:
                if not state["started"]:
                    state["cancelled"] = True
                    raise TimeoutError("UI thread did not respond")
            # It already started: wait for the real outcome instead of guessing.
            if not done.wait(self.UI_TIMEOUT_S):
                raise TimeoutError("UI thread did not finish")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    def _hub_cfg(self) -> dict[str, Any]:
        return (self.app.__dict__.get("config_data") or {}).get("agent_hub") or {}

    def _frame(self, target: str, create: bool = False):
        builtin = _BUILTIN_TAB_TARGETS.get(target)
        if builtin is not None:
            getter = getattr(self.app, "_get_builtin_web_app_browser", None)
            if not callable(getter):
                return None
            return getter(builtin[0], create=create)
        spec = _TAB_TARGET_SPECS.get(target)
        if spec is not None:
            if not self.app._is_provider_tab_enabled(spec[0]):
                return None
            return self.app.__dict__.get(spec[1])
        base, agent_id = parse_agent_target(target)
        if base != "agent_web" or not agent_id or not self.app._is_provider_tab_enabled("agent_hub"):
            return None
        agent = get_agent(self._hub_cfg(), agent_id)
        if agent is None or agent["type"] != "agent" or not agent["enabled"]:
            return None
        return self.app._get_agent_hub_browser(agent_id, create=create)

    def describe_tabs(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.app._is_provider_tab_enabled("agent_hub") and "agent_hub_frame" in self.app.__dict__:
            current = self.app._get_agent_hub_current_agent()
            browsers = self.app.__dict__.get("agent_hub_browsers") or {}
            for agent in agent_hub_enabled_agents(self._hub_cfg()):
                frame = browsers.get(agent["id"])
                out.append({
                    "target": f"agent_web:{agent['id']}",
                    "provider": f"Agent Hub: {agent['name']}",
                    "enabled": True,
                    "opened": bool(getattr(frame, "is_embedded", False)),
                    "active_agent": bool(current and current["id"] == agent["id"]),
                })
        builtin_frames = self.app.__dict__.get("_builtin_web_app_frames") or {}
        for target, (label, _slug) in _BUILTIN_TAB_TARGETS.items():
            if label not in getattr(self.app, "_BUILTIN_WEB_APPS", {}):
                continue
            frame = builtin_frames.get(label)
            out.append({"target": target, "provider": label, "enabled": True,
                        "opened": bool(getattr(frame, "is_embedded", False))})
        for target, (p_key, attr, label, _tab) in _TAB_TARGET_SPECS.items():
            if not self.app._is_provider_tab_enabled(p_key) or attr not in self.app.__dict__:
                continue
            frame = self.app.__dict__.get(attr)
            out.append({"target": target, "provider": label, "enabled": True,
                        "opened": bool(getattr(frame, "is_embedded", False))})
        return out

    def resolve_target(self, target: str) -> tuple[str | None, str]:
        if target in _BUILTIN_TAB_TARGETS:
            label, _slug = _BUILTIN_TAB_TARGETS[target]
            if label not in getattr(self.app, "_BUILTIN_WEB_APPS", {}):
                return None, f"The {label} chat app is not available."
            return target, ""
        spec = _TAB_TARGET_SPECS.get(target)
        if spec is not None:
            p_key, attr, label, _tab = spec
            if not self.app._is_provider_tab_enabled(p_key):
                return None, f"The {label} tab is turned off in Settings."
            if attr not in self.app.__dict__:
                return None, f"The {label} tab is not available."
            return target, ""
        base, agent_id = parse_agent_target(target)
        if base != "agent_web":
            return None, f"Unknown target '{target}'."
        if not self.app._is_provider_tab_enabled("agent_hub"):
            return None, "The Agent Hub is turned off in Settings."
        if not agent_id:
            current = self.app._get_agent_hub_current_agent()
            if current is None:
                return None, "No Agent Hub agent is configured."
            return f"agent_web:{current['id']}", ""
        agent = get_agent(self._hub_cfg(), agent_id)
        if agent is None or agent["type"] != "agent":
            return None, f"Agent Hub agent '{agent_id}' is not configured."
        if not agent.get("enabled", True):
            return None, f"Agent Hub agent '{agent_id}' is disabled."
        return f"agent_web:{agent_id}", ""

    def _switch_to(self, target: str):
        restore = getattr(self.app, "_restore_window_for_task", None)
        if callable(restore):
            restore()
        if target in _BUILTIN_TAB_TARGETS:
            label, _slug = _BUILTIN_TAB_TARGETS[target]
            self.app._select_nav_tab(label)
            return
        spec = _TAB_TARGET_SPECS.get(target)
        if spec is not None:
            self.app._switch_to_chat_tab(spec[3])
            return
        _, agent_id = parse_agent_target(target)
        self.app._switch_to_agent_hub_tab(agent_id)

    def prepare_tab(self, target: str, switch_tab: bool, timeout: float) -> tuple[bool, str]:
        def _run():
            frame = self._frame(target, create=True)
            if frame is None:
                return False, "The tab is not available."
            self.app._wire_tab_bridge(frame, target)
            was_embedded = bool(getattr(frame, "is_embedded", False))
            if not switch_tab and not was_embedded:
                # Hidden restore/prepare must never change the visible tab or the active agent view.
                prep = getattr(self.app, "_prepare_workspace_chat_tab", None)
                if callable(prep):
                    ok, err = prep(target)
                    return bool(ok), str(err or "")
            if switch_tab or not was_embedded:
                self._switch_to(target)
            if not getattr(frame, "is_embedded", False):
                frame.ensure_initialized()
            if not getattr(frame, "is_embedded", False):
                return False, "The embedded browser (WebView2) could not be initialized."
            return True, ""
        try:
            return self._ui(_run, timeout)
        except Exception as ex:
            return False, f"Could not open the tab ({type(ex).__name__})."

    def nav_generation(self, target: str) -> int | None:
        def _run():
            frame = self._frame(target)
            return frame.nav_generation() if frame is not None and hasattr(frame, "nav_generation") else None
        try:
            return self._ui(_run)
        except Exception:
            return None

    @staticmethod
    def _expired(deadline: float | None) -> bool:
        return deadline is not None and time.monotonic() > deadline

    def bridge_command(self, target: str, command: dict[str, Any], gen: int | None = None, deadline: float | None = None) -> bool:
        def _run():
            # Checked on the UI thread right before the side effect: late callbacks do nothing.
            if self._expired(deadline):
                return False
            frame = self._frame(target)
            return bool(frame is not None and frame.tab_bridge_command(command, gen))
        try:
            return bool(self._ui(_run))
        except Exception:
            return False

    def insert_text(self, target: str, text: str, timeout: float, gen: int | None = None, deadline: float | None = None) -> bool:
        def _run():
            if self._expired(deadline):
                return None
            frame = self._frame(target)
            return frame.cdp_insert_text(text, gen) if frame is not None else None
        try:
            task = self._ui(_run)
        except Exception:
            return False
        if task is None:
            return False
        try:
            # The DevTools call completes on the UI thread's message loop; wait for it here (worker thread).
            # A timeout cannot cancel it; a late insert only fills the composer and the full-prompt check before
            # submit (or the non-empty-composer refusal of the next prepare) keeps that from becoming a send.
            if not task.Wait(int(max(0.5, float(timeout)) * 1000)):
                return False
            return not bool(getattr(task, "IsFaulted", False))
        except Exception:
            return False

    def current_url(self, target: str) -> str:
        def _run():
            frame = self._frame(target)
            return frame.current_source() if frame is not None else ""
        try:
            return str(self._ui(_run) or "")
        except Exception:
            return ""

    def reload_tab(self, target: str) -> bool:
        """Reload an embedded chat tab to recover from a hung or unreadable page."""
        def _run() -> bool:
            frame = self._frame(target, create=True)
            if frame is None:
                return False
            try:
                self.app._wire_tab_bridge(frame, target)
            except Exception:
                pass
            if not getattr(frame, "is_embedded", False):
                try:
                    frame.ensure_initialized()
                except Exception:
                    return False
            if not getattr(frame, "is_embedded", False):
                return False
            try:
                reloader = getattr(frame, "reload", None)
                if not callable(reloader):
                    return False
                reloader()
                return True
            except Exception:
                return False
        try:
            return bool(self._ui(_run))
        except Exception:
            return False


class HostDialog(ctk.CTkToplevel):
    """Modern modal dialog for adding or editing an SSH host."""
    def __init__(self, parent, host_data: dict[str, Any] | None = None, alias: str = ""):
        super().__init__(parent)
        self.title("Edit SSH Host" if alias else "Add New SSH Host")
        fit_window_to_screen(self, 560, 610, min_width=420, min_height=300, anchor=parent)
        self.transient(parent)
        self.grab_set()

        self.result = None
        self.original_alias = alias
        self.body = make_scroll_body(self)

        # Header
        header_card = ctk.CTkFrame(self.body, fg_color=THEME_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=8)
        header_card.pack(fill="x", padx=20, pady=(15, 10))

        title_label = ctk.CTkLabel(header_card, text="🔑 Configure SSH Host Alias", font=ctk.CTkFont(size=18, weight="bold"), text_color=THEME_TEXT_PRIMARY)
        title_label.pack(anchor="w", padx=15, pady=(10, 2))

        lbl_sec = ctk.CTkLabel(
            header_card,
            text="🔒 Passwords are encrypted at rest via Windows DPAPI before saving",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=("#059669", "#10B981")
        )
        lbl_sec.pack(anchor="w", padx=15, pady=(0, 10))

        form_frame = ctk.CTkFrame(self.body, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=8)
        form_frame.pack(padx=20, pady=5, fill="both", expand=True)

        # Alias
        ctk.CTkLabel(form_frame, text="Alias Name:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=0, column=0, padx=15, pady=8, sticky="w")
        self.entry_alias = ctk.CTkEntry(form_frame, placeholder_text="e.g. prod-server, vps-backup", width=310, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_alias.grid(row=0, column=1, padx=15, pady=8, sticky="ew")
        if alias:
            self.entry_alias.insert(0, alias)
            self.entry_alias.configure(state="disabled")

        # Host / IP
        ctk.CTkLabel(form_frame, text="Host / IP:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=1, column=0, padx=15, pady=8, sticky="w")
        self.entry_host = ctk.CTkEntry(form_frame, placeholder_text="e.g. 192.168.1.100 or node.example.com", width=310, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_host.grid(row=1, column=1, padx=15, pady=8, sticky="ew")

        # Port
        ctk.CTkLabel(form_frame, text="SSH Port:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=2, column=0, padx=15, pady=8, sticky="w")
        self.entry_port = ctk.CTkEntry(form_frame, placeholder_text="22", width=310, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_port.grid(row=2, column=1, padx=15, pady=8, sticky="ew")
        self.entry_port.insert(0, "22")

        # User
        ctk.CTkLabel(form_frame, text="Username:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=3, column=0, padx=15, pady=8, sticky="w")
        self.entry_user = ctk.CTkEntry(form_frame, placeholder_text="e.g. root, ubuntu, admin", width=310, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_user.grid(row=3, column=1, padx=15, pady=8, sticky="ew")
        self.entry_user.insert(0, "root")

        # Password
        ctk.CTkLabel(form_frame, text="Password:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=4, column=0, padx=15, pady=8, sticky="w")
        self.entry_pw = ctk.CTkEntry(form_frame, placeholder_text="(Optional - DPAPI Encrypted)", show="*", width=310, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_pw.grid(row=4, column=1, padx=15, pady=8, sticky="ew")
        if alias and host_data and host_data.get("password"):
            # Empty field on edit = keep the stored (DPAPI encrypted) password
            self.entry_pw.configure(placeholder_text="(leave empty to keep saved password)")

        # Key Path
        ctk.CTkLabel(form_frame, text="Private Key:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=5, column=0, padx=15, pady=8, sticky="w")
        key_box = ctk.CTkFrame(form_frame, fg_color="transparent")
        key_box.grid(row=5, column=1, padx=15, pady=8, sticky="ew")
        self.entry_key = ctk.CTkEntry(key_box, placeholder_text="(Recommended: .ppk or id_rsa)", width=230, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_key.pack(side="left", fill="x", expand=True, padx=(0, 5))
        btn_browse = ctk.CTkButton(
            key_box,
            text="Browse",
            width=70,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._browse_key
        )
        btn_browse.pack(side="right")

        # Description
        ctk.CTkLabel(form_frame, text="Description:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=6, column=0, padx=15, pady=8, sticky="w")
        self.entry_desc = ctk.CTkEntry(form_frame, placeholder_text="Short description of this server", width=310, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_desc.grid(row=6, column=1, padx=15, pady=8, sticky="ew")

        if host_data:
            self.entry_host.delete(0, "end")
            self.entry_host.insert(0, host_data.get("host", ""))
            self.entry_port.delete(0, "end")
            self.entry_port.insert(0, str(host_data.get("port", 22)))
            self.entry_user.delete(0, "end")
            self.entry_user.insert(0, host_data.get("username", "root"))
            self.entry_key.delete(0, "end")
            self.entry_key.insert(0, host_data.get("private_key_path", ""))
            self.entry_desc.delete(0, "end")
            self.entry_desc.insert(0, host_data.get("description", ""))

        # Button row
        btn_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        btn_frame.pack(padx=20, pady=(15, 20), fill="x")

        btn_cancel = ctk.CTkButton(
            btn_frame,
            text="Cancel",
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            width=100,
            command=self.destroy
        )
        btn_cancel.pack(side="right", padx=(10, 0))

        btn_save = ctk.CTkButton(
            btn_frame,
            text="💾 Save Host",
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            width=130,
            command=self._on_save
        )
        btn_save.pack(side="right")

    def _browse_key(self):
        filename = filedialog.askopenfilename(
            title="Select Private Key File",
            filetypes=[("All Key Files", "*.ppk;*.pem;id_*;*"), ("PuTTY Key (*.ppk)", "*.ppk"), ("All Files", "*.*")]
        )
        if filename:
            self.entry_key.delete(0, "end")
            self.entry_key.insert(0, filename)

    def _on_save(self):
        alias = self.entry_alias.get().strip() or self.original_alias
        host = self.entry_host.get().strip()
        user = self.entry_user.get().strip()
        port_s = self.entry_port.get().strip() or "22"
        password = self.entry_pw.get()
        key_path = self.entry_key.get().strip()
        desc = self.entry_desc.get().strip()

        if not alias:
            messagebox.showerror("Validation Error", "Please provide a valid Host Alias.", parent=self)
            return
        if not host:
            messagebox.showerror("Validation Error", "Please enter a valid Host / IP address.", parent=self)
            return

        try:
            port = int(port_s)
        except ValueError:
            port = 22

        self.result = {
            "alias": alias,
            "data": {
                "host": host,
                "username": user or "root",
                "port": port,
                "password": password,
                "private_key_path": key_path,
                "description": desc
            }
        }
        self.destroy()


class MemoryDialog(ctk.CTkToplevel):
    """Modern modal dialog for adding or editing a persistent memory entry."""
    def __init__(self, parent, memory_data: dict[str, Any] | None = None, key: str = ""):
        super().__init__(parent)
        self.title("Edit Memory" if key else "Add New Memory")
        fit_window_to_screen(self, 600, 560, min_width=420, min_height=300, anchor=parent)
        self.transient(parent)
        self.grab_set()

        self.result = None
        self.original_key = key
        self.body = make_scroll_body(self)

        # Header card
        header_card = ctk.CTkFrame(self.body, fg_color=THEME_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=8)
        header_card.pack(fill="x", padx=20, pady=(15, 10))

        title_label = ctk.CTkLabel(
            header_card,
            text="🧠 " + ("Edit Knowledge Memory" if key else "Create New Memory"),
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        )
        title_label.pack(anchor="w", padx=15, pady=(10, 2))

        lbl_desc = ctk.CTkLabel(
            header_card,
            text="Saved memories persist across sessions and are accessible to Mammouth.ai via memory_recall.",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        lbl_desc.pack(anchor="w", padx=15, pady=(0, 10))

        form_frame = ctk.CTkFrame(self.body, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=8)
        form_frame.pack(padx=20, pady=5, fill="both", expand=True)

        # Key
        ctk.CTkLabel(form_frame, text="Memory Key:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=0, column=0, padx=15, pady=(12, 6), sticky="w")
        self.entry_key = ctk.CTkEntry(form_frame, placeholder_text="e.g. user_project_goals, preferred_tools, server_topology", width=380, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_key.grid(row=0, column=1, padx=15, pady=(12, 6), sticky="ew")
        if key:
            self.entry_key.insert(0, key)
            self.entry_key.configure(state="disabled")

        # Category
        ctk.CTkLabel(form_frame, text="Category:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=1, column=0, padx=15, pady=6, sticky="w")
        self.entry_category = ctk.CTkEntry(form_frame, placeholder_text="e.g. general, coding, infrastructure, architecture", width=380, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_category.grid(row=1, column=1, padx=15, pady=6, sticky="ew")
        initial_cat = memory_data.get("category", "general") if memory_data else "general"
        self.entry_category.insert(0, initial_cat)

        # Content
        ctk.CTkLabel(form_frame, text="Content / Note:", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).grid(row=2, column=0, padx=15, pady=(6, 6), sticky="nw")
        self.text_content = ctk.CTkTextbox(form_frame, height=220, fg_color=THEME_INPUT_BG, border_width=1, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY, wrap="word")
        self.text_content.grid(row=2, column=1, padx=15, pady=(6, 12), sticky="nsew")
        if memory_data and memory_data.get("content"):
            self.text_content.insert("1.0", memory_data.get("content", ""))

        form_frame.grid_columnconfigure(1, weight=1)
        form_frame.grid_rowconfigure(2, weight=1)

        # Button row
        btn_frame = ctk.CTkFrame(self.body, fg_color="transparent")
        btn_frame.pack(padx=20, pady=(12, 16), fill="x")

        btn_cancel = ctk.CTkButton(
            btn_frame,
            text="Cancel",
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            width=100,
            command=self.destroy
        )
        btn_cancel.pack(side="right", padx=(10, 0))

        btn_save = ctk.CTkButton(
            btn_frame,
            text="💾 Save Memory",
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            width=135,
            command=self._on_save
        )
        btn_save.pack(side="right")

    def _on_save(self):
        k = self.entry_key.get().strip() if self.entry_key.cget("state") != "disabled" else self.original_key
        cat = self.entry_category.get().strip() or "general"
        content = self.text_content.get("1.0", "end-1c").strip()

        if not k:
            messagebox.showwarning("Validation Error", "Memory key cannot be empty.", parent=self)
            return
        if not content:
            messagebox.showwarning("Validation Error", "Memory content cannot be empty.", parent=self)
            return

        self.result = {
            "key": k,
            "category": cat,
            "content": content
        }
        self.destroy()


class _SeamlessTabview(ctk.CTkTabview):
    """CTkTabview without top segmented-button row spacing so embedded chat toolbars sit flush at y=0."""

    _outer_spacing: int = 0
    _outer_button_overhang: int = 0

    def _configure_grid(self):
        self.grid_rowconfigure(0, weight=0, minsize=0)
        self.grid_rowconfigure(1, weight=0, minsize=0)
        self.grid_rowconfigure(2, weight=0, minsize=0)
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

    def _set_grid_segmented_button(self):
        try:
            self._segmented_button.grid_remove()
        except Exception:
            pass

    def _set_grid_current_tab(self):
        self._tab_dict[self._current_name].grid(row=3, column=0, sticky="nsew", padx=0, pady=0)


class SplashScreen(ctk.CTkToplevel):
    """OLED Cryo-Ember startup splash popup displayed during application initialization."""
    def __init__(self, parent, initial_progress: float = 0.45, initial_message: str = "Loading configuration and security credentials..."):
        super().__init__(parent)
        self.title("Defrostr Loading...")
        self.overrideredirect(True)
        self.attributes("-topmost", True)

        width, height = 540, 326
        scale = _window_scaling(self)
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = max(0, (screen_w - int(width * scale)) // 2)
        y = max(0, (screen_h - int(height * scale)) // 2)
        self.geometry(f"{width}x{height}+{x}+{y}")
        self.configure(fg_color="#000000")

        container = ctk.CTkFrame(
            self,
            fg_color="#05070B",
            corner_radius=18,
            border_width=1,
            border_color="#1D3354"
        )
        container.pack(fill="both", expand=True, padx=2, pady=2)

        # Top Cryo-Ember gradient accent strip
        accent_bar = tk.Canvas(container, height=4, highlightthickness=0, bd=0, bg="#05070B")
        accent_bar.pack(fill="x", padx=18, pady=(10, 0))
        self._paint_gradient_bar(accent_bar)

        # Top badge strip: Architecture tag + Version pill
        pill_row = ctk.CTkFrame(container, fg_color="transparent")
        pill_row.pack(fill="x", padx=22, pady=(12, 6))

        chip_arch = ctk.CTkFrame(
            pill_row,
            fg_color="#08172B",
            corner_radius=999,
            border_width=1,
            border_color="#1D4ED8"
        )
        chip_arch.pack(side="left")
        ctk.CTkLabel(
            chip_arch,
            text="●  CRYO-EMBER BRIDGE",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#38BDF8"
        ).pack(padx=10, pady=2)

        chip_ver = ctk.CTkFrame(
            pill_row,
            fg_color="#1C1006",
            corner_radius=999,
            border_width=1,
            border_color="#9A3412"
        )
        chip_ver.pack(side="right")
        ctk.CTkLabel(
            chip_ver,
            text=APP_VERSION,
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#FB923C"
        ).pack(padx=10, pady=2)

        # Hero section: Glowing icon badge + wordmark + tagline
        hero = ctk.CTkFrame(container, fg_color="transparent")
        hero.pack(fill="x", padx=24, pady=(8, 12))

        icon_box = ctk.CTkFrame(
            hero,
            width=84,
            height=84,
            corner_radius=18,
            fg_color="#0A0D14",
            border_width=1,
            border_color="#2563EB"
        )
        icon_box.pack(side="left", padx=(0, 16))
        icon_box.pack_propagate(False)

        icon_shown = False
        try:
            for cand in (
                BASE_DIR / "assets" / "icon.png",
                BASE_DIR / "_internal" / "assets" / "icon.png",
                Path(getattr(sys, "_MEIPASS", BASE_DIR)) / "assets" / "icon.png",
                Path(__file__).parent / "assets" / "icon.png",
            ):
                if cand.exists():
                    pil_logo = PILImage.open(str(cand))
                    self._splash_logo = ctk.CTkImage(light_image=pil_logo, dark_image=pil_logo, size=(72, 72))
                    lbl_icon = ctk.CTkLabel(icon_box, text="", image=self._splash_logo)
                    lbl_icon.place(relx=0.5, rely=0.5, anchor="center")
                    icon_shown = True
                    break
        except Exception:
            icon_shown = False

        if not icon_shown:
            lbl_icon = ctk.CTkLabel(icon_box, text="D", font=ctk.CTkFont(size=32, weight="bold"), text_color="#38BDF8")
            lbl_icon.place(relx=0.5, rely=0.5, anchor="center")

        title_col = ctk.CTkFrame(hero, fg_color="transparent")
        title_col.pack(side="left", fill="both", expand=True, pady=6)

        ctk.CTkLabel(
            title_col,
            text="DEFROSTR",
            font=ctk.CTkFont(size=26, weight="bold"),
            text_color="#F8FAFC",
            anchor="w"
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_col,
            text="Every AI. One Local Bridge. Zero Lock-In.",
            font=ctk.CTkFont(size=12),
            text_color="#94A3B8",
            anchor="w"
        ).pack(anchor="w", pady=(2, 6))

        ctk.CTkLabel(
            title_col,
            text="ChatGPT  •  Claude  •  Gemini  •  Qwen  •  Agent Hub",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#7DD3FC",
            anchor="w"
        ).pack(anchor="w")

        # Progress Card
        prog_card = ctk.CTkFrame(
            container,
            fg_color="#0A0D14",
            corner_radius=12,
            border_width=1,
            border_color="#162032"
        )
        prog_card.pack(fill="x", padx=22, pady=(4, 12))

        status_row = ctk.CTkFrame(prog_card, fg_color="transparent")
        status_row.pack(fill="x", padx=14, pady=(10, 6))

        init_clamped = max(0.0, min(1.0, float(initial_progress)))
        self.lbl_status = ctk.CTkLabel(
            status_row,
            text=initial_message,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#38BDF8",
            anchor="w"
        )
        self.lbl_status.pack(side="left", fill="x", expand=True)

        self.lbl_pct = ctk.CTkLabel(
            status_row,
            text=f"{int(round(init_clamped * 100))}%",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#FB923C",
            anchor="e"
        )
        self.lbl_pct.pack(side="right", padx=(8, 0))

        self.progress = ctk.CTkProgressBar(
            prog_card,
            height=7,
            corner_radius=4,
            progress_color="#38BDF8",
            fg_color="#0F172A"
        )
        self.progress.pack(fill="x", padx=14, pady=(0, 12))
        self.progress.set(init_clamped)

        lbl_footer = ctk.CTkLabel(
            container,
            text="OAuth 2.1 + PKCE S256  •  DPAPI Encrypted Vault  •  Isolated WebView2 Profiles",
            font=ctk.CTkFont(size=10),
            text_color="#64748B"
        )
        lbl_footer.pack(side="bottom", pady=(0, 12))

        try:
            self.update()
        except Exception:
            pass

    @staticmethod
    def _paint_gradient_bar(canvas: tk.Canvas):
        stops = ((56, 189, 248), (129, 140, 248), (249, 115, 22))
        segments = 48
        w = 500
        seg_w = w / segments
        for i in range(segments):
            t = i / max(1, segments - 1)
            if t < 0.5:
                u = t * 2.0
                c0, c1 = stops[0], stops[1]
            else:
                u = (t - 0.5) * 2.0
                c0, c1 = stops[1], stops[2]
            r = int(c0[0] + (c1[0] - c0[0]) * u)
            g = int(c0[1] + (c1[1] - c0[1]) * u)
            b = int(c0[2] + (c1[2] - c0[2]) * u)
            color = f"#{r:02x}{g:02x}{b:02x}"
            canvas.create_rectangle(i * seg_w, 0, (i + 1) * seg_w + 1, 4, fill=color, outline="")

    def set_progress(self, val: float, message: str):
        try:
            clamped = max(0.0, min(1.0, float(val)))
            self.progress.set(clamped)
            if clamped >= 0.99:
                self.progress.configure(progress_color="#10B981")
                self.lbl_pct.configure(text="100%", text_color="#10B981")
            else:
                self.lbl_pct.configure(text=f"{int(round(clamped * 100))}%")
            self.lbl_status.configure(text=message)
            self.update()
        except Exception:
            pass

    def close(self):
        """Safely destroy the splash screen and unmask underlying windows."""
        try:
            self.attributes("-topmost", False)
        except Exception:
            pass
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.withdraw()
        except Exception:
            pass
        try:
            self.update_idletasks()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass

    def _windows_set_titlebar_color(self, color_mode: str):
        # Borderless overrideredirect splash has no OS titlebar; avoid CTk's withdraw/update titlebar hook.
        return

    def _set_appearance_mode(self, mode_string):
        # SplashScreen uses a fixed true-OLED dark palette and shouldn't re-enter update() during mode shifts.
        return

    def after(self, ms, func=None, *args):
        """Track only SplashScreen-owned after IDs so destroy() never cancels main-window timers."""
        if not hasattr(self, "_splash_after_ids"):
            self._splash_after_ids = set()
        aid = super().after(ms, func, *args) if func is not None else super().after(ms)
        if aid is not None:
            self._splash_after_ids.add(aid)
        return aid

    def destroy(self):
        """Cancel only SplashScreen's own pending after() callbacks before destroying splash window."""
        try:
            for aid in list(getattr(self, "_splash_after_ids", ())):
                try:
                    super().after_cancel(aid)
                except Exception:
                    pass
            if hasattr(self, "_splash_after_ids"):
                self._splash_after_ids.clear()
        except Exception:
            pass
        super().destroy()


class CTkMammouthQuotaCard(ctk.CTkFrame):
    """Native CustomTkinter Sidebar Card for Mammouth.ai Quota & Telemetry."""

    def __init__(
        self,
        master,
        on_click: Callable[[], None] | None = None,
        on_refresh: Callable[[], None] | None = None,
        **kwargs
    ):
        super().__init__(
            master,
            fg_color=THEME_CARD_BG,
            border_width=1,
            border_color=THEME_CARD_BORDER,
            corner_radius=8,
            cursor="hand2" if on_click else "arrow",
            **kwargs
        )
        self.on_click = on_click
        self.on_refresh = on_refresh
        self._parsed_data: dict[str, Any] = {}
        self._last_refresh_timestamp: float = 0.0

        self._build_ui()

    def _build_ui(self):
        self.inner = ctk.CTkFrame(self, fg_color="transparent")
        self.inner.pack(fill="x", padx=10, pady=8)

        # 1. Header row: Title + Refresh Button
        self.hdr_box = ctk.CTkFrame(self.inner, fg_color="transparent")
        self.hdr_box.pack(fill="x", pady=(0, 4))

        self.lbl_title = ctk.CTkLabel(
            self.hdr_box,
            text="🦣 Quota",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        )
        self.lbl_title.pack(side="left")

        self.btn_refresh = ctk.CTkButton(
            self.hdr_box,
            text="🔄",
            width=22,
            height=20,
            corner_radius=4,
            font=ctk.CTkFont(size=11),
            fg_color="transparent",
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_MUTED,
            command=self._on_refresh_clicked
        )
        self.btn_refresh.pack(side="right")

        # 2. Status Row: Plan Badge + Percentage
        self.status_box = ctk.CTkFrame(self.inner, fg_color="transparent")
        self.status_box.pack(fill="x", pady=(0, 6))

        self.badge_plan = ctk.CTkFrame(
            self.status_box,
            fg_color=THEME_BTN_SEC_HOVER,
            corner_radius=10
        )
        self.badge_plan.pack(side="left")

        self.lbl_plan = ctk.CTkLabel(
            self.badge_plan,
            text="Loading...",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        )
        self.lbl_plan.pack(padx=6, pady=1)

        self.lbl_percent = ctk.CTkLabel(
            self.status_box,
            text="-- %",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=("#059669", "#10B981")
        )
        self.lbl_percent.pack(side="right")

        # 3. Canvas Progress Bar
        self.canvas_bar = ctk.CTkCanvas(
            self.inner,
            height=6,
            highlightthickness=0,
            bd=0
        )
        self.canvas_bar.pack(fill="x", pady=(0, 6))
        self.canvas_bar.bind("<Configure>", lambda e: self._draw_bar())

        # 4. Legend Frame for Models
        self.legend_frame = ctk.CTkFrame(self.inner, fg_color="transparent")
        self.legend_frame.pack(fill="x", pady=(0, 4))

        # 5. Footer info
        self.lbl_footer = ctk.CTkLabel(
            self.inner,
            text="⏳ 3h session window",
            font=ctk.CTkFont(size=9),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_footer.pack(anchor="w")

        # Bind click to open WebApp tab
        self._bind_click_recursive(self)

    def _bind_click_recursive(self, widget):
        if widget != self.btn_refresh and not str(widget).endswith("button"):
            try:
                widget.bind("<Button-1>", lambda e: self._on_card_clicked())
                widget.bind("<Enter>", lambda e: self.configure(border_color=THEME_BTN_SEC_BORDER))
                widget.bind("<Leave>", lambda e: self.configure(border_color=THEME_CARD_BORDER))
            except Exception:
                pass
        for child in widget.winfo_children():
            self._bind_click_recursive(child)

    def _on_card_clicked(self):
        if self.on_click:
            try:
                self.on_click()
            except Exception:
                pass

    def _on_refresh_clicked(self):
        self.btn_refresh.configure(text="⏳")
        self.after(1200, lambda: self.btn_refresh.configure(text="🔄"))
        if self.on_refresh:
            try:
                self.on_refresh()
            except Exception:
                pass

    def update_quota(self, parsed: dict[str, Any]):
        self._parsed_data = parsed or {}
        self._last_refresh_timestamp = time.time()

        is_logged_in = parsed.get("is_logged_in", False)
        plan_label = parsed.get("plan_label", "Not logged in")
        pct = float(parsed.get("total_percent", 0.0))

        self.lbl_plan.configure(text=plan_label)

        if not is_logged_in:
            self.lbl_percent.configure(text="-- %", text_color=THEME_TEXT_MUTED)
            self.badge_plan.configure(fg_color=THEME_BTN_SEC_BG)
            self.lbl_footer.configure(text="🔒 Click to log in")
        else:
            self.lbl_percent.configure(text=f"{int(round(pct))} %")
            if pct < 70.0:
                self.lbl_percent.configure(text_color=("#059669", "#10B981"))
            elif pct < 90.0:
                self.lbl_percent.configure(text_color=("#D97706", "#F59E0B"))
            else:
                self.lbl_percent.configure(text_color=("#DC2626", "#EF4444"))

            self.badge_plan.configure(fg_color=THEME_BTN_SEC_HOVER)
            self.lbl_footer.configure(text="⏳ 3h window • Just now")

        # Update Legend
        for w in self.legend_frame.winfo_children():
            w.destroy()

        if not is_logged_in:
            lbl_hint = ctk.CTkLabel(
                self.legend_frame,
                text="Log in to Mammouth.ai",
                font=ctk.CTkFont(size=10),
                text_color=THEME_TEXT_MUTED
            )
            lbl_hint.pack(anchor="w")
        else:
            brands = parsed.get("brands", [])
            if brands:
                for i in range(0, len(brands), 2):
                    row_f = ctk.CTkFrame(self.legend_frame, fg_color="transparent")
                    row_f.pack(fill="x", pady=1)

                    b1 = brands[i]
                    val_str1 = f"{int(round(b1['value']))}%" if b1['value'] >= 1 else "<1%"
                    ctk.CTkLabel(
                        row_f,
                        text=f"● {b1['label']} {val_str1}",
                        font=ctk.CTkFont(size=10),
                        text_color=b1['color']
                    ).pack(side="left", padx=(0, 6))

                    if i + 1 < len(brands):
                        b2 = brands[i + 1]
                        val_str2 = f"{int(round(b2['value']))}%" if b2['value'] >= 1 else "<1%"
                        ctk.CTkLabel(
                            row_f,
                            text=f"● {b2['label']} {val_str2}",
                            font=ctk.CTkFont(size=10),
                            text_color=b2['color']
                        ).pack(side="left")
            else:
                ctk.CTkLabel(
                    self.legend_frame,
                    text="No activity yet",
                    font=ctk.CTkFont(size=10),
                    text_color=THEME_TEXT_MUTED
                ).pack(anchor="w")

        self._draw_bar()
        self._bind_click_recursive(self.legend_frame)

    def _draw_bar(self):
        if not hasattr(self, "canvas_bar"):
            return

        w = self.canvas_bar.winfo_width()
        if w <= 1:
            w = 195
        h = 6

        is_dark = ctk.get_appearance_mode().lower() == "dark"
        card_bg = "#151B28" if is_dark else "#F8FAFC"
        track_bg = "#1E293B" if is_dark else "#E2E8F0"

        self.canvas_bar.configure(bg=card_bg)
        self.canvas_bar.delete("all")

        self.canvas_bar.create_rectangle(0, 0, w, h, fill=track_bg, outline="")

        if not self._parsed_data or not self._parsed_data.get("is_logged_in"):
            return

        pct = float(self._parsed_data.get("total_percent", 0.0))
        if pct <= 0:
            return

        filled_w = max(2, min(w, int(round(w * (pct / 100.0)))))
        brands = self._parsed_data.get("brands", [])

        if brands:
            total_brand_val = sum(b.get("value", 0.0) for b in brands)
            if total_brand_val <= 0:
                total_brand_val = 1.0

            curr_x = 0
            for i, b in enumerate(brands):
                b_val = b.get("value", 0.0)
                if b_val <= 0:
                    continue
                seg_w = max(2, int(round(filled_w * (b_val / total_brand_val))))
                x_end = min(filled_w, curr_x + seg_w)
                if i == len(brands) - 1:
                    x_end = filled_w

                if x_end > curr_x:
                    self.canvas_bar.create_rectangle(curr_x, 0, x_end, h, fill=b["color"], outline="")
                    curr_x = x_end
        else:
            color = "#10B981" if pct < 70 else ("#F59E0B" if pct < 90 else "#EF4444")
            self.canvas_bar.create_rectangle(0, 0, filled_w, h, fill=color, outline="")


class DefrostrControlCenter(ctk.CTk):
    def __init__(self):
        self._scheduled_after_ids: set[str] = set()
        super().__init__()
        self.withdraw()  # Hide main window during splash screen loading
        self.title(f"Defrostr ❄️🔥 ({APP_VERSION})")
        self.configure(fg_color=THEME_BG)

        # Size and center the main window within the screen (small screens / high DPI scaling)
        try:
            fit_window_to_screen(self, 1160, 840, min_width=1060, min_height=740, margin=40)
        except Exception:
            self.geometry("1160x840")

        # Set window and taskbar icon across frozen, dev, and PyInstaller _internal directories
        icon_ico = None
        icon_png = None
        for cand in [
            BASE_DIR / "assets" / "icon.ico",
            BASE_DIR / "_internal" / "assets" / "icon.ico",
            Path(getattr(sys, "_MEIPASS", BASE_DIR)) / "assets" / "icon.ico",
            Path(__file__).parent / "assets" / "icon.ico",
            BASE_DIR.parent / "assets" / "icon.ico",
            BASE_DIR.parent / "src" / "assets" / "icon.ico",
        ]:
            if cand.exists():
                icon_ico = cand
                break

        for cand in [
            BASE_DIR / "assets" / "icon.png",
            BASE_DIR / "_internal" / "assets" / "icon.png",
            Path(getattr(sys, "_MEIPASS", BASE_DIR)) / "assets" / "icon.png",
            Path(__file__).parent / "assets" / "icon.png",
            BASE_DIR.parent / "assets" / "icon.png",
            BASE_DIR.parent / "src" / "assets" / "icon.png",
        ]:
            if cand.exists():
                icon_png = cand
                break

        if icon_ico:
            try:
                self.iconbitmap(str(icon_ico))
            except Exception:
                pass

        if icon_png:
            try:
                img = tk.PhotoImage(file=str(icon_png))
                self.iconphoto(True, img)
                self._icon_photo_ref = img  # Retain reference so garbage collector does not dispose it
            except Exception:
                pass
        elif icon_ico:
            try:
                pil_img = PILImage.open(str(icon_ico))
                from PIL import ImageTk
                photo = ImageTk.PhotoImage(pil_img)
                self.iconphoto(True, photo)
                self._icon_photo_ref = photo
            except Exception:
                pass

        # Show splash loading screen
        self.splash = None
        try:
            self.splash = SplashScreen(self)
        except Exception:
            pass

        try:

            self.config_data = load_config()
            self.appearance_mode = self.config_data.get("server", {}).get("appearance_mode", "Dark")
            ctk.set_appearance_mode(self.appearance_mode)

            from config import TOOL_PROFILES
            self._profile_labels = [p["label"] for p in TOOL_PROFILES.values()]
            self._profile_id_by_label = {p["label"]: p["id"] for p in TOOL_PROFILES.values()}
            self._profile_label_by_id = {p["id"]: p["label"] for p in TOOL_PROFILES.values()}
            curr_prof_id = str(self.config_data.get("server", {}).get("tool_profile", "mammouth_safe")).strip().lower()
            curr_prof_label = self._profile_label_by_id.get(curr_prof_id, TOOL_PROFILES["mammouth_safe"]["label"])
            self.curr_tool_profile_id = curr_prof_id
            self.var_tool_profile = ctk.StringVar(value=curr_prof_label)

            self.uvicorn_server = None
            self.server_thread: threading.Thread | None = None
            self.is_server_running = False
            self.dynamic_tunnel_url: str | None = None
            self.server_start_time = None
            self.log_filter_mode = "ALL"
            self.sidebar_visible = True
            self.zen_mode_active = False
            default_chat = str(self.config_data.get("embedded_browser", {}).get("default_chat_tab", "chatgpt")).strip().lower()
            if default_chat == "mammouth":
                self.active_chat_tab_key = "💬 Mammouth AI Web"
            elif default_chat == "claude":
                self.active_chat_tab_key = "🟠 Claude Web"
            elif default_chat == "gemini":
                self.active_chat_tab_key = "✨ Gemini Web"
            elif default_chat == "agent_hub":
                self.active_chat_tab_key = AGENT_HUB_TAB_KEY
            else:
                self.active_chat_tab_key = "🤖 ChatGPT Web"
            self.task_countdown_labels: dict[int, ctk.CTkLabel] = {}
            self.scheduler_engine = None
            import queue as _queue_mod
            self._bg_after_queue = _queue_mod.SimpleQueue()

            if self.splash:
                self.splash.set_progress(0.50, "Setting up system logging and audit streams...")

            self._setup_logging()
            self.after(50, self._pump_bg_after_queue)

            if self.splash:
                self.splash.set_progress(0.54, "Building desktop cockpit user interface...")

            self._build_ui()
            self._splash_step(0.89, "Starting Tab Control & Task Scheduler...")
            self._init_tab_control()
            self._schedule_done_card_cleanup()
            self._update_workspace_button_labels()
            self._update_screen_target_button_label()
            self._start_stats_timer()
            self._init_task_scheduler()
            self._init_global_hotkey()
            self.protocol("WM_DELETE_WINDOW", self._on_close)

            # Register interactive screen capture consent callback
            try:
                from modules.screen_capture import set_consent_prompt_callback
                set_consent_prompt_callback(self._prompt_screen_capture_consent)
            except Exception:
                pass

            if self.splash:
                self.splash.set_progress(0.93, "Opening cockpit shell...")

                def finish_loading():
                    self.deiconify()
                    self.lift()
                    self.focus_force()
                    if getattr(self, "splash", None) is not None:
                        try:
                            self.splash.lift()
                            self.splash.set_progress(0.95, "Starting Modern WebView2 cockpit...")
                        except Exception:
                            pass
                    self._init_modern_shell()
                    if getattr(self, "splash", None) is not None:
                        try:
                            self.splash.set_progress(1.0, "Ready!")
                            self.splash.close()
                        except Exception:
                            pass
                        self.splash = None
                    if "--autostart" in sys.argv or self.config_data.get("server", {}).get("auto_start_server", True):
                        self.after(200, self._start_server)
                    if self.config_data.get("server", {}).get("auto_check_updates", True):
                        self.after(2500, self._check_updates_async)
                    if self.config_data.get("server", {}).get("start_in_web_tab", False) or self.config_data.get("embedded_browser", {}).get("zen_mode", False):
                        self.after(400, lambda: self.toggle_zen_mode(True))
                    else:
                        self._schedule_startup_tab(550)

                self.after(120, finish_loading)
            else:
                self.deiconify()
                self._init_modern_shell()
                if "--autostart" in sys.argv or self.config_data.get("server", {}).get("auto_start_server", True):
                    self.after(200, self._start_server)
                if self.config_data.get("server", {}).get("auto_check_updates", True):
                    self.after(2500, self._check_updates_async)
                if self.config_data.get("server", {}).get("start_in_web_tab", False) or self.config_data.get("embedded_browser", {}).get("zen_mode", False):
                    self.after(400, lambda: self.toggle_zen_mode(True))
                else:
                    self._schedule_startup_tab(550)

            # Safety fallback: unmask/close splash if still open after timeout
            def _splash_safety_timeout():
                if getattr(self, "splash", None) is not None:
                    try:
                        self.splash.close()
                    except Exception:
                        pass
                    self.splash = None
                    try:
                        self.deiconify()
                    except Exception:
                        pass
            self.after(10000, _splash_safety_timeout)

        except Exception:
            # On any startup failure, cancel scheduled afters and destroy window before propagating
            try:
                self.cancel_scheduled_afters()
            except Exception:
                pass
            if self.__dict__.get("splash") is not None:
                try:
                    self.splash.close()
                except Exception:
                    pass
                self.splash = None
            if "tk" in self.__dict__ and self.tk:
                try:
                    super().destroy()
                except Exception:
                    pass
            raise


    def _setup_logging(self):
        # _log is thread-safe and batches inserts, so the handler can call it directly from any thread
        handler = GuiLogHandler(self._log)
        formatter = logging.Formatter("[%(levelname)s] %(message)s")
        handler.setFormatter(formatter)

        # Clear any pre-existing handlers on uvicorn loggers to avoid duplicate lines
        for log_name in ("uvicorn", "uvicorn.error", "uvicorn.access", "fastmcp"):
            lg = logging.getLogger(log_name)
            lg.handlers.clear()

        # Attach handler exclusively to top-level uvicorn and fastmcp
        # Child loggers (uvicorn.error, uvicorn.access) automatically propagate here
        u_logger = logging.getLogger("uvicorn")
        u_logger.setLevel(logging.INFO)
        u_logger.addHandler(handler)

        f_logger = logging.getLogger("fastmcp")
        f_logger.setLevel(logging.INFO)
        f_logger.addHandler(handler)

    def _splash_step(self, val: float, message: str):
        splash = self.__dict__.get("splash")
        if splash is not None:
            try:
                splash.set_progress(val, message)
            except Exception:
                pass

    def _build_ui(self):
        # 1. Top Hero Header Banner (Mammouth Deep Slate #0F172A)
        # The header scrolls horizontally when the window is too narrow for the title and all quick buttons.
        self.header_strip = HScrollStrip(self, corner_radius=0, fg_color=THEME_HEADER_BG, border_width=1, border_color=THEME_CARD_BORDER)
        self.header_strip.pack(fill="x", side="top")
        header = self.header_strip.inner

        # App Logo & Title + Collapsible Sidebar Toggle Button
        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left", padx=(14, 5), pady=10)

        self.btn_toggle_sidebar = ctk.CTkButton(
            title_box,
            text="◀",
            width=30,
            height=30,
            corner_radius=6,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
            border_width=1,
            border_color=THEME_CARD_BORDER,
            command=self.toggle_sidebar
        )
        self.btn_toggle_sidebar.pack(side="left", padx=(0, 8))
        
        lbl_icon = ctk.CTkLabel(title_box, text="❄️", font=ctk.CTkFont(size=24))
        lbl_icon.pack(side="left", padx=(0, 10))

        title_text_box = ctk.CTkFrame(title_box, fg_color="transparent")
        title_text_box.pack(side="left")
        
        title_top_row = ctk.CTkFrame(title_text_box, fg_color="transparent")
        title_top_row.pack(anchor="w")
        
        lbl_title = ctk.CTkLabel(title_top_row, text="Defrostr", font=ctk.CTkFont(size=16, weight="bold"), text_color=THEME_TEXT_PRIMARY)
        lbl_title.pack(side="left", padx=(0, 8))

        # Version Pill Badge
        badge_ver = ctk.CTkFrame(title_top_row, fg_color=("#ECFDF5", "#1B2E24"), border_width=1, border_color=("#A7F3D0", "#244E38"), corner_radius=6)
        badge_ver.pack(side="left")
        ctk.CTkLabel(badge_ver, text=f" {APP_VERSION} ", font=ctk.CTkFont(size=11, weight="bold"), text_color=THEME_SUCCESS).pack(padx=4, pady=1)

        lbl_subtitle = ctk.CTkLabel(
            title_text_box,
            text="❄️ Every AI. One Local Bridge. Zero Lock-In.",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        lbl_subtitle.pack(anchor="w")

        # Top Right Controls: Zen Mode, Screenshot, Theme, Status & Power Toggle
        right_box = ctk.CTkFrame(header, fg_color="transparent")
        right_box.pack(side="right", padx=16, pady=10)
        self._build_cockpit_menus(right_box)

        # Update Available Badge Button (Initially hidden)
        self.btn_update_badge = ctk.CTkButton(
            right_box,
            text="🔄 Update Available",
            width=140,
            height=32,
            fg_color=("#3B82F6", "#2563EB"),
            hover_color=("#2563EB", "#1D4ED8"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._show_update_dialog
        )

        # Zen Mode / Chat-First Mode Toggle Button
        self.btn_zen_header = ctk.CTkButton(
            right_box,
            text="🧘 Zen",
            width=78,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self.toggle_zen_mode
        )
        self.btn_zen_header.pack(side="left", padx=(0, 8))

        # Quick Screenshot Button (copies image to clipboard for instant Ctrl+V into Mammouth)
        self.btn_header_screen = ctk.CTkButton(
            right_box,
            text="📸 Screenshot (Ctrl+V)",
            width=160,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._take_and_copy_screenshot_ui
        )
        self.btn_header_screen.pack(side="left", padx=(0, 6))
        self.btn_header_screen.bind("<Button-3>", self._show_screen_target_menu)

        # Target Window / App Selector button
        self.btn_screen_target = ctk.CTkButton(
            right_box,
            text="🎯 Target: Auto ▾",
            width=145,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._show_screen_target_menu
        )
        self.btn_screen_target.pack(side="left", padx=(0, 8))
        self.btn_screen_target.bind("<Button-3>", self._show_screen_target_menu)

        # Quick ChatGPT, Claude & Mammouth.ai Connect Buttons
        self.btn_open_chatgpt = ctk.CTkButton(
            right_box,
            text="🤖 ChatGPT",
            width=96,
            height=32,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._switch_to_chatgpt_tab
        )
        self.btn_open_chatgpt.pack(side="left", padx=(0, 5))

        self.btn_open_claude = ctk.CTkButton(
            right_box,
            text="🟠 Claude",
            width=92,
            height=32,
            fg_color=("#D97757", "#E07A5F"),
            hover_color=("#C25E3F", "#D97757"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._switch_to_claude_tab
        )
        self.btn_open_claude.pack(side="left", padx=(0, 5))

        self.btn_open_gemini = ctk.CTkButton(
            right_box,
            text="✨ Gemini",
            width=94,
            height=32,
            fg_color=("#2563EB", "#3B82F6"),
            hover_color=("#1D4ED8", "#2563EB"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._switch_to_gemini_tab
        )
        self.btn_open_gemini.pack(side="left", padx=(0, 5))

        self.btn_open_agent_hub = ctk.CTkButton(
            right_box,
            text="🧭 Agents",
            width=94,
            height=32,
            fg_color=("#0F766E", "#14B8A6"),
            hover_color=("#115E59", "#0F766E"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._switch_to_agent_hub_tab
        )
        self.btn_open_agent_hub.pack(side="left", padx=(0, 5))

        self.btn_open_mammouth = ctk.CTkButton(
            right_box,
            text="💬 Mammouth AI",
            width=118,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._switch_to_mammouth_tab
        )
        self.btn_open_mammouth.pack(side="left", padx=(0, 8))

        # Theme Switcher
        self.theme_box = ctk.CTkFrame(right_box, fg_color="transparent")
        self.theme_box.pack(side="left", padx=(0, 12))
        self.theme_menu = ctk.CTkOptionMenu(
            self.theme_box,
            values=["Dark", "System", "Light"],
            width=85,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=THEME_CARD_BORDER_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG,
            command=self._on_theme_changed
        )
        self.theme_menu.set(self.appearance_mode)
        self.theme_menu.pack(anchor="w")

        # Status badge frame
        status_box = ctk.CTkFrame(right_box, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=6)
        status_box.pack(side="left", padx=(0, 10))
        self.status_badge = ctk.CTkLabel(
            status_box,
            text="● Server Stopped",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#EF4444"
        )
        self.status_badge.pack(padx=10, pady=4)

        # Main Power Toggle Button
        self.btn_toggle_server = ctk.CTkButton(
            right_box,
            text="▶ START SERVER",
            font=ctk.CTkFont(size=12, weight="bold"),
            fg_color=THEME_SUCCESS,
            hover_color=THEME_SUCCESS_HOVER,
            text_color="#FFFFFF",
            width=135,
            height=34,
            corner_radius=6,
            command=self.toggle_server
        )
        self.btn_toggle_server.pack(side="left")
        self.header_strip.bind_wheel()

        # 2. Main Body Container (Left Nav Rail + Right Canvas)
        body_container = tk.Frame(self, bg="#000000", borderwidth=0, highlightthickness=0)
        body_container.pack(fill="both", expand=True)
        self.body_container = body_container
        self._cockpit_log_ring = deque(maxlen=400)
        self._modern_active_tab = "overview"
        self._modern_rail_collapsed = False
        self._modern_last_size = (0, 0)
        self._cockpit_bridge = CockpitBridge(self)
        self._cockpit_bridge.start_comfyui_discovery_async()
        self.modern_shell = ModernCockpitFrame(self, bridge=self._cockpit_bridge, log_cb=self._log)

        self._splash_step(0.55, "Building navigation rail...")
        self._build_sidebar(body_container)

        self.content_area = ctk.CTkFrame(body_container, fg_color=THEME_BG, corner_radius=0)
        self.content_area.pack(side="left", fill="both", expand=True)

        # 3. Main Tabview (Hides segmented button & top padding seamlessly in favor of Left Navigation Rail)
        self.tabview = _SeamlessTabview(
            self.content_area,
            corner_radius=0,
            border_width=0,
            fg_color=THEME_BG,
            segmented_button_selected_color=THEME_ACCENT,
            segmented_button_selected_hover_color=THEME_ACCENT_HOVER,
            segmented_button_unselected_color=THEME_CARD_BG,
            segmented_button_unselected_hover_color=THEME_SUB_BG,
            segmented_button_fg_color=THEME_BG,
            text_color=THEME_TEXT_PRIMARY,
            command=self._on_tab_changed
        )
        self.tabview.pack(fill="both", expand=True, padx=0, pady=0)

        self.tab_dashboard = self.tabview.add("📊 Dashboard & Live Console")
        self.tab_mammouth_code = self.tabview.add("💻 Mammouth Code CLI")
        self.tab_skills = self.tabview.add("⚡ Modular Capabilities (15 Modules)")
        self.tab_memory = self.tabview.add("🧠 Memory Vault")
        self.tab_prompts = self.tabview.add("📖 Prompt Catalog")
        self.tab_tasks = self.tabview.add("⏱️ Tasks & Automation")
        self.tab_hosts = self.tabview.add("🔑 SSH Fleet & PuTTY Manager")
        self.tab_security = self.tabview.add("🛡️ Security")
        self._settings_tab_key = "⚙️ Settings"
        self.tab_settings = self.tabview.add(self._settings_tab_key)
        # The Agent Hub is the first web tab, before every provider tab
        self.tab_agent_hub = self.tabview.add(AGENT_HUB_TAB_KEY)
        self.tab_chatgpt = self.tabview.add("🤖 ChatGPT Web")
        self.tab_claude = self.tabview.add("🟠 Claude Web")
        self.tab_gemini = self.tabview.add("✨ Gemini Web")
        self.tab_mammouth = self.tabview.add("💬 Mammouth AI Web")

        # Remove horizontal segmented button bar in favor of modern Left Rail (MUST be called after add)
        if hasattr(self.tabview, "_segmented_button"):
            try:
                self.tabview._segmented_button.grid_remove()
            except Exception:
                pass

        self._splash_step(0.58, "Building Dashboard & Live Console...")
        self._setup_builtin_web_app_tabs()
        self._setup_dashboard_tab()
        self._splash_step(0.62, "Building Mammouth Code CLI tab...")
        self._setup_mammouth_code_tab()
        self._splash_step(0.66, "Building Capabilities (15 modules)...")
        self._setup_skills_tab()
        self._splash_step(0.72, "Building Memory Vault...")
        self._setup_memory_tab()
        self._splash_step(0.75, "Building Prompt Catalog...")
        self._setup_prompts_tab()
        self._splash_step(0.78, "Building Tasks & Automation...")
        self._setup_tasks_tab()
        self._splash_step(0.81, "Building SSH Fleet & PuTTY Manager...")
        self._setup_hosts_tab()
        self._splash_step(0.83, "Building Security tab...")
        self._setup_security_tab()
        self._splash_step(0.85, "Building Settings tab...")
        self._setup_settings_tab()
        self._splash_step(0.87, "Preparing AI browser tabs...")
        self._setup_agent_hub_tab()
        self._setup_chatgpt_tab()
        self._setup_claude_tab()
        self._setup_gemini_tab()
        self._setup_mammouth_tab()
        self._apply_provider_tab_visibility()

        self._update_nav_highlight("📊 Dashboard & Live Console")

    def _build_sidebar(self, parent):
        self.sidebar = ctk.CTkFrame(
            parent,
            width=235,
            corner_radius=0,
            fg_color=THEME_HEADER_BG,
            border_width=1,
            border_color=THEME_CARD_BORDER
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        # Nav Section Label
        lbl_nav = ctk.CTkLabel(
            self.sidebar,
            text="NAVIGATION",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=THEME_TEXT_MUTED
        )
        lbl_nav.pack(anchor="w", padx=16, pady=(16, 8))

        # Nav Buttons list
        self._nav_buttons = {}
        nav_items = [
            ("📊 Dashboard & Live Console", "⚡ Dashboard & Status"),
            (AGENT_HUB_TAB_KEY, "Agent Hub - My Chat Apps"),
            ("💻 Mammouth Code CLI", "💻 Mammouth Code"),
            ("⚡ Modular Capabilities (15 Modules)", "🛠️ Tools (15)"),
            ("🧠 Memory Vault", "🧠 Memory Vault"),
            ("📖 Prompt Catalog", "📖 Prompt Catalog"),
            ("⏱️ Tasks & Automation", "⏱️ Scheduled Tasks"),
            ("🔑 SSH Fleet & PuTTY Manager", "🔑 SSH & PuTTY Fleet"),
            ("🛡️ Security", "🛡️ Security"),
            ("⚙️ Settings", "⚙️ Settings"),
            ("🤖 ChatGPT Web", "🤖 ChatGPT WebApp"),
            ("🟠 Claude Web", "🟠 Claude WebApp"),
            ("✨ Gemini Web", "✨ Gemini WebApp"),
            ("💬 Mammouth AI Web", "💬 Mammouth WebApp"),
        ]

        nav_items.extend((label, label) for label in self._BUILTIN_WEB_APPS)
        self._cockpit_nav_items = dict(nav_items)

        # Scrollable nav list: stays usable on small windows and at high DPI scaling.
        # Packed after the bottom box (below) so the bottom box always keeps its space.
        self.sidebar_nav = ctk.CTkScrollableFrame(
            self.sidebar,
            fg_color="transparent",
            corner_radius=0,
            scrollbar_button_color=THEME_SUB_BG,
        )

        for tab_key, label in nav_items:
            btn = ctk.CTkButton(
                self.sidebar_nav,
                text=f"  {label}",
                anchor="w",
                height=35,
                corner_radius=8,
                font=ctk.CTkFont(size=12, weight="bold"),
                fg_color="transparent",
                hover_color=THEME_SUB_BG,
                text_color=THEME_TEXT_MUTED,
                command=lambda k=tab_key: self._select_nav_tab(k)
            )
            btn.pack(fill="x", padx=10, pady=2)
            self._nav_buttons[tab_key] = btn
        self._setup_agent_hub_sidebar(self.sidebar_nav)
        self._apply_section_shortcuts()

        # Bottom Mini Telemetry Card & Tool Profile
        bottom_box = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom_box.pack(side="bottom", fill="x", padx=10, pady=12)
        self.quota_card = None

        # Quick Tool Profile Selector (Sidebar - always visible across all tabs)
        prof_box = ctk.CTkFrame(
            bottom_box,
            fg_color=THEME_CARD_BG,
            border_width=1,
            border_color=THEME_CARD_BORDER,
            corner_radius=8
        )
        prof_box.pack(fill="x", pady=(0, 8))

        inner_prof = ctk.CTkFrame(prof_box, fg_color="transparent")
        inner_prof.pack(fill="x", padx=10, pady=(6, 8))

        lbl_prof_hdr = ctk.CTkLabel(
            inner_prof,
            text="🎯 TOOL PROFILE",
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=THEME_TEXT_MUTED
        )
        lbl_prof_hdr.pack(anchor="w", pady=(0, 4))

        self.sidebar_profile_menu = ctk.CTkOptionMenu(
            inner_prof,
            variable=self.var_tool_profile,
            values=self._profile_labels,
            height=28,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG,
            command=self._on_tool_profile_change
        )
        self.sidebar_profile_menu.pack(fill="x")

        self.mini_card = ctk.CTkFrame(
            bottom_box,
            fg_color=THEME_CARD_BG,
            border_width=1,
            border_color=THEME_CARD_BORDER,
            corner_radius=8
        )
        self.mini_card.pack(fill="x", pady=(0, 8))

        inner_card = ctk.CTkFrame(self.mini_card, fg_color="transparent")
        inner_card.pack(fill="x", padx=10, pady=8)

        self.lbl_nav_tools = ctk.CTkLabel(
            inner_card,
            text=f"⚡ {self._count_active_tools()}",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color=THEME_SUCCESS
        )
        self.lbl_nav_tools.pack(anchor="w", pady=(0, 4))

        self.lbl_nav_cpu = ctk.CTkLabel(
            inner_card,
            text="CPU: 0.0%",
            font=ctk.CTkFont(size=10),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_nav_cpu.pack(anchor="w")
        self.bar_nav_cpu = ctk.CTkProgressBar(inner_card, height=4, progress_color="#10B981", fg_color=THEME_SUB_BG)
        self.bar_nav_cpu.set(0.0)
        self.bar_nav_cpu.pack(fill="x", pady=(1, 4))

        self.lbl_nav_ram = ctk.CTkLabel(
            inner_card,
            text="RAM: 0.0%",
            font=ctk.CTkFont(size=10),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_nav_ram.pack(anchor="w")
        self.bar_nav_ram = ctk.CTkProgressBar(inner_card, height=4, progress_color="#38BDF8", fg_color=THEME_SUB_BG)
        self.bar_nav_ram.set(0.0)
        self.bar_nav_ram.pack(fill="x", pady=(1, 2))

        f_quick_ws = ctk.CTkFrame(bottom_box, fg_color="transparent")
        f_quick_ws.pack(fill="x")

        self.btn_quick_ws = ctk.CTkButton(
            f_quick_ws,
            text="📂 Workspace",
            anchor="center",
            height=32,
            corner_radius=6,
            font=ctk.CTkFont(size=11, weight="bold"),
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._open_workspace_folder
        )
        self.btn_quick_ws.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.btn_quick_ws.bind("<Button-3>", self._show_workspace_context_menu)

        self.btn_quick_ws_choose = ctk.CTkButton(
            f_quick_ws,
            text="📁 Choose",
            width=64,
            height=32,
            corner_radius=6,
            font=ctk.CTkFont(size=10, weight="bold"),
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._choose_active_workspace
        )
        self.btn_quick_ws_choose.pack(side="right")
        self.btn_quick_ws_choose.bind("<Button-3>", self._show_workspace_context_menu)

        self.sidebar_nav.pack(side="top", fill="both", expand=True, padx=0, pady=(0, 4))

    def toggle_sidebar(self):
        """Toggles sidebar visibility for a full-bleed seamless workspace."""
        if getattr(self, "sidebar_visible", True):
            if hasattr(self, "sidebar"):
                self.sidebar.pack_forget()
            self.sidebar_visible = False
            if hasattr(self, "btn_toggle_sidebar"):
                self.btn_toggle_sidebar.configure(text="☰")
        else:
            if hasattr(self, "sidebar") and hasattr(self, "content_area"):
                self.sidebar.pack(side="left", fill="y", before=self.content_area)
            self.sidebar_visible = True
            if hasattr(self, "btn_toggle_sidebar"):
                self.btn_toggle_sidebar.configure(text="◀")

    # Keep labels stable: existing hidden_shortcuts entries use these names.
    _BUILTIN_WEB_APPS = {
        "Qwen Chat": ("qwen", "https://chat.qwen.ai/"),
        "Mistral Vibe Code Web": ("mistral", "https://chat.mistral.ai/work"),
        "Grok": ("grok", "https://grok.com/"),
        "HuggingChat": ("huggingchat", "https://huggingface.co/chat/"),
        "Buffy": ("buffy", "https://freebuff.com/?mode=buffy"),
    }

    def _setup_builtin_web_app_tabs(self):
        self._builtin_web_app_tabs = {}
        for label in self._BUILTIN_WEB_APPS:
            tab = self.tabview.add(label)
            tab.configure(fg_color=THEME_BG)
            self._builtin_web_app_tabs[label] = tab
        self._builtin_web_app_frames = {}

    def _get_builtin_web_app_browser(self, label: str, create: bool = False):
        """Browser frame of a built-in embedded chat app (created lazily when create=True)."""
        if label not in self._BUILTIN_WEB_APPS or label in self._hidden_shortcuts():
            return None
        tabs = self.__dict__.get("_builtin_web_app_tabs")
        frames = self.__dict__.get("_builtin_web_app_frames")
        if tabs is None or frames is None or label not in tabs:
            return None
        if label in frames:
            return frames[label]
        if not create:
            return None
        key, url = self._BUILTIN_WEB_APPS[label]
        frame = DefrostrBrowserFrame(
            tabs[label],
            get_mcp_url_cb=self._calculate_active_endpoint_url,
            start_url=url,
            profile_dir=str(BASE_DIR / "data" / "web_app_profiles" / key),
            screenshot_cb=self._take_and_copy_screenshot,
            zen_toggle_cb=self.toggle_zen_mode,
            brand_name=label,
            embedded_only=True,
            log_cb=self._log,
        )
        frame.pack(fill="both", expand=True)
        frames[label] = frame
        for target, (app_label, _slug) in _BUILTIN_TAB_TARGETS.items():
            if app_label == label:
                self._wire_tab_bridge(frame, target)
        return frame

    def _update_builtin_web_apps(self, current_tab: str):
        tabs = self.__dict__.get("_builtin_web_app_tabs")
        if tabs is None:
            return
        frames = self._builtin_web_app_frames
        for label, frame in frames.items():
            if label != current_tab:
                frame.set_tab_visible(False)
        if current_tab not in tabs or current_tab in self._hidden_shortcuts():
            return
        frame = self._get_builtin_web_app_browser(current_tab, create=True)
        if frame is None:
            return
        frame.ensure_initialized()
        frame.set_tab_visible(True)
    _ESSENTIAL_SECTIONS = frozenset({"📊 Dashboard & Live Console", "⚙️ Settings", "🛡️ Security"})

    def _hidden_shortcuts(self):
        ui = self.config_data.get("cockpit_navigation", {})
        raw = ui.get("hidden_shortcuts", []) if isinstance(ui, dict) else []
        return {key for key in raw if isinstance(key, str)} if isinstance(raw, list) else set()

    def _build_cockpit_menus(self, parent):
        for title, build in (("Chat apps", self._chat_apps_menu), ("Sections", self._sections_menu)):
            btn = ctk.CTkButton(parent, text=f"{title} ▾", width=95, height=32)
            btn.configure(command=lambda b=btn, f=build: self._show_cockpit_menu(b, f))
            btn.pack(side="left", padx=(0, 5))

    def _show_cockpit_menu(self, button, build):
        old = getattr(self, "_cockpit_popup", None)
        if old is not None:
            old[0].destroy()
        menu = tk.Menu(button, tearoff=False)
        self._cockpit_popup = menu, build(menu)
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        finally:
            menu.grab_release()

    def _chat_apps_menu(self, menu):
        hidden = self._hidden_shortcuts()
        for key, tab, label, *_ in self._provider_specs():
            if key == "agent_hub" or self._is_provider_tab_enabled(key):
                menu.add_command(label=label, command=lambda t=tab: self._switch_to_chat_tab(t))
        menu.add_separator()
        for label in self._BUILTIN_WEB_APPS:
            if label not in hidden:
                menu.add_command(label=label, command=lambda key=label: self._select_nav_tab(key))

    def _section_shortcuts(self):
        providers = {entry[1] for entry in self._provider_specs()}
        return {key: label for key, label in self._cockpit_nav_items.items() if key not in providers}

    def _sections_menu(self, menu):
        hidden = self._hidden_shortcuts() - self._ESSENTIAL_SECTIONS
        sections = self._section_shortcuts()
        for key, label in sections.items():
            if key not in hidden and key not in self._BUILTIN_WEB_APPS:
                menu.add_command(label=label, command=lambda k=key: self._select_nav_tab(k))
        menu.add_separator()
        menu.add_command(label="Kanban handoff & cleanup", command=self._open_kanban)
        menu.add_command(label="MCP tool selection", command=self._open_mcp_tool_selection)
        menu.add_command(label="Defrostr quick start for AI", command=self._open_ai_quickstart)
        visibility = tk.Menu(menu, tearoff=False)
        menu.add_cascade(label="Show shortcuts", menu=visibility)
        variables = []
        for key, label in sections.items():
            if key not in self._ESSENTIAL_SECTIONS:
                var = tk.BooleanVar(menu, value=key not in hidden)
                variables.append(var)
                visibility.add_checkbutton(label=label, variable=var,
                                           command=lambda k=key, v=var: self._set_shortcut_visible(k, v))
        return variables

    def _set_shortcut_visible(self, key, var):
        hidden = self._hidden_shortcuts()
        was_visible = key not in hidden
        (hidden.discard if var.get() else hidden.add)(key)
        cfg = load_config()
        cfg.setdefault("cockpit_navigation", {})
        cfg["cockpit_navigation"] = {**(cfg["cockpit_navigation"] if isinstance(cfg["cockpit_navigation"], dict) else {}),
                                     "hidden_shortcuts": sorted(hidden)}
        if save_config(cfg):
            self.config_data["cockpit_navigation"] = cfg["cockpit_navigation"]
            self._apply_section_shortcuts()
        else:
            var.set(was_visible)
            messagebox.showerror("Sections", "Could not save visibility settings.", parent=self)

    def _apply_section_shortcuts(self):
        hidden = self._hidden_shortcuts() - self._ESSENTIAL_SECTIONS
        sections = self._section_shortcuts()
        before = None
        for key, btn in reversed(tuple(self._nav_buttons.items())):
            if key in sections:
                if key in hidden:
                    btn.pack_forget()
                    continue
                if btn.winfo_manager() != "pack":
                    btn.pack(fill="x", padx=10, pady=2, **({"before": before} if before else {}))
            if btn.winfo_manager() == "pack":
                before = btn
        tabview = self.__dict__.get("tabview")
        if tabview is not None and tabview.get() in hidden and tabview.get() in self._BUILTIN_WEB_APPS:
            self._select_nav_tab(AGENT_HUB_TAB_KEY)

    def _open_mcp_tool_selection(self):
        from server import broadcast_tool_list_changed, get_tool_picker_items, _selected_tools, _selection_allows_tool

        cfg = load_config()
        selected = _selected_tools(cfg)
        dialog = ctk.CTkToplevel(self)
        dialog.title("MCP tool selection")
        dialog.geometry("560x570")
        dialog.transient(self)
        ctk.CTkLabel(dialog, text="Checked tools are available only if their module and profile allow them.",
                     wraplength=500).pack(padx=10, pady=10)
        options = ctk.CTkScrollableFrame(dialog)
        options.pack(fill="both", expand=True, padx=10)
        states = {}
        for name, module in get_tool_picker_items():
            initial = name in selected if selected is not None else _selection_allows_tool(
                name, {**cfg, "server": {**cfg["server"], "tool_allowlist": [name]}})
            var = states[name] = tk.BooleanVar(dialog, value=initial)
            ctk.CTkCheckBox(options, text=f"{name}  ·  {module}", variable=var).pack(anchor="w", padx=6, pady=3)

        def apply(value):
            fresh = load_config()
            fresh["server"]["tool_allowlist"] = value
            if not save_config(fresh):
                messagebox.showerror("MCP tool selection", "Could not save the selection.", parent=dialog)
                return
            self.config_data.setdefault("server", {})["tool_allowlist"] = value
            broadcast_tool_list_changed()
            dialog.destroy()

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.pack(pady=10)
        ctk.CTkButton(buttons, text="Save selection", command=lambda: apply([n for n, v in states.items() if v.get()])).pack(side="left", padx=5)
        ctk.CTkButton(buttons, text="Use profile defaults", command=lambda: apply(None)).pack(side="left", padx=5)

    def _open_ai_quickstart(self):
        path = Path(getattr(sys, "_MEIPASS", BASE_DIR)) / "assets" / "DEFROSTR_QUICKSTART.md"
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            messagebox.showerror("Defrostr quick start", "The bundled quick-start file is missing.", parent=self)
            return
        self._review_cockpit_text("Defrostr quick start for AI", content)

    def _review_cockpit_text(self, title, content):
        dialog = ctk.CTkToplevel(self)
        dialog.title(title)
        dialog.geometry("640x420")
        dialog.transient(self)
        text = ctk.CTkTextbox(dialog, wrap="word")
        text.pack(fill="both", expand=True, padx=12, pady=12)
        text.insert("1.0", content)
        ctk.CTkButton(dialog, text="Copy text", command=lambda: self._copy_to_clipboard(
            text.get("1.0", "end-1c"), title)).pack(pady=(0, 12))

    def _open_kanban(self):
        import sqlite3
        from modules.tasks_kanban import task_list, format_handoff, preview_completed_cleanup, delete_previewed_completed

        dialog = ctk.CTkToplevel(self)
        dialog.title("Kanban handoff & cleanup")
        dialog.geometry("600x275")
        dialog.transient(self)
        selected = tk.StringVar(dialog, value="Select a card")
        include = tk.BooleanVar(dialog, value=False)
        cards = {}
        picker = ctk.CTkOptionMenu(dialog, variable=selected, values=["Select a card"], width=540)
        picker.pack(padx=16, pady=12)
        ctk.CTkCheckBox(dialog, text="Include card description in draft", variable=include).pack(pady=5)

        def refresh():
            try:
                rows = task_list(limit=100)
            except sqlite3.Error as exc:
                messagebox.showerror("Kanban", str(exc), parent=dialog)
                return
            cards.clear()
            cards.update({f"#{r['id']} · {r['status']} · {r['title'][:60]}": r for r in rows})
            picker.configure(values=list(cards) or ["No cards"])
            selected.set(next(iter(cards), "No cards"))

        def draft():
            if card := cards.get(selected.get()):
                self._review_cockpit_text("Review Kanban handoff", format_handoff(card, include_description=include.get()))

        def cleanup():
            days = simpledialog.askinteger("Kanban cleanup", "Find done cards last updated more than how many days ago?",
                                           parent=dialog, initialvalue=30, minvalue=1, maxvalue=36500)
            if days is None:
                return
            try:
                preview = preview_completed_cleanup(days)
                if not preview:
                    messagebox.showinfo("Kanban cleanup", "No matching done cards.", parent=dialog)
                    return
                sample = "\n".join(f"#{r['id']} {r['title'][:80]}" for r in preview[:10])
                if len(preview) > 10:
                    sample += f"\n… and {len(preview) - 10} more"
                if messagebox.askyesno("Confirm permanent deletion", f"Delete these {len(preview)} done cards?\n\n{sample}",
                                       parent=dialog, default="no"):
                    count = delete_previewed_completed(days, preview)
                    refresh()
                    messagebox.showinfo("Kanban cleanup", f"Deleted {count}; skipped {len(preview) - count} changed or missing.", parent=dialog)
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("Kanban cleanup", str(exc), parent=dialog)

        for label, action in (("Draft handoff", draft), ("Refresh cards", refresh), ("Preview old done cards…", cleanup)):
            ctk.CTkButton(dialog, text=label, command=action).pack(pady=4)
        refresh()

    def _init_modern_shell(self):
        """Attach the Modern WebView2 Cockpit Shell when enabled on desktop, preserving classic fallback."""
        try:
            self.bind("<Control-k>", self._open_modern_command_palette)
            self.bind("<Control-K>", self._open_modern_command_palette)
            self.bind("<Configure>", self._on_modern_root_configure)
        except Exception:
            pass
        shell = self.__dict__.get("modern_shell")
        if shell is None:
            return
        if not bool(self.config_data.get("server", {}).get("modern_ui", True)):
            return
        if shell.ensure_initialized():
            self._sync_modern_layout()
            self.after(50, self._sync_modern_layout)
            self.after(250, self._sync_modern_layout)

    def _is_modern_web_tab(self, tab_key: str) -> bool:
        if not tab_key:
            return False
        if tab_key.startswith("agent_hub:"):
            return True
        return tab_key in (
            "🤖 ChatGPT Web",
            "🟠 Claude Web",
            "✨ Gemini Web",
            "💬 Mammouth AI Web",
            AGENT_HUB_TAB_KEY,
            *self._BUILTIN_WEB_APPS,
        )

    def _sync_modern_layout(self):
        """Position the WebView2 Cockpit Shell (full workspace vs left rail beside active AI WebView2)."""
        shell = self.__dict__.get("modern_shell")
        body = self.__dict__.get("body_container")
        if shell is None or body is None:
            return
        modern_on = bool(self.config_data.get("server", {}).get("modern_ui", True))
        if not (shell.is_embedded and modern_on):
            shell.place_forget()
            if "header_strip" in self.__dict__ and not self.header_strip.winfo_manager():
                self.header_strip.pack(fill="x", side="top", before=body)
            if body.winfo_manager() != "pack":
                body.place_forget()
                body.pack(fill="both", expand=True)
            return

        if "header_strip" in self.__dict__:
            self.header_strip.pack_forget()
        if "sidebar" in self.__dict__:
            self.sidebar.pack_forget()

        active = str(self.__dict__.get("_modern_active_tab") or "overview")
        if self._is_modern_web_tab(active):
            self.update_idletasks()
            win_w = max(self.winfo_width(), 960)
            zen = bool(self.__dict__.get("zen_mode_active", False))
            collapsed = bool(self.__dict__.get("_modern_rail_collapsed", False))
            scale = _window_scaling(self)
            logical_rail = 0 if zen else (56 if collapsed else 248)
            rail_w = 0 if logical_rail == 0 else min(max(44, int(round(logical_rail * scale))), max(44, win_w - 320))
            if rail_w > 0:
                shell.place_forget()
                shell.place(x=0, y=0, width=rail_w, relheight=1.0)
                shell.set_mode("rail", active, collapsed)
                self.update_idletasks()
                shell.sync_bounds()
            else:
                shell.place_forget()
            body.pack_forget()
            body.place_forget()
            body.place(x=rail_w, y=0, width=max(320, win_w - rail_w), relheight=1.0)
            body.lift()
            self.update_idletasks()
            br = self._get_active_chat_browser()
            if br is not None and hasattr(br, "set_tab_visible"):
                br.set_tab_visible(True)
        else:
            body.pack_forget()
            body.place_forget()
            shell.place_forget()
            shell.place(x=0, y=0, relwidth=1.0, relheight=1.0)
            shell.lift()
            shell.set_mode("full", active, bool(self.__dict__.get("_modern_rail_collapsed", False)))
            self.update_idletasks()
            shell.sync_bounds()

    def _on_modern_root_configure(self, event):
        if event.widget is not self:
            return
        shell = self.__dict__.get("modern_shell")
        if shell is None or not shell.is_embedded:
            return
        size = (event.width, event.height)
        if size == self.__dict__.get("_modern_last_size"):
            return
        self._modern_last_size = size
        self._sync_modern_layout()

    def _push_modern_state(self):
        shell = self.__dict__.get("modern_shell")
        bridge = self.__dict__.get("_cockpit_bridge")
        if shell is not None and shell.is_embedded and bridge is not None:
            try:
                shell.push_state(bridge.build_state_snapshot())
            except Exception:
                pass

    def _open_modern_command_palette(self, _event=None):
        shell = self.__dict__.get("modern_shell")
        if shell is None or not shell.is_embedded:
            return
        active = str(self.__dict__.get("_modern_active_tab") or "overview")
        prev_web = active if self._is_modern_web_tab(active) else None
        body = self.__dict__.get("body_container")
        if body is not None:
            body.pack_forget()
            body.place_forget()
        shell.place_forget()
        shell.place(x=0, y=0, relwidth=1.0, relheight=1.0)
        shell.lift()
        self.update_idletasks()
        shell.sync_bounds()
        shell.send_to_js({"type": "command_palette", "previousWebTab": prev_web})
        return "break"

    def _select_nav_tab(self, tab_key: str):
        if tab_key in self._BUILTIN_WEB_APPS and tab_key in self._hidden_shortcuts():
            return
        if self._is_modern_web_tab(tab_key):
            self._modern_active_tab = tab_key
        if hasattr(self, "tabview") and hasattr(self.tabview, "set"):
            self.tabview.set(tab_key)
            if hasattr(self.tabview, "_segmented_button"):
                try:
                    self.tabview._segmented_button.grid_remove()
                except Exception:
                    pass
        self._update_nav_highlight(tab_key)
        self._on_tab_changed()
        self._sync_modern_layout()

    def _update_nav_highlight(self, current_tab: str):
        self._update_agent_hub_sidebar_highlight(current_tab)
        if not hasattr(self, "_nav_buttons"):
            return
        for tab_key, btn in self._nav_buttons.items():
            if tab_key == current_tab:
                btn.configure(
                    fg_color=THEME_ACCENT,
                    text_color=("#FFFFFF", "#FFFFFF"),
                    border_width=1,
                    border_color=THEME_ACCENT_HOVER
                )
            else:
                btn.configure(
                    fg_color="transparent",
                    text_color=THEME_TEXT_MUTED,
                    border_width=0
                )

    def _setup_chatgpt_tab(self):
        cg_cfg = self.config_data.get("chatgpt_browser", {})
        start_url = cg_cfg.get("start_page", "https://chatgpt.com")
        user_data_dir = cg_cfg.get("user_data_dir", "./data/chatgpt_browser_profile")
        if not os.path.isabs(user_data_dir):
            user_data_dir = str(BASE_DIR / user_data_dir)

        self.chatgpt_browser = DefrostrBrowserFrame(
            self.tab_chatgpt,
            get_mcp_url_cb=self._calculate_active_endpoint_url,
            start_url=start_url,
            profile_dir=user_data_dir,
            screenshot_cb=self._take_and_copy_screenshot,
            zen_toggle_cb=self.toggle_zen_mode,
            brand_name="ChatGPT",
            log_cb=self._log
        )
        self.tab_chatgpt.configure(fg_color=THEME_BG)
        self.chatgpt_browser.pack(fill="both", expand=True, padx=0, pady=0)

    def _setup_claude_tab(self):
        cl_cfg = self.config_data.get("claude_browser", {})
        start_url = cl_cfg.get("start_page", "https://claude.ai")
        user_data_dir = cl_cfg.get("user_data_dir", "./data/claude_browser_profile")
        if not os.path.isabs(user_data_dir):
            user_data_dir = str(BASE_DIR / user_data_dir)

        self.claude_browser = DefrostrBrowserFrame(
            self.tab_claude,
            get_mcp_url_cb=self._calculate_active_endpoint_url,
            start_url=start_url,
            profile_dir=user_data_dir,
            screenshot_cb=self._take_and_copy_screenshot,
            zen_toggle_cb=self.toggle_zen_mode,
            brand_name="Claude",
            log_cb=self._log
        )
        self.tab_claude.configure(fg_color=THEME_BG)
        self.claude_browser.pack(fill="both", expand=True, padx=0, pady=0)

    def _setup_gemini_tab(self):
        gm_cfg = self.config_data.get("gemini_browser", {})
        start_url = gm_cfg.get("start_page", "https://gemini.google.com/devmode?hl=en")
        user_data_dir = gm_cfg.get("user_data_dir", "./data/gemini_browser_profile")
        if not os.path.isabs(user_data_dir):
            user_data_dir = str(BASE_DIR / user_data_dir)
        language = gm_cfg.get("language", "en-US")

        self.gemini_browser = DefrostrBrowserFrame(
            self.tab_gemini,
            get_mcp_url_cb=self._calculate_active_endpoint_url,
            start_url=start_url,
            profile_dir=user_data_dir,
            screenshot_cb=self._take_and_copy_screenshot,
            zen_toggle_cb=self.toggle_zen_mode,
            brand_name="Gemini",
            log_cb=self._log,
            language=language
        )
        self.tab_gemini.configure(fg_color=THEME_BG)
        self.gemini_browser.pack(fill="both", expand=True, padx=0, pady=0)

    def _setup_mammouth_tab(self):
        browser_cfg = self.config_data.get("embedded_browser", {})
        start_url = browser_cfg.get("start_page", "https://mammouth.ai")
        user_data_dir = browser_cfg.get("user_data_dir", "./data/browser_profile")
        if not os.path.isabs(user_data_dir):
            user_data_dir = str(BASE_DIR / user_data_dir)

        self.mammouth_browser = DefrostrBrowserFrame(
            self.tab_mammouth,
            get_mcp_url_cb=self._calculate_active_endpoint_url,
            start_url=start_url,
            profile_dir=user_data_dir,
            screenshot_cb=self._take_and_copy_screenshot,
            zen_toggle_cb=self.toggle_zen_mode,
            brand_name="Mammouth.ai",
            log_cb=self._log
        )
        self.tab_mammouth.configure(fg_color=THEME_BG)
        self.mammouth_browser.pack(fill="both", expand=True, padx=0, pady=0)

    # ---------------------------------------------------------
    # AGENT HUB (generic self-hosted agent web UIs)
    # One tab, a dropdown of configured agents, and one lazily created WebView2 per agent
    # (each with its own isolated user_data_dir profile).
    # ---------------------------------------------------------
    def _setup_agent_hub_sidebar(self, parent):
        """Reserve a group directly below the pinned Agent Hub row."""
        self._agent_hub_sidebar = ctk.CTkFrame(parent, fg_color="transparent")
        self._agent_hub_sidebar.pack(fill="x", padx=(22, 10), after=self._nav_buttons[AGENT_HUB_TAB_KEY])
        self._agent_hub_sidebar_buttons = {}

    def _refresh_agent_hub_sidebar(self, hub: dict[str, Any]):
        panel = self.__dict__.get("_agent_hub_sidebar")
        if panel is None:
            return
        buttons = self._agent_hub_sidebar_buttons
        agents = {agent["id"]: agent for agent in hub["agents"]}
        name_counts: dict[str, int] = {}
        for agent in agents.values():
            name = agent["name"]
            name_counts[name] = name_counts.get(name, 0) + 1
        for agent_id in buttons.keys() - agents.keys():
            buttons.pop(agent_id).destroy()
        # Put new entries nearest the pinned Hub, within easy reach in the scrollable rail.
        for agent_id, agent in reversed(agents.items()):
            name = agent["name"]
            label = f"{name} ({agent_id})" if name_counts[name] > 1 else name
            kind = "Agent" if agent["type"] == "agent" else "Web App"
            if agent_id not in buttons:
                buttons[agent_id] = ctk.CTkButton(
                    panel, anchor="w", height=30, corner_radius=8,
                    font=ctk.CTkFont(size=12), fg_color="transparent",
                    hover_color=THEME_SUB_BG, text_color=THEME_TEXT_MUTED,
                    command=lambda aid=agent_id: self._open_agent_hub_sidebar_app(aid),
                )
            button = buttons[agent_id]
            button.configure(text=f"  {label} - {kind}", state="normal" if hub["enabled"] and agent["enabled"] else "disabled")
            button.pack_forget()
            button.pack(fill="x", pady=2)

    def _open_agent_hub_sidebar_app(self, agent_id: str):
        hub = self._agent_hub_config()
        agent = get_agent(hub, agent_id)
        if not hub["enabled"] or not agent or not agent["enabled"]:
            return
        self._modern_active_tab = f"agent_hub:{agent_id}"
        self._show_agent_hub_agent(agent_id, persist=True)
        self._switch_to_agent_hub_tab()
        self._sync_modern_layout()

    def _update_agent_hub_sidebar_highlight(self, current_tab: str):
        current_id = self.__dict__.get("agent_hub_current_id") if current_tab == AGENT_HUB_TAB_KEY else None
        for agent_id, button in self.__dict__.get("_agent_hub_sidebar_buttons", {}).items():
            selected = agent_id == current_id and button.cget("state") == "normal"
            button.configure(fg_color=THEME_ACCENT if selected else "transparent",
                             text_color="#FFFFFF" if selected else THEME_TEXT_MUTED)

    def _agent_hub_config(self) -> dict[str, Any]:
        """Sanitized copy of the agent_hub config section."""
        return normalize_agent_hub((self.__dict__.get("config_data") or {}).get("agent_hub"))

    def _get_agent_hub_current_agent(self, *, include_web_apps: bool = False) -> dict[str, Any] | None:
        hub = self._agent_hub_config()
        cur_id = self.__dict__.get("agent_hub_current_id") or ""
        if cur_id:
            agent = get_agent(hub, cur_id)
            if agent is not None and agent["enabled"] and (include_web_apps or agent["type"] == "agent"):
                return agent
        return get_active_agent(hub, include_web_apps=include_web_apps)

    def _agent_hub_label_map(self, *, include_web_apps: bool = True) -> dict[str, str]:
        """Dropdown label -> agent id for enabled agents (names disambiguated by id when duplicated)."""
        agents = agent_hub_enabled_agents(self._agent_hub_config(), include_web_apps=include_web_apps)
        names = [a["name"] for a in agents]
        out: dict[str, str] = {}
        for a in agents:
            label = a["name"] if names.count(a["name"]) == 1 else f"{a['name']} [{a['id']}]"
            out[label] = a["id"]
        return out

    def _agent_hub_target_options(self) -> dict[str, str]:
        """Scheduler target labels for the Agent Hub (active agent + each enabled agent)."""
        if not self._is_provider_tab_enabled("agent_hub"):
            return {}
        label_map = self._agent_hub_label_map(include_web_apps=False)
        if not label_map:
            return {}
        opts = {"🧭 Agent Hub Chat": "agent_web"}
        for label, aid in label_map.items():
            opts[f"🧭 Agent: {label}"] = f"agent_web:{aid}"
        return opts

    def _setup_agent_hub_tab(self):
        self.agent_hub_browsers: dict[str, DefrostrBrowserFrame] = {}
        self._agent_hub_frame_types: dict[str, str] = {}
        self.agent_hub_current_id = ""
        self._agent_hub_sign_in_running = False
        self.tab_agent_hub.configure(fg_color=THEME_BG)

        self.agent_hub_frame = ctk.CTkFrame(self.tab_agent_hub, fg_color=THEME_BG, corner_radius=0)
        self.agent_hub_frame.pack(fill="both", expand=True, padx=0, pady=0)

        bar = ctk.CTkFrame(self.agent_hub_frame, fg_color=THEME_HEADER_BG, corner_radius=0, border_width=1, border_color=THEME_CARD_BORDER)
        bar.pack(fill="x", padx=0, pady=0)
        ctk.CTkLabel(
            bar,
            text="🧭 Agent Hub",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(side="left", padx=(12, 8), pady=6)

        self.var_agent_hub_agent = ctk.StringVar(value="")
        self.opt_agent_hub_agent = ctk.CTkOptionMenu(
            bar,
            variable=self.var_agent_hub_agent,
            values=["(no agents configured)"],
            width=230,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG,
            command=self._on_agent_hub_agent_selected
        )
        self.opt_agent_hub_agent.pack(side="left", padx=4, pady=6)

        btn_style = dict(
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
        )
        self.btn_agent_hub_reload = ctk.CTkButton(bar, text="🔄 Reload", width=90, command=self._agent_hub_reload, **btn_style)
        self.btn_agent_hub_reload.pack(side="left", padx=4, pady=6)
        self.btn_agent_hub_sign_in = ctk.CTkButton(bar, text="🔑 Sign in", width=96, command=self._agent_hub_sign_in, **btn_style)
        self.btn_agent_hub_sign_in.pack(side="left", padx=4, pady=6)
        actions = ctk.CTkFrame(self.agent_hub_frame, fg_color=THEME_HEADER_BG, corner_radius=0)
        actions.pack(fill="x")
        ctk.CTkLabel(
            actions, text="Your chat web apps", font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
        ).pack(side="left", padx=(12, 8), pady=8)
        self.btn_agent_hub_add_app = ctk.CTkButton(
            actions, text="+ Add Agent or Web App", width=150, height=28,
            fg_color="#0F766E", hover_color="#115E59", text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"), command=self._open_agent_hub_editor,
        )
        self.btn_agent_hub_add_app.pack(side="left", padx=4, pady=8)
        self.btn_agent_hub_manage = ctk.CTkButton(
            actions, text="Manage Chat Web Apps", width=155,
            command=self._open_agent_hub_settings, **btn_style,
        )
        self.btn_agent_hub_manage.pack(side="left", padx=4, pady=8)

        self.agent_hub_hint_bar = ctk.CTkFrame(
            self.agent_hub_frame,
            corner_radius=0,
            fg_color=("#F0FDFA", "#051917"),
            border_width=1,
            border_color=("#99F6E4", "#134E4A")
        )
        btn_close_hub_hint = ctk.CTkButton(
            self.agent_hub_hint_bar,
            text="✕",
            width=24,
            height=22,
            corner_radius=6,
            fg_color="transparent",
            hover_color=("#CCFBF1", "#133A35"),
            text_color=("#115E59", "#5EEAD4"),
            font=ctk.CTkFont(size=11, weight="bold"),
            command=lambda: self.agent_hub_hint_bar.pack_forget()
        )
        btn_close_hub_hint.pack(side="right", padx=(4, 8), pady=4)
        self.lbl_agent_hub_hint = ctk.CTkLabel(
            self.agent_hub_hint_bar,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=("#115E59", "#99F6E4"),
            anchor="w",
            justify="left",
            wraplength=680,
        )
        self.lbl_agent_hub_hint.pack(side="left", fill="x", expand=True, padx=(10, 4), pady=5)
        self._hub_hint_wrap_last = 680

        def _update_hub_hint_wrap(event):
            try:
                scale = float(self.agent_hub_hint_bar._get_widget_scaling()) or 1.0
            except Exception:
                scale = 1.0
            avail_logical = max(240, int(event.width / scale) - 56)
            if abs(avail_logical - self._hub_hint_wrap_last) >= 8:
                self._hub_hint_wrap_last = avail_logical
                self.lbl_agent_hub_hint.configure(wraplength=avail_logical)

        self.agent_hub_hint_bar.bind("<Configure>", _update_hub_hint_wrap)

        self.agent_hub_container = ctk.CTkFrame(self.agent_hub_frame, fg_color=THEME_BG, corner_radius=0)
        self.agent_hub_container.pack(fill="both", expand=True, padx=0, pady=0)

        self.agent_hub_empty = ctk.CTkFrame(self.agent_hub_container, fg_color="transparent")
        ctk.CTkLabel(self.agent_hub_empty, text="🧭", font=ctk.CTkFont(size=44)).pack(pady=(0, 8))
        self.lbl_agent_hub_empty_title = ctk.CTkLabel(
            self.agent_hub_empty, text="", font=ctk.CTkFont(size=16, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
        )
        self.lbl_agent_hub_empty_title.pack()
        self.lbl_agent_hub_empty_text = ctk.CTkLabel(
            self.agent_hub_empty, text="", font=ctk.CTkFont(size=12),
            text_color=THEME_TEXT_MUTED, justify="center", wraplength=355,
        )
        self.lbl_agent_hub_empty_text.pack(pady=(4, 12))

        self._refresh_agent_hub_selector()

    def _set_agent_hub_hint(self, text: str):
        """Show (or hide, for empty text) the Agent Hub hint bar. Never pass credentials or sign-in links."""
        bar = self.__dict__.get("agent_hub_hint_bar")
        lbl = self.__dict__.get("lbl_agent_hub_hint")
        if bar is None or lbl is None:
            return
        try:
            if text:
                lbl.configure(text=text)
                container = self.__dict__.get("agent_hub_container")
                if container is not None:
                    bar.pack(fill="x", padx=0, pady=0, before=container)
                else:
                    bar.pack(fill="x", padx=0, pady=0)
            else:
                lbl.configure(text="")
                bar.pack_forget()
        except Exception:
            pass

    def _agent_hub_default_hint(self, agent: dict[str, Any]) -> str:
        parts = []
        _, _, warnings = validate_agent_url(agent.get("url", ""))
        parts.extend(f"⚠️ {w}" for w in warnings)
        if agent.get("sign_in_command"):
            parts.append(f"💡 If {agent['name']} asks you to sign in, click 🔑 Sign in to open a one-use link from its local sign-in command.")
        return "  ".join(parts)

    def _refresh_agent_hub_selector(self):
        """Sync the Agent Hub dropdown, cached browser frames and empty state with the config."""
        if "opt_agent_hub_agent" not in self.__dict__:
            return
        hub = self._agent_hub_config()
        self._refresh_agent_hub_sidebar(hub)
        label_map = self._agent_hub_label_map() if hub["enabled"] else {}
        browsers = self.__dict__.get("agent_hub_browsers") or {}
        known_ids = set(label_map.values())

        # Recreate frames when the URL/profile changes; update live selectors in place.
        for aid in list(browsers.keys()):
            agent = get_agent(hub, aid)
            if aid not in known_ids or agent is None:
                self._destroy_agent_hub_browser(aid)
                continue
            br = browsers[aid]
            if (aid not in self._agent_hub_frame_types or self._agent_hub_frame_types[aid] != agent["type"]
                    or br.start_url != agent["url"] or os.path.normcase(resolve_profile_dir(agent, BASE_DIR))
                    != os.path.normcase(str(br.profile_dir))):
                self._destroy_agent_hub_browser(aid)
                continue
            br.composer_selector = agent.get("composer_selector", "")
            br.send_selector = agent.get("send_selector", "")
            br.response_selector = agent.get("response_selector", "")

        if not label_map:
            self.agent_hub_current_id = ""
            try:
                if not hub["enabled"]:
                    title = "Agent Hub is off"
                    detail = ("Add or manage your chat web apps here. To open them, turn on Enable Agent Hub "
                              "under Manage Chat Web Apps, then save Settings.")
                elif hub["agents"]:
                    title = "No enabled chat web apps"
                    detail = "Add a chat web app or enable an existing one under Manage Chat Web Apps."
                else:
                    title = "No chat web apps yet"
                    detail = "Add your own chat web app using its HTTP or HTTPS address, including self-hosted apps."
                self.lbl_agent_hub_empty_title.configure(text=title)
                self.lbl_agent_hub_empty_text.configure(text=detail)
                self.opt_agent_hub_agent.configure(values=[title], state="disabled")
                self.opt_agent_hub_agent.set(title)
                self.btn_agent_hub_reload.configure(state="disabled")
                self.btn_agent_hub_sign_in.configure(state="disabled")
                self.agent_hub_empty.place(relx=0.5, rely=0.45, anchor="center")
            except Exception:
                pass
            self._set_agent_hub_hint("")
            return

        try:
            self.agent_hub_empty.place_forget()
            self.btn_agent_hub_reload.configure(state="normal")
            self.opt_agent_hub_agent.configure(values=list(label_map), state="normal")
        except Exception:
            pass
        current = self._get_agent_hub_current_agent(include_web_apps=True)
        if current is not None:
            self._show_agent_hub_agent(current["id"], persist=False)

    def _destroy_agent_hub_browser(self, agent_id: str):
        browsers = self.__dict__.get("agent_hub_browsers") or {}
        br = browsers.pop(agent_id, None)
        self._agent_hub_frame_types.pop(agent_id, None)
        if br is None:
            return
        try:
            br.set_tab_visible(False)
        except Exception:
            pass
        try:
            br.destroy()
        except Exception:
            pass

    def _get_agent_hub_browser(self, agent_id: str | None = None, create: bool = False):
        """Browser frame of an agent (default: current agent); created lazily when create=True."""
        browsers = self.__dict__.get("agent_hub_browsers")
        if browsers is None or not self._is_provider_tab_enabled("agent_hub"):
            return None
        agent = self._get_agent_hub_current_agent(include_web_apps=True) if not agent_id else get_agent(self._agent_hub_config(), agent_id)
        if agent is None or not agent.get("enabled", True):
            return None
        agent_id = agent["id"]
        if agent_id in browsers:
            return browsers[agent_id]
        if not create:
            return None
        container = self.__dict__.get("agent_hub_container")
        if container is None:
            return None
        br = DefrostrBrowserFrame(
            container,
            get_mcp_url_cb=self._calculate_active_endpoint_url,
            start_url=agent["url"],
            profile_dir=resolve_profile_dir(agent, BASE_DIR),
            screenshot_cb=self._take_and_copy_screenshot,
            zen_toggle_cb=self.toggle_zen_mode,
            brand_name=f"{agent['name']} (Agent Hub)",
            embedded_only=True,
            log_cb=self._log,
            composer_selector=agent.get("composer_selector", ""),
            send_selector=agent.get("send_selector", ""),
            response_selector=agent.get("response_selector", ""),
            allow_insecure_bridge_origin=(agent["type"] == "agent"),
        )
        browsers[agent_id] = br
        self._agent_hub_frame_types[agent_id] = agent["type"]
        if agent["type"] == "agent":
            self._wire_tab_bridge(br, f"agent_web:{agent_id}")
        return br

    def _show_agent_hub_agent(self, agent_id: str, persist: bool = True):
        """Make an agent the visible/current one in the hub (creating its frame lazily)."""
        hub = self._agent_hub_config()
        agent = get_agent(hub, agent_id)
        if not hub["enabled"] or agent is None or not agent.get("enabled", True):
            return
        self.agent_hub_current_id = agent["id"]
        browsers = self.__dict__.get("agent_hub_browsers") or {}
        for aid, other in browsers.items():
            if aid != agent["id"]:
                try:
                    other.set_tab_visible(False)
                    other.pack_forget()
                except Exception:
                    pass
        br = self._get_agent_hub_browser(agent["id"], create=True)
        label_map = self._agent_hub_label_map()
        for label, aid in label_map.items():
            if aid == agent["id"]:
                try:
                    self.opt_agent_hub_agent.set(label)
                except Exception:
                    pass
                break
        try:
            self.btn_agent_hub_sign_in.configure(state="normal" if agent.get("sign_in_command") else "disabled")
        except Exception:
            pass
        if br is not None:
            try:
                br.pack(fill="both", expand=True, padx=0, pady=0)
            except Exception:
                pass
            self._update_agent_hub_visibility()
        self._update_agent_hub_sidebar_highlight(self.tabview.get())
        if not self.__dict__.get("_agent_hub_sign_in_running"):
            self._set_agent_hub_hint(self._agent_hub_default_hint(agent))
        if persist:
            hub_section = (self.__dict__.get("config_data") or {}).get("agent_hub")
            if isinstance(hub_section, dict) and hub_section.get("active") != agent["id"]:
                hub_section["active"] = agent["id"]
                try:
                    save_config(self.config_data)
                except Exception as ex:
                    self._log(f"[AGENT HUB WARNING] Could not persist active agent: {type(ex).__name__}")

    def _update_agent_hub_visibility(self, hub_visible: bool | None = None):
        """Show/initialize only the current agent's WebView2 while the hub tab is visible."""
        browsers = self.__dict__.get("agent_hub_browsers") or {}
        if not browsers:
            return
        if hub_visible is None:
            try:
                hub_visible = self.tabview.get() == AGENT_HUB_TAB_KEY
            except Exception:
                hub_visible = False
        hub_visible = hub_visible and self._is_provider_tab_enabled("agent_hub")
        cur_id = self.__dict__.get("agent_hub_current_id") or ""
        for aid, br in browsers.items():
            try:
                if hub_visible and aid == cur_id:
                    br.ensure_initialized()
                    br.set_tab_visible(True)
                else:
                    br.set_tab_visible(False)
            except Exception:
                pass

    def _on_agent_hub_agent_selected(self, label: str):
        aid = self._agent_hub_label_map().get(label)
        if aid:
            self._show_agent_hub_agent(aid, persist=True)
            self.active_chat_tab_key = AGENT_HUB_TAB_KEY

    def _agent_hub_reload(self):
        br = self._get_agent_hub_browser(create=True)
        if br is None:
            self._set_agent_hub_hint("No chat web app selected. Choose an app or use Add Agent or Web App.")
            return
        if getattr(br, "is_embedded", False):
            br.reload()
        else:
            br.ensure_initialized()

    def _agent_hub_sign_in(self):
        """Run the current agent's optional sign-in command in the background and open its one-use link."""
        if not self._is_provider_tab_enabled("agent_hub"):
            return
        agent = self._get_agent_hub_current_agent(include_web_apps=True)
        if agent is not None and agent["type"] != "agent":
            return
        if agent is None:
            self._set_agent_hub_hint("No chat web app selected. Choose an app or use Add Agent or Web App.")
            return
        if not agent.get("sign_in_command"):
            self._set_agent_hub_hint(
                f"No sign-in command is configured for {agent['name']}. Sign in on the page itself, "
                "or add a sign-in command under ⚙️ Settings → 🧭 Agent Hub."
            )
            return
        if self.__dict__.get("_agent_hub_sign_in_running"):
            return
        self._agent_hub_sign_in_running = True
        try:
            self.btn_agent_hub_sign_in.configure(state="disabled", text="⏳ Signing in…")
        except Exception:
            pass
        self._set_agent_hub_hint(f"🔑 Requesting a one-use sign-in link for {agent['name']}…")
        self._log(f"[AGENT HUB] Running sign-in command for '{agent['id']}'.")
        agent_id = agent["id"]
        command = list(agent.get("sign_in_command") or [])
        agent_url = agent["url"]

        def _worker():
            try:
                res = run_sign_in_command(command, agent_url)
            except Exception as ex:  # defensive: never crash the cockpit
                res = {"ok": False, "reason": "error", "message": f"Sign-in failed ({type(ex).__name__}).", "url": None}
            self.after(0, lambda: self._finish_agent_hub_sign_in(agent_id, res))

        threading.Thread(target=_worker, daemon=True, name=f"AgentHubSignIn-{agent_id}").start()

    def _finish_agent_hub_sign_in(self, agent_id: str, result: dict[str, Any]):
        """UI-thread completion of a sign-in attempt. The link is used once and never logged or stored."""
        self._agent_hub_sign_in_running = False
        agent = get_agent(self._agent_hub_config(), agent_id)
        try:
            self.btn_agent_hub_sign_in.configure(text="🔑 Sign in", state="normal")
        except Exception:
            pass
        if not self._is_provider_tab_enabled("agent_hub") or not agent or agent["type"] != "agent" or not agent["enabled"]:
            if isinstance(result, dict):
                result["url"] = None
            self._refresh_agent_hub_selector()
            return
        name = agent["name"]
        link = result.get("url") if isinstance(result, dict) else None
        if isinstance(result, dict):
            result["url"] = None
        if not (isinstance(result, dict) and result.get("ok") and link):
            reason = result.get("reason", "error") if isinstance(result, dict) else "error"
            message = result.get("message", "Sign-in failed.") if isinstance(result, dict) else "Sign-in failed."
            self._log(f"[AGENT HUB] Sign-in for '{agent_id}' failed ({reason}).")
            self._set_agent_hub_hint(f"⚠️ {message}")
            return
        if self.__dict__.get("agent_hub_current_id") != agent_id:
            self._show_agent_hub_agent(agent_id, persist=False)
        br = self._get_agent_hub_browser(agent_id, create=True)
        opened = bool(br is not None and hasattr(br, "navigate") and br.navigate(link))
        link = None
        if opened:
            self._log(f"[AGENT HUB] Sign-in link obtained for '{agent_id}' and opened in the embedded browser.")
            self._set_agent_hub_hint(f"✅ Sign-in link obtained for {name} and opened here. It is valid once and is never stored.")
        else:
            self._log(f"[AGENT HUB] Sign-in link obtained for '{agent_id}' but the embedded browser is unavailable.")
            self._set_agent_hub_hint("⚠️ Sign-in link obtained, but the embedded browser (WebView2) is unavailable.")

    # ----- Settings: Agent Hub editor -----
    def _open_agent_hub_settings(self):
        shell = self.__dict__.get("modern_shell")
        modern_on = bool(self.config_data.get("server", {}).get("modern_ui", True))
        if shell is not None and shell.is_embedded and modern_on:
            self._modern_active_tab = "settings"
            self._sync_modern_layout()
            shell.open_view("settings", "hub")
            return
        self._select_nav_tab(self._settings_tab_key)
        group = self.agent_hub_settings_group
        scroll = group.master
        self.update_idletasks()
        canvas = getattr(scroll, "_parent_canvas", None)
        if canvas is None and hasattr(scroll, "master"):
            canvas = getattr(scroll.master, "_parent_canvas", None) or (scroll.master if hasattr(scroll.master, "yview_moveto") else None)
        if canvas is not None:
            total_h = max(scroll.winfo_reqheight(), scroll.winfo_height(), 1)
            canvas.yview_moveto(min(max(group.winfo_y() / total_h, 0.0), 1.0))

    def _setup_agent_hub_settings_group(self, parent):
        group = ctk.CTkFrame(parent, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        group.pack(fill="x", pady=6)
        self.agent_hub_settings_group = group
        ctk.CTkLabel(
            group,
            text="Agent Hub - Manage Chat Web Apps",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w", padx=15, pady=(15, 4))
        ctk.CTkLabel(
            group,
            text=(
                "Add, edit, or remove your chat web apps. Each app appears in the sidebar and has its own browser profile. "
                "Optional sign-in commands run without a shell (30 s timeout); a link opens only when its host "
                "matches the app URL and is never logged or stored. Turning off Agent Hub stops app access "
                "without hiding this section or deleting your apps."
            ),
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED,
            anchor="w",
            justify="left",
            wraplength=900
        ).pack(anchor="w", padx=15, pady=(0, 8))
        self.var_show_agent_hub_tab = ctk.BooleanVar(value=self._is_provider_tab_enabled("agent_hub"))
        ctk.CTkSwitch(
            group, text="Enable Agent Hub", variable=self.var_show_agent_hub_tab,
            progress_color="#14B8A6",
        ).pack(anchor="w", padx=15, pady=(0, 8))
        self.agent_hub_settings_list = ctk.CTkFrame(group, fg_color="transparent")
        self.agent_hub_settings_list.pack(fill="x", padx=15, pady=(0, 6))
        f_btns = ctk.CTkFrame(group, fg_color="transparent")
        f_btns.pack(fill="x", padx=15, pady=(0, 15))
        self.btn_agent_hub_add = ctk.CTkButton(
            f_btns,
            text="+ Add Agent or Web App",
            width=130,
            height=30,
            fg_color=("#0F766E", "#14B8A6"),
            hover_color=("#115E59", "#0F766E"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self._open_agent_hub_editor(None)
        )
        self.btn_agent_hub_add.pack(side="left")
        self._refresh_agent_hub_settings_list()

    def _refresh_agent_hub_settings_list(self):
        lst = self.__dict__.get("agent_hub_settings_list")
        if lst is None:
            return
        for child in list(lst.winfo_children()):
            try:
                child.destroy()
            except Exception:
                pass
        hub = self._agent_hub_config()
        if not hub["agents"]:
            ctk.CTkLabel(
                lst,
                text="No agents or web apps configured.",
                font=ctk.CTkFont(size=12),
                text_color=THEME_TEXT_MUTED
            ).pack(anchor="w", pady=2)
            return
        for agent in hub["agents"]:
            row = ctk.CTkFrame(lst, fg_color=THEME_SUB_BG, corner_radius=6)
            row.pack(fill="x", pady=2)
            kind_label = "Agent" if agent.get("type", "agent") == "agent" else "Web App"
            state = "" if agent.get("enabled", True) else "  (disabled)"
            active = "  ★ active" if agent["id"] == hub["active"] else ""
            extras = []
            if agent.get("sign_in_command"):
                extras.append("sign-in command")
            if agent.get("composer_selector") or agent.get("send_selector"):
                extras.append("custom selectors")
            extra_txt = f"  ·  {', '.join(extras)}" if extras else ""
            ctk.CTkLabel(
                row,
                text=f"{agent['name']}  [{kind_label}]  [{agent['id']}]  —  {agent['url']}{extra_txt}{state}{active}",
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=THEME_TEXT_PRIMARY,
                anchor="w"
            ).pack(side="left", fill="x", expand=True, padx=10, pady=5)
            ctk.CTkButton(
                row, text="🗑 Remove", width=86, height=26,
                fg_color=THEME_BTN_SEC_BG, hover_color=("#FEE2E2", "#4C1D1D"), text_color=THEME_TEXT_PRIMARY,
                border_width=1, border_color=THEME_BTN_SEC_BORDER,
                command=lambda aid=agent["id"]: self._confirm_remove_agent_hub_entry(aid)
            ).pack(side="right", padx=(4, 8), pady=4)
            ctk.CTkButton(
                row, text="✏️ Edit", width=70, height=26,
                fg_color=THEME_BTN_SEC_BG, hover_color=THEME_BTN_SEC_HOVER, text_color=THEME_TEXT_PRIMARY,
                border_width=1, border_color=THEME_BTN_SEC_BORDER,
                command=lambda aid=agent["id"]: self._open_agent_hub_editor(aid)
            ).pack(side="right", padx=4, pady=4)

    def _save_agent_hub_entry(self, entry: dict[str, Any], original_id: str | None = None) -> tuple[bool, str, list[str]]:
        """Validate + persist one agent entry. Returns (ok, error, warnings)."""
        raw_hub = (self.__dict__.get("config_data") or {}).get("agent_hub")
        raw_hub = raw_hub if isinstance(raw_hub, dict) else {}
        new_hub, err, warnings = upsert_agent(raw_hub, entry, original_id=original_id)
        if new_hub is None:
            return False, err, []
        if not save_config({**self.config_data, "agent_hub": new_hub}):
            return False, "Could not save configuration.", []
        self.config_data["agent_hub"] = new_hub
        orig = str(original_id or "").strip().lower()
        new_id = str(entry.get("id") or "").strip().lower()
        if orig and new_id and orig != new_id:
            self._destroy_agent_hub_browser(orig)
            if self.__dict__.get("agent_hub_current_id") == orig:
                self.agent_hub_current_id = new_id
        self._refresh_agent_hub_settings_list()
        self._refresh_agent_hub_selector()
        self._apply_provider_tab_visibility()
        self._log(f"[AGENT HUB] Saved agent '{new_id or orig}'.")
        return True, "", warnings

    def _remove_agent_hub_entry(self, agent_id: str) -> bool:
        raw_hub = (self.__dict__.get("config_data") or {}).get("agent_hub")
        if not isinstance(raw_hub, dict):
            return False
        new_hub = remove_agent(raw_hub, agent_id)
        if not save_config({**self.config_data, "agent_hub": new_hub}):
            self._log("[AGENT HUB WARNING] Could not save configuration.")
            return False
        self.config_data["agent_hub"] = new_hub
        self._destroy_agent_hub_browser(agent_id)
        if self.__dict__.get("agent_hub_current_id") == agent_id:
            self.agent_hub_current_id = ""
        self._refresh_agent_hub_settings_list()
        self._refresh_agent_hub_selector()
        self._apply_provider_tab_visibility()
        self._log(f"[AGENT HUB] Removed agent '{agent_id}' (its browser profile folder was kept on disk).")
        return True

    def _confirm_remove_agent_hub_entry(self, agent_id: str):
        if messagebox.askyesno(
            "Remove Agent",
            f"Remove agent '{agent_id}' from the Agent Hub?\n\nIts browser profile folder (logins, cookies) stays on disk.",
            parent=self,
        ):
            if not self._remove_agent_hub_entry(agent_id):
                messagebox.showerror("Agent Hub", "Could not remove the chat web app.", parent=self)

    def _open_agent_hub_editor(self, agent_id: str | None = None):
        """Modal dialog to add or edit an Agent Hub entry."""
        existing = get_agent(self._agent_hub_config(), agent_id) if agent_id else None
        dlg = ctk.CTkToplevel(self)
        dlg.title("Edit Agent or Web App" if existing else "Add Agent or Web App")
        fit_window_to_screen(dlg, 640, 640, min_width=420, min_height=300, anchor=self)
        try:
            dlg.transient(self)
            dlg.grab_set()
        except Exception:
            pass
        self.agent_hub_editor_dialog = dlg
        content = ctk.CTkScrollableFrame(dlg, fg_color="transparent", corner_radius=0)
        content.pack(fill="both", expand=True, padx=12, pady=10)
        dlg.body = content
        ctk.CTkLabel(
            content,
            text="Edit Agent or Web App" if existing else "Add Agent or Web App",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 10))

        def _row(label: str, placeholder: str, value: str = "") -> ctk.CTkEntry:
            ctk.CTkLabel(content, text=label, font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w")
            ent = ctk.CTkEntry(content, placeholder_text=placeholder, width=600)
            if value:
                ent.insert(0, value)
            ent.pack(fill="x", pady=(2, 8))
            return ent

        ent_name = _row("Display name:", "e.g. My Chat App", existing["name"] if existing else "")
        ent_url = _row("Chat web app URL (HTTP or HTTPS):", "e.g. https://chat.example.com/", existing["url"] if existing else "")
        ent_id = _row("ID (optional; generated from the name):", "auto from name", existing["id"] if existing else "")
        kind_labels = {"Agent": "agent", "Web App": "web_app"}
        var_kind = ctk.StringVar(value="Agent" if existing and existing["type"] == "agent" else "Web App")
        ctk.CTkLabel(content, text="Type:").pack(anchor="w")
        kind_picker = ctk.CTkOptionMenu(content, values=list(kind_labels), variable=var_kind)
        kind_picker.pack(anchor="w", pady=(2, 4))
        ctk.CTkLabel(content, text="Web App: browse only. Agent: optional sign-in and automation.",
                     text_color=THEME_TEXT_MUTED, wraplength=355, justify="left").pack(anchor="w", pady=(0, 8))
        ent_cmd = _row(
            "Sign-in command (optional; run without a shell; first link with the same host is opened):",
            "e.g. mytool login --print-link",
            format_sign_in_command(existing.get("sign_in_command")) if existing else "",
        )
        ent_composer = _row("Composer CSS selector (optional):", "e.g. textarea#prompt", existing.get("composer_selector", "") if existing else "")
        ent_send = _row("Send button CSS selector (optional):", "e.g. button[type=submit]", existing.get("send_selector", "") if existing else "")
        ent_response = _row("Answer message CSS selector (optional, used to read answers back):", "e.g. div.assistant-message", existing.get("response_selector", "") if existing else "")
        def _sync_kind(label):
            state = "normal" if kind_labels[label] == "agent" else "disabled"
            for field in (ent_cmd, ent_composer, ent_send, ent_response):
                field.configure(state=state)

        kind_picker.configure(command=_sync_kind)
        _sync_kind(var_kind.get())
        var_enabled = ctk.BooleanVar(value=bool(existing.get("enabled", True)) if existing else True)
        ctk.CTkCheckBox(content, text="Enabled", variable=var_enabled).pack(anchor="w", pady=(2, 10))

        def _submit():
            name = ent_name.get().strip()
            new_id = ent_id.get().strip().lower() or slugify_agent_id(name)
            entry = {
                "id": new_id,
                "name": name or new_id,
                "url": ent_url.get().strip(),
                "type": kind_labels[var_kind.get()],
                "enabled": bool(var_enabled.get()),
                "sign_in_command": ent_cmd.get().strip(),
                "composer_selector": ent_composer.get().strip(),
                "send_selector": ent_send.get().strip(),
                "response_selector": ent_response.get().strip(),
            }
            if existing and existing["id"] == new_id:
                entry["user_data_dir"] = existing.get("user_data_dir", "")
            ok, err, warnings = self._save_agent_hub_entry(entry, original_id=existing["id"] if existing else None)
            if not ok:
                messagebox.showerror("Agent Hub", err, parent=dlg)
                return
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()
            if warnings:
                messagebox.showwarning("Agent Hub", "Saved with warnings:\n\n" + "\n".join(warnings), parent=self)

        btns = ctk.CTkFrame(content, fg_color="transparent")
        btns.pack(fill="x")
        ctk.CTkButton(btns, text="💾 Save", width=120, command=_submit,
                      fg_color=("#0F766E", "#14B8A6"), hover_color=("#115E59", "#0F766E"), text_color="#FFFFFF",
                      font=ctk.CTkFont(weight="bold")).pack(side="right")
        ctk.CTkButton(btns, text="Cancel", width=100, command=dlg.destroy,
                      fg_color=THEME_BTN_SEC_BG, hover_color=THEME_BTN_SEC_HOVER, text_color=THEME_TEXT_PRIMARY,
                      border_width=1, border_color=THEME_BTN_SEC_BORDER).pack(side="right", padx=8)
        return dlg

    def _provider_specs(self) -> list[tuple[str, str, str, str, str, str]]:
        """Canonical provider tab definitions: (key, tab_key, opt_label, browser_attr, top_btn_attr, dash_btn_attr)."""
        return [
            ("agent_hub", AGENT_HUB_TAB_KEY, "Agent Hub", "agent_hub_frame", "btn_open_agent_hub", "btn_open_agent_hub_dash"),
            ("chatgpt", "🤖 ChatGPT Web", "ChatGPT Web", "chatgpt_browser", "btn_open_chatgpt", "btn_open_chatgpt_dash"),
            ("claude", "🟠 Claude Web", "Claude Web", "claude_browser", "btn_open_claude", "btn_open_claude_dash"),
            ("gemini", "✨ Gemini Web", "Gemini Web", "gemini_browser", "btn_open_gemini", "btn_open_gemini_dash"),
            ("mammouth", "💬 Mammouth AI Web", "Mammouth AI Web", "mammouth_browser", "btn_open_mammouth", "btn_open_mammouth_dash"),
        ]

    def _is_provider_tab_enabled(self, provider_key: str) -> bool:
        cfg = self.__dict__.get("config_data") or {}
        if provider_key == "chatgpt":
            return bool(cfg.get("chatgpt_browser", {}).get("enabled", True))
        if provider_key == "claude":
            return bool(cfg.get("claude_browser", {}).get("enabled", True))
        if provider_key == "gemini":
            return bool(cfg.get("gemini_browser", {}).get("enabled", True))
        if provider_key == "mammouth":
            return bool(cfg.get("embedded_browser", {}).get("mammouth_enabled", True))
        if provider_key == "agent_hub":
            return bool((cfg.get("agent_hub") or {}).get("enabled", False))
        return True

    def _apply_provider_tab_visibility(self):
        """Update provider shortcuts and chat defaults; keep Agent Hub navigation pinned."""
        specs = self._provider_specs()
        enabled_keys = [k for k, *_ in specs if self._is_provider_tab_enabled(k)]

        # 1. Sidebar navigation buttons
        nav_btns = self.__dict__.get("_nav_buttons")
        if isinstance(nav_btns, dict):
            for p_key, tab_key, _, _, _, _ in specs:
                if p_key == "agent_hub":
                    continue  # Keep the pinned row in its original position.
                btn = nav_btns.get(tab_key)
                if btn is not None:
                    try:
                        btn.pack_forget()
                    except Exception:
                        pass
            builtin_anchor = next(
                (nav_btns[k] for k in self._BUILTIN_WEB_APPS if nav_btns.get(k) is not None and nav_btns[k].winfo_manager() == "pack"),
                None,
            )
            for p_key, tab_key, _, _, _, _ in specs:
                if p_key != "agent_hub" and p_key in enabled_keys:
                    btn = nav_btns.get(tab_key)
                    if btn is not None:
                        try:
                            btn.pack(fill="x", padx=10, pady=2, **({"before": builtin_anchor} if builtin_anchor is not None else {}))
                        except Exception:
                            pass

        # 2. Top header quick buttons
        theme_box = self.__dict__.get("theme_box")
        for _, _, _, _, top_attr, _ in specs:
            btn = self.__dict__.get(top_attr)
            if btn is not None:
                try:
                    btn.pack_forget()
                except Exception:
                    pass
        for p_key, _, _, _, top_attr, _ in specs:
            if p_key == "agent_hub" or p_key in enabled_keys:
                btn = self.__dict__.get(top_attr)
                if btn is not None:
                    try:
                        pad = (0, 8) if p_key == "mammouth" else (0, 5)
                        if theme_box is not None:
                            btn.pack(side="left", padx=pad, before=theme_box)
                        else:
                            btn.pack(side="left", padx=pad)
                    except Exception:
                        pass

        # 3. Dashboard quick launch buttons
        dash_anchor = self.__dict__.get("btn_dash_screen")
        for _, _, _, _, _, dash_attr in specs:
            btn = self.__dict__.get(dash_attr)
            if btn is not None:
                try:
                    btn.pack_forget()
                except Exception:
                    pass
        for p_key, _, _, _, _, dash_attr in specs:
            if p_key == "agent_hub" or p_key in enabled_keys:
                btn = self.__dict__.get(dash_attr)
                if btn is not None:
                    try:
                        pad = (0, 8) if p_key == "mammouth" else (0, 6)
                        if dash_anchor is not None:
                            btn.pack(side="left", padx=pad, before=dash_anchor)
                        else:
                            btn.pack(side="left", padx=pad)
                    except Exception:
                        pass

        # 4. Dashboard Hero connector URL copy buttons
        url_btn_map = {
            "chatgpt": self.__dict__.get("btn_copy_chatgpt_url"),
            "claude": self.__dict__.get("btn_copy_claude_url"),
            "gemini": self.__dict__.get("btn_copy_gemini_url"),
        }
        for btn in url_btn_map.values():
            if btn is not None:
                try:
                    btn.pack_forget()
                except Exception:
                    pass
        for p_key in ("chatgpt", "claude", "gemini"):
            if p_key in enabled_keys and url_btn_map.get(p_key) is not None:
                try:
                    url_btn_map[p_key].pack(side="left", padx=3)
                except Exception:
                    pass

        # 5. Update Default Chat Tab dropdown options & active tab fallback
        enabled_opt_labels = [opt for p_key, _, opt, _, _, _ in specs if p_key in enabled_keys]
        opt_menu = self.__dict__.get("opt_default_chat_tab")
        if opt_menu is not None and enabled_opt_labels:
            try:
                opt_menu.configure(values=enabled_opt_labels)
                if opt_menu.get() not in enabled_opt_labels:
                    opt_menu.set(enabled_opt_labels[0])
            except Exception:
                pass

        enabled_tab_keys = [tab_k for p_key, tab_k, _, _, _, _ in specs if p_key in enabled_keys]
        if enabled_tab_keys and self.__dict__.get("active_chat_tab_key") not in enabled_tab_keys:
            self.active_chat_tab_key = enabled_tab_keys[0]

        tabview = self.__dict__.get("tabview")
        if tabview is not None:
            try:
                cur_tab = tabview.get()
                all_chat_tabs = {tab_k for _, tab_k, _, _, _, _ in specs}
                if cur_tab != AGENT_HUB_TAB_KEY and cur_tab in all_chat_tabs and cur_tab not in enabled_tab_keys:
                    self._select_nav_tab("📊 Dashboard & Live Console")
            except Exception:
                pass

    def _get_active_chat_tab_key(self) -> str:
        key = self.__dict__.get("active_chat_tab_key")
        tab_browser_map = {
            AGENT_HUB_TAB_KEY: ("agent_hub", "agent_hub_frame"),
            "🤖 ChatGPT Web": ("chatgpt", "chatgpt_browser"),
            "🟠 Claude Web": ("claude", "claude_browser"),
            "✨ Gemini Web": ("gemini", "gemini_browser"),
            "💬 Mammouth AI Web": ("mammouth", "mammouth_browser"),
        }

        def _usable(p_key: str, attr_name: str) -> bool:
            if attr_name not in self.__dict__ or not self._is_provider_tab_enabled(p_key):
                return False
            if p_key == "agent_hub":
                return self._get_agent_hub_current_agent() is not None
            return True

        if key in self._BUILTIN_WEB_APPS and key not in self._hidden_shortcuts() and "_builtin_web_app_tabs" in self.__dict__:
            return key
        if key in tab_browser_map:
            p_key, attr_name = tab_browser_map[key]
            if _usable(p_key, attr_name):
                return key
        for tab_k, (p_key, attr_name) in tab_browser_map.items():
            if _usable(p_key, attr_name):
                return tab_k
        for tab_k, (_, attr_name) in tab_browser_map.items():
            if attr_name in self.__dict__:
                return tab_k
        return "💬 Mammouth AI Web"

    def _get_active_chat_browser(self):
        tab_key = self._get_active_chat_tab_key()
        if tab_key == "🤖 ChatGPT Web" and "chatgpt_browser" in self.__dict__:
            return self.__dict__.get("chatgpt_browser")
        if tab_key == "🟠 Claude Web" and "claude_browser" in self.__dict__:
            return self.__dict__.get("claude_browser")
        if tab_key == "✨ Gemini Web" and "gemini_browser" in self.__dict__:
            return self.__dict__.get("gemini_browser")
        if tab_key == AGENT_HUB_TAB_KEY and "agent_hub_frame" in self.__dict__:
            return self._get_agent_hub_browser(create=True)
        if tab_key in self._BUILTIN_WEB_APPS and "_builtin_web_app_tabs" in self.__dict__:
            self._update_builtin_web_apps(tab_key)
            return (self.__dict__.get("_builtin_web_app_frames") or {}).get(tab_key)
        return self.__dict__.get("mammouth_browser")

    def toggle_zen_mode(self, enable: bool | None = None):
        """Toggle Zen / Chat-First Mode: collapse navigation rail and give 100% viewport to active AI chat."""
        if enable is None:
            self.zen_mode_active = not self.zen_mode_active
        else:
            self.zen_mode_active = bool(enable)

        active_tab_key = self._get_active_chat_tab_key()
        active_browser = self._get_active_chat_browser()

        if self.zen_mode_active:
            if self.sidebar_visible:
                if "sidebar" in self.__dict__ and self.sidebar:
                    self.sidebar.pack_forget()
                self.sidebar_visible = False
                if "btn_toggle_sidebar" in self.__dict__ and self.btn_toggle_sidebar:
                    self.btn_toggle_sidebar.configure(text="☰")
            self._select_nav_tab(active_tab_key)
            if "btn_zen_header" in self.__dict__ and self.btn_zen_header:
                self.btn_zen_header.configure(
                    text="🧘 Normal",
                    fg_color=THEME_ACCENT,
                    hover_color=THEME_ACCENT_HOVER,
                    text_color="#FFFFFF",
                    border_color=THEME_ACCENT_HOVER
                )
            if active_browser and hasattr(active_browser, "set_zen_state"):
                active_browser.set_zen_state(True)
            self._log(f"[ZEN MODE] Activated Chat-First Zen Mode ({active_tab_key}, Sidebar collapsed).")
        else:
            if not self.sidebar_visible:
                if "sidebar" in self.__dict__ and "content_area" in self.__dict__:
                    self.sidebar.pack(side="left", fill="y", before=self.content_area)
                self.sidebar_visible = True
                if "btn_toggle_sidebar" in self.__dict__ and self.btn_toggle_sidebar:
                    self.btn_toggle_sidebar.configure(text="◀")
            if "btn_zen_header" in self.__dict__ and self.btn_zen_header:
                self.btn_zen_header.configure(
                    text="🧘 Zen",
                    fg_color=THEME_BTN_SEC_BG,
                    hover_color=THEME_BTN_SEC_HOVER,
                    text_color=THEME_TEXT_PRIMARY,
                    border_color=THEME_BTN_SEC_BORDER
                )
            hub_browsers = list((self.__dict__.get("agent_hub_browsers") or {}).values())
            builtin_browsers = list((self.__dict__.get("_builtin_web_app_frames") or {}).values())
            for br in (self.__dict__.get("chatgpt_browser"), self.__dict__.get("claude_browser"), self.__dict__.get("gemini_browser"), self.__dict__.get("mammouth_browser"), *hub_browsers, *builtin_browsers):
                if br and hasattr(br, "set_zen_state"):
                    br.set_zen_state(False)
            self._log("[ZEN MODE] Deactivated Zen Mode (Standard Cockpit layout restored).")
        self._sync_modern_layout()

    def _init_global_hotkey(self):
        """Initialize global hotkeys (Cockpit summon, Screen Copilot, Smart Clipboard) using Win32 RegisterHotKey."""
        srv_cfg = self.config_data.get("server", {})

        # 1. Cockpit summon hotkey (default: Ctrl+Shift+M, ID: 2001)
        if srv_cfg.get("global_hotkey_enabled", True):
            hotkey_spec = srv_cfg.get("global_hotkey", "Ctrl+Shift+M")
            try:
                parts = [p.strip() for p in hotkey_spec.split("+")]
                key = parts[-1] if parts else "M"
                mods = "+".join(parts[:-1]) if len(parts) > 1 else "Ctrl+Shift"
                ok = register_global_hotkey(
                    lambda: self.after(0, self._on_global_hotkey_summon),
                    key=key,
                    modifiers=mods,
                    hotkey_id=2001
                )
                if ok:
                    self._log(f"[QUICK-LAUNCHER] Global summon hotkey active: {hotkey_spec} (ID: 2001)")
                else:
                    self._log(f"[QUICK-LAUNCHER] Global hotkey {hotkey_spec} not bound (may conflict or non-Windows).")
            except Exception as e:
                self._log(f"[QUICK-LAUNCHER] Hotkey registration error: {e}")

        # 2. Multimodal Screen & Window Copilot hotkey (default: Ctrl+Shift+Space, ID: 2002)
        if srv_cfg.get("screen_copilot_hotkey_enabled", True):
            copilot_spec = srv_cfg.get("screen_copilot_hotkey", "Ctrl+Shift+Space")
            try:
                parts = [p.strip() for p in copilot_spec.split("+")]
                key = parts[-1] if parts else "SPACE"
                mods = "+".join(parts[:-1]) if len(parts) > 1 else "Ctrl+Shift"
                ok = register_global_hotkey(
                    self._on_screen_copilot_hotkey,
                    key=key,
                    modifiers=mods,
                    hotkey_id=2002
                )
                if ok:
                    self._log(f"[COPILOT] Screen Copilot global hotkey active: {copilot_spec} (ID: 2002)")
            except Exception as e:
                self._log(f"[COPILOT] Copilot hotkey registration error: {e}")

        # 3. Smart Clipboard AI hotkey (default: Ctrl+Shift+K, ID: 2003)
        if srv_cfg.get("smart_clipboard_hotkey_enabled", True):
            clip_spec = srv_cfg.get("smart_clipboard_hotkey", "Ctrl+Shift+K")
            try:
                parts = [p.strip() for p in clip_spec.split("+")]
                key = parts[-1] if parts else "K"
                mods = "+".join(parts[:-1]) if len(parts) > 1 else "Ctrl+Shift"
                ok = register_global_hotkey(
                    lambda: self.after(0, self._on_smart_clipboard_hotkey),
                    key=key,
                    modifiers=mods,
                    hotkey_id=2003
                )
                if ok:
                    self._log(f"[SMART CLIPBOARD] Global hotkey active: {clip_spec} (ID: 2003)")
            except Exception as e:
                self._log(f"[SMART CLIPBOARD] Hotkey registration error: {e}")

    def _summon_cockpit_to_foreground(self):
        """Summon and activate the Defrostr Cockpit window to the foreground."""
        try:
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = self.winfo_id()
            top_hwnd = user32.GetParent(hwnd) or hwnd
            self.deiconify()
            self.lift()
            self.focus_force()
            user32.ShowWindow(top_hwnd, 9)  # SW_RESTORE
            user32.SetForegroundWindow(top_hwnd)
            self._select_nav_tab(self._get_active_chat_tab_key())
        except Exception as e:
            self._log(f"[SUMMON] Error bringing window to front: {e}")

    def show_toast(self, title: str, message: str, duration_ms: int = 3500):
        """Display an elegant non-blocking toast banner inside the cockpit."""
        try:
            if hasattr(self, "_active_toast") and self._active_toast:
                try:
                    self._active_toast.destroy()
                except Exception:
                    pass
                self._active_toast = None

            toast = ctk.CTkFrame(
                self,
                fg_color=("#1E293B", "#0F172A"),
                border_width=1,
                border_color=THEME_ACCENT,
                corner_radius=8
            )
            self._active_toast = toast
            toast.place(relx=0.98, rely=0.07, anchor="ne")
            toast.lift()

            content = ctk.CTkFrame(toast, fg_color="transparent")
            content.pack(padx=14, pady=8)

            lbl_t = ctk.CTkLabel(
                content,
                text=title,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=THEME_ACCENT
            )
            lbl_t.pack(anchor="w")

            lbl_m = ctk.CTkLabel(
                content,
                text=message[:120],
                font=ctk.CTkFont(size=11),
                text_color="#F8FAFC"
            )
            lbl_m.pack(anchor="w")

            def _dismiss(*args):
                if hasattr(self, "_active_toast") and self._active_toast == toast:
                    try:
                        toast.destroy()
                    except Exception:
                        pass
                    self._active_toast = None

            toast.bind("<Button-1>", _dismiss)
            content.bind("<Button-1>", _dismiss)
            lbl_t.bind("<Button-1>", _dismiss)
            lbl_m.bind("<Button-1>", _dismiss)
            self.after(duration_ms, _dismiss)
        except Exception as e:
            self._log(f"[TOAST] Notification display error: {e}")

    def _on_screen_copilot_hotkey(self):
        """Handle Multimodal Screen Copilot hotkey (Ctrl+Shift+Space).
        Captures the active foreground window BEFORE summoning Defroster,
        copies image to clipboard, and bridges to Mammouth AI chat."""
        threading.Thread(target=self._capture_active_window_copilot_async, daemon=True, name="ScreenCopilotWorker").start()

    def _capture_active_window_copilot_async(self):
        try:
            from modules.screen_capture import screen_capture_active_window_local, copy_image_to_clipboard
            res = screen_capture_active_window_local(save_to_workspace=True, include_metadata=True)
            saved_p = res.get("saved_path") if isinstance(res, dict) else None
            win_title = res.get("window_title", "Active Window") if isinstance(res, dict) else "Active Window"
            proc_name = res.get("process_name", "") if isinstance(res, dict) else ""

            if saved_p and os.path.exists(saved_p):
                copy_image_to_clipboard(saved_p)
                self.after(0, lambda: self._on_screen_copilot_completed(win_title, proc_name, saved_p))
            else:
                self.after(0, lambda: self._log(f"[COPILOT ERROR] Window capture returned: {res}"))
        except Exception as ex:
            self.after(0, lambda ex=ex: self._log(f"[COPILOT ERROR] Screen copilot error: {ex}"))

    def _on_screen_copilot_completed(self, win_title: str, proc_name: str, saved_path: str):
        disp_proc = f" ({proc_name})" if proc_name else ""
        self._log(f"[COPILOT] Captured active window '{win_title}'{disp_proc} -> {saved_path}")
        self.show_toast("📸 Screen Copilot", f"Captured '{win_title[:35]}'{disp_proc} — In clipboard & Chat ready!")

        # Summon window to front and focus active chat (ChatGPT or Mammouth)
        self._summon_cockpit_to_foreground()
        active_browser = self._get_active_chat_browser()
        if active_browser and hasattr(active_browser, "focus_and_paste"):
            active_browser.focus_and_paste(delay_ms=100)

    def _on_smart_clipboard_hotkey(self):
        """Handle Smart Clipboard hotkey (Ctrl+Shift+K).
        Reads Unicode clipboard text, shows toast feedback, summons Cockpit, and focuses chat."""
        try:
            from modules.smart_clipboard import get_clipboard_text
            clip_text = get_clipboard_text()
            char_count = len(clip_text)
            self._log(f"[SMART CLIPBOARD] Quick-Action summon via Ctrl+Shift+K ({char_count} chars).")
            if char_count > 0:
                snippet = (clip_text[:50] + "...") if len(clip_text) > 50 else clip_text
                snippet = snippet.replace("\n", " ").replace("\r", "")
                self.show_toast("📋 Smart Clipboard", f"Loaded {char_count} chars: '{snippet}'")
            else:
                self.show_toast("📋 Smart Clipboard", "Clipboard is currently empty.")

            self._summon_cockpit_to_foreground()
            active_browser = self._get_active_chat_browser()
            if active_browser and hasattr(active_browser, "focus_and_paste"):
                active_browser.focus_and_paste(delay_ms=100)
        except Exception as ex:
            self._log(f"[SMART CLIPBOARD ERROR] Hotkey execution error: {ex}")

    def _on_global_hotkey_summon(self):
        """Handle global hotkey trigger: summon Cockpit to front and focus active chat prompt."""
        try:
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = self.winfo_id()
            top_hwnd = user32.GetParent(hwnd) or hwnd
            is_fg = (user32.GetForegroundWindow() == top_hwnd)
            is_iconified = (self.state() == "iconic")

            # If already frontmost and active: toggle minimize
            if is_fg and not is_iconified:
                self.iconify()
                return

            # Otherwise, summon window to front
            self._summon_cockpit_to_foreground()
            active_browser = self._get_active_chat_browser()
            if active_browser and hasattr(active_browser, "focus_and_paste"):
                active_browser.focus_and_paste(delay_ms=100)
        except Exception as ex:
            self._log(f"[QUICK-LAUNCHER] Error summoning window: {ex}")

    def _on_quota_updated(self, payload: dict[str, Any] | None):
        pass

    def _on_quota_manual_refresh(self):
        pass

    def _schedule_quota_refresh_loop(self):
        pass

    def _take_and_copy_screenshot(self) -> str | None:
        try:
            # User-initiated capture: the click is the consent. Does NOT open the gate for MCP clients.
            from modules.screen_capture import screen_capture_local, copy_image_to_clipboard
            res = screen_capture_local(monitor=1, save_to_workspace=True)
            saved_p = res.get("saved_path") if isinstance(res, dict) else None
            if saved_p and os.path.exists(saved_p):
                copy_image_to_clipboard(saved_p)
                self._log(f"[VISION] Screenshot captured: {saved_p} (In Clipboard for Ctrl+V)")
                return saved_p
            else:
                self._log(f"[VISION ERROR] Screenshot capture failed: {res}")
                return None
        except Exception as e:
            self._log(f"[VISION ERROR] Screenshot error: {e}")
            return None

    def _update_screen_target_button_label(self):
        try:
            from modules.screen_capture import screen_get_tracked_window
            info = screen_get_tracked_window()
            mode = info.get("mode", "auto")
            if mode == "window" and info.get("is_valid"):
                proc = info.get("process_name") or ""
                title = info.get("title") or ""
                clean_name = proc.replace(".exe", "").capitalize() if proc else title[:12]
                disp = (clean_name[:11] + "…") if len(clean_name) > 12 else clean_name
                label_text = f"🎯 {disp} ▾"
            elif mode == "monitor":
                label_text = "🖥️ Screen ▾"
            elif mode == "snip":
                label_text = "✂️ Snip ▾"
            else:
                label_text = "🎯 Target: Auto ▾"

            if hasattr(self, "btn_screen_target") and self.btn_screen_target:
                self.btn_screen_target.configure(text=label_text)
        except Exception:
            pass

    def _set_screen_target(self, target_spec: Any):
        try:
            from modules.screen_capture import screen_set_tracked_window
            res = screen_set_tracked_window(target_spec)
            self._update_screen_target_button_label()
            msg = res.get("message", "Target updated.")
            self._log(f"[VISION] {msg}")
            self.show_toast("🎯 Screen Target", msg)
        except Exception as e:
            self._log(f"[VISION ERROR] Error setting target window: {e}")

    def _show_screen_target_menu(self, event=None):
        try:
            from modules.screen_capture import screen_list_windows, screen_get_tracked_window
            cur_info = screen_get_tracked_window()
            cur_mode = cur_info.get("mode", "auto")
            cur_hwnd = cur_info.get("hwnd")

            menu = tk.Menu(self, tearoff=0, bg="#1E293B", fg="#F8FAFC", activebackground="#38BDF8", activeforeground="#0F172A", font=("Segoe UI", 9))

            # Preset targets
            chk_auto = "✓ " if cur_mode == "auto" else "   "
            chk_snip = "✓ " if cur_mode == "snip" else "   "
            chk_screen = "✓ " if cur_mode == "monitor" else "   "

            menu.add_command(
                label=f"{chk_auto}⚡ Auto (Smart Active App - excludes Defrostr)",
                command=lambda: self._set_screen_target("auto")
            )
            menu.add_command(
                label=f"{chk_snip}✂️ Snipping Tool (Interactive Area Snip)",
                command=lambda: self._set_screen_target("snip")
            )
            menu.add_command(
                label=f"{chk_screen}🖥️ Entire Screen / Monitor 1",
                command=lambda: self._set_screen_target("monitor")
            )
            menu.add_separator()

            # Active Windows list
            open_wins = screen_list_windows(include_minimized=False, include_system=False, exclude_self=True)
            if open_wins:
                menu.add_command(label="--- Select Application to Track ---", state="disabled")
                for w in open_wins[:15]:
                    h = w["hwnd"]
                    proc = w.get("process_name", "")
                    title = w.get("title", "Window")
                    clean_title = (title[:38] + "…") if len(title) > 40 else title
                    is_this_tracked = (cur_mode == "window" and cur_hwnd == h)
                    chk = "✓ " if is_this_tracked else "   "
                    lbl = f"{chk}💻 {proc} — {clean_title}"
                    menu.add_command(label=lbl, command=lambda hwnd_val=h: self._set_screen_target(hwnd_val))
            else:
                menu.add_command(label="(No other open desktop applications detected)", state="disabled")

            menu.add_separator()
            menu.add_command(
                label="🔄 Refresh Open Windows",
                command=lambda: self.after(50, self._show_screen_target_menu)
            )

            self._screen_target_menu = menu
            if event and hasattr(event, "x_root") and hasattr(event, "y_root"):
                menu.tk_popup(event.x_root, event.y_root)
            elif hasattr(self, "btn_screen_target"):
                x = self.btn_screen_target.winfo_rootx()
                y = self.btn_screen_target.winfo_rooty() + self.btn_screen_target.winfo_height()
                menu.tk_popup(x, y)
            else:
                menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        except Exception as e:
            self._log(f"[ERROR] Could not display screen target menu: {e}")

    def _take_and_copy_screenshot_ui(self):
        """Take screenshot based on selected tracking target (window, monitor, or snipping tool),
        copies image to clipboard, and automatically pastes it into Mammouth AI Web chat."""
        from modules.screen_capture import screen_get_tracked_window
        target_info = screen_get_tracked_window()
        mode = target_info.get("mode", "auto")

        # If interactive snipping tool is selected
        if mode == "snip":
            self._run_snipping_tool_flow()
            return

        # If full monitor is selected
        if mode == "monitor":
            if hasattr(self, "btn_header_screen"):
                self.btn_header_screen.configure(text="📸 Capturing screen...", fg_color="#0284C7")
            saved = self._take_and_copy_screenshot()
            if saved and hasattr(self, "btn_header_screen"):
                self.btn_header_screen.configure(text="✓ In Clipboard & Chat!", fg_color="#10B981")
                self.after(3000, lambda: self.btn_header_screen.configure(text="📸 Screenshot (Ctrl+V)", fg_color=THEME_BTN_SEC_BG))
                self._switch_to_active_chat_tab()
                active_browser = self._get_active_chat_browser()
                if active_browser and hasattr(active_browser, "focus_and_paste"):
                    active_browser.focus_and_paste(delay_ms=300)
            else:
                if hasattr(self, "btn_header_screen"):
                    self.btn_header_screen.configure(text="📸 Screenshot (Ctrl+V)", fg_color=THEME_BTN_SEC_BG)
            return

        # Otherwise (window or auto mode): capture the target window directly!
        if hasattr(self, "btn_header_screen"):
            self.btn_header_screen.configure(text="📸 Capturing window...", fg_color="#0284C7")

        def _capture_worker():
            try:
                from modules.screen_capture import screen_capture_active_window_local, copy_image_to_clipboard
                res = screen_capture_active_window_local(save_to_workspace=True, include_metadata=True)
                saved_p = res.get("saved_path") if isinstance(res, dict) else None
                win_title = res.get("window_title", "Active Window") if isinstance(res, dict) else "Active Window"
                proc_name = res.get("process_name", "") if isinstance(res, dict) else ""

                if saved_p and os.path.exists(saved_p):
                    copy_image_to_clipboard(saved_p)
                    self.after(0, lambda: self._on_window_capture_ui_completed(win_title, proc_name, saved_p))
                else:
                    self.after(0, lambda: self._on_window_capture_ui_failed(str(res)))
            except Exception as e:
                self.after(0, lambda err=e: self._on_window_capture_ui_failed(str(err)))

        threading.Thread(target=_capture_worker, daemon=True).start()

    def _on_window_capture_ui_completed(self, win_title: str, proc_name: str, saved_path: str):
        disp_proc = f" ({proc_name})" if proc_name else ""
        self._log(f"[VISION] Window captured: '{win_title}'{disp_proc} -> {saved_path} (In Clipboard & Pasting)")
        self.show_toast("📸 Screen Copilot", f"Captured '{win_title[:32]}'{disp_proc} — In Clipboard & Chat ready!")
        if hasattr(self, "btn_header_screen"):
            self.btn_header_screen.configure(text="✓ In Clipboard & Chat!", fg_color="#10B981")
            self.after(3000, lambda: self.btn_header_screen.configure(text="📸 Screenshot (Ctrl+V)", fg_color=THEME_BTN_SEC_BG))

        self._switch_to_active_chat_tab()
        active_browser = self._get_active_chat_browser()
        if active_browser and hasattr(active_browser, "focus_and_paste"):
            active_browser.focus_and_paste(delay_ms=250)

    def _on_window_capture_ui_failed(self, err_msg: str):
        self._log(f"[VISION ERROR] Capture failed: {err_msg}")
        if hasattr(self, "btn_header_screen"):
            self.btn_header_screen.configure(text="📸 Screenshot (Ctrl+V)", fg_color=THEME_BTN_SEC_BG)
        self.show_toast("⚠️ Capture Failed", "Could not capture target window. Check display permissions.")

    def _run_snipping_tool_flow(self):
        """Interactively launches Windows Snipping Tool (ms-screenclip:), intercepts clipboard capture,
        switches to Mammouth WebApp, and automatically pastes the image into the chat field."""
        if hasattr(self, "btn_header_screen"):
            self.btn_header_screen.configure(text="✂️ Select area...", fg_color="#0284C7")

        from modules.screen_capture import launch_windows_snipping_tool, copy_image_to_clipboard, get_workspace_screenshots_dir, _cleanup_old_screenshots
        from PIL import ImageGrab, Image as PILImage

        if sys.platform != "win32":
            saved = self._take_and_copy_screenshot()
            if saved and hasattr(self, "btn_header_screen"):
                self.btn_header_screen.configure(text="✓ In Clipboard!", fg_color="#10B981")
                self.after(2500, lambda: self.btn_header_screen.configure(text="📸 Screenshot (Ctrl+V)", fg_color=THEME_BTN_SEC_BG))
            return

        import ctypes
        _get_clip_seq = ctypes.windll.user32.GetClipboardSequenceNumber
        initial_seq = _get_clip_seq()

        launched = launch_windows_snipping_tool()
        if not launched:
            saved = self._take_and_copy_screenshot()
            if saved and hasattr(self, "btn_header_screen"):
                self.btn_header_screen.configure(text="✓ In Clipboard!", fg_color="#10B981")
                self.after(2500, lambda: self.btn_header_screen.configure(text="📸 Screenshot (Ctrl+V)", fg_color=THEME_BTN_SEC_BG))
            return

        def _snip_watcher():
            start_t = time.time()
            max_wait = 30.0
            new_image = None
            last_seq = initial_seq
            while time.time() - start_t < max_wait:
                time.sleep(0.35)
                try:
                    seq = _get_clip_seq()
                    if seq == last_seq:
                        continue
                    last_seq = seq
                    cur = ImageGrab.grabclipboard()
                    if isinstance(cur, PILImage.Image):
                        new_image = cur
                        break
                except Exception:
                    pass

            saved_ok = False
            dest_path = None
            if new_image is not None:
                filename = f"snip_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:-3]}.png"
                target_dir = get_workspace_screenshots_dir()
                dest_path = target_dir / filename
                try:
                    new_image.save(str(dest_path), format="PNG", optimize=True)
                    saved_ok = True
                    _cleanup_old_screenshots(target_dir=target_dir, max_keep=25)
                    copy_image_to_clipboard(str(dest_path))
                except Exception as e:
                    if not saved_ok:
                        self.after(0, lambda err=e: self._log(f"[SNIP] Could not save snip: {err}"))

            if saved_ok:
                self.after(0, lambda: self._on_snip_completed(str(dest_path)))
            else:
                self.after(0, self._on_snip_cancelled)

        threading.Thread(target=_snip_watcher, daemon=True).start()

    def _on_snip_completed(self, saved_path: str):
        self._log(f"[VISION] Snip captured: {saved_path} (Ready in clipboard and focusing chat)")
        if hasattr(self, "btn_header_screen"):
            self.btn_header_screen.configure(text="✓ In Clipboard & Chat!", fg_color="#10B981")
            self.after(3000, lambda: self.btn_header_screen.configure(text="📸 Screenshot (Ctrl+V)", fg_color=THEME_BTN_SEC_BG))

        # 1. Bring Defroster to foreground
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            pass

        # 2. Switch to active AI WebApp tab
        self._switch_to_active_chat_tab()

        # 3. Focus chat input and trigger Ctrl+V paste safely on UI thread
        active_browser = self._get_active_chat_browser()
        if active_browser and hasattr(active_browser, "focus_and_paste"):
            active_browser.focus_and_paste(delay_ms=300)

    def _on_snip_cancelled(self):
        if hasattr(self, "btn_header_screen"):
            self.btn_header_screen.configure(text="📸 Screenshot (Ctrl+V)", fg_color=THEME_BTN_SEC_BG)

    def _prepare_workspace_chat_tab(self, target: str) -> tuple[bool, str]:
        """Open a chat tab in the background (hidden) for the Workspace chat panel without changing views."""
        t = str(target or "").strip().lower()
        frame = None
        if t == "buffy_web":
            frame = self._get_builtin_web_app_browser("Buffy", create=True)
        elif t.startswith("agent_web:"):
            aid = t.split(":", 1)[1]
            frame = self._get_agent_hub_browser(aid, create=True)
        else:
            spec = _TAB_TARGET_SPECS.get(t)
            if spec is not None and self._is_provider_tab_enabled(spec[0]):
                frame = self.__dict__.get(spec[1])
        if frame is None:
            return False, "The chat tab is not available."
        self._wire_tab_bridge(frame, t)
        was_embedded = bool(getattr(frame, "is_embedded", False))
        if not was_embedded:
            try:
                if not frame.winfo_manager():
                    frame.pack(fill="both", expand=True, padx=0, pady=0)
            except Exception:
                pass
            try:
                frame.ensure_initialized()
            except Exception as ex:
                return False, f"The chat tab could not start ({type(ex).__name__})."
        if not getattr(frame, "is_embedded", False):
            return False, "The embedded browser could not be initialized."
        if not was_embedded:
            try:
                frame.set_tab_visible(False)
            except Exception:
                pass
        return True, ""

    def _switch_to_chat_tab(self, tab_key: str):
        self.active_chat_tab_key = tab_key
        if tab_key == AGENT_HUB_TAB_KEY and self.__dict__.get("agent_hub_current_id"):
            self._modern_active_tab = f"agent_hub:{self.__dict__['agent_hub_current_id']}"
        else:
            self._modern_active_tab = tab_key
        self.tabview.set(tab_key)
        if hasattr(self.tabview, "_segmented_button"):
            try:
                self.tabview._segmented_button.grid_remove()
            except Exception:
                pass
        self._update_nav_highlight(tab_key)
        self._on_tab_changed()
        self._sync_modern_layout()

    def _switch_to_chatgpt_tab(self):
        self._switch_to_chat_tab("🤖 ChatGPT Web")

    def _switch_to_claude_tab(self):
        self._switch_to_chat_tab("🟠 Claude Web")

    def _switch_to_gemini_tab(self):
        self._switch_to_chat_tab("✨ Gemini Web")

    def _switch_to_mammouth_tab(self):
        self._switch_to_chat_tab("💬 Mammouth AI Web")

    def _switch_to_agent_hub_tab(self, agent_id: str | None = None):
        if agent_id and agent_id != self.__dict__.get("agent_hub_current_id"):
            self._show_agent_hub_agent(agent_id, persist=False)
        self._switch_to_chat_tab(AGENT_HUB_TAB_KEY)

    # ---------------------------------------------------------
    # STARTUP TAB (embedded_browser.startup_tab)
    # ---------------------------------------------------------
    def _startup_tab_setting(self) -> str:
        val = str((self.__dict__.get("config_data") or {}).get("embedded_browser", {}).get("startup_tab", "agent_hub")).strip().lower()
        return val if val in STARTUP_TAB_VALUES else "agent_hub"

    def _resolve_startup_tab_key(self) -> str | None:
        """Tab to select on launch, or None for the classic behaviour (active chat tab if auto-open is on)."""
        setting = self._startup_tab_setting()
        if setting == "dashboard":
            return "📊 Dashboard & Live Console"
        if (
            setting == "agent_hub"
            and "agent_hub_frame" in self.__dict__
            and self._is_provider_tab_enabled("agent_hub")
            and self._get_agent_hub_current_agent(include_web_apps=True) is not None
        ):
            return AGENT_HUB_TAB_KEY
        return None

    def _schedule_startup_tab(self, delay_ms: int = 550):
        """Select the startup tab shortly after launch; the first server auto-open will not override it."""
        key = self._resolve_startup_tab_key()
        if key is not None:
            self._startup_view_lock_until = time.time() + 20.0
        self.after(delay_ms, lambda k=key: self._open_startup_tab(k))

    def _open_startup_tab(self, key: str | None = None):
        if key == AGENT_HUB_TAB_KEY:
            self._switch_to_agent_hub_tab()
        elif key == "📊 Dashboard & Live Console":
            self._modern_active_tab = "overview"
            self._select_nav_tab(key)
        elif key is not None:
            self._select_nav_tab(key)
        elif self.config_data.get("embedded_browser", {}).get("auto_open_on_server_start", True):
            self._switch_to_active_chat_tab()

    # ---------------------------------------------------------
    # CHAT TAB CONTROL (MCP tools tabs_list / tab_send / tab_read / ...)
    # ---------------------------------------------------------
    def _tab_control_enabled(self) -> bool:
        mods = (self.__dict__.get("config_data") or {}).get("modules") or {}
        return bool((mods.get("tab_control") or {}).get("enabled", False))

    def _wire_tab_bridge(self, frame, target: str):
        """Enable (or disable) the page bridge of one chat tab according to the tab_control module switch."""
        if frame is None or not hasattr(frame, "set_tab_bridge"):
            return
        hub = get_tab_control_hub()
        try:
            frame.set_tab_bridge(self._tab_control_enabled(), lambda ev, t=target: hub.on_bridge_event(t, ev),
                                 lambda t=target: hub.on_navigation(t))
        except Exception:
            pass

    def _refresh_tab_bridges(self):
        for target, (_p, attr, _l, _t) in _TAB_TARGET_SPECS.items():
            self._wire_tab_bridge(self.__dict__.get(attr), target)
        hub = self._agent_hub_config()
        for agent in agent_hub_enabled_agents(hub) if hub["enabled"] else ():
            frame = self.__dict__.get("agent_hub_browsers", {}).get(agent["id"])
            self._wire_tab_bridge(frame, f"agent_web:{agent['id']}")
        builtin_frames = self.__dict__.get("_builtin_web_app_frames") or {}
        for target, (label, _slug) in _BUILTIN_TAB_TARGETS.items():
            self._wire_tab_bridge(builtin_frames.get(label), target)

    def _auto_track_chat_tasks_enabled(self) -> bool:
        mods = (self.__dict__.get("config_data") or {}).get("modules") or {}
        kb = mods.get("tasks_kanban") or {}
        return bool(kb.get("enabled", True)) and bool(kb.get("auto_track_chat_tasks", True))

    def _kanban_tracking_allowed(self) -> bool:
        if not self._auto_track_chat_tasks_enabled():
            return False
        if os.environ.get("DEFROSTR_TEST_ISOLATION") == "1" and not self.__dict__.get("_allow_kanban_track_in_tests", False):
            return False
        return True

    def _done_retention_days(self) -> int:
        try:
            from modules.tasks_kanban import normalize_done_retention_days

            ws = (self.__dict__.get("config_data") or {}).get("workspace_ui") or {}
            return normalize_done_retention_days(ws.get("done_retention_days"))
        except Exception:
            return 30

    def _auto_cleanup_done_cards(self) -> int:
        """Remove done cards older than the configured Workspace retention (0 = never)."""
        try:
            from modules.tasks_kanban import auto_cleanup_completed

            return int(auto_cleanup_completed(self._done_retention_days()))
        except Exception as ex:
            logger.debug("Done-card auto cleanup skipped: %s", ex)
            return 0

    def _schedule_done_card_cleanup(self, delay_ms: int = 3000):
        """Run done-card cleanup at startup and then once per hour."""
        try:
            if self.__dict__.get("_is_destroyed", False) or "tk" not in self.__dict__ or not self.tk:
                return
            self.after(delay_ms, self._done_cleanup_tick)
        except Exception:
            pass

    def _done_cleanup_tick(self):
        self._auto_cleanup_done_cards()
        if self.__dict__.get("_is_destroyed", False) or "tk" not in self.__dict__ or not self.tk:
            return
        try:
            self.after(3600000, self._done_cleanup_tick)
        except Exception:
            pass

    def _on_kanban_changed(self):
        if self.__dict__.get("_is_destroyed", False) or "tk" not in self.__dict__ or not self.tk:
            return
        if self.__dict__.get("_kanban_push_pending", False):
            return
        self._kanban_push_pending = True

        def _flush():
            self._kanban_push_pending = False
            if not self.__dict__.get("_is_destroyed", False):
                self._push_modern_state()

        try:
            self.after(80, _flush)
        except Exception:
            self._kanban_push_pending = False

    def _on_tab_control_task_event(self, phase: str, req: Any):
        if not self._kanban_tracking_allowed():
            return
        try:
            from modules.tasks_kanban import discard_chat_task, record_chat_task_finished, record_chat_task_started

            origin = str(getattr(req, "origin", "") or "")
            request_id = str(getattr(req, "id", "") or "")
            if origin == "workspace_chat" and phase == "finished" and str(getattr(req, "status", "") or "") != "done":
                code = str(getattr(req, "error_code", "") or "")
                err_text = str(getattr(req, "error", "") or code)
                hard_failed = code in ("llm_unavailable", "llm_gone", "mcp_unavailable")
                if not hard_failed:
                    try:
                        from modules.cockpit_bridge import classify_blocked_summary

                        hard_failed = classify_blocked_summary(err_text) == "failed"
                    except Exception:
                        hard_failed = False
                if not hard_failed and code in (
                    "unsupported_page", "stale_in_flight", "timeout", "tab_busy", "bridge_not_ready",
                    "composer_not_found", "tab_unavailable", "tab_fenced", "navigated",
                ):
                    discard_chat_task(request_id)
                    return
            if phase == "checkup":
                # The 300 s checkup found the agent still working (again): leave blocked and keep the card running.
                count = int(getattr(req, "checkups", 0) or 0)
                said = str(getattr(req, "last_said", "") or "").strip()
                summary = f"Still working (checkup #{count}) — agent still active"
                if said:
                    summary = f"Still working (checkup #{count}) — last said: {said[:150]}"
                record_chat_task_started(
                    target=str(getattr(req, "target", "") or ""),
                    prompt=str(getattr(req, "prompt", "") or ""),
                    source="tab_control",
                    request_id=request_id,
                    status="in_progress",
                    result_summary=summary,
                )
            elif phase == "blocked":
                # The agent needs the user's confirmation/approval: the only automatic path to a blocked card.
                count = int(getattr(req, "checkups", 0) or 0)
                said = str(getattr(req, "last_said", "") or "").strip()
                summary = "Needs your confirmation/approval in the agent chat"
                if said:
                    summary += f" — last said: {said[:150]}"
                record_chat_task_started(
                    target=str(getattr(req, "target", "") or ""),
                    prompt=str(getattr(req, "prompt", "") or ""),
                    source="tab_control",
                    request_id=request_id,
                    status="blocked",
                    result_summary=summary,
                )
            elif phase == "queued":
                record_chat_task_started(
                    target=str(getattr(req, "target", "") or ""),
                    prompt=str(getattr(req, "prompt", "") or ""),
                    source="tab_control",
                    request_id=str(getattr(req, "id", "") or ""),
                    status="todo",
                    result_summary="Queued behind active chat tab task",
                )
            elif phase == "in_progress":
                record_chat_task_started(
                    target=str(getattr(req, "target", "") or ""),
                    prompt=str(getattr(req, "prompt", "") or ""),
                    source="tab_control",
                    request_id=str(getattr(req, "id", "") or ""),
                    status="in_progress",
                    result_summary="Running in chat window…",
                )
            elif phase == "finished":
                req_status = str(getattr(req, "status", "") or "")
                ans_obj = getattr(req, "answer", None)
                ans_text = str(ans_obj.get("text", "") if isinstance(ans_obj, dict) else (ans_obj or ""))
                err_text = str(getattr(req, "error", "") or getattr(req, "error_code", "") or req_status)
                if req_status == "done":
                    record_chat_task_finished(
                        request_id=str(getattr(req, "id", "") or ""),
                        status="done",
                        target=str(getattr(req, "target", "") or ""),
                        prompt=str(getattr(req, "prompt", "") or ""),
                        answer_text=ans_text,
                        source="tab_control",
                    )
                else:
                    record_chat_task_finished(
                        request_id=str(getattr(req, "id", "") or ""),
                        status="blocked",
                        target=str(getattr(req, "target", "") or ""),
                        prompt=str(getattr(req, "prompt", "") or ""),
                        error_text=err_text,
                        source="tab_control",
                    )
        except Exception as ex:
            logger.debug("Tab-control Kanban tracking notice: %s", ex)

    def _init_tab_control(self):
        """Attach this window as tab-control host (the MCP tools fail closed without it)."""
        self._tab_host = CockpitTabHost(self)
        hub = get_tab_control_hub()
        hub.attach_host(self._tab_host)
        hub.set_task_observer(self._on_tab_control_task_event)
        try:
            from modules.tasks_kanban import register_listener as register_kanban_listener

            register_kanban_listener(self._on_kanban_changed)
            self._kanban_listener_registered = True
        except Exception:
            pass
        try:
            if self._kanban_tracking_allowed():
                from modules.tasks_kanban import discard_stale_chat_tasks

                removed = int(discard_stale_chat_tasks() or 0)
                if removed and hasattr(self, "_log"):
                    self._log(f"[WORKSPACE] Cleared {removed} stale chat task card(s) left by the previous session.")
        except Exception:
            pass
        self._refresh_tab_bridges()

    def _startup_restore_targets(self) -> list[str]:
        """Agent tabs whose MCP/web connection is restored automatically after the server is live."""
        cfg = self.__dict__.get("config_data") or {}
        mods = cfg.get("modules") or {}
        if not bool((mods.get("tab_control") or {}).get("enabled", False)):
            return []
        targets: list[str] = []
        try:
            if self._is_provider_tab_enabled("gemini"):
                targets.append("gemini_web")
        except Exception:
            pass
        try:
            from modules.cockpit_bridge import _workspace_agents_from_cfg

            for agent in _workspace_agents_from_cfg(cfg, self):
                target = str(agent.get("target") or "").strip().lower()
                if target and target not in targets:
                    targets.append(target)
        except Exception:
            pass
        if len(targets) <= 1:
            # Fallback when the Workspace agent helper is unavailable: enabled Hub agents + Buffy.
            try:
                if self._is_provider_tab_enabled("agent_hub"):
                    for agent in (cfg.get("agent_hub") or {}).get("agents") or []:
                        if isinstance(agent, dict) and agent.get("enabled", True) and agent.get("type", "agent") == "agent":
                            aid = str(agent.get("id") or "").strip().lower()
                            if aid:
                                target = f"agent_web:{aid}"
                                if target not in targets:
                                    targets.append(target)
                if "buffy_web" not in targets and "Buffy" in getattr(self, "_BUILTIN_WEB_APPS", {}):
                    targets.append("buffy_web")
            except Exception:
                pass
        return targets

    def _remember_gemini_devmode_app(self, name: str) -> None:
        """Persist the Gemini DevMode custom app that was selected manually once, so it is reused after restarts."""
        clean = str(name or "").strip()[:80]
        cfg = self.__dict__.get("config_data")
        if not clean or not isinstance(cfg, dict):
            return
        gm = cfg.setdefault("gemini_browser", {})
        if not isinstance(gm, dict):
            return
        if str(gm.get("devmode_app_name") or "") == clean:
            return
        gm["devmode_app_name"] = clean
        try:
            save_config(cfg)
        except Exception:
            pass

    def _persist_public_mcp_url(self, url: str | None = None) -> str:
        """Persist the canonical public /mcp URL so the embedded tabs' connector endpoint stays the same."""
        cfg = self.__dict__.get("config_data")
        if not isinstance(cfg, dict):
            return ""
        if url is None:
            try:
                url, _live = self._resolve_connector_mcp_url()
            except Exception:
                url = ""
        clean = str(url or "").strip().rstrip("/")
        low = clean.lower()
        if (not clean.startswith("https://")) or "[" in clean or "your-" in low:
            return ""
        server_cfg = cfg.setdefault("server", {})
        if not isinstance(server_cfg, dict):
            return ""
        if str(server_cfg.get("public_mcp_url") or "") != clean:
            server_cfg["public_mcp_url"] = clean
            try:
                save_config(cfg)
            except Exception:
                pass
        return clean

    def _wait_for_mcp_endpoint_ready(self, port: int, timeout_s: float = 25.0) -> bool:
        """Wait (bounded) until the local MCP server answers and the configured tunnel is active."""
        deadline = time.monotonic() + max(0.0, float(timeout_s))
        server_up = False
        while True:
            if self.__dict__.get("_is_destroyed", False) or not getattr(self, "is_server_running", False):
                return False
            if not server_up:
                try:
                    with socket.create_connection(("127.0.0.1", int(port)), timeout=0.3):
                        server_up = True
                except OSError:
                    pass
            if server_up:
                server_cfg = (self.__dict__.get("config_data") or {}).get("server") or {}
                auto_tunnel = bool(server_cfg.get("auto_tunnel", False))
                mode = str(server_cfg.get("tunnel_mode") or "Tailscale Funnel")
                tunnel_ready = True
                if auto_tunnel:
                    if mode == "Tailscale Funnel":
                        tunnel_ready = bool(self.__dict__.get("_funnel_active", False))
                    elif mode in ("Cloudflare Tunnel", "Serveo (Public SSH Tunnel)", "ngrok"):
                        tunnel_ready = bool(self.__dict__.get("dynamic_tunnel_url")) or bool(
                            server_cfg.get("cloudflare_custom_url") or server_cfg.get("ngrok_custom_url")
                        )
                if tunnel_ready:
                    return True
            if time.monotonic() >= deadline:
                return server_up
            time.sleep(0.25)

    def _schedule_startup_tab_restore(self) -> None:
        """Once the MCP server and tunnel are live, reconnect the configured agent tabs automatically."""
        if self.__dict__.get("_is_destroyed", False) or self.__dict__.get("_tab_restore_started", False):
            return
        if not getattr(self, "is_server_running", False):
            return
        self._tab_restore_started = True
        app = self
        try:
            port = int(((app.__dict__.get("config_data") or {}).get("server") or {}).get("port", 8742))
        except (TypeError, ValueError):
            port = 8742

        def worker():
            try:
                app._wait_for_mcp_endpoint_ready(port, timeout_s=25.0)
                if app.__dict__.get("_is_destroyed", False):
                    return
                try:
                    app.after(0, app._persist_public_mcp_url)
                except Exception:
                    pass
                if not app._tab_control_enabled():
                    return
                targets = app._startup_restore_targets()
                if not targets:
                    return
                hub = get_tab_control_hub()
                if hub.host is None:
                    return
                gm_cfg = (app.__dict__.get("config_data") or {}).get("gemini_browser") or {}
                app_name = str(gm_cfg.get("devmode_app_name") or "")
                res = hub.restore_tabs(targets, gemini_app_name=app_name)
                results = res.get("results") if isinstance(res, dict) else {}
                ok_targets = [t for t, r in (results or {}).items() if isinstance(r, dict) and r.get("ok")]
                bad_targets = [t for t, r in (results or {}).items() if not (isinstance(r, dict) and r.get("ok"))]
                conn_app = str((res or {}).get("connector_app") or "").strip()
                if conn_app:
                    try:
                        app.after(0, app._remember_gemini_devmode_app, conn_app)
                    except Exception:
                        pass
                msg = f"[RECONNECT] Agent tabs restored: {', '.join(ok_targets) or 'none'}"
                if bad_targets:
                    msg += f" (not ready: {', '.join(bad_targets)})"
                if conn_app:
                    msg += f"; Gemini connector: {conn_app}"
                try:
                    app.after(0, app._log, msg)
                except Exception:
                    pass
            except Exception as ex:
                try:
                    app.after(0, app._log, f"[RECONNECT] Startup tab restore skipped: {type(ex).__name__}: {ex}")
                except Exception:
                    pass

        threading.Thread(target=worker, daemon=True, name="StartupTabRestore").start()

    def _switch_to_active_chat_tab(self):
        active_key = self._get_active_chat_tab_key()
        if active_key == "🤖 ChatGPT Web" and "chatgpt_browser" in self.__dict__:
            self._switch_to_chatgpt_tab()
        elif active_key == "🟠 Claude Web" and "claude_browser" in self.__dict__:
            self._switch_to_claude_tab()
        elif active_key == "✨ Gemini Web" and "gemini_browser" in self.__dict__:
            self._switch_to_gemini_tab()
        elif active_key == AGENT_HUB_TAB_KEY and "agent_hub_frame" in self.__dict__:
            self._switch_to_agent_hub_tab()
        elif active_key in self._BUILTIN_WEB_APPS:
            self._switch_to_chat_tab(active_key)
        else:
            self._switch_to_mammouth_tab()

    def _on_tab_changed(self):
        current = self.tabview.get()
        self._update_nav_highlight(current)
        if current == "⏱️ Tasks & Automation" and hasattr(self, "_refresh_task_cards"):
            self._refresh_task_cards()
        elif current == "🧠 Memory Vault" and hasattr(self, "_refresh_memory_list"):
            self._refresh_memory_list()
        if current in ("🤖 ChatGPT Web", "🟠 Claude Web", "✨ Gemini Web", "💬 Mammouth AI Web", AGENT_HUB_TAB_KEY, *self._BUILTIN_WEB_APPS):
            self.active_chat_tab_key = current
        self._update_agent_hub_visibility(current == AGENT_HUB_TAB_KEY)
        self._update_builtin_web_apps(current)
        for tab_name, attr_name in (
            ("🤖 ChatGPT Web", "chatgpt_browser"),
            ("🟠 Claude Web", "claude_browser"),
            ("✨ Gemini Web", "gemini_browser"),
            ("💬 Mammouth AI Web", "mammouth_browser"),
        ):
            if hasattr(self, attr_name):
                br = getattr(self, attr_name)
                if current == tab_name:
                    br.ensure_initialized()
                    br.set_tab_visible(True)
                else:
                    br.set_tab_visible(False)

    def _check_updates_async(self, manual: bool = False):
        server_cfg = self.config_data.get("server", {})
        if not manual:
            last_check = float(server_cfg.get("last_update_check_time", 0.0))
            now = time.time()
            # 86400 seconds = 24 hours (once a day on startup)
            if (now - last_check) < 86400:
                self._log("[UPDATER] Daily update check skipped (last checked less than 24 hours ago).")
                return

        def worker():
            try:
                update_info = check_for_update(APP_VERSION)
                # Persist last update check timestamp
                now_ts = time.time()
                self.config_data.setdefault("server", {})["last_update_check_time"] = now_ts
                try:
                    save_config(self.config_data)
                except Exception:
                    pass

                if update_info:
                    self.after(0, self._on_update_found, update_info)
                    if manual:
                        self.after(0, self._show_update_dialog)
                elif manual:
                    self.after(0, lambda: messagebox.showinfo("Up to Date", f"Defrostr is up to date ({APP_VERSION})!", parent=self))
                else:
                    self._log(f"[UPDATER] Daily startup check completed: Defrostr is up to date ({APP_VERSION}).")
            except Exception as e:
                if manual:
                    # Bind e now: Python deletes the except variable when the block ends
                    self.after(0, lambda err=e: messagebox.showwarning("Update Check", f"Update check failed: {err}", parent=self))
                else:
                    self._log(f"[UPDATER] Daily update check error: {e}")

        t = threading.Thread(target=worker, daemon=True)
        t.start()

    def _on_update_found(self, update_info: dict[str, Any]):
        self.available_update = update_info
        ver = update_info.get("version", "vNew")
        self.btn_update_badge.configure(text=f"🔄 Update: {ver}")
        try:
            self.btn_update_badge.pack(side="left", padx=(0, 8), before=self.btn_zen_header)
        except Exception:
            self.btn_update_badge.pack(side="left", padx=(0, 8))
        self._log(f"[UPDATER] A newer version is available: {ver} (Current: {APP_VERSION})")
        if hasattr(self, "update_banner") and hasattr(self, "lbl_update_banner_text") and hasattr(self, "endpoint_card"):
            self.lbl_update_banner_text.configure(
                text=f"🎉 New update available: {ver} (Installed: {APP_VERSION}) — Faster & more stable with Mammouth.ai!"
            )
            self.update_banner.pack(fill="x", padx=10, pady=(10, 0), before=self.endpoint_card)

    def _show_update_dialog(self):
        if not getattr(self, "available_update", None):
            self._check_updates_async(manual=True)
            return

        upd = self.available_update
        ver = upd.get("version", "")
        notes = upd.get("body", "No release notes available.")
        size_mb = round(upd.get("zip_size", 0) / (1024 * 1024), 1)

        is_frozen = getattr(sys, "frozen", False)
        dlg = ctk.CTkToplevel(self)
        dlg.title("Update Available")
        fit_window_to_screen(dlg, 520, 510, min_width=400, min_height=280, anchor=self)
        dlg.configure(fg_color=THEME_BG)
        dlg.transient(self)
        dlg.grab_set()
        upd_body = make_scroll_body(dlg)

        ctk.CTkLabel(upd_body, text="🎉 New Update Available!", font=ctk.CTkFont(size=18, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(pady=(20, 4))
        ctk.CTkLabel(upd_body, text=f"Version {ver} (approx. {size_mb} MB) • Currently installed: {APP_VERSION}", font=ctk.CTkFont(size=12), text_color=("#64748B", "#94A3B8")).pack(pady=(0, 10))

        tb = ctk.CTkTextbox(upd_body, width=470, height=200, corner_radius=8, font=ctk.CTkFont(size=11), fg_color=THEME_INPUT_BG, border_width=1, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        tb.pack(padx=20, pady=5)
        tb.insert("1.0", notes)
        tb.configure(state="disabled")

        lbl_progress = ctk.CTkLabel(upd_body, text="", font=ctk.CTkFont(size=11), text_color=("#64748B", "#94A3B8"))
        lbl_progress.pack(pady=(5, 0))

        progress_bar = ctk.CTkProgressBar(upd_body, width=470, progress_color="#10B981", fg_color=("#E2E8F0", "#1E293B"))
        progress_bar.set(0)

        btn_box = ctk.CTkFrame(upd_body, fg_color="transparent")
        btn_box.pack(fill="x", padx=20, pady=15)

        def start_download():
            btn_install.configure(state="disabled")
            progress_bar.pack(pady=5)

            def dl_worker():
                def prog_cb(pct, msg):
                    self.after(0, lambda: [progress_bar.set(pct), lbl_progress.configure(text=msg)])

                success, result = download_and_verify_update(upd, progress_cb=prog_cb)
                if not success:
                    self.after(0, lambda: messagebox.showerror("Update Error", f"Download or verification failed:\n\n{result}", parent=dlg))
                    self.after(0, lambda: btn_install.configure(state="normal"))
                else:
                    self.after(0, lambda: lbl_progress.configure(text="Installing update & restarting..."))
                    target_dir = str(BASE_DIR)
                    pid = os.getpid()
                    applied = apply_update_and_restart(result, target_dir, pid)
                    if applied:
                        # The updater script is already waiting for this PID: close without a cancel option
                        self.after(500, lambda: self._on_close(force=True))
                    else:
                        self.after(0, lambda: messagebox.showerror("Update Error", "Could not start updater script.", parent=dlg))

            threading.Thread(target=dl_worker, daemon=True).start()

        btn_cancel = ctk.CTkButton(
            btn_box,
            text="Later",
            width=100,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=dlg.destroy
        )
        btn_cancel.pack(side="left")

        if not is_frozen:
            lbl_dev = ctk.CTkLabel(upd_body, text="ℹ️ Dev Mode: Running from source code. In-app update disabled to preserve git workspace.\nUse 'git pull' or download release binary from GitHub.", font=ctk.CTkFont(size=11), text_color=("#D97706", "#FBBF24"), wraplength=470, justify="center")
            lbl_dev.pack(pady=(2, 6))

        btn_install = ctk.CTkButton(
            btn_box,
            text="⬇️ Download & Install Now" if is_frozen else "Dev Mode (Use git pull)",
            font=ctk.CTkFont(weight="bold"),
            fg_color=("#059669", "#10B981") if is_frozen else THEME_BTN_SEC_BG,
            hover_color=("#047857", "#059669") if is_frozen else THEME_BTN_SEC_HOVER,
            text_color="#FFFFFF" if is_frozen else THEME_TEXT_MUTED,
            command=start_download if is_frozen else (lambda: None),
            state="normal" if is_frozen else "disabled"
        )
        btn_install.pack(side="right")

        btn_gh = ctk.CTkButton(
            btn_box,
            text="🌐 View on GitHub",
            width=130,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            command=lambda: os.startfile(upd.get("html_url", "https://github.com/hellforgex/Mammouth-Defroster-9000/releases"))
        )
        btn_gh.pack(side="left", padx=(10, 0))


    def _on_theme_changed(self, choice: str):
        ctk.set_appearance_mode(choice)
        self.appearance_mode = choice
        self.config_data["server"]["appearance_mode"] = choice
        save_config(self.config_data)
        self._log(f"Theme switched to: {choice} (saved to config.json)")

    # ---------------------------------------------------------
    # TAB 1: DASHBOARD & LIVE LOGS
    # ---------------------------------------------------------
    def _setup_dashboard_tab(self):
        # Update Notice Banner (packed dynamically when update is available)
        self.update_banner = ctk.CTkFrame(
            self.tab_dashboard,
            fg_color=("#ECFDF5", "#1B2E24"),
            border_width=1,
            border_color=("#10B981", "#10B981"),
            corner_radius=8
        )
        self.lbl_update_banner_text = ctk.CTkLabel(
            self.update_banner,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#065F46", "#A7F3D0")
        )
        self.lbl_update_banner_text.pack(side="left", padx=(15, 10), pady=10)

        btn_banner_dismiss = ctk.CTkButton(
            self.update_banner,
            text="✕",
            width=28,
            height=28,
            fg_color="transparent",
            hover_color=("#D1FAE5", "#047857"),
            text_color=("#065F46", "#A7F3D0"),
            font=ctk.CTkFont(size=13, weight="bold"),
            command=lambda: self.update_banner.pack_forget()
        )
        btn_banner_dismiss.pack(side="right", padx=(4, 10), pady=8)

        btn_banner_action = ctk.CTkButton(
            self.update_banner,
            text="⬇️ Update Now",
            width=150,
            height=28,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._show_update_dialog
        )
        btn_banner_action.pack(side="right", padx=(10, 4), pady=8)

        # 1. Hero Engine & Endpoint Card
        card = ctk.CTkFrame(self.tab_dashboard, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        card.pack(fill="x", padx=15, pady=(12, 10))
        self.endpoint_card = card

        # Mode Selection Bar inside Hero Card
        mode_bar = ctk.CTkFrame(card, fg_color="transparent")
        mode_bar.pack(fill="x", padx=15, pady=(12, 6))

        # Security Status Badges - packed RIGHT first so they are NEVER clipped or squeezed
        pills_box = ctk.CTkFrame(mode_bar, fg_color="transparent")
        pills_box.pack(side="right")

        self.lbl_oauth_status = ctk.CTkLabel(
            pills_box,
            text="⚡ OAuth 2.0 Ready",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#0284C7", "#38BDF8")
        )
        self.lbl_oauth_status.pack(side="left", padx=5)

        self.lbl_auth_status = ctk.CTkLabel(
            pills_box,
            text="🔐 Bearer Token Active" if self.config_data.get("server", {}).get("enforce_auth", True) else "🔓 Open / No Auth",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#059669", "#10B981") if self.config_data.get("server", {}).get("enforce_auth", True) else "#F59E0B"
        )
        self.lbl_auth_status.pack(side="left", padx=5)

        self.lbl_sandbox_status = ctk.CTkLabel(
            pills_box,
            text="🔒 Sandbox ON" if self.config_data.get("server", {}).get("enforce_workspace_sandbox", True) else "⚠️ Full Machine",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#059669", "#10B981") if self.config_data.get("server", {}).get("enforce_workspace_sandbox", True) else "#EF4444"
        )
        self.lbl_sandbox_status.pack(side="left", padx=5)

        ctk.CTkLabel(mode_bar, text="Exposure Mode:", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        
        tunnel_modes = ["Serveo (Public SSH Tunnel)", "Tailscale Funnel", "Cloudflare Tunnel", "ngrok", "Direct / LAN IP", "Custom Domain"]
        current_mode = self.config_data.get("server", {}).get("tunnel_mode", "Tailscale Funnel")
        self.dash_mode_menu = ctk.CTkOptionMenu(
            mode_bar,
            values=tunnel_modes,
            width=170,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG,
            command=self._on_dash_mode_changed
        )
        self.dash_mode_menu.set(current_mode)
        self.dash_mode_menu.pack(side="left", padx=(8, 12))

        ctk.CTkLabel(mode_bar, text="Route Path:", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left", padx=(0, 5))
        paths = ["/sse", "/mcp", "/messages", "/"]
        current_path = self.config_data.get("server", {}).get("endpoint_path", "/sse")
        self.dash_path_menu = ctk.CTkOptionMenu(
            mode_bar,
            values=paths,
            width=100,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG,
            command=self._on_dash_path_changed
        )
        self.dash_path_menu.set(current_path)
        self.dash_path_menu.pack(side="left")

        # Dedicated Tool Exposure Profile Row inside Hero Card
        prof_row = ctk.CTkFrame(card, fg_color="transparent")
        prof_row.pack(fill="x", padx=15, pady=(2, 8))

        ctk.CTkLabel(prof_row, text="🎯 Active Tool Profile:", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.dash_profile_menu = ctk.CTkOptionMenu(
            prof_row,
            variable=self.var_tool_profile,
            values=self._profile_labels,
            width=300,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG,
            command=self._on_tool_profile_change
        )
        self.dash_profile_menu.pack(side="left", padx=(10, 8))

        curr_prof_id = str(self.config_data.get("server", {}).get("tool_profile", "mammouth_safe")).strip().lower()
        from config import TOOL_PROFILES
        curr_p_info = TOOL_PROFILES.get(curr_prof_id, TOOL_PROFILES["mammouth_safe"])
        curr_est = curr_p_info.get("token_estimate", 0)
        self.dash_profile_badge = ctk.CTkLabel(
            prof_row,
            text=f"~{curr_est:,} tok" if curr_prof_id not in ("all", "custom") else (f"~{curr_est:,} tok" if curr_est <= 7719 else f"⚠️ ~{curr_est:,} tok") if curr_prof_id == "all" else "⚙️ Custom",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#10B981" if (curr_prof_id != "all" or curr_est <= 7719) else "#EF4444"
        )
        self.dash_profile_badge.pack(side="left", padx=(0, 10))

        raw_desc = curr_p_info.get("description", "")
        short_desc = raw_desc[:55] + "..." if len(raw_desc) > 55 else raw_desc
        self.dash_profile_subtext = ctk.CTkLabel(
            prof_row,
            text=f"({short_desc})" if short_desc else "",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        self.dash_profile_subtext.pack(side="left")

        # Primary Public Endpoint Row
        row1 = ctk.CTkFrame(card, fg_color="transparent")
        row1.pack(fill="x", padx=15, pady=6)
        
        self.lbl_primary_title = ctk.CTkLabel(row1, text="🌐 Public SSE URL:", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY, width=160, anchor="w")
        self.lbl_primary_title.pack(side="left")
        
        self.lbl_public_url = ctk.CTkLabel(row1, text=self._calculate_active_endpoint_url(), font=ctk.CTkFont(size=13, weight="bold"), text_color=("#0284C7", "#38BDF8"))
        self.lbl_public_url.pack(side="left", padx=10)
        
        btn_box1 = ctk.CTkFrame(row1, fg_color="transparent")
        btn_box1.pack(side="right")
        
        btn_detect_ts = ctk.CTkButton(
            btn_box1,
            text="🔄 Detect",
            width=80,
            height=28,
            fg_color=("#ECFDF5", "#1B2E24"),
            hover_color=("#D1FAE5", "#244E38"),
            text_color=("#047857", "#10B981"),
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=("#A7F3D0", "#244E38"),
            command=self._manual_detect_url
        )
        btn_detect_ts.pack(side="left", padx=3)

        btn_copy_pub = ctk.CTkButton(
            btn_box1,
            text="📋 Copy URL",
            width=95,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=lambda: self._copy_to_clipboard(self.lbl_public_url.cget("text"), "Public URL")
        )
        btn_copy_pub.pack(side="left", padx=3)

        btn_copy_json = ctk.CTkButton(
            btn_box1,
            text="⚙️ MCP JSON",
            width=95,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._copy_mcp_client_config
        )
        btn_copy_json.pack(side="left", padx=3)

        self.btn_copy_chatgpt_url = ctk.CTkButton(
            btn_box1,
            text="🤖 ChatGPT URL",
            width=112,
            height=28,
            fg_color=("#ECFDF5", "#122B24"),
            hover_color=("#D1FAE5", "#1B3F35"),
            text_color=("#047857", "#10B981"),
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=("#A7F3D0", "#244E38"),
            command=self._copy_chatgpt_connector_url
        )
        self.btn_copy_chatgpt_url.pack(side="left", padx=3)

        self.btn_copy_claude_url = ctk.CTkButton(
            btn_box1,
            text="🟠 Claude URL",
            width=105,
            height=28,
            fg_color=("#FFF7ED", "#2D1E18"),
            hover_color=("#FFEDD5", "#3D2920"),
            text_color=("#C2410C", "#E07A5F"),
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=("#FDBA74", "#5C3A2E"),
            command=self._copy_claude_connector_url
        )
        self.btn_copy_claude_url.pack(side="left", padx=3)

        self.btn_copy_gemini_url = ctk.CTkButton(
            btn_box1,
            text="✨ Gemini URL",
            width=108,
            height=28,
            fg_color=("#EFF6FF", "#162033"),
            hover_color=("#DBEAFE", "#1E2D47"),
            text_color=("#1D4ED8", "#60A5FA"),
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=("#BFDBFE", "#2E466E"),
            command=self._copy_gemini_connector_url
        )
        self.btn_copy_gemini_url.pack(side="left", padx=3)

        # Localhost Endpoint Row
        row2 = ctk.CTkFrame(card, fg_color="transparent")
        row2.pack(fill="x", padx=15, pady=(4, 6))
        
        ctk.CTkLabel(row2, text="💻 Localhost URL:", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY, width=160, anchor="w").pack(side="left")
        self.lbl_local_url = ctk.CTkLabel(row2, text=self._calculate_local_endpoint_url(), font=ctk.CTkFont(size=12), text_color=("#64748B", "#A0A0A5"))
        self.lbl_local_url.pack(side="left", padx=10)
        
        btn_box2 = ctk.CTkFrame(row2, fg_color="transparent")
        btn_box2.pack(side="right")
        
        btn_copy_loc = ctk.CTkButton(
            btn_box2,
            text="📋 Copy URL",
            width=95,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=lambda: self._copy_to_clipboard(self.lbl_local_url.cget("text"), "Localhost URL")
        )
        btn_copy_loc.pack(side="left", padx=3)

        # Active Bearer Token Row
        row3 = ctk.CTkFrame(card, fg_color="transparent")
        row3.pack(fill="x", padx=15, pady=(4, 12))

        self.lbl_key_title = ctk.CTkLabel(row3, text="🔑 Bearer API Key:", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY, width=160, anchor="w")
        self.lbl_key_title.pack(side="left")

        current_token = self.config_data.get("server", {}).get("api_token", "")
        self.dash_token_visible = False
        display_tok = "•" * 28 if current_token else "(No Key Generated)"
        self.lbl_dash_key = ctk.CTkLabel(
            row3,
            text=display_tok,
            font=ctk.CTkFont(size=13, weight="bold", family="Consolas" if os.name == "nt" else "Monospace"),
            text_color=("#059669", "#10B981")
        )
        self.lbl_dash_key.pack(side="left", padx=10)

        btn_box3 = ctk.CTkFrame(row3, fg_color="transparent")
        btn_box3.pack(side="right")

        self.btn_toggle_dash_key = ctk.CTkButton(
            btn_box3,
            text="👁️ Show Key",
            width=95,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._toggle_dash_key_visibility
        )
        self.btn_toggle_dash_key.pack(side="left", padx=3)

        btn_copy_dash_key = ctk.CTkButton(
            btn_box3,
            text="📋 Copy Key",
            width=95,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=lambda: self._copy_to_clipboard(self.config_data.get("server", {}).get("api_token", ""), "Bearer Key")
        )
        btn_copy_dash_key.pack(side="left", padx=3)

        # 2. Four Clean Flat Metric Tiles (Horizontal Row)
        metrics_frame = ctk.CTkFrame(self.tab_dashboard, fg_color="transparent")
        metrics_frame.pack(fill="x", padx=15, pady=(0, 10))

        # Tile 1: Tools
        tile1 = ctk.CTkFrame(metrics_frame, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        tile1.pack(side="left", fill="both", expand=True, padx=(0, 8))
        ctk.CTkLabel(tile1, text="TOOLS", font=ctk.CTkFont(size=10, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", padx=14, pady=(10, 2))
        self.lbl_stat_tools = ctk.CTkLabel(tile1, text=f"⚡ {self._count_active_tools()}", font=ctk.CTkFont(size=14, weight="bold"), text_color=("#059669", "#10B981"))
        self.lbl_stat_tools.pack(anchor="w", padx=14, pady=(0, 10))

        # Tile 2: CPU
        tile2 = ctk.CTkFrame(metrics_frame, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        tile2.pack(side="left", fill="both", expand=True, padx=(0, 8))
        ctk.CTkLabel(tile2, text="CPU USAGE", font=ctk.CTkFont(size=10, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", padx=14, pady=(10, 2))
        self.lbl_stat_cpu = ctk.CTkLabel(tile2, text="💻 CPU: 0.0%", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY)
        self.lbl_stat_cpu.pack(anchor="w", padx=14)
        self.bar_cpu = ctk.CTkProgressBar(tile2, height=5, progress_color="#10B981", fg_color=("#E2E8F0", "#1E293B"))
        self.bar_cpu.set(0.0)
        self.bar_cpu.pack(fill="x", padx=14, pady=(3, 10))

        # Tile 3: RAM
        tile3 = ctk.CTkFrame(metrics_frame, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        tile3.pack(side="left", fill="both", expand=True, padx=(0, 8))
        ctk.CTkLabel(tile3, text="MEMORY (RAM)", font=ctk.CTkFont(size=10, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", padx=14, pady=(10, 2))
        self.lbl_stat_ram = ctk.CTkLabel(tile3, text="🧠 RAM: 0.0%", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY)
        self.lbl_stat_ram.pack(anchor="w", padx=14)
        self.bar_ram = ctk.CTkProgressBar(tile3, height=5, progress_color="#38BDF8", fg_color=("#E2E8F0", "#1E293B"))
        self.bar_ram.set(0.0)
        self.bar_ram.pack(fill="x", padx=14, pady=(3, 10))

        # Tile 4: Uptime
        tile4 = ctk.CTkFrame(metrics_frame, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        tile4.pack(side="left", fill="both", expand=True)
        ctk.CTkLabel(tile4, text="SERVER UPTIME", font=ctk.CTkFont(size=10, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", padx=14, pady=(10, 2))
        self.lbl_stat_uptime = ctk.CTkLabel(tile4, text="⏱️ Uptime: 00:00:00", font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY)
        self.lbl_stat_uptime.pack(anchor="w", padx=14, pady=(0, 10))

        # 3. Quick Action Buttons Bar
        actions_bar = ctk.CTkFrame(self.tab_dashboard, fg_color="transparent")
        actions_bar.pack(fill="x", padx=15, pady=(0, 8))

        self.btn_open_chatgpt_dash = ctk.CTkButton(
            actions_bar,
            text="🤖 ChatGPT",
            width=105,
            height=30,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._switch_to_chatgpt_tab
        )
        self.btn_open_chatgpt_dash.pack(side="left", padx=(0, 6))

        self.btn_open_claude_dash = ctk.CTkButton(
            actions_bar,
            text="🟠 Claude",
            width=100,
            height=30,
            fg_color=("#D97757", "#E07A5F"),
            hover_color=("#C25E3F", "#D97757"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._switch_to_claude_tab
        )
        self.btn_open_claude_dash.pack(side="left", padx=(0, 6))

        self.btn_open_gemini_dash = ctk.CTkButton(
            actions_bar,
            text="✨ Gemini",
            width=100,
            height=30,
            fg_color=("#2563EB", "#3B82F6"),
            hover_color=("#1D4ED8", "#2563EB"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._switch_to_gemini_tab
        )
        self.btn_open_gemini_dash.pack(side="left", padx=(0, 6))

        self.btn_open_agent_hub_dash = ctk.CTkButton(
            actions_bar,
            text="🧭 Agent Hub",
            width=110,
            height=30,
            fg_color=("#0F766E", "#14B8A6"),
            hover_color=("#115E59", "#0F766E"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._switch_to_agent_hub_tab
        )
        self.btn_open_agent_hub_dash.pack(side="left", padx=(0, 6))

        self.btn_open_mammouth_dash = ctk.CTkButton(
            actions_bar,
            text="💬 Mammouth AI",
            width=130,
            height=30,
            fg_color=THEME_ACCENT,
            hover_color=THEME_ACCENT_HOVER,
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._switch_to_mammouth_tab
        )
        self.btn_open_mammouth_dash.pack(side="left", padx=(0, 8))

        self.btn_dash_screen = ctk.CTkButton(
            actions_bar,
            text="📸 Capture Desktop",
            width=140,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._test_screenshot
        )
        self.btn_dash_screen.pack(side="left", padx=(0, 8))

        btn_mc = ctk.CTkButton(
            actions_bar,
            text="💻 Mammouth Code",
            width=150,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._launch_mammouth_code
        )
        btn_mc.pack(side="left", padx=(0, 8))

        btn_tasks = ctk.CTkButton(
            actions_bar,
            text="⏱️ Scheduled Tasks",
            width=140,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=lambda: self._select_nav_tab("⏱️ Tasks & Automation")
        )
        btn_tasks.pack(side="left", padx=(0, 8))

        self.btn_ws = ctk.CTkButton(
            actions_bar,
            text="📂 Open Workspace",
            width=135,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._open_workspace_folder
        )
        self.btn_ws.pack(side="left", padx=(0, 6))
        self.btn_ws.bind("<Button-3>", self._show_workspace_context_menu)

        self.btn_choose_ws = ctk.CTkButton(
            actions_bar,
            text="📁 Choose Workspace",
            width=145,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._choose_active_workspace
        )
        self.btn_choose_ws.pack(side="left", padx=(0, 4))
        self.btn_choose_ws.bind("<Button-3>", self._show_workspace_context_menu)

        self.btn_ws_menu = ctk.CTkButton(
            actions_bar,
            text="▾",
            width=28,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._show_workspace_context_menu
        )
        self.btn_ws_menu.pack(side="left", padx=(0, 8))

        btn_export = ctk.CTkButton(
            actions_bar,
            text="💾 Save Log",
            width=100,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._export_logs
        )
        btn_export.pack(side="right", padx=(8, 0))

        btn_clear = ctk.CTkButton(
            actions_bar,
            text="🧹 Clear Logs",
            width=100,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._clear_logs
        )
        btn_clear.pack(side="right")

        # 4. Text Console with Modern Monospace Styling
        self.log_textbox = ctk.CTkTextbox(
            self.tab_dashboard,
            font=ctk.CTkFont(family="Consolas" if os.name == "nt" else "Monospace", size=12),
            wrap="word",
            fg_color=("#FFFFFF", "#1C1C1F"),
            text_color=("#0F172A", "#E2E8F0"),
            border_width=1,
            border_color=("#CBD5E1", "#323338"),
            corner_radius=8
        )
        self.log_textbox.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        self._log(f"Defrostr {APP_VERSION} initialized. Multi-AI MCP Cockpit ready.")

    def _setup_memory_tab(self):
        self._all_memories = []

        top_bar = ctk.CTkFrame(self.tab_memory, fg_color="transparent")
        top_bar.pack(fill="x", padx=15, pady=(12, 8))

        right_btns = ctk.CTkFrame(top_bar, fg_color="transparent")
        right_btns.pack(side="right", padx=(10, 0))

        title_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        title_box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            title_box,
            text="🧠 Persistent Memory & Knowledge Vault",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Cross-session long-term memory for Mammouth.ai. Persistent SQLite backend with real-time indexing.",
            font=ctk.CTkFont(size=12),
            text_color=THEME_TEXT_MUTED,
            wraplength=480,
            justify="left"
        ).pack(anchor="w")

        btn_refresh = ctk.CTkButton(
            right_btns,
            text="🔄 Refresh",
            width=90,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            font=ctk.CTkFont(weight="bold"),
            command=self._refresh_memory_list
        )
        btn_refresh.pack(side="left", padx=(0, 8))

        btn_add = ctk.CTkButton(
            right_btns,
            text="➕ Add Memory",
            width=130,
            height=32,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._add_memory
        )
        btn_add.pack(side="left")

        # Filter & Search Bar
        filter_bar = ctk.CTkFrame(self.tab_memory, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=8)
        filter_bar.pack(fill="x", padx=15, pady=(0, 10))

        filter_inner = ctk.CTkFrame(filter_bar, fg_color="transparent")
        filter_inner.pack(fill="x", padx=12, pady=8)

        # Search box
        self.entry_memory_search = ctk.CTkEntry(
            filter_inner,
            placeholder_text="🔍 Search memories by key, content, or category...",
            width=340,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        self.entry_memory_search.pack(side="left", padx=(0, 12))
        self.entry_memory_search.bind("<KeyRelease>", lambda e: self._on_memory_filter_change())

        # Category Filter Dropdown
        ctk.CTkLabel(filter_inner, text="Category:", font=ctk.CTkFont(size=12, weight="bold"), text_color=THEME_TEXT_MUTED).pack(side="left", padx=(0, 6))
        self.opt_memory_category = ctk.CTkOptionMenu(
            filter_inner,
            values=["All Categories"],
            command=lambda v: self._on_memory_filter_change(),
            fg_color=THEME_INPUT_BG,
            text_color=THEME_TEXT_PRIMARY,
            button_color=THEME_ACCENT,
            button_hover_color=THEME_ACCENT_HOVER,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            width=160
        )
        self.opt_memory_category.pack(side="left", padx=(0, 15))

        # Stats Telemetry Label
        self.lbl_memory_stats = ctk.CTkLabel(
            filter_inner,
            text="0 Memories | 0 Categories",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=THEME_ACCENT
        )
        self.lbl_memory_stats.pack(side="right")

        # Scrollable list for memory cards
        self.memory_scroll = ctk.CTkScrollableFrame(self.tab_memory, fg_color="transparent")
        self.memory_scroll.pack(fill="both", expand=True, padx=15, pady=(0, 12))

        self._refresh_memory_list()

    def _refresh_memory_list(self):
        try:
            self._all_memories = memory_get_all(limit=500)
            cats = memory_get_categories()
            menu_cats = ["All Categories"] + sorted(list(set(cats)))
            if hasattr(self, "opt_memory_category"):
                current_selected = self.opt_memory_category.get()
                self.opt_memory_category.configure(values=menu_cats)
                if current_selected in menu_cats:
                    self.opt_memory_category.set(current_selected)
                else:
                    self.opt_memory_category.set("All Categories")

            stats = memory_get_stats()
            if hasattr(self, "lbl_memory_stats"):
                total_cnt = stats.get("total", 0)
                cat_cnt = stats.get("categories", 0)
                tot_chars = stats.get("total_chars", 0)
                size_str = f"{tot_chars} chars" if tot_chars < 1024 else f"{tot_chars / 1024:.1f} KB"
                self.lbl_memory_stats.configure(
                    text=f"📚 {total_cnt} Memories  |  🏷️ {cat_cnt} Categories  |  💾 {size_str}"
                )
        except Exception as e:
            self._all_memories = []
            self._log(f"[MEMORY] Error refreshing memory list: {e}")

        self._render_memory_cards()

    def _on_memory_filter_change(self):
        self._render_memory_cards()

    def _render_memory_cards(self):
        if not hasattr(self, "memory_scroll"):
            return

        for w in self.memory_scroll.winfo_children():
            w.destroy()

        search_q = self.entry_memory_search.get().strip().lower() if hasattr(self, "entry_memory_search") else ""
        selected_cat = self.opt_memory_category.get() if hasattr(self, "opt_memory_category") else "All Categories"

        filtered = []
        for m in getattr(self, "_all_memories", []):
            if selected_cat != "All Categories" and m.get("category", "") != selected_cat:
                continue
            if search_q:
                k_match = search_q in m.get("key", "").lower()
                c_match = search_q in m.get("content", "").lower()
                cat_match = search_q in m.get("category", "").lower()
                if not (k_match or c_match or cat_match):
                    continue
            filtered.append(m)

        if not filtered:
            empty_card = ctk.CTkFrame(
                self.memory_scroll,
                fg_color=THEME_CARD_BG,
                border_width=1,
                border_color=THEME_CARD_BORDER,
                corner_radius=10
            )
            empty_card.pack(fill="x", pady=20, padx=10)
            msg = "No memories found matching your search." if (search_q or selected_cat != "All Categories") else (
                "No persistent memories stored yet.\n\nClick '➕ Add Memory' above to add sovereign notes, preferences, or instructions,\n"
                "or let Mammouth.ai save memories automatically using the memory_save tool!"
            )
            ctk.CTkLabel(
                empty_card,
                text=msg,
                font=ctk.CTkFont(size=13),
                text_color=THEME_TEXT_MUTED
            ).pack(padx=20, pady=30)
            return

        for item in filtered:
            card = ctk.CTkFrame(
                self.memory_scroll,
                fg_color=THEME_CARD_BG,
                border_width=1,
                border_color=THEME_CARD_BORDER,
                corner_radius=10
            )
            card.pack(fill="x", pady=6)

            # Card Header (Key, Category Pill, Timestamp, Action Buttons)
            header_row = ctk.CTkFrame(card, fg_color="transparent")
            header_row.pack(fill="x", padx=15, pady=(12, 6))

            left_header = ctk.CTkFrame(header_row, fg_color="transparent")
            left_header.pack(side="left", fill="x", expand=True)

            key_lbl = ctk.CTkLabel(
                left_header,
                text=f"🧠 {item.get('key', '')}",
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color=THEME_TEXT_PRIMARY
            )
            key_lbl.pack(side="left")

            # Category pill badge
            cat_name = item.get("category", "general")
            cat_badge = ctk.CTkFrame(
                left_header,
                fg_color=("#E0E7FF", "#2E3654") if cat_name != "general" else ("#F1F5F9", "#334155"),
                border_width=1,
                border_color=("#C7D2FE", "#434D77") if cat_name != "general" else ("#CBD5E1", "#475569"),
                corner_radius=5
            )
            cat_badge.pack(side="left", padx=10)
            ctk.CTkLabel(
                cat_badge,
                text=f"🏷️ {cat_name}",
                font=ctk.CTkFont(size=10, weight="bold"),
                text_color=("#4338CA", "#A5B4FC") if cat_name != "general" else THEME_TEXT_MUTED
            ).pack(padx=5, pady=1)

            # Updated timestamp & length
            upd = item.get("updated_at", "")[:19].replace("T", " ")
            chars = len(item.get("content", ""))
            chars_str = f"{chars} chars" if chars < 1024 else f"{chars / 1024:.1f} KB"
            ctk.CTkLabel(
                left_header,
                text=f"•  Updated: {upd}  ({chars_str})",
                font=ctk.CTkFont(size=11),
                text_color=THEME_TEXT_MUTED
            ).pack(side="left", padx=5)

            # Action Buttons Box
            btn_box = ctk.CTkFrame(header_row, fg_color="transparent")
            btn_box.pack(side="right")

            btn_copy = ctk.CTkButton(
                btn_box,
                text="📋 Copy",
                width=75,
                height=28,
                fg_color=THEME_BTN_SEC_BG,
                hover_color=THEME_BTN_SEC_HOVER,
                text_color=THEME_TEXT_PRIMARY,
                border_width=1,
                border_color=THEME_BTN_SEC_BORDER,
                font=ctk.CTkFont(size=11, weight="bold"),
            )
            content_val = item.get("content", "")
            btn_copy.configure(command=lambda c=content_val, b=btn_copy: self._copy_memory_content(c, b))
            btn_copy.pack(side="left", padx=3)

            btn_edit = ctk.CTkButton(
                btn_box,
                text="✏️ Edit",
                width=70,
                height=28,
                fg_color=THEME_BTN_SEC_BG,
                hover_color=THEME_BTN_SEC_HOVER,
                text_color=THEME_TEXT_PRIMARY,
                border_width=1,
                border_color=THEME_BTN_SEC_BORDER,
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda m=item: self._edit_memory(m)
            )
            btn_edit.pack(side="left", padx=3)

            key_val = item.get("key", "")
            btn_del = ctk.CTkButton(
                btn_box,
                text="🗑️ Delete",
                width=75,
                height=28,
                fg_color=("#FEF2F2", "#3B1D22"),
                hover_color=("#FEE2E2", "#4C242B"),
                text_color=("#DC2626", "#F87171"),
                border_width=1,
                border_color=("#FECACA", "#5C2B34"),
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda k=key_val: self._delete_memory(k)
            )
            btn_del.pack(side="left", padx=3)

            # Content preview textbox
            content_text = item.get("content", "")
            lines_cnt = min(8, max(2, len(content_text.splitlines())))
            tb_height = min(150, max(50, lines_cnt * 20))
            tb = ctk.CTkTextbox(
                card,
                height=tb_height,
                fg_color=THEME_INPUT_BG,
                border_width=1,
                border_color=THEME_CARD_BORDER,
                text_color=THEME_TEXT_PRIMARY,
                wrap="word",
                font=ctk.CTkFont(family="Consolas" if os.name == "nt" else "Monospace", size=11)
            )
            tb.pack(fill="x", padx=15, pady=(2, 12))
            tb.insert("1.0", content_text)
            tb.configure(state="disabled")

    def _add_memory(self):
        dlg = MemoryDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            k = dlg.result["key"]
            cat = dlg.result["category"]
            cnt = dlg.result["content"]
            res = memory_save(key=k, content=cnt, category=cat)
            self._log(f"[MEMORY] 💾 Saved memory '{k}' in category '{cat}': {res}")
            self.show_toast("Memory Saved", f"Successfully saved memory '{k}'.")
            self._refresh_memory_list()

    def _edit_memory(self, item: dict[str, Any]):
        dlg = MemoryDialog(self, memory_data=item, key=item.get("key", ""))
        self.wait_window(dlg)
        if dlg.result:
            k = dlg.result["key"]
            cat = dlg.result["category"]
            cnt = dlg.result["content"]
            res = memory_save(key=k, content=cnt, category=cat)
            self._log(f"[MEMORY] ✏️ Updated memory '{k}': {res}")
            self.show_toast("Memory Updated", f"Successfully updated memory '{k}'.")
            self._refresh_memory_list()

    def _delete_memory(self, key: str):
        if not key:
            return
        if not messagebox.askyesno("Confirm Deletion", f"Are you sure you want to delete memory '{key}'?\n\nThis cannot be undone.", parent=self):
            return
        res = memory_delete(key=key)
        self._log(f"[MEMORY] 🗑️ Deleted memory '{key}': {res}")
        self.show_toast("Memory Deleted", f"Deleted memory '{key}'.")
        self._refresh_memory_list()

    def _copy_memory_content(self, text: str, btn: ctk.CTkButton):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            orig_text = btn.cget("text")
            btn.configure(text="✓ Copied!", text_color=THEME_SUCCESS)
            self.after(1600, lambda: btn.configure(text=orig_text, text_color=THEME_TEXT_PRIMARY))
        except Exception as e:
            self._log(f"[MEMORY] Error copying to clipboard: {e}")

    def _setup_prompts_tab(self):
        top_bar = ctk.CTkFrame(self.tab_prompts, fg_color="transparent")
        top_bar.pack(fill="x", padx=15, pady=(12, 10))

        title_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        title_box.pack(side="left")
        ctk.CTkLabel(
            title_box,
            text="📖 AI Prompt Catalog (ChatGPT, Claude & Mammouth.ai)",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Optimized prompts for ChatGPT, Claude & Mammouth.ai. Copy to clipboard or send directly into the active chat.",
            font=ctk.CTkFont(size=12),
            text_color=THEME_TEXT_MUTED
        ).pack(anchor="w")

        scroll = ctk.CTkScrollableFrame(self.tab_prompts, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=15, pady=(0, 15))

        prompts = [
            (
                "🖥️ Screen Inspection & OCR",
                "Vision",
                "Captures your screen for Mammouth to inspect menus, errors, and visual content.",
                "Use the screen_capture tool (target='fullscreen', monitor=1) to take a screenshot of my screen and analyze currently visible windows, error messages, and contents."
            ),
            (
                "📊 System Diagnostics & Top Processes",
                "System",
                "Queries active background processes and their resource consumption.",
                "Perform system diagnostics using system_get_processes and show me the top 5 processes by memory and CPU usage in a clear table."
            ),
            (
                "📁 Workspace Project Scaffolding",
                "Files",
                "Creates a new script or configuration directly in the local workspace.",
                "Create a new Python file 'pipeline.py' in the local workspace using file_write. Implement a clean pipeline with proper error handling and documentation."
            ),
            (
                "💻 Mammouth Code CLI Task",
                "Coding Agent",
                "Launches a coding task headlessly or in an interactive terminal with Mammouth Code.",
                "Use mammouth_code (action='run_task') to start a task: 'Analyze the current project and scaffold a modular REST API with tests'."
            ),
            (
                "☁️ Google Drive File Search",
                "Cloud",
                "Searches connected Google Drive documents for keywords.",
                "Use gdrive_list to search for recent documents and summarize file names, links, and last modified dates in a table."
            ),
            (
                "🐧 SSH Linux Server Health Check",
                "Remote",
                "Executes status commands on saved PuTTY/SSH host profiles.",
                "Use ssh_exec_command on my saved Linux host to run 'uptime && df -h && free -m' and summarize the server health status."
            ),
        ]

        for title, category, desc, prompt_text in prompts:
            card = ctk.CTkFrame(
                scroll,
                fg_color=THEME_CARD_BG,
                border_width=1,
                border_color=THEME_CARD_BORDER,
                corner_radius=10
            )
            card.pack(fill="x", pady=6)

            left = ctk.CTkFrame(card, fg_color="transparent")
            left.pack(side="left", padx=15, pady=12, fill="x", expand=True)

            t_row = ctk.CTkFrame(left, fg_color="transparent")
            t_row.pack(anchor="w")

            ctk.CTkLabel(
                t_row,
                text=title,
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color=THEME_TEXT_PRIMARY
            ).pack(side="left")

            badge = ctk.CTkFrame(
                t_row,
                fg_color=("#F1F5F9", "#1E2028"),
                border_width=1,
                border_color=THEME_CARD_BORDER,
                corner_radius=5
            )
            badge.pack(side="left", padx=8)
            ctk.CTkLabel(
                badge,
                text=f" {category} ",
                font=ctk.CTkFont(size=10, weight="bold"),
                text_color=("#059669", "#10B981")
            ).pack(padx=3, pady=1)

            ctk.CTkLabel(
                left,
                text=desc,
                font=ctk.CTkFont(size=12),
                text_color=("#64748B", "#A0A0A5"),
                anchor="w"
            ).pack(anchor="w", pady=(2, 6))

            prompt_box = ctk.CTkFrame(
                left,
                fg_color=THEME_INPUT_BG,
                border_width=1,
                border_color=("#E2E8F0", "#323338"),
                corner_radius=6
            )
            prompt_box.pack(fill="x")

            ctk.CTkLabel(
                prompt_box,
                text=prompt_text,
                font=ctk.CTkFont(size=11, family="Consolas" if os.name == "nt" else "Monospace"),
                text_color=("#334155", "#E2E8F0"),
                wraplength=600,
                justify="left",
                anchor="w"
            ).pack(fill="x", padx=10, pady=8)

            btn_box = ctk.CTkFrame(card, fg_color="transparent")
            btn_box.pack(side="right", padx=15, pady=12)

            btn_send_chat = ctk.CTkButton(
                btn_box,
                text="🚀 Send to Chat",
                width=130,
                height=32,
                fg_color=THEME_ACCENT,
                hover_color=THEME_ACCENT_HOVER,
                text_color="#FFFFFF",
                font=ctk.CTkFont(weight="bold"),
                command=lambda p=prompt_text: self._send_prompt_to_active_chat(p)
            )
            btn_send_chat.pack(side="right", padx=(6, 0))

            btn_copy = ctk.CTkButton(
                btn_box,
                text="📋 Copy Prompt",
                width=130,
                height=32,
                fg_color=("#059669", "#10B981"),
                hover_color=("#047857", "#059669"),
                text_color="#FFFFFF",
                font=ctk.CTkFont(weight="bold"),
                command=lambda p=prompt_text: self._copy_to_clipboard(p, "Prompt")
            )
            btn_copy.pack(side="right")

    def _send_prompt_to_active_chat(self, prompt_text: str):
        """Switch to active AI web chat (ChatGPT, Claude or Mammouth) and inject + submit the prompt."""
        self._switch_to_active_chat_tab()
        active_browser = self._get_active_chat_browser()
        if active_browser and hasattr(active_browser, "send_chat_prompt"):
            active_browser.send_chat_prompt(prompt_text, auto_submit=True, delay_ms=350)
            active_key = self._get_active_chat_tab_key()
            self._log(f"[CHAT] Dispatched prompt to {active_key}: '{prompt_text[:50]}...'")
            if self._kanban_tracking_allowed():
                try:
                    from modules.tasks_kanban import record_chat_task_started

                    record_chat_task_started(
                        target=active_key,
                        prompt=prompt_text,
                        source="prompt_catalog",
                        status="in_progress",
                        result_summary=f"Dispatched to {active_key}",
                    )
                except Exception:
                    pass

    def _on_scheduler_changed(self):
        if self.__dict__.get("_is_destroyed", False):
            return
        try:
            self.after(0, self._refresh_task_cards)
            self._on_kanban_changed()
        except Exception:
            pass

    def _init_task_scheduler(self):
        """Initialize the automated task scheduler and register event callbacks."""
        if "task_countdown_labels" not in self.__dict__ or self.task_countdown_labels is None:
            self.task_countdown_labels: dict[int, ctk.CTkLabel] = {}
        try:
            self.scheduler_engine = TaskSchedulerEngine.get_instance()
            self.scheduler_engine.register_handler("mammouth_web", self._on_trigger_mammouth_web_task)
            self.scheduler_engine.register_handler("chatgpt_web", self._on_trigger_chatgpt_web_task)
            self.scheduler_engine.register_handler("claude_web", self._on_trigger_claude_web_task)
            self.scheduler_engine.register_handler("gemini_web", self._on_trigger_gemini_web_task)
            self.scheduler_engine.register_handler("buffy_web", self._on_trigger_buffy_web_task)
            self.scheduler_engine.register_handler("agent_web", self._on_trigger_agent_web_task)
            self.scheduler_engine.register_handler("mammouth_code", self._on_trigger_mammouth_code_task)
            self.scheduler_engine.register_handler("powershell", self._on_trigger_powershell_task)
            self.scheduler_engine.register_handler("notification", self._on_trigger_notification_task)
            self.scheduler_engine.register_listener(self._on_scheduler_changed)
            # Only spawn the live background thread for real Tk windows (not headless __new__ test mocks)
            if "tk" in self.__dict__ and self.tk:
                self.scheduler_engine.start_background_loop(poll_interval=1.0)
                self._owns_scheduler_loop = True
            self.after(1000, self._on_scheduler_tick)
            self._log("[TASK SCHEDULER] Initialized and background loop started.")
        except Exception as e:
            self._log(f"[TASK SCHEDULER WARNING] Init failed: {e}")

    def _on_scheduler_tick(self):
        """Runs every 1 second on the Tkinter UI thread to update countdowns (and run fallback check if loop inactive)."""
        if self.__dict__.get("_is_destroyed", False):
            return
        try:
            eng = self.__dict__.get("scheduler_engine")
            if eng and not getattr(eng, "_running", False):
                eng.check_and_run_due_tasks()
            self._update_task_countdowns()
        except Exception as e:
            if not self.__dict__.get("_is_destroyed", False) and hasattr(self, "_log"):
                self._log(f"[TASK SCHEDULER TICK WARNING] {e}")
        finally:
            if not self.__dict__.get("_is_destroyed", False):
                try:
                    self.after(1000, self._on_scheduler_tick)
                except Exception:
                    pass

    def _restore_window_for_task(self):
        """Bring Cockpit out of minimized/withdrawn state so the embedded browser can render and focus."""
        try:
            if hasattr(self, "state") and self.state() == "iconic":
                self.state("normal")
        except Exception:
            pass
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except Exception:
            pass

    def _dispatch_web_chat_task(self, task: dict[str, Any], browser_attr: "str | Callable[[], Any]", switch_fn, label: str) -> str:
        """Shared UI-thread dispatcher for embedded AI web chat targets."""
        prompt = task.get("prompt", "")
        name = task.get("name", "Task")
        task_id = task.get("id")
        target = str(task.get("target") or label)
        runs_done = task.get("runs_done", 0) + 1
        switch_tab = bool(task.get("switch_tab", 1))
        auto_submit = bool(task.get("auto_submit", 1))
        sched_req_id = f"sched-{task_id}-{runs_done}" if task_id is not None else ""

        self._log(f"[TASK SCHEDULER] ⏱️ Triggering '{name}' (Run #{runs_done}) -> {label} Chat")

        def _do_trigger():
            try:
                self._restore_window_for_task()
                if switch_tab:
                    switch_fn()
                if callable(browser_attr):
                    browser = browser_attr()
                else:
                    browser = self.__dict__.get(browser_attr) or getattr(self, browser_attr, None)
                if browser and hasattr(browser, "send_chat_prompt"):
                    ok = browser.send_chat_prompt(prompt, auto_submit=auto_submit, delay_ms=450 if switch_tab else 50)
                    if not ok:
                        self._log(f"[TASK WARNING] {label} browser unavailable for '{name}'.")
                    if self._kanban_tracking_allowed():
                        try:
                            from modules.tasks_kanban import record_chat_task_started

                            record_chat_task_started(
                                target=target,
                                prompt=prompt,
                                source="scheduler",
                                request_id=sched_req_id,
                                status=("in_progress" if auto_submit else "todo") if ok else "blocked",
                                title=name,
                                result_summary=(
                                    f"Scheduler Run #{runs_done} dispatched to {label}"
                                    if ok
                                    else f"{label} browser unavailable"
                                ),
                            )
                        except Exception:
                            pass
                else:
                    self._log(f"[TASK WARNING] {label} browser unavailable for '{name}'.")
            except Exception as ex:
                self._log(f"[TASK WARNING] {label} trigger error: {ex}")

        self.after(0, _do_trigger)
        return f"Dispatched to {label}"

    def _on_trigger_mammouth_web_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Injects prompt into the embedded Mammouth AI Web chat."""
        return self._dispatch_web_chat_task(task, "mammouth_browser", self._switch_to_mammouth_tab, "Mammouth AI Web")

    def _on_trigger_chatgpt_web_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Injects prompt into the embedded ChatGPT Web chat."""
        return self._dispatch_web_chat_task(task, "chatgpt_browser", self._switch_to_chatgpt_tab, "ChatGPT Web")

    def _on_trigger_claude_web_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Injects prompt into the embedded Claude Web chat."""
        return self._dispatch_web_chat_task(task, "claude_browser", self._switch_to_claude_tab, "Claude Web")

    def _on_trigger_gemini_web_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Injects prompt into the embedded Gemini Web chat."""
        return self._dispatch_web_chat_task(task, "gemini_browser", self._switch_to_gemini_tab, "Gemini Web")

    def _get_buffy_web_browser(self):
        br = self._get_builtin_web_app_browser("Buffy", create=True)
        if br is not None and hasattr(br, "ensure_initialized") and not getattr(br, "is_embedded", False):
            try:
                br.ensure_initialized()
            except Exception:
                pass
        return br

    def _switch_to_buffy_tab(self):
        self._select_nav_tab("Buffy")

    def _on_trigger_buffy_web_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Injects prompt into the embedded Buffy chat app."""
        return self._dispatch_web_chat_task(task, self._get_buffy_web_browser, self._switch_to_buffy_tab, "Buffy")

    def _on_trigger_agent_web_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Injects prompt into an Agent Hub agent ('agent_web' = active agent, 'agent_web:<id>' = pinned)."""
        _, agent_id = parse_agent_target(task.get("target", "agent_web"))
        hub_cfg = (self.__dict__.get("config_data") or {}).get("agent_hub") or {}
        name = task.get("name", "Task")
        if not bool(hub_cfg.get("enabled", False)):
            self._log(f"[TASK WARNING] Agent Hub is disabled; '{name}' was not dispatched.")
            return "Error: Agent Hub is disabled in Settings."
        agent = get_agent(hub_cfg, agent_id) if agent_id else self._get_agent_hub_current_agent()
        if agent is None or agent["type"] != "agent":
            msg = f"Agent Hub agent '{agent_id}' is not configured." if agent_id else "No Agent Hub agent is configured."
            self._log(f"[TASK WARNING] {msg} '{name}' was not dispatched.")
            return f"Error: {msg}"
        if not agent.get("enabled", True):
            self._log(f"[TASK WARNING] Agent Hub agent '{agent['id']}' is disabled; '{name}' was not dispatched.")
            return f"Error: Agent Hub agent '{agent['id']}' is disabled."
        aid = agent["id"]
        return self._dispatch_web_chat_task(
            task,
            lambda: self._get_agent_hub_browser(aid, create=True),
            lambda: self._switch_to_agent_hub_tab(aid),
            f"Agent Hub ({agent['name']})",
        )

    def _on_trigger_mammouth_code_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Runs Mammouth Code CLI headlessly."""
        task_id = task.get("id")
        prompt = task.get("prompt", "")
        name = task.get("name", "Task")
        runs_done = task.get("runs_done", 0) + 1
        sched_req_id = f"sched-{task_id}-{runs_done}" if task_id is not None else ""
        self._log(f"[TASK SCHEDULER] 💻 Triggering '{name}' (Run #{runs_done}) -> Mammouth Code CLI")
        if self._kanban_tracking_allowed():
            try:
                from modules.tasks_kanban import record_chat_task_started

                record_chat_task_started(
                    target="mammouth_code",
                    prompt=prompt,
                    source="scheduler",
                    request_id=sched_req_id,
                    status="in_progress",
                    title=name,
                    result_summary=f"Running Mammouth Code CLI (Run #{runs_done})…",
                )
            except Exception:
                pass

        def _run():
            t0 = time.perf_counter()
            try:
                from modules.mammouth_code import run_mammouth_task
                res = run_mammouth_task(task_prompt=prompt, stream_output=False, timeout_seconds=180)
                dur = round((time.perf_counter() - t0) * 1000)
                ok = bool(res.get("success"))
                status_str = "Success" if ok else f"Error: {res.get('error', 'unknown')}"
                self._log(f"[TASK SCHEDULER] Mammouth Code Run #{runs_done} finished: {status_str}")
                if task_id is not None:
                    scheduler_update_run_result(task_id, runs_done, "success" if ok else "error", 0 if ok else -1, status_str, duration_ms=dur)
                if self._kanban_tracking_allowed():
                    try:
                        from modules.tasks_kanban import record_chat_task_finished

                        record_chat_task_finished(
                            request_id=sched_req_id,
                            status="done" if ok else "blocked",
                            target="mammouth_code",
                            prompt=prompt,
                            answer_text=str(res.get("output") or status_str) if ok else "",
                            error_text="" if ok else status_str,
                            source="scheduler",
                            title=name,
                        )
                    except Exception:
                        pass
            except Exception as e:
                dur = round((time.perf_counter() - t0) * 1000)
                self._log(f"[TASK WARNING] Mammouth Code trigger error: {e}")
                if task_id is not None:
                    scheduler_update_run_result(task_id, runs_done, "error", -1, f"Error: {e}", duration_ms=dur)
                if self._kanban_tracking_allowed():
                    try:
                        from modules.tasks_kanban import record_chat_task_finished

                        record_chat_task_finished(
                            request_id=sched_req_id,
                            status="blocked",
                            target="mammouth_code",
                            prompt=prompt,
                            error_text=f"Error: {e}",
                            source="scheduler",
                            title=name,
                        )
                    except Exception:
                        pass

        # Runs up to 180s: never block the Tk scheduler tick with it
        threading.Thread(target=_run, daemon=True, name=f"SchedMammouthCode-{task_id}").start()
        return "Started in background"

    def _on_trigger_powershell_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Runs local PowerShell command."""
        task_id = task.get("id")
        prompt = task.get("prompt", "")
        name = task.get("name", "Task")
        runs_done = task.get("runs_done", 0) + 1
        sched_req_id = f"sched-{task_id}-{runs_done}" if task_id is not None else ""
        self._log(f"[TASK SCHEDULER] ⚡ Triggering '{name}' (Run #{runs_done}) -> PowerShell")

        cfg = load_config()
        if not cfg.get("modules", {}).get("shell_processes", {}).get("enabled", False):
            self._log(f"[TASK SCHEDULER] PowerShell task '{name}' skipped: module 'shell_processes' is disabled.")
            return "Error: shell_processes module disabled"

        if self._kanban_tracking_allowed():
            try:
                from modules.tasks_kanban import record_chat_task_started

                record_chat_task_started(
                    target="powershell",
                    prompt=prompt,
                    source="scheduler",
                    request_id=sched_req_id,
                    status="in_progress",
                    title=name,
                    result_summary=f"Running PowerShell (Run #{runs_done})…",
                )
            except Exception:
                pass

        def _run():
            t0 = time.perf_counter()
            try:
                from modules.shell_processes import command_run
                res = command_run(command=prompt)
                dur = round((time.perf_counter() - t0) * 1000)
                exit_code = res.get("exit_code", -1)
                status = res.get("status", "error")
                out = (res.get("stdout") or "").strip()
                err = (res.get("stderr") or res.get("error") or "").strip()
                self._log(f"[TASK SCHEDULER] PowerShell Run #{runs_done} finished (exit {exit_code}).")
                if status == "permission_denied" or exit_code != 0:
                    summary = f"Error (exit {exit_code}): {err or out or status}"
                    run_st = "error"
                else:
                    summary = f"Exit 0: {out[:200]}" if out else "Exit 0 (OK)"
                    run_st = "success"
                if task_id is not None:
                    scheduler_update_run_result(task_id, runs_done, run_st, exit_code, summary, duration_ms=dur)
                if self._kanban_tracking_allowed():
                    try:
                        from modules.tasks_kanban import record_chat_task_finished

                        record_chat_task_finished(
                            request_id=sched_req_id,
                            status="done" if run_st == "success" else "blocked",
                            target="powershell",
                            prompt=prompt,
                            answer_text=out or summary if run_st == "success" else "",
                            error_text="" if run_st == "success" else summary,
                            source="scheduler",
                            title=name,
                        )
                    except Exception:
                        pass
            except Exception as e:
                dur = round((time.perf_counter() - t0) * 1000)
                self._log(f"[TASK WARNING] PowerShell trigger error: {e}")
                if task_id is not None:
                    scheduler_update_run_result(task_id, runs_done, "error", -1, f"Error: {e}", duration_ms=dur)
                if self._kanban_tracking_allowed():
                    try:
                        from modules.tasks_kanban import record_chat_task_finished

                        record_chat_task_finished(
                            request_id=sched_req_id,
                            status="blocked",
                            target="powershell",
                            prompt=prompt,
                            error_text=f"Error: {e}",
                            source="scheduler",
                            title=name,
                        )
                    except Exception:
                        pass

        threading.Thread(target=_run, daemon=True, name=f"SchedPowerShell-{task_id}").start()
        return "Started in background"

    def _on_trigger_notification_task(self, task: dict[str, Any]) -> str:
        """Trigger handler: Displays desktop alert & sound."""
        prompt = task.get("prompt", "")
        name = task.get("name", "Task")
        runs_done = task.get("runs_done", 0) + 1
        self._log(f"[TASK SCHEDULER] 🔔 Alert: '{name}' (Run #{runs_done}): {prompt[:60]}...")
        if sys.platform == "win32":
            try:
                import winsound
                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            except Exception:
                pass
        return "Notification displayed"

    def _setup_tasks_tab(self):
        """Build the Tasks & Automation UI view."""
        top_bar = ctk.CTkFrame(self.tab_tasks, fg_color="transparent")
        top_bar.pack(fill="x", padx=15, pady=(12, 10))

        # Pack action buttons to the right FIRST so they are never clipped
        btn_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        btn_box.pack(side="right", padx=(10, 0))

        ctk.CTkButton(
            btn_box,
            text="⚽ Live Match Report (5 Min)",
            width=165,
            height=32,
            fg_color=THEME_ACCENT,
            hover_color=THEME_ACCENT_HOVER,
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._quick_start_football_live_task
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_box,
            text="➕ New Task",
            width=130,
            height=32,
            fg_color=THEME_SUCCESS,
            hover_color=THEME_SUCCESS_HOVER,
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self._show_new_task_dialog()
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_box,
            text="🔄",
            width=36,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            command=self._refresh_task_cards
        ).pack(side="left")

        # Title box fills remaining left space with wrapping support
        title_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        title_box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            title_box,
            text="⏱️ Tasks & Automation (Task Scheduler)",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Trigger recurring tasks in Mammouth AI Chat, Code CLI, or system.",
            font=ctk.CTkFont(size=12),
            text_color=THEME_TEXT_MUTED,
            wraplength=480,
            justify="left"
        ).pack(anchor="w")

        # KPI Metrics Row
        self.task_kpi_frame = ctk.CTkFrame(self.tab_tasks, fg_color="transparent")
        self.task_kpi_frame.pack(fill="x", padx=15, pady=(0, 10))

        # Metric 1: Running tasks
        m1 = ctk.CTkFrame(self.task_kpi_frame, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=8)
        m1.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkLabel(m1, text="Running Tasks", font=ctk.CTkFont(size=11), text_color=THEME_TEXT_MUTED).pack(anchor="w", padx=12, pady=(8, 0))
        self.lbl_task_stat_running = ctk.CTkLabel(m1, text="0 active", font=ctk.CTkFont(size=16, weight="bold"), text_color=THEME_SUCCESS)
        self.lbl_task_stat_running.pack(anchor="w", padx=12, pady=(0, 8))

        # Metric 2: Next trigger
        m2 = ctk.CTkFrame(self.task_kpi_frame, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=8)
        m2.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkLabel(m2, text="Next Trigger", font=ctk.CTkFont(size=11), text_color=THEME_TEXT_MUTED).pack(anchor="w", padx=12, pady=(8, 0))
        self.lbl_task_stat_next = ctk.CTkLabel(m2, text="No active task", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY)
        self.lbl_task_stat_next.pack(anchor="w", padx=12, pady=(0, 8))

        # Metric 3: Total executions
        m3 = ctk.CTkFrame(self.task_kpi_frame, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=8)
        m3.pack(side="left", fill="x", expand=True, padx=(8, 0))
        ctk.CTkLabel(m3, text="Total Executions", font=ctk.CTkFont(size=11), text_color=THEME_TEXT_MUTED).pack(anchor="w", padx=12, pady=(8, 0))
        self.lbl_task_stat_total = ctk.CTkLabel(m3, text="0", font=ctk.CTkFont(size=16, weight="bold"), text_color=("#9F6C45", "#C8A37C"))
        self.lbl_task_stat_total.pack(anchor="w", padx=12, pady=(0, 8))

        # Scrollable Tasks Frame
        self.tasks_scroll = ctk.CTkScrollableFrame(self.tab_tasks, fg_color="transparent")
        self.tasks_scroll.pack(fill="both", expand=True, padx=15, pady=(0, 15))

        self._refresh_task_cards()

    def _refresh_task_cards(self):
        """Re-render the list of scheduled tasks cards and update KPI stats."""
        if self.__dict__.get("_is_destroyed", False):
            return
        tasks_scroll = self.__dict__.get("tasks_scroll")
        if tasks_scroll is None:
            return
        if "tk" in self.__dict__ and self.tk:
            try:
                if not self.winfo_exists():
                    return
            except Exception:
                return

        try:
            for w in tasks_scroll.winfo_children():
                try:
                    w.destroy()
                except Exception:
                    pass
        except Exception:
            return

        if "task_countdown_labels" not in self.__dict__ or self.task_countdown_labels is None:
            self.task_countdown_labels = {}
        else:
            self.task_countdown_labels.clear()

        tasks = scheduler_list_tasks()

        # Update KPI metrics
        active_count = len([t for t in tasks if t.get("status") == "active"])
        total_runs = sum(t.get("runs_done", 0) for t in tasks)

        if hasattr(self, "lbl_task_stat_running"):
            self.lbl_task_stat_running.configure(text=f"{active_count} active")
        if hasattr(self, "lbl_task_stat_total"):
            self.lbl_task_stat_total.configure(text=str(total_runs))
        if hasattr(self, "lbl_task_stat_next") and active_count == 0:
            self.lbl_task_stat_next.configure(text="No active task")

        if not tasks:
            empty_card = ctk.CTkFrame(
                self.tasks_scroll,
                fg_color=THEME_CARD_BG,
                border_width=1,
                border_color=THEME_CARD_BORDER,
                corner_radius=12
            )
            empty_card.pack(fill="x", pady=25, padx=20)

            inner = ctk.CTkFrame(empty_card, fg_color="transparent")
            inner.pack(pady=35, padx=20)

            ctk.CTkLabel(inner, text="⏱️", font=ctk.CTkFont(size=44)).pack()
            ctk.CTkLabel(
                inner,
                text="No automated tasks configured yet",
                font=ctk.CTkFont(size=16, weight="bold"),
                text_color=THEME_TEXT_PRIMARY
            ).pack(pady=(10, 4))
            ctk.CTkLabel(
                inner,
                text="Create scheduled tasks to automatically trigger match updates, crypto alerts, or maintenance in Mammouth AI chat.",
                font=ctk.CTkFont(size=12),
                text_color=THEME_TEXT_MUTED,
                wraplength=550,
                justify="center"
            ).pack(pady=(0, 16))

            btn_row = ctk.CTkFrame(inner, fg_color="transparent")
            btn_row.pack()

            ctk.CTkButton(
                btn_row,
                text="⚽ Start Live Football Ticker (Every 5 Min)",
                fg_color=THEME_ACCENT,
                hover_color=THEME_ACCENT_HOVER,
                font=ctk.CTkFont(weight="bold"),
                height=34,
                command=self._quick_start_football_live_task
            ).pack(side="left", padx=6)

            ctk.CTkButton(
                btn_row,
                text="➕ Create Custom Task",
                fg_color=THEME_SUCCESS,
                hover_color=THEME_SUCCESS_HOVER,
                font=ctk.CTkFont(weight="bold"),
                height=34,
                command=lambda: self._show_new_task_dialog()
            ).pack(side="left", padx=6)
            return

        for task in tasks:
            task_id = task["id"]
            name = task.get("name", "Task")
            status = task.get("status", "active")
            target = task.get("target", "mammouth_web")
            interval_sec = task.get("interval_seconds", 300)
            repeats = task.get("repeat_count", 0)
            runs_done = task.get("runs_done", 0)
            prompt = task.get("prompt", "")
            last_run = task.get("last_run", "")

            card = ctk.CTkFrame(
                self.tasks_scroll,
                fg_color=THEME_CARD_BG,
                border_width=1,
                border_color=THEME_CARD_BORDER,
                corner_radius=10
            )
            card.pack(fill="x", pady=6)

            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=15, pady=12)

            # Top Row: Title + Target Badge + Status Badge + Actions
            top_row = ctk.CTkFrame(inner, fg_color="transparent")
            top_row.pack(fill="x", pady=(0, 6))

            # Right action buttons packed FIRST to prevent clipping from long task names
            right_actions = ctk.CTkFrame(top_row, fg_color="transparent")
            right_actions.pack(side="right", padx=(8, 0))

            left_box = ctk.CTkFrame(top_row, fg_color="transparent")
            left_box.pack(side="left", fill="x", expand=True)

            ctk.CTkLabel(
                left_box,
                text=name,
                font=ctk.CTkFont(size=14, weight="bold"),
                text_color=THEME_TEXT_PRIMARY
            ).pack(side="left")

            # Target badge
            target_labels = {
                "chatgpt_web": ("🤖 ChatGPT Web", ("#ECFDF5", "#122B24"), ("#059669", "#10B981")),
                "claude_web": ("🟠 Claude Web", ("#FFF7ED", "#2D1E18"), ("#C2410C", "#E07A5F")),
                "gemini_web": ("✨ Gemini Web", ("#EFF6FF", "#162033"), ("#1D4ED8", "#60A5FA")),
                "buffy_web": ("Buffy", ("#FDF2F8", "#2A1322"), ("#DB2777", "#F472B6")),
                "agent_web": ("🧭 Agent Hub", ("#F0FDFA", "#13302C"), ("#0F766E", "#2DD4BF")),
                "mammouth_web": ("💬 Mammouth AI Web", ("#FFF7ED", "#1F130B"), ("#EA580C", "#FB923C")),
                "mammouth_code": ("💻 Mammouth Code", ("#FEF3C7", "#1F1809"), ("#D97706", "#FBBF24")),
                "powershell": ("⚡ PowerShell", ("#EFF6FF", "#1E293B"), ("#2563EB", "#60A5FA")),
                "notification": ("🔔 Notification", ("#FFFBEB", "#382D1D"), ("#D97706", "#FBBF24"))
            }
            tgt_base, tgt_agent = parse_agent_target(target)
            tgt_text, tgt_bg, tgt_fg = target_labels.get(tgt_base, ("⚙️ Target", ("#F1F5F9", "#1E2028"), ("#64748B", "#94A3B8")))
            if tgt_agent:
                tgt_text = f"{tgt_text}: {tgt_agent}"

            t_badge = ctk.CTkFrame(left_box, fg_color=tgt_bg, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=5)
            t_badge.pack(side="left", padx=8)
            ctk.CTkLabel(t_badge, text=f" {tgt_text} ", font=ctk.CTkFont(size=10, weight="bold"), text_color=tgt_fg).pack(padx=3, pady=1)

            # Status badge
            status_labels = {
                "active": ("🟢 Active", ("#DCFCE7", "#14532D"), ("#16A34A", "#4ADE80")),
                "paused": ("⏸️ Paused", ("#FEF3C7", "#713F12"), ("#D97706", "#FBBF24")),
                "completed": ("🏁 Completed", ("#F1F5F9", "#1E2028"), ("#64748B", "#94A3B8")),
                "stopped": ("⏹️ Stopped", ("#FEE2E2", "#450A0A"), ("#DC2626", "#F87171"))
            }
            st_text, st_bg, st_fg = status_labels.get(status, ("•", ("#F1F5F9", "#1E2028"), ("#64748B", "#94A3B8")))

            s_badge = ctk.CTkFrame(left_box, fg_color=st_bg, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=5)
            s_badge.pack(side="left")
            ctk.CTkLabel(s_badge, text=f" {st_text} ", font=ctk.CTkFont(size=10, weight="bold"), text_color=st_fg).pack(padx=3, pady=1)

            # 1. Trigger Now
            btn_run_now = ctk.CTkButton(
                right_actions,
                text="⚡ Run Now",
                width=115,
                height=28,
                fg_color=("#059669", "#10B981"),
                hover_color=("#047857", "#059669"),
                text_color="#FFFFFF",
                font=ctk.CTkFont(size=11, weight="bold"),
                command=lambda tid=task_id: self._trigger_task_now_ui(tid)
            )
            btn_run_now.pack(side="left", padx=(0, 6))

            # 2. Pause / Resume
            if status == "active":
                btn_pause = ctk.CTkButton(
                    right_actions,
                    text="⏸️ Pause",
                    width=85,
                    height=28,
                    fg_color=THEME_BTN_SEC_BG,
                    hover_color=THEME_BTN_SEC_HOVER,
                    text_color=THEME_TEXT_PRIMARY,
                    font=ctk.CTkFont(size=11),
                    command=lambda tid=task_id: self._pause_task_ui(tid)
                )
                btn_pause.pack(side="left", padx=(0, 6))
            else:
                btn_resume = ctk.CTkButton(
                    right_actions,
                    text="▶️ Start",
                    width=85,
                    height=28,
                    fg_color=THEME_BTN_SEC_BG,
                    hover_color=THEME_BTN_SEC_HOVER,
                    text_color=THEME_TEXT_PRIMARY,
                    font=ctk.CTkFont(size=11),
                    command=lambda tid=task_id: self._resume_task_ui(tid)
                )
                btn_resume.pack(side="left", padx=(0, 6))

            # 3. Delete
            btn_del = ctk.CTkButton(
                right_actions,
                text="🗑️",
                width=32,
                height=28,
                fg_color=("#FEE2E2", "#381E1E"),
                hover_color=("#FECACA", "#542222"),
                text_color=("#DC2626", "#F87171"),
                font=ctk.CTkFont(size=12),
                command=lambda tid=task_id: self._delete_task_ui(tid)
            )
            btn_del.pack(side="left")

            # Second Row: Interval, Runs progress, Countdown timer, Last run
            info_row = ctk.CTkFrame(inner, fg_color="transparent")
            info_row.pack(fill="x", pady=(2, 6))

            interv_min = round(interval_sec / 60, 1)
            interv_str = f"{int(interv_min)} Min" if interv_min.is_integer() else f"{interv_min} Min"

            ctk.CTkLabel(
                info_row,
                text=f"⏱️ Every {interv_str} ({interval_sec}s)",
                font=ctk.CTkFont(size=11),
                text_color=THEME_TEXT_MUTED
            ).pack(side="left", padx=(0, 15))

            rep_str = f"🔁 Run {runs_done} of {repeats}" if repeats > 0 else f"🔁 Run {runs_done} (continuous)"
            ctk.CTkLabel(
                info_row,
                text=rep_str,
                font=ctk.CTkFont(size=11),
                text_color=THEME_TEXT_MUTED
            ).pack(side="left", padx=(0, 15))

            lbl_cd = ctk.CTkLabel(
                info_row,
                text="⏳ Calculating...",
                font=ctk.CTkFont(size=11, weight="bold"),
                text_color=("#4F46E5", "#818CF8")
            )
            lbl_cd.pack(side="left", padx=(0, 15))
            self.task_countdown_labels[task_id] = lbl_cd

            if last_run:
                try:
                    lr_dt = datetime.fromisoformat(last_run)
                    lr_str = lr_dt.strftime("%H:%M:%S")
                except Exception:
                    lr_str = last_run[:19]
                ctk.CTkLabel(
                    info_row,
                    text=f"Last run: {lr_str}",
                    font=ctk.CTkFont(size=11),
                    text_color=THEME_TEXT_MUTED
                ).pack(side="left")

            # Third Row: Prompt Box Preview
            prompt_box = ctk.CTkFrame(
                inner,
                fg_color=THEME_INPUT_BG,
                border_width=1,
                border_color=("#E2E8F0", "#323338"),
                corner_radius=6
            )
            prompt_box.pack(fill="x")

            ctk.CTkLabel(
                prompt_box,
                text=prompt,
                font=ctk.CTkFont(size=11, family="Consolas" if os.name == "nt" else "Monospace"),
                text_color=("#334155", "#E2E8F0"),
                wraplength=640,
                justify="left",
                anchor="w"
            ).pack(fill="x", padx=10, pady=8)

            last_res = str(task.get("last_result") or "").strip()
            if last_res and last_res != "Scheduled":
                is_err = last_res.lower().startswith("error") or "skipped" in last_res.lower()
                res_color = ("#DC2626", "#F87171") if is_err else ("#059669", "#34D399")
                ctk.CTkLabel(
                    inner,
                    text=f"Status: {last_res[:140]}",
                    font=ctk.CTkFont(size=10, weight="bold" if is_err else "normal"),
                    text_color=res_color,
                    anchor="w"
                ).pack(fill="x", pady=(4, 0))

        # Trigger countdown calculation immediately
        self._update_task_countdowns()

    def _update_task_countdowns(self):
        """Update live countdown labels on all rendered task cards."""
        labels = self.__dict__.get("task_countdown_labels")
        if not labels:
            if hasattr(self, "lbl_task_stat_next"):
                try:
                    self.lbl_task_stat_next.configure(text="No active task")
                except Exception:
                    pass
            return

        try:
            now_dt = datetime.now()
            earliest_dt = None
            earliest_task_name = None

            tasks = scheduler_list_tasks()
            task_map = {t["id"]: t for t in tasks}

            for tid, lbl in list(labels.items()):
                try:
                    task = task_map.get(tid)
                    if not task:
                        continue

                    status = task.get("status", "active")
                    next_run = task.get("next_run", "")

                    if status == "active" and next_run:
                        try:
                            nr_dt = datetime.fromisoformat(next_run)
                            if nr_dt.tzinfo is not None:
                                nr_dt = nr_dt.astimezone().replace(tzinfo=None)
                            diff = (nr_dt - now_dt).total_seconds()
                            if diff > 0:
                                mm = int(diff) // 60
                                ss = int(diff) % 60
                                lbl.configure(text=f"⏳ Next trigger: {mm:02d}:{ss:02d} min", text_color=("#4F46E5", "#818CF8"))
                            else:
                                lbl.configure(text="⏳ Executing...", text_color=("#059669", "#10B981"))

                            if earliest_dt is None or nr_dt < earliest_dt:
                                earliest_dt = nr_dt
                                earliest_task_name = task.get("name", "Task")
                        except Exception:
                            try:
                                lbl.configure(text=f"⏳ {next_run[:19]}")
                            except Exception:
                                pass
                    elif status == "paused":
                        lbl.configure(text="⏸️ Paused", text_color=("#D97706", "#FBBF24"))
                    elif status == "completed":
                        lbl.configure(text="🏁 Completed", text_color=THEME_TEXT_MUTED)
                    elif status == "stopped":
                        lbl.configure(text="⏹️ Stopped", text_color=("#DC2626", "#F87171"))
                except Exception:
                    pass

            if hasattr(self, "lbl_task_stat_next"):
                if earliest_dt is not None:
                    try:
                        e_diff = (earliest_dt - now_dt).total_seconds()
                        if e_diff > 0:
                            mm = int(e_diff) // 60
                            ss = int(e_diff) % 60
                            short_name = (earliest_task_name[:16] + "...") if len(earliest_task_name or "") > 18 else earliest_task_name
                            self.lbl_task_stat_next.configure(text=f"{mm:02d}:{ss:02d} min ({short_name})")
                        else:
                            self.lbl_task_stat_next.configure(text="Executing...")
                    except Exception:
                        self.lbl_task_stat_next.configure(text="Scheduled")
                else:
                    self.lbl_task_stat_next.configure(text="No active task")
        except Exception as err:
            if hasattr(self, "_log"):
                try:
                    self._log(f"[TASK COUNTDOWN ERROR] {err}")
                except Exception:
                    pass

    def _trigger_task_now_ui(self, task_id: int):
        res = scheduler_trigger_task_now(task_id)
        if isinstance(res, dict) and "error" in res:
            self._log(f"[TASK WARNING] Could not trigger task #{task_id}: {res['error']}")
        else:
            self._log(f"[TASK SCHEDULER] ⚡ Immediate trigger queued for task #{task_id}.")
        self._refresh_task_cards()

    def _pause_task_ui(self, task_id: int):
        scheduler_pause_task(task_id)
        self._refresh_task_cards()

    def _resume_task_ui(self, task_id: int):
        scheduler_resume_task(task_id)
        self._refresh_task_cards()

    def _delete_task_ui(self, task_id: int):
        scheduler_delete_task(task_id)
        self._refresh_task_cards()

    def _quick_start_football_live_task(self):
        """1-Click shortcut: Creates and launches the 5-minute football live ticker task immediately."""
        active_tab = self._get_active_chat_tab_key()
        target_web = {
            "🤖 ChatGPT Web": "chatgpt_web",
            "🟠 Claude Web": "claude_web",
            "✨ Gemini Web": "gemini_web",
            "💬 Mammouth AI Web": "mammouth_web",
            AGENT_HUB_TAB_KEY: "agent_web",
        }.get(active_tab, "mammouth_web")
        task = scheduler_create_task(
            name="⚽ Live Match Report: Football",
            prompt="Provide a detailed live report of the ongoing football match: Search the web for current score, goals, cards, substitutions, and match events over the last 5 minutes.",
            interval_seconds=300,
            repeat_count=20,
            target=target_web,
            auto_submit=True,
            switch_tab=True,
            start_immediately=True
        )
        if isinstance(task, dict) and "error" in task:
            messagebox.showerror("Task Creation Error", task["error"], parent=self)
            return
        self._log(f"[TASK SCHEDULER] ⚽ Football live report started (ID #{task.get('id')}, target={target_web}). Next trigger in 1-2s, then every 5 minutes.")
        self._select_nav_tab("⏱️ Tasks & Automation")
        self._refresh_task_cards()

    def _show_new_task_dialog(self, preset_id: str | None = None):
        """Modal dialog to configure and launch a new scheduled automated task."""
        dlg = ctk.CTkToplevel(self)
        self.new_task_dialog = dlg
        dlg.title("Create New Automated Task")
        fit_window_to_screen(dlg, 640, 580, min_width=420, min_height=300, anchor=self)
        dlg.grab_set()

        content = ctk.CTkScrollableFrame(dlg, fg_color="transparent", corner_radius=0)
        content.pack(fill="both", expand=True, padx=12, pady=10)
        dlg.body = content

        ctk.CTkLabel(
            content,
            text="⏱️ New Automated Task",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, 2))
        ctk.CTkLabel(
            content,
            text="Define name, interval, and the prompt to execute automatically.",
            font=ctk.CTkFont(size=12),
            text_color=THEME_TEXT_MUTED
        ).pack(anchor="w", pady=(0, 14))

        # Preset selector
        presets = scheduler_get_presets()
        preset_names = ["-- Select Preset (Optional) --"] + [p["name"] for p in presets]

        ctk.CTkLabel(content, text="Preset (Optional):", font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w")

        def on_preset_selected(choice):
            for p in presets:
                if p["name"] == choice:
                    entry_name.delete(0, "end")
                    entry_name.insert(0, p["name"])

                    txt_prompt.delete("1.0", "end")
                    txt_prompt.insert("1.0", p["prompt"])

                    entry_interval.delete(0, "end")
                    entry_interval.insert(0, str(round(p["interval_seconds"] / 60, 1)))

                    entry_repeats.delete(0, "end")
                    entry_repeats.insert(0, str(p.get("repeat_count", 0)))

                    tgt_labels_rev = {
                        "chatgpt_web": "🤖 ChatGPT Web Chat",
                        "claude_web": "🟠 Claude Web Chat",
                        "gemini_web": "✨ Gemini Web Chat",
                        "buffy_web": "Buffy",
                        "agent_web": "🧭 Agent Hub Chat",
                        "mammouth_web": "💬 Mammouth AI Web Chat",
                        "mammouth_code": "💻 Mammouth Code CLI",
                        "powershell": "⚡ PowerShell",
                        "notification": "🔔 Notification"
                    }
                    default_web_label = {
                        "🤖 ChatGPT Web": "🤖 ChatGPT Web Chat",
                        "🟠 Claude Web": "🟠 Claude Web Chat",
                        "✨ Gemini Web": "✨ Gemini Web Chat",
                        "Buffy": "Buffy",
                        AGENT_HUB_TAB_KEY: "🧭 Agent Hub Chat",
                    }.get(self._get_active_chat_tab_key(), "💬 Mammouth AI Web Chat")
                    raw_tgt = p.get("target", "mammouth_web")
                    menu_target.set(default_web_label if raw_tgt == "mammouth_web" else tgt_labels_rev.get(raw_tgt, default_web_label))
                    break

        menu_presets = ctk.CTkOptionMenu(content, values=preset_names, command=on_preset_selected, width=600)
        menu_presets.pack(fill="x", pady=(2, 10))

        # Task Name
        ctk.CTkLabel(content, text="Task Name:", font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w")
        entry_name = ctk.CTkEntry(content, placeholder_text="e.g. ⚽ Live Football Match Report", width=600)
        entry_name.pack(fill="x", pady=(2, 10))

        # Action Prompt
        ctk.CTkLabel(content, text="Prompt / Command (sent on each trigger):", font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w")
        txt_prompt = ctk.CTkTextbox(content, height=110, font=ctk.CTkFont(size=12))
        txt_prompt.pack(fill="x", pady=(2, 10))

        # Timing grid: Interval + Repeats + Target
        grid_frame = ctk.CTkFrame(content, fg_color="transparent")
        grid_frame.pack(fill="x", pady=(0, 10))

        # Col 1: Interval in minutes
        col1 = ctk.CTkFrame(grid_frame, fg_color="transparent")
        col1.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkLabel(col1, text="Interval (Minutes):", font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w")
        entry_interval = ctk.CTkEntry(col1)
        entry_interval.insert(0, "5.0")
        entry_interval.pack(fill="x", pady=(2, 0))

        # Col 2: Max Repeats (0 = infinite)
        col2 = ctk.CTkFrame(grid_frame, fg_color="transparent")
        col2.pack(side="left", fill="x", expand=True, padx=3)
        ctk.CTkLabel(col2, text="Repeat Count (0 = Continuous):", font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w")
        entry_repeats = ctk.CTkEntry(col2)
        entry_repeats.insert(0, "20")
        entry_repeats.pack(fill="x", pady=(2, 0))

        # Col 3: Target
        col3 = ctk.CTkFrame(grid_frame, fg_color="transparent")
        col3.pack(side="left", fill="x", expand=True, padx=(6, 0))
        ctk.CTkLabel(col3, text="Execution Target:", font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w")
        target_options = [
            "🤖 ChatGPT Web Chat",
            "🟠 Claude Web Chat",
            "✨ Gemini Web Chat",
            "💬 Mammouth AI Web Chat",
            "Buffy",
            "💻 Mammouth Code CLI",
            "⚡ PowerShell",
            "🔔 Notification"
        ]
        agent_target_map = self._agent_hub_target_options()
        if agent_target_map:
            target_options[0:0] = list(agent_target_map.keys())  # Agent Hub first, like the tabs
        menu_target = ctk.CTkOptionMenu(col3, values=target_options)
        menu_target.set({
            "🤖 ChatGPT Web": "🤖 ChatGPT Web Chat",
            "🟠 Claude Web": "🟠 Claude Web Chat",
            "✨ Gemini Web": "✨ Gemini Web Chat",
            "Buffy": "Buffy",
            AGENT_HUB_TAB_KEY: "🧭 Agent Hub Chat" if agent_target_map else "💬 Mammouth AI Web Chat",
        }.get(self._get_active_chat_tab_key(), "💬 Mammouth AI Web Chat"))
        menu_target.pack(fill="x", pady=(2, 0))

        # Checkbox: Start immediately
        chk_immediate_var = ctk.BooleanVar(value=True)
        chk_immediate = ctk.CTkCheckBox(
            content,
            text="Trigger first execution immediately (after 2s, then on interval)",
            variable=chk_immediate_var,
            font=ctk.CTkFont(size=12)
        )
        chk_immediate.pack(anchor="w", pady=(4, 16))

        # Apply preset if one was requested
        if preset_id:
            for p in presets:
                if p["id"] == preset_id:
                    menu_presets.set(p["name"])
                    on_preset_selected(p["name"])
                    break
        else:
            # Default to football live ticker as example!
            menu_presets.set(presets[0]["name"])
            on_preset_selected(presets[0]["name"])

        # Bottom Buttons
        btn_box = ctk.CTkFrame(content, fg_color="transparent")
        btn_box.pack(fill="x")

        def submit():
            name = entry_name.get().strip()
            prompt = txt_prompt.get("1.0", "end").strip()
            if not name:
                messagebox.showerror("Error", "Please enter a name for the task.", parent=dlg)
                return
            if not prompt:
                messagebox.showerror("Error", "Please enter a prompt.", parent=dlg)
                return

            try:
                interv_m = float(entry_interval.get().replace(",", "."))
                interv_sec = max(10, int(interv_m * 60))
            except ValueError:
                interv_sec = 300

            try:
                repeats = max(0, int(entry_repeats.get()))
            except ValueError:
                repeats = 0

            tgt_map = {
                "🤖 ChatGPT Web Chat": "chatgpt_web",
                "🟠 Claude Web Chat": "claude_web",
                "✨ Gemini Web Chat": "gemini_web",
                "💬 Mammouth AI Web Chat": "mammouth_web",
                "Buffy": "buffy_web",
                "💻 Mammouth Code CLI": "mammouth_code",
                "⚡ PowerShell": "powershell",
                "🔔 Notification": "notification"
            }
            tgt_map.update(agent_target_map)
            target_str = tgt_map.get(menu_target.get(), "chatgpt_web")

            res = scheduler_create_task(
                name=name,
                prompt=prompt,
                interval_seconds=interv_sec,
                repeat_count=repeats,
                target=target_str,
                auto_submit=True,
                switch_tab=True,
                start_immediately=chk_immediate_var.get()
            )
            if isinstance(res, dict) and "error" in res:
                messagebox.showerror("Task Creation Error", res["error"], parent=dlg)
                return

            self._log(f"[TASK SCHEDULER] ✅ New task created: '{name}' (ID #{res.get('id')}, target={target_str}, interval={interv_sec}s).")
            dlg.destroy()
            self._refresh_task_cards()

        ctk.CTkButton(
            btn_box,
            text="Cancel",
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            width=100,
            height=34,
            command=dlg.destroy
        ).pack(side="right", padx=(8, 0))

        ctk.CTkButton(
            btn_box,
            text="✅ Create & Start Task",
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            width=200,
            height=34,
            command=submit
        ).pack(side="right")

    def _count_active_tools(self) -> str:
        prof_id = str(self.config_data.get("server", {}).get("tool_profile", "mammouth_safe")).strip().lower()
        from config import TOOL_PROFILES
        try:
            from server import get_streamlined_tool_counts
            mod_counts, total_tools = get_streamlined_tool_counts()
        except Exception:
            mod_counts = {
                "memory": 3, "tasks_kanban": 1, "task_scheduler": 2, "file_ops": 5,
                "shell_processes": 3, "putty_ssh": 3, "system_monitor": 3, "web_tools": 1,
                "screen_capture": 2, "mammouth_code": 1, "claude_code": 1, "desktop_input": 3,
                "google_drive": 4, "browser_agent": 5, "workspace_memory": 1, "smart_clipboard": 1,
                "tab_control": 6,
            }
            total_tools = 3 + sum(mod_counts.values())

        if prof_id in TOOL_PROFILES and prof_id not in ("all", "custom"):
            p_tools = len(TOOL_PROFILES[prof_id].get("tools", []))
            return f"{p_tools} Promoted ({total_tools} Total)"
        elif prof_id == "custom":
            mods = self.config_data.get("modules", {})
            cnt = 3  # core tools
            for k, v in mods.items():
                if v.get("enabled", True):
                    cnt += mod_counts.get(k, 1)
            return f"{cnt} Custom ({total_tools} Total)"
        else:
            return f"{total_tools} Promoted (All)"

    def _copy_mcp_client_config(self):
        url = self._calculate_active_endpoint_url()
        token = self.config_data.get("server", {}).get("api_token", "")
        # For HTTP transport (Claude Code & Streamable HTTP), normalize endpoint to /mcp
        if url.endswith("/sse"):
            http_url = url[:-4] + "/mcp"
        elif not url.endswith(("/mcp", "/sse")):
            http_url = url.rstrip("/") + "/mcp"
        else:
            http_url = url
        cfg_snippet = {
            "mcpServers": {
                "defrostr": {
                    "type": "http",
                    "url": http_url,
                    "headers": {
                        "Authorization": f"Bearer {token}"
                    }
                }
            }
        }
        json_str = json.dumps(cfg_snippet, indent=2)
        self.clipboard_clear()
        self.clipboard_append(json_str)
        self._log("[CLIPBOARD] Copied MCP JSON configuration snippet.")
        messagebox.showinfo("MCP JSON Config Copied", f"Copied MCP client configuration snippet to clipboard:\n\n{json_str}", parent=self)

    def _export_logs(self):
        f = filedialog.asksaveasfilename(
            title="Save Console Log",
            defaultextension=".txt",
            filetypes=[("Text Files (*.txt)", "*.txt"), ("All Files (*.*)", "*.*")]
        )
        if f:
            content = self.log_textbox.get("1.0", "end")
            Path(f).write_text(content, encoding="utf-8")
            self._log(f"[LOG] Exported console logs to: {f}")
            messagebox.showinfo("Log Saved", f"Successfully exported logs to:\n\n{f}", parent=self)

    def _get_active_workspace(self) -> Path:
        raw = self.config_data.get("server", {}).get("workspace_root", "./workspace")
        raw = os.path.expandvars(os.path.expanduser(str(raw)))
        if not os.path.isabs(raw):
            raw = str((BASE_DIR / raw).resolve())
        p = Path(raw).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    def _update_workspace_button_labels(self):
        """Update workspace buttons across sidebar and cockpit to display active directory name."""
        try:
            ws = self._get_active_workspace()
            name = ws.name or str(ws)
            disp_sidebar = (name[:11] + "…") if len(name) > 12 else name
            disp_cockpit = (name[:14] + "…") if len(name) > 15 else name
            if hasattr(self, "btn_quick_ws") and self.btn_quick_ws:
                self.btn_quick_ws.configure(text=f"📂 {disp_sidebar}")
            if hasattr(self, "btn_ws") and self.btn_ws:
                self.btn_ws.configure(text=f"📂 Open ({disp_cockpit})")
        except Exception:
            pass

    def _open_workspace_folder(self):
        ws = self._get_active_workspace()
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(ws))
            else:
                webbrowser.open(ws.as_uri())
            self._log(f"[EXPLORER] Opened active workspace directory: {ws} (Right-click or 'Choose' to change)")
        except Exception as e:
            self._log(f"[ERROR] Could not open workspace: {e}")

    def _choose_active_workspace(self):
        cur_ws = str(self._get_active_workspace())
        folder = filedialog.askdirectory(title="Choose Active Workspace Folder", initialdir=cur_ws, parent=self)
        if folder:
            norm_folder = str(Path(folder).resolve())
            self.config_data.setdefault("server", {})["workspace_root"] = norm_folder
            save_config(self.config_data)

            if hasattr(self, "entry_workspace"):
                try:
                    self.entry_workspace.delete(0, "end")
                    self.entry_workspace.insert(0, norm_folder)
                except Exception:
                    pass

            if hasattr(self, "ent_mc_ws"):
                try:
                    self.ent_mc_ws.delete(0, "end")
                    self.ent_mc_ws.insert(0, norm_folder)
                except Exception:
                    pass

            self._update_workspace_button_labels()
            self._log(f"[WORKSPACE] 📁 Active workspace updated to: {norm_folder}")

            try:
                from modules.workspace_indexer import workspace_index_directory
                threading.Thread(
                    target=lambda: workspace_index_directory(directory_path=norm_folder),
                    daemon=True
                ).start()
                self._log(f"[WORKSPACE] 🧠 Sovereign memory indexing triggered for: {norm_folder}")
            except Exception:
                pass

            messagebox.showinfo(
                "Active Workspace Changed",
                f"Active workspace successfully set to:\n\n{norm_folder}\n\nAll tools, sandboxing, and terminal environments are now anchored here.",
                parent=self
            )

    def _show_workspace_context_menu(self, event=None):
        try:
            active_ws = str(self._get_active_workspace())
            short_name = os.path.basename(active_ws) or active_ws
            menu = tk.Menu(self, tearoff=0, bg="#1E293B", fg="#F8FAFC", activebackground="#38BDF8", activeforeground="#0F172A", font=("Segoe UI", 9))
            menu.add_command(label=f"📂 Open Folder in Explorer ({short_name})", command=self._open_workspace_folder)
            menu.add_command(label="📁 Choose Active Workspace Directory...", command=self._choose_active_workspace)
            menu.add_separator()
            menu.add_command(label=f"📋 Copy Workspace Path ({short_name})", command=lambda: self._copy_workspace_path_to_clipboard(active_ws))

            self._ws_context_menu = menu
            if event and hasattr(event, "x_root") and hasattr(event, "y_root"):
                menu.tk_popup(event.x_root, event.y_root)
            else:
                menu.tk_popup(self.winfo_pointerx(), self.winfo_pointery())
        except Exception as e:
            self._log(f"[ERROR] Could not display workspace options menu: {e}")

    def _copy_workspace_path_to_clipboard(self, path_str: str):
        try:
            self.clipboard_clear()
            self.clipboard_append(path_str)
            self.update()
            self._log(f"[WORKSPACE] Copied workspace path to clipboard: {path_str}")
        except Exception as e:
            self._log(f"[ERROR] Could not copy path to clipboard: {e}")

    def _start_stats_timer(self):
        def update_stats():
            try:
                import psutil
                cpu = psutil.cpu_percent(interval=None)
                ram = psutil.virtual_memory().percent
                if hasattr(self, "lbl_stat_cpu"):
                    self.lbl_stat_cpu.configure(text=f"💻 CPU: {cpu:.1f}%")
                if hasattr(self, "lbl_stat_ram"):
                    self.lbl_stat_ram.configure(text=f"🧠 RAM: {ram:.1f}%")
                if hasattr(self, "bar_cpu"):
                    self.bar_cpu.set(cpu / 100.0)
                if hasattr(self, "bar_ram"):
                    self.bar_ram.set(ram / 100.0)

                if hasattr(self, "lbl_nav_cpu"):
                    self.lbl_nav_cpu.configure(text=f"CPU: {cpu:.1f}%")
                if hasattr(self, "lbl_nav_ram"):
                    self.lbl_nav_ram.configure(text=f"RAM: {ram:.1f}%")
                if hasattr(self, "bar_nav_cpu"):
                    self.bar_nav_cpu.set(cpu / 100.0)
                if hasattr(self, "bar_nav_ram"):
                    self.bar_nav_ram.set(ram / 100.0)

                # Detect and sync external profile change (e.g. via defroster_catalog tool call)
                try:
                    disk_cfg = load_config()
                    disk_prof_id = str(disk_cfg.get("server", {}).get("tool_profile", "mammouth_safe")).strip().lower()
                    if disk_prof_id != getattr(self, "curr_tool_profile_id", None):
                        self.config_data = disk_cfg
                        self.curr_tool_profile_id = disk_prof_id
                        from config import TOOL_PROFILES
                        disk_label = self._profile_label_by_id.get(disk_prof_id, TOOL_PROFILES.get(disk_prof_id, {}).get("label", disk_prof_id))
                        if hasattr(self, "var_tool_profile") and self.var_tool_profile.get() != disk_label:
                            self.var_tool_profile.set(disk_label)
                        self._update_schema_gauge(disk_prof_id)
                except Exception:
                    pass

                active_cnt = self._count_active_tools()
                if hasattr(self, "lbl_stat_tools"):
                    self.lbl_stat_tools.configure(text=f"⚡ {active_cnt}")
                if hasattr(self, "lbl_nav_tools"):
                    self.lbl_nav_tools.configure(text=f"⚡ {active_cnt}")

                if self.is_server_running and self.server_start_time:
                    elapsed = int(time.time() - self.server_start_time)
                    hrs, rem = divmod(elapsed, 3600)
                    mins, secs = divmod(rem, 60)
                    self.lbl_stat_uptime.configure(text=f"⏱️ Uptime: {hrs:02d}:{mins:02d}:{secs:02d}")
                else:
                    self.lbl_stat_uptime.configure(text="⏱️ Uptime: 00:00:00")
            except Exception:
                pass
            self.after(2000, update_stats)

        self.after(1000, update_stats)

    def _test_screenshot(self):
        try:
            # Test button is a local, user-initiated capture: no consent dialog and no global grant
            from modules.screen_capture import screen_capture_local
            res = screen_capture_local(monitor=1, save_to_workspace=True)

            saved_p = res.get("saved_path") if isinstance(res, dict) else None
            if saved_p and os.path.exists(saved_p):
                self._log(f"[VISION] Screenshot captured successfully: {saved_p}")
                os.startfile(saved_p)
            else:
                self._log(f"[VISION] Screenshot result: {res}")
        except Exception as e:
            self._log(f"[VISION ERROR] {e}")

    def _launch_mammouth_code(self):
        try:
            from modules.mammouth_code import launch_mammouth_terminal, get_mammouth_code_status
            st = get_mammouth_code_status()
            if not st.get("installed"):
                self._select_nav_tab("💻 Mammouth Code CLI")
                self._log("[MAMMOUTH CODE] CLI is not installed. Opened Mammouth Code tab for installation.")
                messagebox.showinfo("Mammouth Code Not Installed", "Mammouth Code CLI is not installed yet.\n\nPlease click 'Install Mammouth Code' in the Mammouth Code tab to set it up automatically.", parent=self)
                return

            res = launch_mammouth_terminal()
            if res.get("success"):
                term = res.get("terminal", "Terminal")
                ws = res.get("workspace", "")
                self._log(f"[MAMMOUTH CODE] 💻 Launched interactive session via {term} in '{ws}'")
            else:
                self._log(f"[MAMMOUTH CODE ERROR] {res.get('error')}")
                messagebox.showerror("Launch Error", f"Could not launch Mammouth Code:\n\n{res.get('error')}", parent=self)
        except Exception as e:
            self._log(f"[MAMMOUTH CODE ERROR] {e}")

    def _on_dash_mode_changed(self, choice: str):
        self.config_data["server"]["tunnel_mode"] = choice
        self.opt_tunnel_mode.set(choice)
        save_config(self.config_data)
        if self.is_server_running:
            port = self.config_data.get("server", {}).get("port", 8742)
            # Close whatever tunnel was exposing the port before, otherwise it stays public
            self._stop_all_tunnels()
            self._start_tunnel_for_mode(choice, port)
        self._refresh_all_endpoint_labels()
        self._log(f"Switched exposure tunnel mode to: {choice}")

    def _on_dash_path_changed(self, choice: str):
        self.config_data["server"]["endpoint_path"] = choice
        self.opt_endpoint_path.set(choice)
        save_config(self.config_data)
        self._refresh_all_endpoint_labels()
        self._log(f"Switched endpoint route path to: {choice}")

    def _calculate_active_endpoint_url(self) -> str:
        cfg = self.config_data.get("server", {})
        mode = cfg.get("tunnel_mode", "Tailscale Funnel")
        path = cfg.get("endpoint_path", "/sse")

        if mode == "Tailscale Funnel":
            ts_domain = get_tailscale_public_domain_cached(
                cfg.get("tailscale_path", ""),
                on_update=lambda: self.after(0, self._refresh_all_endpoint_labels)
            )
            if ts_domain:
                return f"{ts_domain}{path}"
            stored = str(cfg.get("public_mcp_url") or "").strip()
            if stored.startswith("https://") and "[" not in stored:
                return stored if stored.rstrip("/").endswith(path) else stored.rstrip("/") + path
            return f"https://[your-tailscale-node].ts.net{path}"

        elif mode == "Serveo (Public SSH Tunnel)":
            if self.__dict__.get("serveo_url", None):
                return f"{self.serveo_url.rstrip('/')}{path}"
            return f"https://[random].serveousercontent.com{path} (Starting...)"

        elif mode == "Cloudflare Tunnel":
            if self.dynamic_tunnel_url:
                return f"{self.dynamic_tunnel_url.rstrip('/')}{path}"
            custom_cf = cfg.get("cloudflare_custom_url", "").strip()
            if custom_cf:
                return f"{custom_cf.rstrip('/')}{path}"
            if self.is_server_running and self.__dict__.get("cf_proc", None):
                return f"https://[connecting].trycloudflare.com{path} (Starting...)"
            return f"https://[your-app].trycloudflare.com{path}"

        elif mode == "ngrok":
            if self.dynamic_tunnel_url:
                return f"{self.dynamic_tunnel_url.rstrip('/')}{path}"
            custom_ng = cfg.get("ngrok_custom_url", "").strip()
            if custom_ng:
                return f"{custom_ng.rstrip('/')}{path}"
            return f"https://[your-ngrok-id].ngrok-free.app{path}"

        elif mode == "Direct / LAN IP":
            lan_ip = get_lan_ip()
            port = cfg.get("port", 8742)
            return f"http://{lan_ip}:{port}{path}"

        elif mode == "Custom Domain":
            custom_url = cfg.get("custom_public_url", "").strip()
            if custom_url:
                return f"{custom_url.rstrip('/')}{path}"
            return f"https://mcp.yourdomain.com{path}"

        port = cfg.get("port", 8742)
        return f"http://127.0.0.1:{port}{path}"

    def _calculate_local_endpoint_url(self) -> str:
        cfg = self.config_data.get("server", {})
        port = cfg.get("port", 8742)
        path = cfg.get("endpoint_path", "/sse")
        return f"http://127.0.0.1:{port}{path}"

    def _refresh_all_endpoint_labels(self):
        self.lbl_public_url.configure(text=self._calculate_active_endpoint_url())
        self.lbl_local_url.configure(text=self._calculate_local_endpoint_url())
        if hasattr(self, "lbl_dash_key"):
            cur_tok = self.config_data.get("server", {}).get("api_token", "")
            if getattr(self, "dash_token_visible", False):
                self.lbl_dash_key.configure(text=cur_tok if cur_tok else "(No Key Generated)")
            else:
                self.lbl_dash_key.configure(text="•" * 28 if cur_tok else "(No Key Generated)")
        if "lbl_claude_tunnel_ep" in self.__dict__:
            try:
                self._refresh_claude_code_status()
            except Exception:
                pass
        self._push_modern_state()

    def _toggle_dash_key_visibility(self):
        self.dash_token_visible = not getattr(self, "dash_token_visible", False)
        cur_tok = self.config_data.get("server", {}).get("api_token", "")
        if self.dash_token_visible:
            self.lbl_dash_key.configure(text=cur_tok if cur_tok else "(No Key Generated)")
            self.btn_toggle_dash_key.configure(text="🔒 Hide Key")
        else:
            self.lbl_dash_key.configure(text="•" * 28 if cur_tok else "(No Key Generated)")
            self.btn_toggle_dash_key.configure(text="👁️ Show Key")

    def _manual_detect_url(self):
        cfg = self.config_data.get("server", {})
        mode = cfg.get("tunnel_mode", "Tailscale Funnel")
        
        if mode == "Tailscale Funnel":
            self._log("[DISCOVERY] Querying local Tailscale daemon for domain name...")
            domain = get_tailscale_public_domain(cfg.get("tailscale_path", ""))
            if domain:
                self._log(f"[DISCOVERY] Successfully detected Tailscale domain: {domain}")
                if self.is_server_running:
                    port = cfg.get("port", 8742)
                    self._start_tailscale_funnel(port)
                self._refresh_all_endpoint_labels()
                msg = f"Successfully detected your Tailscale domain:\n\n{domain}"
                if self.is_server_running:
                    msg += f"\n\nTailscale Funnel proxy activated on port {cfg.get('port', 8742)}."
                messagebox.showinfo("Tailscale Discovered", msg, parent=self)
            else:
                self._log("[DISCOVERY WARNING] Could not detect active Tailscale domain.")
                messagebox.showwarning("Tailscale Not Found", "Could not detect active Tailscale node.\n\nMake sure Tailscale is running and connected.", parent=self)
        
        elif mode == "Cloudflare Tunnel":
            url = self.__dict__.get("dynamic_tunnel_url", None)
            if url:
                self._refresh_all_endpoint_labels()
                messagebox.showinfo("Cloudflare Tunnel Discovered", f"Cloudflare Tunnel is active:\n\n{url}", parent=self)
            elif self.is_server_running:
                cf_bin = find_cloudflared_binary(cfg.get("cloudflared_path", ""))
                if not cf_bin:
                    messagebox.showwarning("cloudflared Not Found", "Could not locate cloudflared binary.\n\nPlease place cloudflared.exe in the app directory or ensure it is on PATH.", parent=self)
                else:
                    self._log(f"[DISCOVERY] Found cloudflared at: {cf_bin}. Connecting Cloudflare tunnel now...")
                    port = cfg.get("port", 8742)
                    self._start_cloudflare_tunnel(port)
                    messagebox.showinfo("Cloudflare Tunnel Starting", f"Located cloudflared at:\n{cf_bin}\n\nConnecting quick tunnel in the background. The Public URL will update automatically once established.", parent=self)
            else:
                cf_bin = find_cloudflared_binary(cfg.get("cloudflared_path", ""))
                status = f"cloudflared found at:\n{cf_bin}" if cf_bin else "cloudflared.exe not found on system."
                messagebox.showinfo("Cloudflare Tunnel", f"{status}\n\nClick '▶ START SERVER' on the left to start the server and connect the Cloudflare tunnel.", parent=self)

        elif mode in ("Serveo (Public SSH Tunnel)", "ngrok"):
            url = self.__dict__.get("dynamic_tunnel_url", None)
            if url:
                self._refresh_all_endpoint_labels()
                messagebox.showinfo(f"{mode} Discovered", f"{mode} is active:\n\n{url}", parent=self)
            elif self.is_server_running:
                port = cfg.get("port", 8742)
                if mode == "Serveo (Public SSH Tunnel)":
                    self._start_serveo_tunnel(port)
                else:
                    self._start_ngrok_tunnel(port)
                messagebox.showinfo(f"{mode} Starting", f"Connecting {mode} in background. The Public URL will update shortly.", parent=self)
            else:
                messagebox.showinfo(f"{mode}", f"Click '▶ START SERVER' on the left to start the server and connect {mode}.", parent=self)
                
        else:
            self._refresh_all_endpoint_labels()
            messagebox.showinfo("URL Refreshed", f"Refreshed URL display for mode: {mode}", parent=self)

    def _copy_to_clipboard(self, text: str, label_name: str = "Item"):
        if text and text.startswith("dpapi:"):
            try:
                decrypted = _decrypt_dpapi(text)
                if decrypted and not decrypted.startswith("dpapi:"):
                    text = decrypted
            except Exception:
                pass
        self.clipboard_clear()
        self.clipboard_append(text)
        self._log(f"[CLIPBOARD] Copied {label_name} to clipboard: {text}")
        messagebox.showinfo("Copied to Clipboard", f"Copied {label_name} to clipboard:\n\n{text}", parent=self)

    _LOG_MAX_LINES = 5000
    _LOG_FLUSH_MS = 150

    def _log(self, message: str):
        """Thread-safe console logging.

        Tk widgets must only be touched from the main thread, so every caller (tunnel threads,
        uvicorn, scheduler workers) just enqueues the line; the main thread flushes the queue in
        batches every 150 ms and caps the console at _LOG_MAX_LINES lines.
        """
        clean_msg = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', str(message))
        clean_msg = redact_secrets(clean_msg)
        timestamp = time.strftime("[%H:%M:%S]")
        line_no_nl = f"{timestamp} {clean_msg}"
        ring = self.__dict__.get("_cockpit_log_ring")
        if ring is not None:
            ring.append(line_no_nl)
        shell = self.__dict__.get("modern_shell")
        if shell is not None and shell.is_embedded:
            shell.push_log(line_no_nl)
        queue_ = self.__dict__.get("_log_queue")
        if queue_ is None:
            import queue as _queue_mod
            queue_ = self.__dict__.setdefault("_log_queue", _queue_mod.SimpleQueue())
        queue_.put(f"{line_no_nl}\n")
        if threading.current_thread() is threading.main_thread():
            self._flush_log_queue()

    def _flush_log_queue(self):
        queue_ = self.__dict__.get("_log_queue")
        if queue_ is None or not hasattr(self, "log_textbox"):
            self._schedule_log_flush()
            return
        lines = []
        try:
            while True:
                lines.append(queue_.get_nowait())
        except Exception:
            pass
        if lines:
            try:
                self.log_textbox.insert("end", "".join(lines))
                line_count = int(self.log_textbox.index("end-1c").split(".")[0])
                if line_count > self._LOG_MAX_LINES:
                    self.log_textbox.delete("1.0", f"{line_count - self._LOG_MAX_LINES}.0")
                self.log_textbox.see("end")
            except Exception:
                pass
        self._schedule_log_flush()

    def _schedule_log_flush(self):
        # Single recurring pump on the Tk thread that drains lines queued by background threads
        if not self.__dict__.get("_log_pump_active"):
            self.__dict__["_log_pump_active"] = True

            def _pump():
                self.__dict__["_log_pump_active"] = False
                self._flush_log_queue()

            self.after(self._LOG_FLUSH_MS, _pump)

    def _clear_logs(self):
        self.log_textbox.delete("1.0", "end")
        self._log("Console cleared.")

    # ---------------------------------------------------------
    # TAB: MAMMOUTH CODE CLI AGENT
    # ---------------------------------------------------------
    def _setup_mammouth_code_tab(self):
        top_bar = ctk.CTkFrame(self.tab_mammouth_code, fg_color="transparent")
        top_bar.pack(fill="x", padx=15, pady=(10, 10))

        btn_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        btn_box.pack(side="right", padx=(10, 0))

        title_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        title_box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            title_box,
            text="💻 Mammouth Code Terminal Agent",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_box,
            text="Official terminal-based AI coding agent by Mammouth AI (fork of OpenCode)",
            font=ctk.CTkFont(size=12),
            text_color=THEME_TEXT_MUTED,
            wraplength=480,
            justify="left"
        ).pack(anchor="w")

        self.btn_mc_refresh = ctk.CTkButton(
            btn_box,
            text="🔄 Check Status",
            width=120,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._refresh_mammouth_code_status
        )
        self.btn_mc_refresh.pack(side="left", padx=(0, 8))

        self.btn_mc_sync = ctk.CTkButton(
            btn_box,
            text="🔗 Link Defrostr MCP",
            width=180,
            height=32,
            fg_color=THEME_ACCENT,
            hover_color=THEME_ACCENT_HOVER,
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._sync_mammouth_code_mcp
        )
        self.btn_mc_sync.pack(side="left", padx=(0, 6))

        self.btn_claude_sync = ctk.CTkButton(
            btn_box,
            text="☁️ Link Claude Cloud (.mcp.json)",
            width=230,
            height=32,
            fg_color=("#4F46E5", "#6366F1"),
            hover_color=("#4338CA", "#4F46E5"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self._sync_claude_code_mcp(target_cloud=True)
        )
        self.btn_claude_sync.pack(side="left", padx=(0, 6))

        self.btn_claude_copy_url = ctk.CTkButton(
            btn_box,
            text="📋 Copy Claude.ai URL",
            width=170,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            font=ctk.CTkFont(weight="bold"),
            command=self._copy_claude_connector_url
        )
        self.btn_claude_copy_url.pack(side="left")

        mc_scroll = ctk.CTkScrollableFrame(self.tab_mammouth_code, fg_color="transparent")
        mc_scroll.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        # CARD 1: Status & Quick Installer
        card_status = ctk.CTkFrame(mc_scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        card_status.pack(fill="x", pady=6)

        c1_inner = ctk.CTkFrame(card_status, fg_color="transparent")
        c1_inner.pack(fill="x", padx=15, pady=12)

        ctk.CTkLabel(c1_inner, text="STATUS & INSTALLATION", font=ctk.CTkFont(size=12, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 4))

        status_row = ctk.CTkFrame(c1_inner, fg_color="transparent")
        status_row.pack(fill="x", pady=(0, 6))

        self.lbl_mc_status = ctk.CTkLabel(
            status_row,
            text="Checking installation...",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=("#475569", "#CBD5E1")
        )
        self.lbl_mc_status.pack(side="left")

        self.btn_mc_install = ctk.CTkButton(
            status_row,
            text="⚡ Install / Update",
            width=200,
            height=30,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._install_mammouth_code_bg
        )
        self.btn_mc_install.pack(side="right")

        self.lbl_mc_path = ctk.CTkLabel(
            c1_inner,
            text="Path: -",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_mc_path.pack(anchor="w")

        self.lbl_mc_bridge = ctk.CTkLabel(
            c1_inner,
            text="MCP Bridge: -",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_mc_bridge.pack(anchor="w")

        # CARD 2: Interactive Terminal Launcher
        card_launch = ctk.CTkFrame(mc_scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        card_launch.pack(fill="x", pady=6)

        c2_inner = ctk.CTkFrame(card_launch, fg_color="transparent")
        c2_inner.pack(fill="x", padx=15, pady=12)

        ctk.CTkLabel(c2_inner, text="LAUNCH INTERACTIVE TERMINAL", font=ctk.CTkFont(size=12, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(c2_inner, text="Launches a visible console window directly in your chosen project directory with preset environment variables.", font=ctk.CTkFont(size=11), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 8))

        ws_row = ctk.CTkFrame(c2_inner, fg_color="transparent")
        ws_row.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(ws_row, text="Workspace Folder:", width=130, anchor="w", font=ctk.CTkFont(weight="bold")).pack(side="left")
        default_ws = self.config_data.get("server", {}).get("workspace_root", "./workspace")
        if not os.path.isabs(default_ws):
            default_ws = str((BASE_DIR / default_ws).resolve())

        self.ent_mc_ws = ctk.CTkEntry(ws_row, height=32)
        self.ent_mc_ws.insert(0, default_ws)
        self.ent_mc_ws.pack(side="left", fill="x", expand=True, padx=(0, 8))

        btn_browse_ws = ctk.CTkButton(
            ws_row,
            text="📁 Browse",
            width=110,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            command=self._browse_mc_workspace
        )
        btn_browse_ws.pack(side="right")

        opts_row = ctk.CTkFrame(c2_inner, fg_color="transparent")
        opts_row.pack(fill="x", pady=(4, 8))

        self.chk_mc_continue = ctk.CTkCheckBox(
            opts_row,
            text="Resume previous session in this project directory (-c)",
            font=ctk.CTkFont(size=12)
        )
        self.chk_mc_continue.pack(side="left")

        ctk.CTkLabel(opts_row, text="Terminal:", font=ctk.CTkFont(size=12, weight="bold"), text_color=THEME_TEXT_MUTED).pack(side="left", padx=(20, 6))
        self.opt_mc_term = ctk.CTkOptionMenu(
            opts_row,
            values=["PowerShell Console", "Windows Terminal (wt)"],
            width=175,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_ACCENT,
            button_hover_color=THEME_ACCENT_HOVER,
            text_color=THEME_TEXT_PRIMARY,
        )
        self.opt_mc_term.set("PowerShell Console")
        self.opt_mc_term.pack(side="left")

        btn_term_launch = ctk.CTkButton(
            c2_inner,
            text="▶ Open Interactive Terminal",
            height=36,
            fg_color=THEME_ACCENT,
            hover_color=THEME_ACCENT_HOVER,
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._launch_mc_terminal_from_tab
        )
        btn_term_launch.pack(fill="x", pady=(4, 0))

        # CARD 3: Headless Task Execution (mammouth run)
        card_headless = ctk.CTkFrame(mc_scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        card_headless.pack(fill="x", pady=6)

        c3_inner = ctk.CTkFrame(card_headless, fg_color="transparent")
        c3_inner.pack(fill="x", padx=15, pady=12)

        ctk.CTkLabel(c3_inner, text="HEADLESS TASK RUNNER (mammouth run)", font=ctk.CTkFont(size=12, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(c3_inner, text="Send coding tasks directly to Mammouth Code in the background. Live output appears below.", font=ctk.CTkFont(size=11), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 8))

        self.txt_mc_prompt = ctk.CTkTextbox(c3_inner, height=70, font=ctk.CTkFont(size=12))
        self.txt_mc_prompt.pack(fill="x", pady=(0, 6))

        h_controls = ctk.CTkFrame(c3_inner, fg_color="transparent")
        h_controls.pack(fill="x", pady=(0, 6))

        self.chk_mc_auto = ctk.CTkCheckBox(h_controls, text="Auto-approve permissions (--auto)", font=ctk.CTkFont(size=12))
        self.chk_mc_auto.select()
        self.chk_mc_auto.pack(side="left")

        self.btn_mc_run = ctk.CTkButton(
            h_controls,
            text="🚀 Run Headless Task",
            width=200,
            height=32,
            fg_color=THEME_ACCENT,
            hover_color=THEME_ACCENT_HOVER,
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._run_mc_headless_task_bg
        )
        self.btn_mc_run.pack(side="right")

        self.txt_mc_console = ctk.CTkTextbox(
            c3_inner,
            height=140,
            font=ctk.CTkFont(family="Consolas", size=11),
            fg_color=("#0F172A", "#1E1E24"),
            text_color=("#F8FAFC", "#E2E8F0")
        )
        self.txt_mc_console.pack(fill="x", pady=(4, 0))

        # CARD 4: API Key & Configuration
        card_cfg = ctk.CTkFrame(mc_scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        card_cfg.pack(fill="x", pady=6)

        c4_inner = ctk.CTkFrame(card_cfg, fg_color="transparent")
        c4_inner.pack(fill="x", padx=15, pady=12)

        ctk.CTkLabel(c4_inner, text="AUTHENTICATION & SETTINGS", font=ctk.CTkFont(size=12, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(c4_inner, text="The Mammouth API key is encrypted via Windows DPAPI and passed automatically to Mammouth Code.", font=ctk.CTkFont(size=11), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 8))

        key_row = ctk.CTkFrame(c4_inner, fg_color="transparent")
        key_row.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(key_row, text="MAMMOUTH_API_KEY:", width=150, anchor="w", font=ctk.CTkFont(weight="bold")).pack(side="left")

        current_key = self.config_data.get("mammouth_code", {}).get("api_key", "")
        self.ent_mc_key = ctk.CTkEntry(key_row, show="*", height=32)
        if current_key:
            self.ent_mc_key.insert(0, current_key)
        self.ent_mc_key.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.btn_mc_show_key = ctk.CTkButton(
            key_row,
            text="👁️",
            width=40,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            command=self._toggle_mc_key_visibility
        )
        self.btn_mc_show_key.pack(side="left", padx=(0, 8))

        btn_save_key = ctk.CTkButton(
            key_row,
            text="💾 Save (DPAPI)",
            width=160,
            height=32,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._save_mc_api_key
        )
        btn_save_key.pack(side="right")

        # CARD 5: Claude Code & Cloud Sessions (.mcp.json)
        card_claude = ctk.CTkFrame(mc_scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        card_claude.pack(fill="x", pady=6)

        c5_inner = ctk.CTkFrame(card_claude, fg_color="transparent")
        c5_inner.pack(fill="x", padx=15, pady=12)

        ctk.CTkLabel(c5_inner, text="☁️ CLAUDE CODE & CLOUD SESSIONS (.mcp.json)", font=ctk.CTkFont(size=12, weight="bold"), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 4))
        ctk.CTkLabel(c5_inner, text="Make Defrostr available inside Claude Code Cloud Sessions ('claude --cloud') via public exposure tunnel.", font=ctk.CTkFont(size=11), text_color=THEME_TEXT_MUTED).pack(anchor="w", pady=(0, 8))

        claude_stat_row = ctk.CTkFrame(c5_inner, fg_color="transparent")
        claude_stat_row.pack(fill="x", pady=(0, 4))

        self.lbl_claude_status = ctk.CTkLabel(
            claude_stat_row,
            text="Claude CLI: Checking...",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        )
        self.lbl_claude_status.pack(side="left")

        self.lbl_claude_cloud_ready = ctk.CTkLabel(
            c5_inner,
            text="Cloud Session Bridge: Checking .mcp.json...",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_claude_cloud_ready.pack(anchor="w", pady=(0, 2))

        self.lbl_claude_tunnel_ep = ctk.CTkLabel(
            c5_inner,
            text="Tunnel Endpoint: -",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_claude_tunnel_ep.pack(anchor="w", pady=(0, 8))

        c5_btn_row = ctk.CTkFrame(c5_inner, fg_color="transparent")
        c5_btn_row.pack(fill="x", pady=(0, 6))

        self.btn_claude_sync_cloud = ctk.CTkButton(
            c5_btn_row,
            text="☁️ Sync .mcp.json for Cloud Sessions",
            height=34,
            fg_color=("#4F46E5", "#6366F1"),
            hover_color=("#4338CA", "#4F46E5"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._sync_claude_code_mcp(target_cloud=True)
        )
        self.btn_claude_sync_cloud.pack(side="left", fill="x", expand=True, padx=(0, 6))

        self.btn_claude_launch_cloud = ctk.CTkButton(
            c5_btn_row,
            text="☁️ Launch Cloud Session",
            height=34,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._launch_claude_terminal_from_tab(cloud=True)
        )
        self.btn_claude_launch_cloud.pack(side="left", padx=(0, 6))

        self.btn_claude_launch_local = ctk.CTkButton(
            c5_btn_row,
            text="▶ Local Terminal",
            height=34,
            width=130,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self._launch_claude_terminal_from_tab(cloud=False)
        )
        self.btn_claude_launch_local.pack(side="left", padx=(0, 6))

        self.btn_c5_copy_url = ctk.CTkButton(
            c5_btn_row,
            text="📋 Copy Claude.ai URL",
            height=34,
            width=160,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._copy_claude_connector_url
        )
        self.btn_c5_copy_url.pack(side="left")

        c5_opts_row = ctk.CTkFrame(c5_inner, fg_color="transparent")
        c5_opts_row.pack(fill="x", pady=(4, 4))

        self.chk_claude_use_env = ctk.CTkCheckBox(
            c5_opts_row,
            text="Use ${DEFROSTR_TOKEN} in .mcp.json (instead of token)",
            font=ctk.CTkFont(size=11)
        )
        self.chk_claude_use_env.pack(side="left", padx=(0, 15))

        self.chk_claude_global = ctk.CTkCheckBox(
            c5_opts_row,
            text="Also sync global ~/.claude.json for local sessions",
            font=ctk.CTkFont(size=11)
        )
        self.chk_claude_global.select()
        self.chk_claude_global.pack(side="left")

        # Initial background status query
        self.after(500, self._refresh_mammouth_code_status)

    def _refresh_mammouth_code_status(self):
        try:
            from modules.mammouth_code import get_mammouth_code_status
            st = get_mammouth_code_status()
            if st.get("installed"):
                ver = st.get("version", "Installed")
                self.lbl_mc_status.configure(
                    text=f"🟢 Mammouth Code: Installed ({ver})",
                    text_color=("#059669", "#10B981")
                )
                self.btn_mc_install.configure(text="⚡ Upgrade (mammouth upgrade)")
            else:
                self.lbl_mc_status.configure(
                    text="🔴 Mammouth Code: Not Installed",
                    text_color=("#DC2626", "#EF4444")
                )
                self.btn_mc_install.configure(text="⚡ Install (PowerShell)")

            p = st.get("executable_path", "-") or "-"
            self.lbl_mc_path.configure(text=f"Executable: {p}")

            if st.get("mcp_bridge_synced"):
                self.lbl_mc_bridge.configure(
                    text="MCP Bridge: 🟢 Connected (defrostr active in opencode.json)",
                    text_color=("#059669", "#10B981")
                )
            else:
                self.lbl_mc_bridge.configure(
                    text="MCP Bridge: ⚪ Not synced yet (Click 'Link Defrostr MCP' above)",
                    text_color=THEME_TEXT_MUTED
                )
            self._refresh_claude_code_status()
        except Exception as ex:
            self._log(f"[MAMMOUTH CODE] Status refresh failed: {ex}")

    def _browse_mc_workspace(self):
        folder = filedialog.askdirectory(title="Select project folder for Mammouth Code", parent=self)
        if folder:
            self.ent_mc_ws.delete(0, "end")
            self.ent_mc_ws.insert(0, folder)

    def _launch_mc_terminal_from_tab(self):
        ws = self.ent_mc_ws.get().strip()
        cont = bool(self.chk_mc_continue.get())
        pref = self.opt_mc_term.get() if hasattr(self, "opt_mc_term") else "PowerShell"
        pref_term = "wt" if "Windows Terminal" in pref else "powershell"
        from modules.mammouth_code import launch_mammouth_terminal
        res = launch_mammouth_terminal(workspace_path=ws, continue_session=cont, preferred_terminal=pref_term)
        if res.get("success"):
            self._log(f"[MAMMOUTH CODE] 💻 Launched {res.get('terminal')} in '{res.get('workspace')}' (resumed={cont})")
        else:
            self._log(f"[MAMMOUTH CODE ERROR] {res.get('error')}")
            messagebox.showerror("Launch Error", f"Could not launch Mammouth Code:\n\n{res.get('error')}", parent=self)

    def _install_mammouth_code_bg(self):
        self.btn_mc_install.configure(text="⏳ Executing...", state="disabled")
        self._log("[MAMMOUTH CODE] Installation / upgrade started...")

        def _worker():
            from modules.mammouth_code import install_or_update_mammouth_code
            res = install_or_update_mammouth_code()
            def _done():
                self.btn_mc_install.configure(state="normal")
                self._refresh_mammouth_code_status()
                if res.get("success"):
                    self._log(f"[MAMMOUTH CODE] ✓ {res.get('action').capitalize()} completed successfully ({res.get('duration_seconds')}s)!")
                    messagebox.showinfo("Mammouth Code", f"Mammouth Code was successfully configured!\n\nPath: {res.get('path')}", parent=self)
                else:
                    self._log(f"[MAMMOUTH CODE ERROR] Installation failed: {res.get('stderr')}")
                    messagebox.showerror("Error", f"Installation failed:\n\n{res.get('stderr')}", parent=self)
            self.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def _run_mc_headless_task_bg(self):
        prompt = self.txt_mc_prompt.get("1.0", "end").strip()
        if not prompt:
            messagebox.showwarning("Empty Prompt", "Please enter a task prompt for Mammouth Code.", parent=self)
            return

        ws = self.ent_mc_ws.get().strip()
        auto_appr = bool(self.chk_mc_auto.get())

        self.btn_mc_run.configure(text="⏳ Task running...", state="disabled")
        self.txt_mc_console.delete("1.0", "end")
        self.txt_mc_console.insert("end", f"🚀 Starting task in {ws}...\nPrompt: {prompt}\n\n")
        self._log(f"[MAMMOUTH CODE] Headless task started: '{prompt[:40]}...'")

        def _worker():
            from modules.mammouth_code import run_mammouth_task
            res = run_mammouth_task(prompt, workspace_path=ws, auto_approve=auto_appr)
            def _done():
                self.btn_mc_run.configure(text="🚀 Run Headless Task", state="normal")
                if res.get("success"):
                    self.txt_mc_console.insert("end", f"✓ Task completed successfully ({res.get('duration_seconds')}s):\n\n")
                    self.txt_mc_console.insert("end", res.get("output", "") + "\n")
                    self._log(f"[MAMMOUTH CODE] Task completed successfully ({res.get('duration_seconds')}s)")
                else:
                    self.txt_mc_console.insert("end", f"❌ Error (return code {res.get('returncode')}):\n\n")
                    self.txt_mc_console.insert("end", res.get("error", "") + "\n")
                    if res.get("output"):
                        self.txt_mc_console.insert("end", res.get("output") + "\n")
                    self._log(f"[MAMMOUTH CODE ERROR] Task failed: {res.get('error')}")
                self.txt_mc_console.see("end")
            self.after(0, _done)

        threading.Thread(target=_worker, daemon=True).start()

    def _sync_mammouth_code_mcp(self):
        url = self._calculate_active_endpoint_url()
        tok = self.config_data.get("server", {}).get("api_token", "")
        ws = self.ent_mc_ws.get().strip()
        from modules.mammouth_code import sync_opencode_mcp_config
        res = sync_opencode_mcp_config(workspace_path=ws, server_url=url, api_token=tok)
        if res.get("success"):
            cfgs = "\n".join(res.get("updated_configs", []))
            self._log(f"[MAMMOUTH CODE] MCP Bridge synced with: {url}")
            messagebox.showinfo(
                "MCP Bridge Synced",
                f"Defrostr was successfully registered as an MCP server for Mammouth Code!\n\nUpdated configurations:\n{cfgs}\n\nMammouth Code now has access to all Defrostr capabilities (Vision, System Diagnostics, Memory, etc.)!",
                parent=self
            )
            self._refresh_mammouth_code_status()
        else:
            messagebox.showerror("Error", "Could not update MCP configuration.", parent=self)

    def _toggle_mc_key_visibility(self):
        cur = self.ent_mc_key.cget("show")
        if cur == "*":
            self.ent_mc_key.configure(show="")
            self.btn_mc_show_key.configure(text="🔒")
        else:
            self.ent_mc_key.configure(show="*")
            self.btn_mc_show_key.configure(text="👁️")

    def _save_mc_api_key(self):
        key = self.ent_mc_key.get().strip()
        if "mammouth_code" not in self.config_data:
            self.config_data["mammouth_code"] = {}
        self.config_data["mammouth_code"]["api_key"] = key
        saved = save_config(self.config_data)
        if saved:
            self._log("[SECURITY] Mammouth API key saved to config.json encrypted via Windows DPAPI.")
            messagebox.showinfo("Saved", "Mammouth API key securely saved with Windows DPAPI encryption!", parent=self)
            self._refresh_mammouth_code_status()
        else:
            messagebox.showerror("Error", "Configuration could not be saved.", parent=self)

    def _refresh_claude_code_status(self):
        try:
            ws = self.ent_mc_ws.get().strip() if "ent_mc_ws" in self.__dict__ else None
            from modules.claude_code import get_claude_code_status, resolve_public_tunnel_url
            st = get_claude_code_status(workspace_path=ws)
            if "lbl_claude_status" in self.__dict__:
                if st.get("installed"):
                    ver = st.get("version", "Installed")
                    self.lbl_claude_status.configure(
                        text=f"🟢 Claude CLI: Installed ({ver})",
                        text_color=("#059669", "#10B981")
                    )
                else:
                    self.lbl_claude_status.configure(
                        text="⚪ Claude CLI: Not detected on PATH (npm install -g @anthropic-ai/claude-code)",
                        text_color=THEME_TEXT_MUTED
                    )

            if "lbl_claude_tunnel_ep" in self.__dict__:
                pub_tunnel = resolve_public_tunnel_url()
                if pub_tunnel:
                    self.lbl_claude_tunnel_ep.configure(
                        text=f"Tunnel Endpoint: 🟢 Active ({pub_tunnel})",
                        text_color=("#059669", "#10B981")
                    )
                else:
                    self.lbl_claude_tunnel_ep.configure(
                        text="Tunnel Endpoint: ⚠️ No public tunnel active (Tailscale Funnel / Cloudflare / Serveo needed for Cloud)",
                        text_color=("#D97706", "#F59E0B")
                    )

            if "lbl_claude_cloud_ready" in self.__dict__:
                if st.get("workspace_mcp_synced"):
                    cfg_url = st.get("configured_url", "")
                    if st.get("cloud_ready"):
                        self.lbl_claude_cloud_ready.configure(
                            text=f"Cloud Session Bridge: 🟢 Ready (.mcp.json configured -> {cfg_url})",
                            text_color=("#059669", "#10B981")
                        )
                    else:
                        self.lbl_claude_cloud_ready.configure(
                            text=f"Cloud Session Bridge: ⚠️ .mcp.json configured with local/HTTP URL ({cfg_url})",
                            text_color=("#D97706", "#F59E0B")
                        )
                else:
                    self.lbl_claude_cloud_ready.configure(
                        text="Cloud Session Bridge: ⚪ .mcp.json not present in workspace (Click 'Sync .mcp.json' below)",
                        text_color=THEME_TEXT_MUTED
                    )
        except Exception as ex:
            self._log(f"[CLAUDE CODE] Status refresh failed: {ex}")

    def _sync_claude_code_mcp(self, target_cloud: bool = True):
        ws = self.ent_mc_ws.get().strip() if "ent_mc_ws" in self.__dict__ else None
        tok = self.config_data.get("server", {}).get("api_token", "")
        use_env = bool(self.chk_claude_use_env.get()) if "chk_claude_use_env" in self.__dict__ else False
        sync_glob = bool(self.chk_claude_global.get()) if "chk_claude_global" in self.__dict__ else True

        from modules.claude_code import sync_claude_code_mcp
        res = sync_claude_code_mcp(
            workspace_path=ws,
            api_token=tok,
            target_cloud=target_cloud,
            use_env_var=use_env,
            sync_global=sync_glob
        )

        if res.get("success"):
            cfgs = "\n".join(res.get("updated_configs", []))
            target_desc = "Cloud Sessions" if target_cloud else "Local Sessions"
            self._log(f"[CLAUDE CODE] .mcp.json synced for {target_desc} -> {res.get('server_url')}")
            
            msg = (
                f"Defrostr registered for Claude Code ({target_desc})!\n\n"
                f"Server URL: {res.get('server_url')}\n"
                f"Updated files:\n{cfgs}\n\n"
            )
            if res.get("warning"):
                msg += f"⚠️ {res.get('warning')}\n\n"
            if target_cloud:
                msg += "Tip: Commit .mcp.json to your Git repository and run 'claude --cloud' (or launch via web at claude.ai/code) to use Defrostr in cloud sessions!"
            
            messagebox.showinfo("Claude Code MCP Synced", msg, parent=self)
            self._refresh_claude_code_status()
        else:
            err_msg = "\n".join(res.get("errors", ["Unknown error"]))
            messagebox.showerror("Error", f"Could not sync Claude Code configuration:\n\n{err_msg}", parent=self)

    def _resolve_connector_mcp_url(self) -> tuple[str, bool]:
        """Resolve canonical /mcp endpoint URL and whether a public tunnel is active."""
        from modules.claude_code import resolve_public_tunnel_url, resolve_active_server_url, get_active_tunnel_info
        live_info = get_active_tunnel_info()
        live_tunnel = live_info.get("tunnel_url") if isinstance(live_info, dict) else None
        url = (
            getattr(self, "dynamic_tunnel_url", None)
            or resolve_public_tunnel_url(endpoint_path="/mcp")
            or ""
        )
        if not url:
            stored = str(((self.__dict__.get("config_data") or {}).get("server") or {}).get("public_mcp_url") or "").strip()
            if stored.startswith("https://") and "[" not in stored and "your-" not in stored.lower():
                url = stored
        if not url:
            url = resolve_active_server_url(target_cloud=False, endpoint_path="/mcp")
        if url:
            clean = url.rstrip("/")
            if clean.endswith("/sse"):
                clean = clean[:-4] + "/mcp"
            elif not clean.endswith("/mcp"):
                clean = clean + "/mcp"
            url = clean
        tunnel_is_live = bool(
            getattr(self, "dynamic_tunnel_url", None)
            or live_tunnel
            or getattr(self, "_funnel_active", False)
            or self.config_data.get("server", {}).get("custom_public_url", "").strip()
            or self.config_data.get("server", {}).get("cloudflare_custom_url", "").strip()
            or self.config_data.get("server", {}).get("ngrok_custom_url", "").strip()
        )
        return url, tunnel_is_live

    def _connector_tunnel_warning(self, provider: str, url: str, tunnel_is_live: bool) -> str:
        if not url.startswith("https://") or "127.0.0.1" in url or "localhost" in url:
            return (
                f"\n\n⚠️ Notice: The copied URL points to a local address. {provider} web connectors "
                "require a public HTTPS endpoint. Select 'Cloudflare Tunnel' (or 'Tailscale Funnel') "
                "and enable Auto-Tunnel / Start Server first."
            )
        if not tunnel_is_live:
            return (
                f"\n\n⚠️ Notice: No active public tunnel was detected yet! Make sure your chosen tunnel "
                f"(Cloudflare Tunnel or Tailscale Funnel) is running before connecting in {provider}."
            )
        return ""

    def _copy_claude_connector_url(self):
        url, tunnel_is_live = self._resolve_connector_mcp_url()
        self.clipboard_clear()
        self.clipboard_append(url)
        self._log(f"[CLAUDE] Copied Claude.ai Connector URL to clipboard: {url}")
        warn = self._connector_tunnel_warning("Claude.ai", url, tunnel_is_live)
        messagebox.showinfo(
            "Claude.ai Connector URL Copied",
            f"Copied MCP Endpoint URL to clipboard:\n\n{url}{warn}\n\n"
            "In Claude (claude.ai):\n"
            "1. Open Settings -> Connectors -> Add custom connector\n"
            "2. Paste this URL (leave OAuth Client ID & Secret blank — Defrostr uses automatic DCR + PKCE S256)\n"
            "3. Click Connect — when Defrostr's OAuth screen opens, paste your Bearer API Key (from the Dashboard) and click Allow Access.",
            parent=self
        )

    def _copy_chatgpt_connector_url(self):
        url, tunnel_is_live = self._resolve_connector_mcp_url()
        self.clipboard_clear()
        self.clipboard_append(url)
        self._log(f"[CHATGPT] Copied ChatGPT Connector URL to clipboard: {url}")
        warn = self._connector_tunnel_warning("ChatGPT", url, tunnel_is_live)
        messagebox.showinfo(
            "ChatGPT Connector URL Copied",
            f"Copied MCP Endpoint URL to clipboard:\n\n{url}{warn}\n\n"
            "In ChatGPT (chatgpt.com):\n"
            "1. Open Settings -> Apps & Connectors -> Advanced settings -> Enable Developer mode\n"
            "2. Click Create / Add MCP Connector and paste this URL\n"
            "3. Choose OAuth authentication — when Defrostr's OAuth screen opens, paste your Bearer API Key (from the Dashboard) and click Allow Access.",
            parent=self
        )

    def _copy_gemini_connector_url(self):
        url, tunnel_is_live = self._resolve_connector_mcp_url()
        self.clipboard_clear()
        self.clipboard_append(url)
        self._log(f"[GEMINI] Copied Gemini Developer Mode Connector URL to clipboard: {url}")
        warn = self._connector_tunnel_warning("Google Gemini", url, tunnel_is_live)
        messagebox.showinfo(
            "Gemini Developer Mode Connector URL Copied",
            f"Copied MCP Endpoint URL to clipboard:\n\n{url}{warn}\n\n"
            "How to unlock & connect in Google Gemini (any personal Google account — no separate Dev Account needed):\n"
            "• In some countries, localized Gemini UIs hide custom MCP servers — they appear & run in English (?hl=en):\n"
            "  https://gemini.google.com/devmode?hl=en\n"
            "• Unlock checklist (one-time per Google account):\n"
            "  1. Sign in with a personal 18+ Google account (Workspace/school accounts may require admin approval).\n"
            "  2. In Gemini bottom-left ⚙️ Settings → Activity, turn ON 'Gemini Apps Activity' (Keep Activity).\n"
            "  3. Open Developer Mode via ⚙️ Settings → 'Gemini Apps Developer Mode' (or click 🧪 DevMode / 🌐 Open in Browser).\n\n"
            "Steps to connect Defrostr:\n"
            "1. Open https://gemini.google.com/devmode?hl=en (via 🧪 DevMode or 🌐 Open in Browser)\n"
            "2. In 'Choose an app' click '+ Create new'\n"
            "3. Paste this /mcp URL (leave OAuth Client ID & Secret blank — Defrostr uses automatic DCR + PKCE S256)\n"
            "4. Click Connect — when Defrostr's OAuth screen opens, paste your Bearer API Key (from Dashboard -> Copy Key) and click Allow Access.",
            parent=self
        )

    def _launch_claude_terminal_from_tab(self, cloud: bool = True):
        ws = self.ent_mc_ws.get().strip() if "ent_mc_ws" in self.__dict__ else None
        pref = self.opt_mc_term.get() if "opt_mc_term" in self.__dict__ else "PowerShell"
        pref_term = "wt" if "Windows Terminal" in pref else "powershell"

        from modules.claude_code import launch_claude_terminal
        try:
            res = launch_claude_terminal(
                workspace_path=ws,
                cloud=cloud,
                preferred_terminal=pref_term
            )
            if res.get("success"):
                mode_str = "Cloud Session ('claude --cloud')" if cloud else "Local Session ('claude')"
                self._log(f"[CLAUDE CODE] 💻 Launched {res.get('terminal')} for {mode_str} in '{res.get('workspace')}'")
            else:
                self._log(f"[CLAUDE CODE ERROR] {res.get('error')}")
                messagebox.showerror("Launch Error", f"Could not launch Claude Code:\n\n{res.get('error')}", parent=self)
        except PermissionError as pe:
            self._log(f"[SECURITY] Claude Code launch blocked: {pe}")
            messagebox.showerror("Permission Denied (Admin Shell Required)", str(pe), parent=self)
        except Exception as ex:
            self._log(f"[CLAUDE CODE ERROR] {ex}")
            messagebox.showerror("Error", f"Failed to launch Claude Code:\n\n{ex}", parent=self)

    # ---------------------------------------------------------
    # TAB 2: SKILLS & MODULES
    # ---------------------------------------------------------
    def _setup_skills_tab(self):
        top_bar = ctk.CTkFrame(self.tab_skills, fg_color="transparent")
        top_bar.pack(fill="x", padx=15, pady=(10, 10))

        btn_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        btn_box.pack(side="right", padx=(10, 0))

        title_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        title_box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(title_box, text="⚡ Modular Defrostr Capabilities", font=ctk.CTkFont(size=17, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w")
        ctk.CTkLabel(title_box, text="Toggle individual tools dynamically exposed to connected AI models", font=ctk.CTkFont(size=12), text_color=("#475569", "#9CA3AF"), wraplength=480, justify="left").pack(anchor="w")

        btn_enable_safe = ctk.CTkButton(
            btn_box,
            text="🛡️ Web Chat Safe",
            width=165,
            height=32,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._enable_safe_skills
        )
        btn_enable_safe.pack(side="left", padx=5)

        btn_save_skills = ctk.CTkButton(
            btn_box,
            text="💾 Save Modules",
            width=130,
            height=32,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._save_skills
        )
        btn_save_skills.pack(side="left")

        # Profile & Schema Budget Card
        profile_card = ctk.CTkFrame(self.tab_skills, fg_color=THEME_CARD_BG, corner_radius=10, border_width=1, border_color=THEME_CARD_BORDER)
        profile_card.pack(fill="x", padx=15, pady=(0, 10))

        prof_inner = ctk.CTkFrame(profile_card, fg_color="transparent")
        prof_inner.pack(fill="x", padx=14, pady=10)

        prof_left = ctk.CTkFrame(prof_inner, fg_color="transparent")
        prof_left.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            prof_left,
            text="🎯 Active Tool Exposure Profile (MCP tools/list schema)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w")

        opt_profile = ctk.CTkOptionMenu(
            prof_left,
            variable=self.var_tool_profile,
            values=self._profile_labels,
            width=380,
            height=30,
            fg_color=THEME_INPUT_BG,
            button_color=THEME_ACCENT,
            button_hover_color=THEME_ACCENT_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._on_tool_profile_change
        )
        opt_profile.pack(anchor="w", pady=(6, 2))

        prof_right = ctk.CTkFrame(prof_inner, fg_color="transparent")
        prof_right.pack(side="right", padx=(10, 0))

        self.lbl_schema_gauge = ctk.CTkLabel(
            prof_right,
            text="",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#10B981"
        )
        self.lbl_schema_gauge.pack(anchor="e")

        self.lbl_schema_subtext = ctk.CTkLabel(
            prof_right,
            text="Platform Limit: ~7,719 tokens",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        curr_prof_id = getattr(self, "curr_tool_profile_id", None) or getattr(self, "_profile_id_by_label", {}).get(
            self.var_tool_profile.get() if hasattr(self, "var_tool_profile") else "",
            str(self.config_data.get("server", {}).get("tool_profile", "mammouth_safe")).strip().lower()
        )
        self._update_schema_gauge(curr_prof_id)

        self.scroll_skills = ctk.CTkScrollableFrame(self.tab_skills, fg_color="transparent")
        self.scroll_skills.pack(fill="both", expand=True, padx=15, pady=(0, 10))
        scroll = self.scroll_skills

        self.module_switches = {}
        modules = self.config_data.get("modules", {})

        icons = {
            "memory": "🧠",
            "tasks_kanban": "📋",
            "task_scheduler": "⏱️",
            "file_ops": "📁",
            "shell_processes": "💻",
            "putty_ssh": "🔑",
            "system_monitor": "📊",
            "web_tools": "🌐",
            "screen_capture": "👁️",
            "mammouth_code": "💻",
            "claude_code": "🤖",
            "desktop_input": "🖱️",
            "google_drive": "☁️",
            "browser_agent": "🌐",
            "workspace_memory": "💾",
            "smart_clipboard": "📑",
            "tab_control": "🗂️"
        }

        try:
            from server import get_streamlined_tool_counts
            _mod_cnts, _ = get_streamlined_tool_counts()
        except Exception:
            _mod_cnts = {
                "memory": 3, "tasks_kanban": 1, "task_scheduler": 2, "file_ops": 5,
                "shell_processes": 3, "putty_ssh": 3, "system_monitor": 3, "web_tools": 1,
                "screen_capture": 2, "mammouth_code": 1, "claude_code": 1, "desktop_input": 3,
                "google_drive": 4, "browser_agent": 5, "workspace_memory": 1, "smart_clipboard": 1,
                "tab_control": 6,
            }

        def _fmt_cnt(mod_key: str, suffix: str = "") -> str:
            n = _mod_cnts.get(mod_key, 1)
            noun = "Tool" if n == 1 else "Tools"
            return f"{n} {noun}{f' ({suffix})' if suffix else ''}"

        tool_counts = {
            "memory": _fmt_cnt("memory"),
            "tasks_kanban": _fmt_cnt("tasks_kanban"),
            "task_scheduler": _fmt_cnt("task_scheduler", "Automated Triggers"),
            "file_ops": _fmt_cnt("file_ops"),
            "shell_processes": _fmt_cnt("shell_processes", "Privileged"),
            "putty_ssh": _fmt_cnt("putty_ssh"),
            "system_monitor": _fmt_cnt("system_monitor"),
            "web_tools": _fmt_cnt("web_tools", "SSRF Shield"),
            "screen_capture": _fmt_cnt("screen_capture", "Vision Gate"),
            "mammouth_code": _fmt_cnt("mammouth_code", "Agent Bridge"),
            "claude_code": _fmt_cnt("claude_code", "Cloud Sessions & CLI"),
            "desktop_input": _fmt_cnt("desktop_input"),
            "google_drive": _fmt_cnt("google_drive", "Cloud & Docs"),
            "browser_agent": _fmt_cnt("browser_agent", "Playwright"),
            "workspace_memory": _fmt_cnt("workspace_memory", "Local RAG"),
            "smart_clipboard": _fmt_cnt("smart_clipboard", "AI Bridge"),
            "tab_control": _fmt_cnt("tab_control", "Opt-in"),
            "unreal_viewport": _fmt_cnt("unreal_viewport", "UE Editor"),
        }

        for key, mod in modules.items():
            card = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
            card.pack(fill="x", pady=6)

            left = ctk.CTkFrame(card, fg_color="transparent")
            left.pack(side="left", padx=15, pady=12, fill="x", expand=True)

            icon = icons.get(key, "⚙️")
            cnt = tool_counts.get(key, "Tools")
            
            title_row = ctk.CTkFrame(left, fg_color="transparent")
            title_row.pack(anchor="w")

            disp_name = f"{icon}  {mod.get('name', key)}"

            lbl_name = ctk.CTkLabel(title_row, text=disp_name, font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME_TEXT_PRIMARY)
            lbl_name.pack(side="left")

            badge_cnt = ctk.CTkFrame(title_row, fg_color=("#F1F5F9", "#1E2028"), border_width=1, border_color=THEME_CARD_BORDER, corner_radius=5)
            badge_cnt.pack(side="left", padx=6)
            ctk.CTkLabel(badge_cnt, text=f" {cnt} ", font=ctk.CTkFont(size=11), text_color=THEME_TEXT_MUTED).pack(padx=4, pady=1)

            lbl_desc = ctk.CTkLabel(left, text=mod.get("description", ""), font=ctk.CTkFont(size=12), text_color=THEME_TEXT_MUTED, anchor="w")
            lbl_desc.pack(anchor="w", pady=(4, 0))

            if key == "screen_capture":
                sub_opts = ctk.CTkFrame(left, fg_color=THEME_INPUT_BG, corner_radius=6)
                sub_opts.pack(fill="x", pady=(8, 0))
                ctk.CTkLabel(
                    sub_opts,
                    text="🛡️ Screen capture consent & privacy gate are managed centrally in the Security tab.",
                    font=ctk.CTkFont(size=11, weight="bold"),
                    text_color=THEME_TEXT_MUTED
                ).pack(side="left", padx=10, pady=6)
                ctk.CTkButton(
                    sub_opts,
                    text="🛡️ Open Security Tab",
                    width=155,
                    height=26,
                    fg_color=THEME_BTN_SEC_BG,
                    hover_color=THEME_BTN_SEC_HOVER,
                    text_color=THEME_TEXT_PRIMARY,
                    border_width=1,
                    border_color=THEME_BTN_SEC_BORDER,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    command=lambda: self._select_nav_tab("🛡️ Security")
                ).pack(side="right", padx=10, pady=6)

            elif key == "shell_processes":
                sub_opts = ctk.CTkFrame(left, fg_color=THEME_INPUT_BG, corner_radius=6)
                sub_opts.pack(fill="x", pady=(8, 0))
                ctk.CTkLabel(
                    sub_opts,
                    text="🛡️ Admin shell & HTTP download policies are managed centrally in the Security tab.",
                    font=ctk.CTkFont(size=11, weight="bold"),
                    text_color=THEME_TEXT_MUTED
                ).pack(side="left", padx=10, pady=6)
                ctk.CTkButton(
                    sub_opts,
                    text="🛡️ Open Security Tab",
                    width=155,
                    height=26,
                    fg_color=THEME_BTN_SEC_BG,
                    hover_color=THEME_BTN_SEC_HOVER,
                    text_color=THEME_TEXT_PRIMARY,
                    border_width=1,
                    border_color=THEME_BTN_SEC_BORDER,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    command=lambda: self._select_nav_tab("🛡️ Security")
                ).pack(side="right", padx=10, pady=6)

            elif key == "google_drive":
                sub_opts = ctk.CTkFrame(left, fg_color=THEME_INPUT_BG, corner_radius=6)
                sub_opts.pack(fill="x", pady=(8, 0))

                # The real status needs a network call; it is filled in from a worker thread.
                is_auth = False
                status_text = "● Checking..."
                status_color = "#94A3B8"

                self.lbl_gdrive_status = ctk.CTkLabel(
                    sub_opts,
                    text=status_text,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    text_color=status_color
                )
                self.lbl_gdrive_status.pack(side="left", padx=10, pady=6)

                self.btn_gdrive_connect = ctk.CTkButton(
                    sub_opts,
                    text="🔑 Connect Google Drive" if not is_auth else "🔄 Re-authenticate",
                    width=170,
                    height=26,
                    fg_color=("#059669", "#10B981"),
                    hover_color=("#047857", "#059669"),
                    text_color="#FFFFFF",
                    font=ctk.CTkFont(size=11, weight="bold"),
                    command=self._on_gdrive_connect
                )
                self.btn_gdrive_connect.pack(side="left", padx=10, pady=6)
                self._refresh_gdrive_status_async()

                btn_gdrive_creds = ctk.CTkButton(
                    sub_opts,
                    text="📂 Select credentials.json",
                    width=165,
                    height=26,
                    fg_color=THEME_BTN_SEC_BG,
                    hover_color=THEME_BTN_SEC_HOVER,
                    text_color=THEME_TEXT_PRIMARY,
                    font=ctk.CTkFont(size=11),
                    border_width=1,
                    border_color=THEME_BTN_SEC_BORDER,
                    command=self._on_gdrive_browse_credentials
                )
                btn_gdrive_creds.pack(side="left", padx=5, pady=6)

                btn_gdrive_disconnect = ctk.CTkButton(
                    sub_opts,
                    text="🔌 Disconnect",
                    width=100,
                    height=26,
                    fg_color=("#EF4444", "#DC2626"),
                    hover_color=("#B91C1C", "#991B1B"),
                    text_color="#FFFFFF",
                    font=ctk.CTkFont(size=11, weight="bold"),
                    command=self._on_gdrive_disconnect
                )
                btn_gdrive_disconnect.pack(side="left", padx=5, pady=6)

            elif key == "browser_agent":
                sub_opts = ctk.CTkFrame(left, fg_color=THEME_INPUT_BG, corner_radius=6)
                sub_opts.pack(fill="x", pady=(8, 0))

                b_cfg = self.config_data.get("browser_agent", {})
                self.var_browser_agent_headless = ctk.BooleanVar(value=b_cfg.get("headless", False))

                sw_headless = ctk.CTkSwitch(
                    sub_opts,
                    text="🕶️ Headless (Background)" if self.var_browser_agent_headless.get() else "👁️ Visible Window",
                    variable=self.var_browser_agent_headless,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    text_color=THEME_TEXT_PRIMARY,
                    progress_color=THEME_ACCENT,
                    command=self._on_browser_agent_headless_toggle
                )
                sw_headless.pack(side="left", padx=10, pady=6)
                self.sw_browser_agent_headless = sw_headless

                # Browser channel selector
                try:
                    from modules.browser_agent import list_available_browsers
                    _avail = list_available_browsers()
                    _browser_options = [f"{b['channel']} — {b['label']}" for b in _avail]
                    _browser_channels = [b['channel'] for b in _avail]
                except Exception:
                    _browser_options = ["chromium — Chromium (Playwright built-in)"]
                    _browser_channels = ["chromium"]
                _current_channel = b_cfg.get("channel", "msedge")
                _current_option = next(
                    (o for o, c in zip(_browser_options, _browser_channels, strict=False) if c == _current_channel),
                    _browser_options[0] if _browser_options else "chromium — Chromium"
                )
                self._browser_channel_map = dict(zip(_browser_options, _browser_channels, strict=False))
                self.var_browser_channel = ctk.StringVar(value=_current_option)
                opt_browser = ctk.CTkOptionMenu(
                    sub_opts,
                    variable=self.var_browser_channel,
                    values=_browser_options,
                    width=220,
                    height=26,
                    fg_color=THEME_INPUT_BG,
                    button_color=THEME_ACCENT,
                    button_hover_color=THEME_ACCENT_HOVER,
                    text_color=THEME_TEXT_PRIMARY,
                    font=ctk.CTkFont(size=11),
                    command=self._on_browser_agent_channel_change
                )
                opt_browser.pack(side="left", padx=6, pady=6)
                self.opt_browser_channel = opt_browser

                btn_start_browser = ctk.CTkButton(
                    sub_opts,
                    text="🚀 Launch Browser",
                    width=130,
                    height=26,
                    fg_color=THEME_BTN_SEC_BG,
                    hover_color=THEME_BTN_SEC_HOVER,
                    border_width=1,
                    border_color=THEME_BTN_SEC_BORDER,
                    text_color=THEME_TEXT_PRIMARY,
                    font=ctk.CTkFont(size=11, weight="bold"),
                    command=self._on_browser_agent_launch
                )
                btn_start_browser.pack(side="left", padx=5, pady=6)
                self.btn_start_browser = btn_start_browser

                btn_close_browser = ctk.CTkButton(
                    sub_opts,
                    text="⏹️ Close",
                    width=100,
                    height=26,
                    fg_color=("#EF4444", "#DC2626"),
                    hover_color=("#B91C1C", "#991B1B"),
                    text_color="#FFFFFF",
                    font=ctk.CTkFont(size=11, weight="bold"),
                    command=self._on_browser_agent_close
                )
                btn_close_browser.pack(side="left", padx=5, pady=6)

            right_ctrl = ctk.CTkFrame(card, fg_color="transparent")
            right_ctrl.pack(side="right", padx=20, pady=12)

            switch_var = ctk.BooleanVar(value=mod.get("enabled", True))
            switch = ctk.CTkSwitch(
                right_ctrl,
                text="Active",
                variable=switch_var,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=("#0F172A", "#E5E7EB"),
                progress_color="#10B981"
            )
            switch.pack(side="right")

            self.module_switches[key] = switch_var

    def _on_screen_consent_toggled(self):
        val = self.var_screen_req_consent.get()
        self.config_data.setdefault("modules", {}).setdefault("screen_capture", {})["require_consent"] = val
        save_config(self.config_data)
        if hasattr(self, "var_settings_screen_consent"):
            self.var_settings_screen_consent.set(val)
        if hasattr(self, "lbl_consent_badge"):
            if val:
                self.lbl_consent_badge.configure(text="● Status: Pending Consent", text_color="#F59E0B")
            else:
                self.lbl_consent_badge.configure(text="● Status: Always Allowed", text_color="#10B981")
        self._log(f"[SECURITY] Screen capture 'require_consent' toggled to {val}.")

    def _on_browser_agent_headless_toggle(self):
        val = self.var_browser_agent_headless.get()
        if hasattr(self, "sw_browser_agent_headless"):
            self.sw_browser_agent_headless.configure(text="🕶️ Headless (Background)" if val else "👁️ Visible Window")
        self.config_data.setdefault("browser_agent", {})["headless"] = val
        save_config(self.config_data)
        try:
            from modules.browser_agent import init_browser_agent, browser_status, browser_restart
            init_browser_agent(self.config_data.get("browser_agent", {}))
            st = browser_status()
            if st.get("running"):
                threading.Thread(target=lambda: browser_restart(headless=val), daemon=True).start()
                self._log(f"[BROWSER AGENT] Headless mode toggled to: {val} (browser restarted)")
        except Exception as e:
            self._log(f"[BROWSER AGENT] Config update: {e}")

    def _on_browser_agent_channel_change(self, option: str):
        channel = getattr(self, "_browser_channel_map", {}).get(option, "chromium")
        self.config_data.setdefault("browser_agent", {})["channel"] = channel
        save_config(self.config_data)
        try:
            from modules.browser_agent import browser_restart, browser_status
            st = browser_status()
            if st.get("running"):
                threading.Thread(
                    target=lambda: browser_restart(channel=channel),
                    daemon=True
                ).start()
                self._log(f"[BROWSER AGENT] Browser switched to: {channel}")
        except Exception as e:
            self._log(f"[BROWSER AGENT] Channel change error: {e}")

    def _on_browser_agent_launch(self):
        if hasattr(self, "btn_start_browser"):
            self.btn_start_browser.configure(state="disabled", text="⏳ Starting...")

        def _bg():
            try:
                from modules.browser_agent import init_browser_agent, browser_restart, browser_navigate
                cfg = self.config_data.get("browser_agent", {})
                init_browser_agent(cfg)
                ch = cfg.get("channel", "msedge")
                hl = bool(cfg.get("headless", False))
                res = browser_restart(headless=hl, channel=ch)
                if isinstance(res, dict) and res.get("error"):
                    err = res["error"]
                    self._log(f"[BROWSER AGENT ERROR] Launch failed: {err}")
                    self.after(0, lambda: messagebox.showerror("Browser Error", f"Failed to launch browser:\n\n{err}", parent=self))
                    return
                nav_res = browser_navigate("about:blank")
                if isinstance(nav_res, dict) and nav_res.get("error"):
                    err = nav_res["error"]
                    self._log(f"[BROWSER AGENT ERROR] Initial navigation failed: {err}")
                    self.after(0, lambda: messagebox.showerror("Browser Error", f"Browser launch warning:\n\n{err}", parent=self))
                    return
                self._log(f"[BROWSER AGENT] Automated browser window ({ch}, headless={hl}) launched successfully.")
                self.after(0, lambda: messagebox.showinfo("Browser Agent", f"Automated browser ({ch}) started successfully!\n\nControlled by Defrostr MCP.", parent=self))
            except Exception as e:
                self._log(f"[BROWSER AGENT ERROR] {e}")
                self.after(0, lambda e=e: messagebox.showerror("Browser Error", f"Failed to launch browser: {e}", parent=self))
            finally:
                if hasattr(self, "btn_start_browser"):
                    self.after(0, lambda: self.btn_start_browser.configure(state="normal", text="🚀 Launch Browser"))

        threading.Thread(target=_bg, daemon=True).start()

    def _on_browser_agent_close(self):
        try:
            from modules.browser_agent import browser_close
            threading.Thread(target=browser_close, daemon=True).start()
            self._log("[BROWSER AGENT] Automated browser closed.")
        except Exception as e:
            self._log(f"[BROWSER AGENT] Error closing browser: {e}")

    def _on_ui_grant_session_consent(self):
        from modules.screen_capture import screen_grant_consent
        screen_grant_consent("always")
        if hasattr(self, "lbl_consent_badge"):
            self.lbl_consent_badge.configure(text="● Status: Granted (Session)", text_color="#10B981")
        if hasattr(self, "btn_ui_grant_consent"):
            self.btn_ui_grant_consent.configure(text="✅ Consent Active", fg_color="#047857")
        self._log("[SECURITY] Explicit screen capture consent GRANTED for current session.")
        messagebox.showinfo("Consent Granted", "Screen capture permission has been granted for this session.\n\nConnected AI assistants and MCP clients can now capture screenshots.", parent=self)

    def _prompt_screen_capture_consent(self) -> str:
        """Thread-safe user prompt when incoming MCP screen capture requests consent."""
        import threading
        result = ["denied"]
        expired = [False]
        event = threading.Event()

        def ask():
            if expired[0]:
                # The MCP request already timed out before the dialog could be shown
                event.set()
                return
            try:
                self.deiconify()
                self.lift()
                self.focus_force()
                ans = messagebox.askyesno(
                    "Desktop Screen Capture Request",
                    "A connected AI assistant / MCP client (e.g. Mammouth.ai) is requesting a screenshot of your desktop.\n\n"
                    "Do you want to grant screen capture permission for this session?",
                    parent=self
                )
                if expired[0]:
                    # Answer arrived after the request timed out: ignore it, consent was not granted
                    self._log("[VISION] Consent dialog answered after the request timed out — ignored.")
                elif ans:
                    result[0] = "always"
                    self._log("[VISION] Screen capture permission GRANTED by user via dialog.")
                    if hasattr(self, "lbl_consent_badge"):
                        self.lbl_consent_badge.configure(text="● Status: Granted (Session)", text_color="#10B981")
                    if hasattr(self, "btn_ui_grant_consent"):
                        self.btn_ui_grant_consent.configure(text="✅ Consent Active", fg_color="#047857")
                else:
                    result[0] = "denied"
                    self._log("[VISION] Screen capture permission DENIED by user.")
            except Exception as e:
                self._log(f"[VISION ERROR] Prompt dialog error: {e}")
            finally:
                event.set()

        if threading.current_thread() is threading.main_thread():
            # Called on the Tk thread: queuing via after() and waiting would deadlock the mainloop
            ask()
            return result[0]

        self.after(0, ask)
        if not event.wait(timeout=30):
            expired[0] = True
            return "denied"
        return result[0]

    def _on_tool_profile_change(self, selected_label: str):
        prof_id = getattr(self, "_profile_id_by_label", {}).get(selected_label)
        if not prof_id:
            if selected_label in getattr(self, "_profile_label_by_id", {}):
                prof_id = selected_label
            else:
                prof_id = "mammouth_safe"

        canonical_label = getattr(self, "_profile_label_by_id", {}).get(prof_id, selected_label)
        if hasattr(self, "var_tool_profile") and self.var_tool_profile.get() != canonical_label:
            self.var_tool_profile.set(canonical_label)

        self.curr_tool_profile_id = prof_id
        self.config_data.setdefault("server", {})["tool_profile"] = prof_id
        save_config(self.config_data)
        self._update_schema_gauge(prof_id)
        if hasattr(self, "lbl_stat_tools"):
            self.lbl_stat_tools.configure(text=f"⚡ {self._count_active_tools()}")
        if hasattr(self, "lbl_nav_tools"):
            self.lbl_nav_tools.configure(text=f"⚡ {self._count_active_tools()}")
        self._log(f"[TOOLS] Active tool profile switched to '{prof_id}' ({canonical_label}).")
        if self.is_server_running:
            try:
                from server import broadcast_tool_list_changed
                broadcast_tool_list_changed()
                self._log("[TOOLS] Broadcasted tools/list_changed notification to connected MCP sessions.")
            except Exception as e:
                self._log(f"[TOOLS WARNING] Could not broadcast tools changed: {e}")

    def _update_schema_gauge(self, prof_id: str):
        from config import TOOL_PROFILES
        p_info = TOOL_PROFILES.get(prof_id, TOOL_PROFILES["mammouth_safe"])
        est = p_info.get("token_estimate", 0)
        t_cnt = len(p_info.get("tools", []))
        if prof_id == "all":
            if est <= 7719:
                badge_text = f"✅ ~{est:,} tokens (All active tools)"
                color = "#10B981"
                subtext = f"Fits Mammouth AI Chat (~{est:,} / 7,719 limit)"
            else:
                badge_text = f"⚠️ ~{est:,} tokens (49 max tools)"
                color = "#F59E0B"
                subtext = f"Above the Mammouth AI Chat limit (~{est:,} / 7,719); try tool_listing 'lazy'"
        elif prof_id == "custom":
            badge_text = "⚙️ Custom Selection"
            color = "#10B981"
            subtext = "Promotes tools from enabled modules below"
        else:
            badge_text = f"✅ ~{est:,} tokens ({t_cnt} tools promoted)"
            color = "#10B981"
            subtext = f"Safe for Mammouth AI Chat (~{est:,} / 7,719 limit)"

        if hasattr(self, "lbl_schema_gauge"):
            self.lbl_schema_gauge.configure(text=badge_text, text_color=color)
        if hasattr(self, "lbl_schema_subtext"):
            self.lbl_schema_subtext.configure(text=subtext)
        if hasattr(self, "dash_profile_badge"):
            if prof_id == "all":
                dash_col = "#10B981" if est <= 7719 else "#F59E0B"
                dash_pfx = "✅" if est <= 7719 else "⚠️"
                self.dash_profile_badge.configure(text=f"{dash_pfx} {est/1000:.1f}k tok", text_color=dash_col)
            elif prof_id == "custom":
                self.dash_profile_badge.configure(text="⚙️ Custom", text_color="#10B981")
            else:
                self.dash_profile_badge.configure(text=f"~{est:,} tok", text_color="#10B981")
        if hasattr(self, "dash_profile_subtext"):
            raw_desc = p_info.get("description", "")
            short_desc = raw_desc[:55] + "..." if len(raw_desc) > 55 else raw_desc
            self.dash_profile_subtext.configure(text=f"({short_desc})" if short_desc else "")

    def _enable_safe_skills(self):
        from config import TOOL_PROFILES
        lbl = TOOL_PROFILES["mammouth_safe"]["label"]
        self._on_tool_profile_change(lbl)
        self._log(f"[TOOLS] Preset 'Mammouth Chat Safe' activated: {len(TOOL_PROFILES['mammouth_safe']['tools'])} core tools promoted under ~{TOOL_PROFILES['mammouth_safe']['token_estimate']:,} tokens.")

    def _save_skills(self):
        for key, var in self.module_switches.items():
            if key in self.config_data["modules"]:
                self.config_data["modules"][key]["enabled"] = var.get()

        self._persist_security_fields()

        save_config(self.config_data)
        self._log("Updated module configuration in config.json.")
        self._refresh_tab_bridges()
        if hasattr(self, "lbl_stat_tools"):
            self.lbl_stat_tools.configure(text=f"⚡ {self._count_active_tools()}")
        if self.is_server_running:
            messagebox.showinfo("Saved", "Skills configuration saved!\n\nNote: Please restart the server for active tool updates to take effect.", parent=self)
        else:
            messagebox.showinfo("Saved", "Skills configuration saved successfully!", parent=self)

    def _apply_gdrive_status(self, stat: dict):
        """Updates every Google Drive status widget from a gdrive_status() result (UI thread only)."""
        is_auth = bool(stat.get("authenticated", False))
        user_email = stat.get("user_email", "")
        updates = (
            ("lbl_gdrive_status", {"text": f"● Connected: {user_email}" if is_auth else "● Not Connected"}),
            ("lbl_settings_gdrive_status", {"text": f"● Status: Connected ({user_email})" if is_auth else "● Status: Not Connected"}),
        )
        color = "#10B981" if is_auth else "#94A3B8"
        for attr, kwargs in updates:
            widget = getattr(self, attr, None)
            try:
                if widget is not None and widget.winfo_exists():
                    widget.configure(text_color=color, **kwargs)
            except Exception:
                pass
        btn = getattr(self, "btn_gdrive_connect", None)
        try:
            if btn is not None and btn.winfo_exists():
                btn.configure(text="🔄 Re-authenticate" if is_auth else "🔑 Connect Google Drive")
        except Exception:
            pass

    def _refresh_gdrive_status_async(self, on_done=None):
        """Runs gdrive_status() (network I/O) off the UI thread, then applies the result."""
        def _worker():
            try:
                from modules.google_drive import gdrive_status
                stat = gdrive_status()
            except Exception as e:
                stat = {"authenticated": False, "error": str(e)}

            def _apply():
                self._apply_gdrive_status(stat)
                if on_done:
                    on_done(stat)
            try:
                self.after(0, _apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _on_gdrive_connect(self):
        self._refresh_gdrive_status_async(on_done=self._continue_gdrive_connect)

    def _continue_gdrive_connect(self, stat: dict):
        from modules.google_drive import start_oauth_flow
        if stat.get("authenticated", False):
            user_email = stat.get("user_email", "Connected")
            self._log(f"[GDRIVE] Google Drive is already authenticated as: {user_email}")
            messagebox.showinfo("Connected", f"Google Drive is already connected!\n\nAccount: {user_email}", parent=self)
            return

        res = start_oauth_flow()
        if not res.get("success"):
            messagebox.showerror("OAuth Error", res.get("error", "Unknown error"), parent=self)
            return
        auth_url = res.get("auth_url")
        self._log(f"[GDRIVE] Starting automated OAuth loopback login at {res.get('redirect_uri')}...")
        webbrowser.open(auth_url)
        messagebox.showinfo(
            "Browser Opened",
            "Opening your web browser for Google Drive authorization.\n\nPlease log in and grant permissions. The token exchange and setup will complete automatically.",
            parent=self
        )

        # Only the newest login attempt keeps polling, and it gives up after ~3 minutes.
        self._gdrive_poll_gen = getattr(self, "_gdrive_poll_gen", 0) + 1
        poll_gen = self._gdrive_poll_gen
        max_attempts = 90

        def poll_gdrive_auth(attempt=1):
            if poll_gen != self._gdrive_poll_gen:
                return

            def _on_result(stat):
                if poll_gen != self._gdrive_poll_gen:
                    return
                if stat.get("authenticated", False):
                    self._log(f"[GDRIVE] Successfully authenticated with Google Drive! Account: {stat.get('user_email', '')}")
                elif attempt < max_attempts:
                    self.after(2000, lambda: poll_gdrive_auth(attempt + 1))
                else:
                    self._log("[GDRIVE] Stopped waiting for Google Drive login (timeout).")

            self._refresh_gdrive_status_async(on_done=_on_result)

        self.after(2000, poll_gdrive_auth)

    def _on_gdrive_browse_credentials(self):
        from modules.google_drive import CREDENTIALS_FILE
        f = filedialog.askopenfilename(
            title="Select Google Cloud credentials.json",
            filetypes=[("JSON Files (*.json)", "*.json"), ("All Files (*.*)", "*.*")],
            parent=self
        )
        if f:
            try:
                shutil.copyfile(f, str(CREDENTIALS_FILE))
                self._log(f"[GDRIVE] Copied credentials.json to {CREDENTIALS_FILE}")
                messagebox.showinfo("Credentials Saved", "Successfully imported credentials.json!\n\nYou can now click 'Connect Google Drive'.", parent=self)
            except Exception as e:
                messagebox.showerror("Copy Error", f"Could not copy credentials file: {e}", parent=self)

    def _on_gdrive_disconnect(self):
        from modules.google_drive import disconnect_gdrive
        disconnect_gdrive()
        self._log("[GDRIVE] Google Drive disconnected and credentials removed.")
        if hasattr(self, "lbl_gdrive_status"):
            self.lbl_gdrive_status.configure(text="● Not Connected", text_color="#94A3B8")
        if hasattr(self, "lbl_settings_gdrive_status"):
            self.lbl_settings_gdrive_status.configure(text="● Status: Not Connected", text_color="#94A3B8")
        if hasattr(self, "btn_gdrive_connect"):
            self.btn_gdrive_connect.configure(text="🔑 Connect Google Drive")
        if hasattr(self, "entry_gdrive_client_id"):
            self.entry_gdrive_client_id.delete(0, "end")
        if hasattr(self, "entry_gdrive_client_secret"):
            self.entry_gdrive_client_secret.delete(0, "end")
        messagebox.showinfo("Disconnected", "Successfully disconnected Google Drive.", parent=self)

    # ---------------------------------------------------------
    # TAB 3: SSH HOST MANAGER
    # ---------------------------------------------------------
    def _setup_hosts_tab(self):
        top_bar = ctk.CTkFrame(self.tab_hosts, fg_color="transparent")
        top_bar.pack(fill="x", padx=15, pady=(10, 10))

        title_box = ctk.CTkFrame(top_bar, fg_color="transparent")
        title_box.pack(side="left")
        ctk.CTkLabel(title_box, text="Configured SSH Servers & PuTTY Aliases", font=ctk.CTkFont(size=17, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w")
        ctk.CTkLabel(title_box, text="🔒 Passwords stored with Windows DPAPI hardware encryption", font=ctk.CTkFont(size=12, weight="bold"), text_color=("#059669", "#10B981")).pack(anchor="w")

        btn_add = ctk.CTkButton(
            top_bar,
            text="➕ Add Server",
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            width=130,
            height=32,
            command=self._add_host
        )
        btn_add.pack(side="right")

        self.hosts_scroll = ctk.CTkScrollableFrame(self.tab_hosts, fg_color="transparent")
        self.hosts_scroll.pack(fill="both", expand=True, padx=15, pady=(0, 10))

        self._refresh_hosts_list()

    def _load_hosts_file(self) -> dict[str, Any]:
        if HOSTS_FILE.exists():
            try:
                return json.loads(HOSTS_FILE.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_hosts_file(self, data: dict[str, Any]):
        HOSTS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _refresh_hosts_list(self):
        for widget in self.hosts_scroll.winfo_children():
            widget.destroy()

        hosts = self._load_hosts_file()
        if not hosts:
            empty_card = ctk.CTkFrame(self.hosts_scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
            empty_card.pack(fill="x", pady=20, padx=10)
            ctk.CTkLabel(
                empty_card,
                text="No remote SSH hosts configured yet.\nClick '➕ Add Server' above to configure server login profiles for plink / pscp.",
                font=ctk.CTkFont(size=13),
                text_color=THEME_TEXT_MUTED
            ).pack(padx=20, pady=25)
            return

        for alias, info in hosts.items():
            card = ctk.CTkFrame(self.hosts_scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
            card.pack(fill="x", pady=6)

            left = ctk.CTkFrame(card, fg_color="transparent")
            left.pack(side="left", padx=15, pady=12, fill="x", expand=True)

            host_row = ctk.CTkFrame(left, fg_color="transparent")
            host_row.pack(anchor="w")

            host_str = f"🐧 {alias}  —  {info.get('username', 'root')}@{info.get('host', 'localhost')}:{info.get('port', 22)}"
            ctk.CTkLabel(host_row, text=host_str, font=ctk.CTkFont(size=14, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")

            has_pw = str(info.get("password", "")).strip() != ""
            if has_pw:
                badge_sec = ctk.CTkFrame(host_row, fg_color=("#ECFDF5", "#1B2E24"), border_width=1, border_color=("#A7F3D0", "#244E38"), corner_radius=5)
                badge_sec.pack(side="left", padx=8)
                ctk.CTkLabel(badge_sec, text=" 🔒 DPAPI Protected ", font=ctk.CTkFont(size=10, weight="bold"), text_color=("#047857", "#10B981")).pack(padx=3, pady=1)

            desc = info.get("description") or "No description"
            has_key = f"Key: {Path(info.get('private_key_path', '')).name}" if info.get("private_key_path") else "No key file"
            subtext = f"{desc} | {has_key}"
            ctk.CTkLabel(left, text=subtext, font=ctk.CTkFont(size=12), text_color=THEME_TEXT_MUTED, anchor="w").pack(anchor="w", pady=(4, 0))

            btn_box = ctk.CTkFrame(card, fg_color="transparent")
            btn_box.pack(side="right", padx=15, pady=12)

            btn_putty = ctk.CTkButton(
                btn_box,
                text="🚀 PuTTY",
                width=80,
                height=28,
                fg_color=("#059669", "#10B981"),
                hover_color=("#047857", "#059669"),
                text_color="#FFFFFF",
                font=ctk.CTkFont(weight="bold"),
                command=lambda a=alias: self._launch_putty(a)
            )
            btn_putty.pack(side="left", padx=3)

            btn_edit = ctk.CTkButton(
                btn_box,
                text="Edit",
                width=65,
                height=28,
                fg_color=THEME_BTN_SEC_BG,
                hover_color=THEME_BTN_SEC_HOVER,
                text_color=THEME_TEXT_PRIMARY,
                font=ctk.CTkFont(weight="bold"),
                border_width=1,
                border_color=THEME_BTN_SEC_BORDER,
                command=lambda a=alias, d=info: self._edit_host(a, d)
            )
            btn_edit.pack(side="left", padx=3)

            btn_del = ctk.CTkButton(
                btn_box,
                text="Delete",
                width=65,
                height=28,
                fg_color=("#FEF2F2", "#3B1D22"),
                hover_color=("#FEE2E2", "#4C242B"),
                text_color=("#DC2626", "#F87171"),
                font=ctk.CTkFont(weight="bold"),
                border_width=1,
                border_color=("#FECACA", "#5C2B34"),
                command=lambda a=alias: self._delete_host(a)
            )
            btn_del.pack(side="left", padx=3)

    def _launch_putty(self, alias: str):
        try:
            res = ssh_open_putty_window(alias)
            if "error" in res:
                self._log(f"[PUTTY ERROR] {res['error']}")
                messagebox.showerror("PuTTY Error", res["error"], parent=self)
            else:
                self._log(f"[PUTTY] Launched interactive PuTTY session for '{alias}'")
        except Exception as e:
            self._log(f"[PUTTY ERROR] {e}")

    def _add_host(self):
        dlg = HostDialog(self)
        self.wait_window(dlg)
        if dlg.result:
            alias = dlg.result["alias"]
            data = dlg.result["data"]
            ssh_save_host(
                alias=alias,
                host=data.get("host", ""),
                username=data.get("username", "root"),
                password=data.get("password", ""),
                private_key_path=data.get("private_key_path", ""),
                port=data.get("port", 22),
                description=data.get("description", "")
            )
            self._refresh_hosts_list()
            self._log(f"Added new SSH Host alias (DPAPI Encrypted): {alias}")

    def _edit_host(self, alias: str, info: dict[str, Any]):
        dlg = HostDialog(self, host_data=info, alias=alias)
        self.wait_window(dlg)
        if dlg.result:
            new_alias = dlg.result["alias"]
            data = dlg.result["data"]
            if new_alias != alias:
                hosts = self._load_hosts_file()
                if alias in hosts:
                    del hosts[alias]
                    self._save_hosts_file(hosts)
            ssh_save_host(
                alias=new_alias,
                host=data.get("host", ""),
                username=data.get("username", "root"),
                password=data.get("password", ""),
                private_key_path=data.get("private_key_path", ""),
                port=data.get("port", 22),
                description=data.get("description", "")
            )
            self._refresh_hosts_list()
            self._log(f"Updated SSH Host alias (DPAPI Encrypted): {new_alias}")

    def _delete_host(self, alias: str):
        if messagebox.askyesno("Confirm Delete", f"Are you sure you want to delete host '{alias}'?", parent=self):
            hosts = self._load_hosts_file()
            if alias in hosts:
                del hosts[alias]
                self._save_hosts_file(hosts)
                self._refresh_hosts_list()
                self._log(f"Deleted SSH Host alias: {alias}")

    # ---------------------------------------------------------
    # TAB: DEDICATED SECURITY CENTER
    # ---------------------------------------------------------
    def _setup_security_tab(self):
        scroll = ctk.CTkScrollableFrame(self.tab_security, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=15, pady=10)

        hdr = ctk.CTkFrame(scroll, fg_color="transparent")
        hdr.pack(fill="x", pady=(4, 8))
        ctk.CTkLabel(
            hdr,
            text="🛡️ Security, Auth, Sandboxing & Privacy Controls",
            font=ctk.CTkFont(size=17, weight="bold"),
            text_color=THEME_TEXT_PRIMARY
        ).pack(anchor="w")
        ctk.CTkLabel(
            hdr,
            text="All Defrostr security policies consolidated in one place (Authentication, Workspace & Secret Shield, Shell Elevation, Vision Consent, TLS).",
            font=ctk.CTkFont(size=12),
            text_color=THEME_TEXT_MUTED
        ).pack(anchor="w")

        # 1. Authentication & API Tokens Group (Secure by Default)
        auth_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        auth_group.pack(fill="x", pady=6)

        ctk.CTkLabel(auth_group, text="🔒 Authentication & API Tokens (Secure by Default)", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        f5 = ctk.CTkFrame(auth_group, fg_color="transparent")
        f5.pack(fill="x", padx=15, pady=5)
        self.var_enforce_auth = ctk.BooleanVar(value=self.config_data.get("server", {}).get("enforce_auth", True))
        sw_auth = ctk.CTkSwitch(f5, text="Require Bearer Token Authentication (Authorization Header)", variable=self.var_enforce_auth, font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY, progress_color="#10B981")
        sw_auth.pack(side="left")

        f6 = ctk.CTkFrame(auth_group, fg_color="transparent")
        f6.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f6, text="Active Bearer Token:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_token = ctk.CTkEntry(f6, width=280, show="*", fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        tok_val = self.config_data.get("server", {}).get("api_token", "")

        self.entry_token.insert(0, tok_val)
        self.entry_token.pack(side="left", padx=(0, 5))

        self.btn_show_token = ctk.CTkButton(
            f6,
            text="👁️",
            width=36,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._toggle_token_visibility
        )
        self.btn_show_token.pack(side="left", padx=(0, 5))

        self.btn_copy_tok = ctk.CTkButton(
            f6,
            text="📋 Copy Key",
            width=95,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=lambda: self._copy_to_clipboard(self.entry_token.get(), "Bearer Key")
        )
        self.btn_copy_tok.pack(side="left", padx=(0, 5))

        btn_gen_tok = ctk.CTkButton(
            f6,
            text="🎲 Generate",
            width=95,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._generate_new_token
        )
        btn_gen_tok.pack(side="left")

        f_qtok = ctk.CTkFrame(auth_group, fg_color="transparent")
        f_qtok.pack(fill="x", padx=15, pady=(4, 6))
        self.var_allow_query_token = ctk.BooleanVar(value=bool(self.config_data.get("server", {}).get("allow_query_token", False)))
        ctk.CTkSwitch(
            f_qtok,
            text="Allow URL query-string tokens (?token=...) for legacy web clients (disabled by default)",
            variable=self.var_allow_query_token,
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#F59E0B"
        ).pack(side="left")

        f_oauth_hosts = ctk.CTkFrame(auth_group, fg_color="transparent")
        f_oauth_hosts.pack(fill="x", padx=15, pady=(4, 4))
        ctk.CTkLabel(
            f_oauth_hosts,
            text="Extra OAuth Redirect Hosts:",
            width=185,
            anchor="w",
            font=ctk.CTkFont(weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
        ).pack(side="left")
        self.entry_extra_oauth_hosts = ctk.CTkEntry(
            f_oauth_hosts,
            width=420,
            placeholder_text="e.g. chat.custom.ai, app.example.com",
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY,
        )
        valid_extra_hosts, _ = normalize_extra_oauth_redirect_hosts(
            self.config_data.get("server", {}).get("extra_oauth_redirect_hosts", [])
        )
        if valid_extra_hosts:
            self.entry_extra_oauth_hosts.insert(0, ", ".join(valid_extra_hosts))
        self.entry_extra_oauth_hosts.pack(side="left", fill="x", expand=True)

        ctk.CTkLabel(
            auth_group,
            text="Comma-separated exact HTTPS hostnames (no * wildcards, schemes, ports, or paths). Built-in: Mammouth, ChatGPT, Claude, Gemini, Qwen, Mistral, Grok, HuggingChat, localhost.",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED,
            wraplength=680,
            justify="left",
        ).pack(anchor="w", padx=15, pady=(0, 14))

        # 2. Workspace & Secret-File Shield Group
        ws_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        ws_group.pack(fill="x", pady=6)

        ctk.CTkLabel(ws_group, text="📁 Workspace & Secret-File Sandboxing", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        f_ws1 = ctk.CTkFrame(ws_group, fg_color="transparent")
        f_ws1.pack(fill="x", padx=15, pady=5)
        self.var_sandbox = ctk.BooleanVar(value=self.config_data.get("server", {}).get("enforce_workspace_sandbox", True))
        sw_sandbox = ctk.CTkSwitch(f_ws1, text="Enforce Workspace Sandbox (Restricts file access to ./workspace)", variable=self.var_sandbox, font=ctk.CTkFont(size=13, weight="bold"), text_color=THEME_TEXT_PRIMARY, progress_color="#10B981")
        sw_sandbox.pack(side="left")

        f_ws_sec = ctk.CTkFrame(ws_group, fg_color="transparent")
        f_ws_sec.pack(fill="x", padx=15, pady=5)
        self.var_protect_secret_files = ctk.BooleanVar(value=bool(self.config_data.get("server", {}).get("protect_secret_files", True)))
        ctk.CTkSwitch(
            f_ws_sec,
            text="Secret-File Shield (Block file_read / file_search_text on .env, keys, oauth.db, config.json)",
            variable=self.var_protect_secret_files,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        ).pack(side="left")

        f_ws2 = ctk.CTkFrame(ws_group, fg_color="transparent")
        f_ws2.pack(fill="x", padx=15, pady=(5, 15))
        ctk.CTkLabel(f_ws2, text="Workspace Path:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_workspace = ctk.CTkEntry(f_ws2, width=280, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_workspace.insert(0, str(self.config_data.get("server", {}).get("workspace_root", "./workspace")))
        self.entry_workspace.pack(side="left", padx=(0, 5))

        btn_browse_ws = ctk.CTkButton(
            f_ws2,
            text="📂 Browse",
            width=85,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._browse_workspace
        )
        btn_browse_ws.pack(side="left")

        # 3. Elevated Shell & Download Security Group
        shell_sec_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        shell_sec_group.pack(fill="x", pady=6)

        ctk.CTkLabel(shell_sec_group, text="⚡ PowerShell & Elevated Execution Policy", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        row_admin = ctk.CTkFrame(shell_sec_group, fg_color="transparent")
        row_admin.pack(fill="x", padx=15, pady=4)
        self.var_admin_shell = ctk.BooleanVar(value=self.config_data.get("server", {}).get("allow_admin_shell", False))
        self.sw_admin_shell = ctk.CTkSwitch(
            row_admin,
            text="⚡ Admin / Modifying (Full Access)" if self.var_admin_shell.get() else "🔒 Diagnostics & Read-Only",
            variable=self.var_admin_shell,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#EF4444",
            command=self._on_admin_shell_toggle
        )
        self.sw_admin_shell.pack(side="left")
        self.lbl_admin_shell_hint = ctk.CTkLabel(
            row_admin,
            text="Get-*/ipconfig only  vs  Set-*/Remove-*/sc/schtasks",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_admin_shell_hint.pack(side="left", padx=12)

        row_downloads = ctk.CTkFrame(shell_sec_group, fg_color="transparent")
        row_downloads.pack(fill="x", padx=15, pady=(4, 15))
        self.var_shell_downloads = ctk.BooleanVar(value=self.config_data.get("server", {}).get("allow_shell_downloads", False))
        self.sw_shell_downloads = ctk.CTkSwitch(
            row_downloads,
            text="🌐 HTTP / Downloads Allowed (irm, iwr, curl, wget)" if self.var_shell_downloads.get() else "🛡️ HTTP / Downloads Blocked",
            variable=self.var_shell_downloads,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#F59E0B",
            command=self._on_shell_downloads_toggle
        )
        self.sw_shell_downloads.pack(side="left")
        self.lbl_shell_downloads_hint = ctk.CTkLabel(
            row_downloads,
            text="Opt-in for Invoke-RestMethod / curl / wget (requires Admin mode; iex stays blocked)",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        )
        self.lbl_shell_downloads_hint.pack(side="left", padx=12)

        # 4. Vision & Desktop Screen Capture Privacy Gate
        vis_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        vis_group.pack(fill="x", pady=6)

        ctk.CTkLabel(vis_group, text="👁️ Vision & Desktop Screen Capture Privacy Gate", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        f_vis1 = ctk.CTkFrame(vis_group, fg_color="transparent")
        f_vis1.pack(fill="x", padx=15, pady=5)
        self.var_screen_req_consent = ctk.BooleanVar(value=self.config_data.get("modules", {}).get("screen_capture", {}).get("require_consent", True))
        self.var_settings_screen_consent = self.var_screen_req_consent
        sw_vis = ctk.CTkSwitch(
            f_vis1,
            text="Require User Consent before capturing screenshots (Privacy Shield)",
            variable=self.var_screen_req_consent,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#F59E0B",
            command=self._on_screen_consent_toggled
        )
        sw_vis.pack(side="left")

        self.lbl_consent_badge = ctk.CTkLabel(
            f_vis1,
            text="● Status: Pending Consent" if self.var_screen_req_consent.get() else "● Status: Always Allowed",
            font=ctk.CTkFont(size=11, weight="bold"),
            text_color="#F59E0B" if self.var_screen_req_consent.get() else "#10B981"
        )
        self.lbl_consent_badge.pack(side="left", padx=14)

        f_vis2 = ctk.CTkFrame(vis_group, fg_color="transparent")
        f_vis2.pack(fill="x", padx=15, pady=(5, 15))
        self.btn_ui_grant_consent = ctk.CTkButton(
            f_vis2,
            text="🔓 Grant Screen Capture Consent for this Session",
            width=320,
            height=30,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._on_ui_grant_session_consent
        )
        self.btn_ui_grant_consent.pack(side="left", padx=(0, 12))

        btn_pick_target = ctk.CTkButton(
            f_vis2,
            text="🎯 Select Target App / Window...",
            width=250,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._show_screen_target_menu
        )
        btn_pick_target.pack(side="left")

        # 5. LAN TLS Encryption & Protocol Metadata Group
        tls_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        tls_group.pack(fill="x", pady=6)

        ctk.CTkLabel(tls_group, text="🛡️ LAN HTTPS / TLS & MCP Protocol Safety", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        f_tls1 = ctk.CTkFrame(tls_group, fg_color="transparent")
        f_tls1.pack(fill="x", padx=15, pady=5)
        self.var_enable_tls = ctk.BooleanVar(value=self.config_data.get("server", {}).get("enable_tls", False))
        sw_tls = ctk.CTkSwitch(
            f_tls1,
            text="Enable Local HTTPS TLS (Uses auto-generated cert.pem if missing)",
            variable=self.var_enable_tls,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        )
        sw_tls.pack(side="left")

        f_ann1 = ctk.CTkFrame(tls_group, fg_color="transparent")
        f_ann1.pack(fill="x", padx=15, pady=(5, 15))
        self.var_expose_tool_annotations = ctk.BooleanVar(value=bool(self.config_data.get("server", {}).get("expose_tool_annotations", False)))
        ctk.CTkSwitch(
            f_ann1,
            text="Expose MCP Tool Annotations (readOnlyHint / destructiveHint for Claude & Gemini)",
            variable=self.var_expose_tool_annotations,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        ).pack(side="left")

        btn_save_sec = ctk.CTkButton(
            scroll,
            text="🛡️ Save Security Settings",
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            height=40,
            command=self._save_security
        )
        btn_save_sec.pack(fill="x", pady=15)

    # ---------------------------------------------------------
    # TAB: SETTINGS (Network, Providers, Hotkeys & Updates)
    # ---------------------------------------------------------
    def _setup_settings_tab(self):
        scroll = ctk.CTkScrollableFrame(self.tab_settings, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=15, pady=10)

        # 1. Network Settings Group
        net_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        net_group.pack(fill="x", pady=6)

        ctk.CTkLabel(net_group, text="🌐 Network & Server Binding", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        f1 = ctk.CTkFrame(net_group, fg_color="transparent")
        f1.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f1, text="Server Port:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_port = ctk.CTkEntry(f1, width=120, fg_color=THEME_INPUT_BG, border_color=THEME_CARD_BORDER, text_color=THEME_TEXT_PRIMARY)
        self.entry_port.insert(0, str(self.config_data.get("server", {}).get("port", 8742)))
        self.entry_port.pack(side="left")

        f2 = ctk.CTkFrame(net_group, fg_color="transparent")
        f2.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f2, text="Bind Address:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.opt_host = ctk.CTkOptionMenu(
            f2,
            values=["127.0.0.1", "0.0.0.0"],
            width=120,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG
        )
        self.opt_host.set(self.config_data.get("server", {}).get("host", "127.0.0.1"))
        self.opt_host.pack(side="left")

        f3 = ctk.CTkFrame(net_group, fg_color="transparent")
        f3.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f3, text="Default Tunnel Mode:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.opt_tunnel_mode = ctk.CTkOptionMenu(
            f3,
            values=["Serveo (Public SSH Tunnel)", "Tailscale Funnel", "Cloudflare Tunnel", "ngrok", "Direct / LAN IP", "Custom Domain"],
            width=200,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG,
            command=self._on_settings_mode_changed
        )
        self.opt_tunnel_mode.set(self.config_data.get("server", {}).get("tunnel_mode", "Tailscale Funnel"))
        self.opt_tunnel_mode.pack(side="left")

        f4 = ctk.CTkFrame(net_group, fg_color="transparent")
        f4.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f4, text="Default Route Path:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.opt_endpoint_path = ctk.CTkOptionMenu(
            f4,
            values=["/sse", "/mcp", "/messages", "/"],
            width=120,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG
        )
        self.opt_endpoint_path.set(self.config_data.get("server", {}).get("endpoint_path", "/sse"))
        self.opt_endpoint_path.pack(side="left")

        f_auto = ctk.CTkFrame(net_group, fg_color="transparent")
        f_auto.pack(fill="x", padx=15, pady=5)
        self.var_auto_tunnel = ctk.BooleanVar(value=bool(self.config_data.get("server", {}).get("auto_tunnel", False)))
        sw_auto = ctk.CTkSwitch(
            f_auto,
            text="Auto-start Public Tunnel on Server Start (Tailscale/Cloudflare/Serveo)",
            variable=self.var_auto_tunnel,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        )
        sw_auto.pack(side="left")

        # Cloudflare Binary Path
        f_cf = ctk.CTkFrame(net_group, fg_color="transparent")
        f_cf.pack(fill="x", padx=15, pady=(5, 15))
        ctk.CTkLabel(f_cf, text="Cloudflare Path:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_cf_bin = ctk.CTkEntry(
            f_cf,
            width=280,
            placeholder_text="e.g. cloudflared.exe (auto-detected if blank)",
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        saved_cf = self.config_data.get("server", {}).get("cloudflared_path", "")
        if saved_cf:
            self.entry_cf_bin.insert(0, saved_cf)
        else:
            detected_cf = find_cloudflared_binary()
            if detected_cf:
                self.entry_cf_bin.insert(0, detected_cf)
        self.entry_cf_bin.pack(side="left", padx=(0, 5))

        btn_browse_cf = ctk.CTkButton(
            f_cf,
            text="📁 Browse",
            width=85,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._browse_cloudflared
        )
        btn_browse_cf.pack(side="left", padx=(0, 5))

        btn_detect_cf = ctk.CTkButton(
            f_cf,
            text="🔄 Detect",
            width=80,
            height=28,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._detect_cloudflared_in_settings
        )
        btn_detect_cf.pack(side="left")

        # 2. Google Drive Cloud Integration & Browser Login
        gdrive_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        gdrive_group.pack(fill="x", pady=6)

        ctk.CTkLabel(gdrive_group, text="📁 Google Drive Cloud Integration & Browser Login", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        # Status row
        f_gd_stat = ctk.CTkFrame(gdrive_group, fg_color="transparent")
        f_gd_stat.pack(fill="x", padx=15, pady=5)

        self.lbl_settings_gdrive_status = ctk.CTkLabel(
            f_gd_stat,
            text="● Status: Checking...",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#94A3B8"
        )
        self.lbl_settings_gdrive_status.pack(side="left")
        self._refresh_gdrive_status_async()

        # Buttons row: Launch Browser Login, Import credentials.json, Disconnect
        f_gd_btns = ctk.CTkFrame(gdrive_group, fg_color="transparent")
        f_gd_btns.pack(fill="x", padx=15, pady=8)

        btn_launch_login = ctk.CTkButton(
            f_gd_btns,
            text="🌐 Launch Login Browser",
            width=180,
            height=30,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._on_gdrive_connect
        )
        btn_launch_login.pack(side="left", padx=(0, 8))

        btn_import_creds = ctk.CTkButton(
            f_gd_btns,
            text="📂 Import credentials.json",
            width=180,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            command=self._on_gdrive_browse_credentials
        )
        btn_import_creds.pack(side="left", padx=(0, 8))

        btn_disc_gd = ctk.CTkButton(
            f_gd_btns,
            text="🔌 Disconnect",
            width=100,
            height=30,
            fg_color=("#FEF2F2", "#3B1D22"),
            hover_color=("#FEE2E2", "#4D242B"),
            text_color=("#DC2626", "#F87171"),
            font=ctk.CTkFont(weight="bold"),
            border_width=1,
            border_color=("#FECACA", "#5C2B34"),
            command=self._on_gdrive_disconnect
        )
        btn_disc_gd.pack(side="left")

        # Custom GCP OAuth Client Credentials (optional)
        f_gd_cid = ctk.CTkFrame(gdrive_group, fg_color="transparent")
        f_gd_cid.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f_gd_cid, text="OAuth Client ID:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_gdrive_client_id = ctk.CTkEntry(
            f_gd_cid,
            width=320,
            placeholder_text="Optional: Google Cloud OAuth Client ID",
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        saved_cid = self.config_data.get("modules", {}).get("google_drive", {}).get("client_id", "")
        if saved_cid:
            self.entry_gdrive_client_id.insert(0, saved_cid)
        self.entry_gdrive_client_id.pack(side="left", padx=(0, 8))

        f_gd_csec = ctk.CTkFrame(gdrive_group, fg_color="transparent")
        f_gd_csec.pack(fill="x", padx=15, pady=(5, 15))
        ctk.CTkLabel(f_gd_csec, text="OAuth Client Secret:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_gdrive_client_secret = ctk.CTkEntry(
            f_gd_csec,
            width=320,
            show="*",
            placeholder_text="Optional: Google Cloud Client Secret",
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        saved_csec = self.config_data.get("modules", {}).get("google_drive", {}).get("client_secret", "")
        if saved_csec and saved_csec.startswith("dpapi:"):
            try:
                decrypted = _decrypt_dpapi(saved_csec)
                if decrypted and not decrypted.startswith("dpapi:"):
                    saved_csec = decrypted
            except Exception:
                pass
        if saved_csec:
            self.entry_gdrive_client_secret.insert(0, saved_csec)
        self.entry_gdrive_client_secret.pack(side="left", padx=(0, 8))

        # 8. In-App Browsers (ChatGPT, Claude, Gemini & Mammouth.ai)
        browser_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        browser_group.pack(fill="x", pady=6)

        ctk.CTkLabel(browser_group, text="💬 In-App Browsers (ChatGPT, Claude, Gemini & Mammouth.ai)", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        f_br_vis = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br_vis.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f_br_vis, text="Visible Provider Tabs:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.var_show_chatgpt_tab = ctk.BooleanVar(value=bool(self.config_data.get("chatgpt_browser", {}).get("enabled", True)))
        self.var_show_claude_tab = ctk.BooleanVar(value=bool(self.config_data.get("claude_browser", {}).get("enabled", True)))
        self.var_show_gemini_tab = ctk.BooleanVar(value=bool(self.config_data.get("gemini_browser", {}).get("enabled", True)))
        self.var_show_mammouth_tab = ctk.BooleanVar(value=bool(self.config_data.get("embedded_browser", {}).get("mammouth_enabled", True)))
        for p_label, p_var, p_color in (
            ("🤖 ChatGPT", self.var_show_chatgpt_tab, "#10B981"),
            ("🟠 Claude", self.var_show_claude_tab, "#E07A5F"),
            ("✨ Gemini", self.var_show_gemini_tab, "#3B82F6"),
            ("💬 Mammouth AI", self.var_show_mammouth_tab, "#FB923C"),
        ):
            ctk.CTkSwitch(
                f_br_vis,
                text=p_label,
                variable=p_var,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=THEME_TEXT_PRIMARY,
                progress_color=p_color
            ).pack(side="left", padx=(0, 14))

        f_br1 = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br1.pack(fill="x", padx=15, pady=5)
        self.var_browser_auto_open = ctk.BooleanVar(value=self.config_data.get("embedded_browser", {}).get("auto_open_on_server_start", True))
        sw_browser_auto = ctk.CTkSwitch(
            f_br1,
            text="Automatically open default AI chat tab on server start",
            variable=self.var_browser_auto_open,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        )
        sw_browser_auto.pack(side="left")

        f_br_zen = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br_zen.pack(fill="x", padx=15, pady=5)
        self.var_start_in_web_tab = ctk.BooleanVar(value=self.config_data.get("server", {}).get("start_in_web_tab", False))
        sw_start_in_web = ctk.CTkSwitch(
            f_br_zen,
            text="Start directly in Chat tab on launch (Chat-First / Zen Mode)",
            variable=self.var_start_in_web_tab,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        )
        sw_start_in_web.pack(side="left")

        f_br_def = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br_def.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f_br_def, text="Default Chat Tab:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        def_chat_val = str(self.config_data.get("embedded_browser", {}).get("default_chat_tab", "chatgpt")).strip().lower()
        self.opt_default_chat_tab = ctk.CTkOptionMenu(
            f_br_def,
            values=["Agent Hub", "ChatGPT Web", "Claude Web", "Gemini Web", "Mammouth AI Web"],
            width=190,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG
        )
        default_opt_label = {"mammouth": "Mammouth AI Web", "claude": "Claude Web", "gemini": "Gemini Web", "agent_hub": "Agent Hub"}.get(def_chat_val, "ChatGPT Web")
        self.opt_default_chat_tab.set(default_opt_label)
        self.opt_default_chat_tab.pack(side="left", padx=(0, 8))

        f_br_start = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br_start.pack(fill="x", padx=15, pady=5, after=f_br_def)
        ctk.CTkLabel(f_br_start, text="Start on:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.opt_startup_tab = ctk.CTkOptionMenu(
            f_br_start,
            values=[STARTUP_TAB_LABELS[v] for v in STARTUP_TAB_VALUES],
            width=190,
            fg_color=THEME_BTN_SEC_BG,
            button_color=THEME_BTN_SEC_HOVER,
            button_hover_color=("#CBD5E1", "#42434B"),
            text_color=THEME_TEXT_PRIMARY,
            dropdown_fg_color=THEME_CARD_BG,
            dropdown_text_color=THEME_TEXT_PRIMARY,
            dropdown_hover_color=THEME_BTN_SEC_BG
        )
        self.opt_startup_tab.set(STARTUP_TAB_LABELS[self._startup_tab_setting()])
        self.opt_startup_tab.pack(side="left", padx=(0, 8))
        ctk.CTkLabel(
            f_br_start,
            text="Agent Hub falls back to the default chat tab when the hub is off or has no agent.",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        ).pack(side="left")

        ctk.CTkButton(
            f_br_def,
            text="🤖 ChatGPT MCP URL",
            width=155,
            height=28,
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._copy_chatgpt_connector_url
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            f_br_def,
            text="🟠 Claude MCP URL",
            width=145,
            height=28,
            fg_color=("#D97757", "#E07A5F"),
            hover_color=("#C25E3F", "#D97757"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._copy_claude_connector_url
        ).pack(side="left", padx=(0, 6))

        ctk.CTkButton(
            f_br_def,
            text="✨ Gemini MCP URL",
            width=150,
            height=28,
            fg_color=("#2563EB", "#3B82F6"),
            hover_color=("#1D4ED8", "#2563EB"),
            text_color="#FFFFFF",
            font=ctk.CTkFont(weight="bold"),
            command=self._copy_gemini_connector_url
        ).pack(side="left")

        f_br_cg = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br_cg.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f_br_cg, text="ChatGPT URL:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_chatgpt_start_url = ctk.CTkEntry(
            f_br_cg,
            width=320,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        cg_start_val = self.config_data.get("chatgpt_browser", {}).get("start_page", "https://chatgpt.com")
        self.entry_chatgpt_start_url.insert(0, cg_start_val)
        self.entry_chatgpt_start_url.pack(side="left", padx=(0, 8))

        f_br_cl = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br_cl.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f_br_cl, text="Claude URL:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_claude_start_url = ctk.CTkEntry(
            f_br_cl,
            width=320,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        cl_start_val = self.config_data.get("claude_browser", {}).get("start_page", "https://claude.ai")
        self.entry_claude_start_url.insert(0, cl_start_val)
        self.entry_claude_start_url.pack(side="left", padx=(0, 8))

        f_br_gm = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br_gm.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(f_br_gm, text="Gemini URL:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_gemini_start_url = ctk.CTkEntry(
            f_br_gm,
            width=320,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        gm_start_val = self.config_data.get("gemini_browser", {}).get("start_page", "https://gemini.google.com/devmode?hl=en")
        self.entry_gemini_start_url.insert(0, gm_start_val)
        self.entry_gemini_start_url.pack(side="left", padx=(0, 8))

        ctk.CTkLabel(f_br_gm, text="Locale:", width=55, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_gemini_language = ctk.CTkEntry(
            f_br_gm,
            width=80,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        gm_lang_val = self.config_data.get("gemini_browser", {}).get("language", "en-US")
        self.entry_gemini_language.insert(0, gm_lang_val)
        self.entry_gemini_language.pack(side="left", padx=(0, 8))
        ctk.CTkLabel(
            f_br_gm,
            text="In some countries, keep ?hl=en + en-US for Developer Mode MCP",
            font=ctk.CTkFont(size=11),
            text_color=THEME_TEXT_MUTED
        ).pack(side="left")

        f_br2 = ctk.CTkFrame(browser_group, fg_color="transparent")
        f_br2.pack(fill="x", padx=15, pady=(5, 15))
        ctk.CTkLabel(f_br2, text="Mammouth.ai URL:", width=160, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(side="left")
        self.entry_browser_start_url = ctk.CTkEntry(
            f_br2,
            width=320,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        start_page_val = self.config_data.get("embedded_browser", {}).get("start_page", "https://mammouth.ai")
        self.entry_browser_start_url.insert(0, start_page_val)
        self.entry_browser_start_url.pack(side="left", padx=(0, 8))

        # 8a. Agent Hub (self-hosted agent web UIs)
        self._setup_agent_hub_settings_group(scroll)

        # 8b. Global Keyboard Shortcuts & Copilot Hotkeys
        hk_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        hk_group.pack(fill="x", pady=6)

        ctk.CTkLabel(hk_group, text="⌨️ Global Keyboard Shortcuts & Copilot Hotkeys", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 6))
        ctk.CTkLabel(hk_group, text="Fully configurable system-wide hotkeys. Supported modifiers: Ctrl, Shift, Alt, Win. Keys: A-Z, 0-9, Space, Enter, Tab, Esc, F1-F12.", font=ctk.CTkFont(size=12), text_color=THEME_TEXT_MUTED).pack(anchor="w", padx=15, pady=(0, 10))

        # Cockpit summon hotkey
        f_hk1 = ctk.CTkFrame(hk_group, fg_color="transparent")
        f_hk1.pack(fill="x", padx=15, pady=4)
        self.var_global_hotkey = ctk.BooleanVar(value=self.config_data.get("server", {}).get("global_hotkey_enabled", True))
        ctk.CTkSwitch(
            f_hk1,
            text="Cockpit Summon / Toggle:",
            variable=self.var_global_hotkey,
            width=250,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        ).pack(side="left")
        self.entry_global_hotkey = ctk.CTkEntry(
            f_hk1,
            width=180,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        self.entry_global_hotkey.insert(0, self.config_data.get("server", {}).get("global_hotkey", "Ctrl+Shift+M"))
        self.entry_global_hotkey.pack(side="left", padx=10)

        # Screen Copilot hotkey
        f_hk2 = ctk.CTkFrame(hk_group, fg_color="transparent")
        f_hk2.pack(fill="x", padx=15, pady=4)
        self.var_screen_copilot_hotkey = ctk.BooleanVar(value=self.config_data.get("server", {}).get("screen_copilot_hotkey_enabled", True))
        ctk.CTkSwitch(
            f_hk2,
            text="Screen & Window Copilot:",
            variable=self.var_screen_copilot_hotkey,
            width=250,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        ).pack(side="left")
        self.entry_screen_copilot_hotkey = ctk.CTkEntry(
            f_hk2,
            width=180,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        self.entry_screen_copilot_hotkey.insert(0, self.config_data.get("server", {}).get("screen_copilot_hotkey", "Ctrl+Shift+Space"))
        self.entry_screen_copilot_hotkey.pack(side="left", padx=10)

        # Smart Clipboard hotkey
        f_hk3 = ctk.CTkFrame(hk_group, fg_color="transparent")
        f_hk3.pack(fill="x", padx=15, pady=(4, 15))
        self.var_smart_clipboard_hotkey = ctk.BooleanVar(value=self.config_data.get("server", {}).get("smart_clipboard_hotkey_enabled", True))
        ctk.CTkSwitch(
            f_hk3,
            text="Smart Clipboard AI Quick-Action:",
            variable=self.var_smart_clipboard_hotkey,
            width=250,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        ).pack(side="left")
        self.entry_smart_clipboard_hotkey = ctk.CTkEntry(
            f_hk3,
            width=180,
            fg_color=THEME_INPUT_BG,
            border_color=THEME_CARD_BORDER,
            text_color=THEME_TEXT_PRIMARY
        )
        self.entry_smart_clipboard_hotkey.insert(0, self.config_data.get("server", {}).get("smart_clipboard_hotkey", "Ctrl+Shift+K"))
        self.entry_smart_clipboard_hotkey.pack(side="left", padx=10)

        # 9. Software Updates
        upd_group = ctk.CTkFrame(scroll, fg_color=THEME_CARD_BG, border_width=1, border_color=THEME_CARD_BORDER, corner_radius=10)
        upd_group.pack(fill="x", pady=6)

        ctk.CTkLabel(upd_group, text="🔄 Software Updates & Version", font=ctk.CTkFont(size=15, weight="bold"), text_color=THEME_TEXT_PRIMARY).pack(anchor="w", padx=15, pady=(15, 10))

        f_upd1 = ctk.CTkFrame(upd_group, fg_color="transparent")
        f_upd1.pack(fill="x", padx=15, pady=5)
        self.var_auto_check_updates = ctk.BooleanVar(value=self.config_data.get("server", {}).get("auto_check_updates", True))
        sw_auto_upd = ctk.CTkSwitch(
            f_upd1,
            text="Check for updates automatically on startup (GitHub Releases)",
            variable=self.var_auto_check_updates,
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=THEME_TEXT_PRIMARY,
            progress_color="#10B981"
        )
        sw_auto_upd.pack(side="left")

        f_upd2 = ctk.CTkFrame(upd_group, fg_color="transparent")
        f_upd2.pack(fill="x", padx=15, pady=(5, 15))
        ctk.CTkLabel(f_upd2, text=f"Installed Version: {APP_VERSION}", width=220, anchor="w", font=ctk.CTkFont(weight="bold"), text_color=("#64748B", "#94A3B8")).pack(side="left")
        btn_manual_upd = ctk.CTkButton(
            f_upd2,
            text="🔍 Check for Updates Now",
            width=220,
            height=30,
            fg_color=THEME_BTN_SEC_BG,
            hover_color=THEME_BTN_SEC_HOVER,
            text_color=THEME_TEXT_PRIMARY,
            border_width=1,
            border_color=THEME_BTN_SEC_BORDER,
            font=ctk.CTkFont(weight="bold"),
            command=lambda: self._check_updates_async(manual=True)
        )
        btn_manual_upd.pack(side="left")

        # Save Settings Button
        btn_save_all = ctk.CTkButton(
            scroll,
            text="💾 Save All Settings",
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=("#059669", "#10B981"),
            hover_color=("#047857", "#059669"),
            text_color="#FFFFFF",
            height=40,
            command=self._save_settings
        )
        btn_save_all.pack(fill="x", pady=15)

    def _browse_workspace(self):
        folder = filedialog.askdirectory(title="Select Workspace Directory")
        if folder:
            self.entry_workspace.delete(0, "end")
            self.entry_workspace.insert(0, folder)

    def _browse_cloudflared(self):
        filename = filedialog.askopenfilename(
            title="Select cloudflared Executable",
            filetypes=[("Executable Files", "*.exe;cloudflared*"), ("All Files", "*.*")]
        )
        if filename:
            self.entry_cf_bin.delete(0, "end")
            self.entry_cf_bin.insert(0, filename)

    def _detect_cloudflared_in_settings(self):
        detected = find_cloudflared_binary()
        if detected:
            self.entry_cf_bin.delete(0, "end")
            self.entry_cf_bin.insert(0, detected)
            messagebox.showinfo("cloudflared Detected", f"Found cloudflared binary at:\n\n{detected}", parent=self)
        else:
            messagebox.showwarning("cloudflared Not Found", "Could not automatically locate cloudflared.\n\nPlease place cloudflared.exe in the app directory or use Browse to select it.", parent=self)

    def _toggle_token_visibility(self):
        if self.entry_token.cget("show") == "*":
            self.entry_token.configure(show="")
            self.btn_show_token.configure(text="🔒")
        else:
            self.entry_token.configure(show="*")
            self.btn_show_token.configure(text="👁️")

    def _generate_new_token(self):
        if messagebox.askyesno("Generate Token", "Generate a new 32-character authentication token?", parent=self):
            new_tok = generate_secure_token()
            self.entry_token.delete(0, "end")
            self.entry_token.insert(0, new_tok)
            self._log("Generated new secure API authentication token.")

    def _on_admin_shell_toggle(self):
        if self.var_admin_shell.get():
            confirm = messagebox.askyesno(
                "Enable Administrative Shell Execution?",
                "WARNING: Enabling administrative shell execution allows MCP tools to execute modifying PowerShell commands and system binaries.\n\nAre you sure you want to enable this?",
                parent=self
            )
            if not confirm:
                self.var_admin_shell.set(False)
        if hasattr(self, "sw_admin_shell"):
            self.sw_admin_shell.configure(
                text="⚡ Admin / Modifying (Full Access)" if self.var_admin_shell.get() else "🔒 Diagnostics & Read-Only"
            )

    def _on_shell_downloads_toggle(self):
        if self.var_shell_downloads.get():
            confirm = messagebox.askyesno(
                "Enable Shell HTTP & Download Commands?",
                "WARNING: Enabling shell HTTP & download commands allows MCP tools to run Invoke-RestMethod (irm), Invoke-WebRequest (iwr), curl, wget, and .NET WebClient downloads in PowerShell/CMD (requires Admin Shell mode; 'iex' and stagers stay blocked).\n\nAre you sure you want to enable this?",
                parent=self
            )
            if not confirm:
                self.var_shell_downloads.set(False)
        if hasattr(self, "sw_shell_downloads"):
            self.sw_shell_downloads.configure(
                text="🌐 HTTP / Downloads Allowed (irm, iwr, curl, wget)" if self.var_shell_downloads.get() else "🛡️ HTTP / Downloads Blocked"
            )

    def _on_settings_mode_changed(self, choice: str):
        self.dash_mode_menu.set(choice)

    def _on_settings_screen_consent_changed(self):
        val = self.var_settings_screen_consent.get()
        self.config_data.setdefault("modules", {}).setdefault("screen_capture", {})["require_consent"] = val
        save_config(self.config_data)
        if hasattr(self, "var_screen_req_consent"):
            self.var_screen_req_consent.set(val)
        if hasattr(self, "lbl_consent_badge"):
            if val:
                self.lbl_consent_badge.configure(text="● Status: Pending Consent", text_color="#F59E0B")
            else:
                self.lbl_consent_badge.configure(text="● Status: Always Allowed", text_color="#10B981")
        self._log(f"[SECURITY] Screen capture 'require_consent' updated to {val} from Settings.")

    def _persist_security_fields(self):
        """Persist security settings from whichever Security/Skills/Settings controls exist (GUI or test mocks)."""
        srv = self.config_data.setdefault("server", {})
        if hasattr(self, "var_enforce_auth"):
            srv["enforce_auth"] = self.var_enforce_auth.get()
        if hasattr(self, "entry_token"):
            raw_tok = self.entry_token.get().strip()
            if raw_tok.startswith("dpapi:"):
                try:
                    decrypted = _decrypt_dpapi(raw_tok)
                    if decrypted and not decrypted.startswith("dpapi:"):
                        raw_tok = decrypted
                except Exception:
                    pass
            srv["api_token"] = raw_tok
        if hasattr(self, "var_allow_query_token"):
            srv["allow_query_token"] = self.var_allow_query_token.get()
        self._invalid_oauth_hosts_warning = []
        if hasattr(self, "entry_extra_oauth_hosts"):
            valid_hosts, invalid_hosts = normalize_extra_oauth_redirect_hosts(self.entry_extra_oauth_hosts.get())
            srv["extra_oauth_redirect_hosts"] = valid_hosts
            self._invalid_oauth_hosts_warning = invalid_hosts
            canonical_hosts = ", ".join(valid_hosts)
            try:
                if hasattr(self.entry_extra_oauth_hosts, "delete") and hasattr(self.entry_extra_oauth_hosts, "insert"):
                    self.entry_extra_oauth_hosts.delete(0, "end")
                    if canonical_hosts:
                        self.entry_extra_oauth_hosts.insert(0, canonical_hosts)
            except Exception:
                pass
            if invalid_hosts:
                self._log(
                    "[SECURITY WARNING] Rejected invalid Extra OAuth Redirect Hosts "
                    f"(exact HTTPS DNS hostnames only): {', '.join(invalid_hosts)}"
                )
        if hasattr(self, "var_admin_shell"):
            srv["allow_admin_shell"] = self.var_admin_shell.get()
        if hasattr(self, "var_shell_downloads"):
            srv["allow_shell_downloads"] = self.var_shell_downloads.get()
        if hasattr(self, "var_enable_tls"):
            srv["enable_tls"] = self.var_enable_tls.get()
        if hasattr(self, "var_expose_tool_annotations"):
            srv["expose_tool_annotations"] = self.var_expose_tool_annotations.get()
        if hasattr(self, "var_sandbox"):
            srv["enforce_workspace_sandbox"] = self.var_sandbox.get()
        if hasattr(self, "var_protect_secret_files"):
            srv["protect_secret_files"] = self.var_protect_secret_files.get()
        if hasattr(self, "entry_workspace"):
            srv["workspace_root"] = self.entry_workspace.get().strip() or "./workspace"
        if hasattr(self, "var_screen_req_consent"):
            self.config_data.setdefault("modules", {}).setdefault("screen_capture", {})["require_consent"] = self.var_screen_req_consent.get()
        elif hasattr(self, "var_settings_screen_consent"):
            self.config_data.setdefault("modules", {}).setdefault("screen_capture", {})["require_consent"] = self.var_settings_screen_consent.get()

    def _save_security(self):
        self._persist_security_fields()
        save_config(self.config_data)
        self._refresh_all_endpoint_labels()
        if hasattr(self, "_update_workspace_button_labels"):
            self._update_workspace_button_labels()
        self._log("[SECURITY] Security & sandboxing policy saved to config.json.")
        invalid_hosts = getattr(self, "_invalid_oauth_hosts_warning", [])
        if invalid_hosts:
            messagebox.showwarning(
                "Invalid OAuth Redirect Hosts Ignored",
                "Security settings were saved, but invalid Extra OAuth Redirect Host entries were removed "
                "(only exact HTTPS DNS hostnames without wildcards, schemes, ports, or paths are allowed):\n\n"
                + ", ".join(invalid_hosts),
                parent=self
            )
            return
        if self.is_server_running:
            messagebox.showinfo(
                "Security Saved",
                "Security settings saved!\n\nNote: Authentication, TLS, token, or CORS changes apply after restarting the server (OAuth redirect validation updates immediately).",
                parent=self
            )
        else:
            messagebox.showinfo("Security Saved", "Security settings saved successfully!", parent=self)

    def _save_settings(self):
        try:
            port = int(self.entry_port.get().strip())
        except ValueError:
            port = 8742

        self.config_data["server"]["port"] = port
        self.config_data["server"]["host"] = self.opt_host.get().strip() or "127.0.0.1"
        self.config_data["server"]["tunnel_mode"] = self.opt_tunnel_mode.get()
        self.config_data["server"]["endpoint_path"] = self.opt_endpoint_path.get()
        if hasattr(self, "var_auto_tunnel"):
            self.config_data["server"]["auto_tunnel"] = self.var_auto_tunnel.get()
        self._persist_security_fields()
        if hasattr(self, "entry_cf_bin"):
            self.config_data["server"]["cloudflared_path"] = self.entry_cf_bin.get().strip()

        if hasattr(self, "var_show_chatgpt_tab"):
            self.config_data.setdefault("chatgpt_browser", {})["enabled"] = self.var_show_chatgpt_tab.get()
        if hasattr(self, "var_show_claude_tab"):
            self.config_data.setdefault("claude_browser", {})["enabled"] = self.var_show_claude_tab.get()
        if hasattr(self, "var_show_gemini_tab"):
            self.config_data.setdefault("gemini_browser", {})["enabled"] = self.var_show_gemini_tab.get()
        if hasattr(self, "var_show_mammouth_tab"):
            self.config_data.setdefault("embedded_browser", {})["mammouth_enabled"] = self.var_show_mammouth_tab.get()
        if hasattr(self, "var_show_agent_hub_tab"):
            hub_section = self.config_data.get("agent_hub")
            if not isinstance(hub_section, dict):
                hub_section = {"enabled": False, "active": "", "agents": []}
                self.config_data["agent_hub"] = hub_section
            hub_section["enabled"] = bool(self.var_show_agent_hub_tab.get())

        if hasattr(self, "entry_gdrive_client_id"):
            gd_cid = self.entry_gdrive_client_id.get().strip()
            self.config_data.setdefault("modules", {}).setdefault("google_drive", {})["client_id"] = gd_cid
        if hasattr(self, "entry_gdrive_client_secret"):
            gd_csec = self.entry_gdrive_client_secret.get().strip()
            if gd_csec and not gd_csec.startswith("dpapi:"):
                gd_csec = _encrypt_dpapi(gd_csec)
            self.config_data.setdefault("modules", {}).setdefault("google_drive", {})["client_secret"] = gd_csec

        if hasattr(self, "var_browser_auto_open"):
            self.config_data.setdefault("embedded_browser", {})["auto_open_on_server_start"] = self.var_browser_auto_open.get()
        if hasattr(self, "opt_default_chat_tab"):
            sel_chat = self.opt_default_chat_tab.get()
            if "Mammouth" in sel_chat:
                def_chat = "mammouth"
                self.active_chat_tab_key = "💬 Mammouth AI Web"
            elif "Claude" in sel_chat:
                def_chat = "claude"
                self.active_chat_tab_key = "🟠 Claude Web"
            elif "Gemini" in sel_chat:
                def_chat = "gemini"
                self.active_chat_tab_key = "✨ Gemini Web"
            elif "Agent Hub" in sel_chat:
                def_chat = "agent_hub"
                self.active_chat_tab_key = AGENT_HUB_TAB_KEY
            else:
                def_chat = "chatgpt"
                self.active_chat_tab_key = "🤖 ChatGPT Web"
            self.config_data.setdefault("embedded_browser", {})["default_chat_tab"] = def_chat
        if hasattr(self, "opt_startup_tab"):
            sel_start = self.opt_startup_tab.get()
            start_val = next((k for k, v in STARTUP_TAB_LABELS.items() if v == sel_start), "agent_hub")
            self.config_data.setdefault("embedded_browser", {})["startup_tab"] = start_val
        if hasattr(self, "entry_chatgpt_start_url"):
            new_cg_url = self.entry_chatgpt_start_url.get().strip() or "https://chatgpt.com"
            self.config_data.setdefault("chatgpt_browser", {})["start_page"] = new_cg_url
            if hasattr(self, "chatgpt_browser"):
                self.chatgpt_browser.start_url = new_cg_url
        if hasattr(self, "entry_claude_start_url"):
            new_cl_url = self.entry_claude_start_url.get().strip() or "https://claude.ai"
            self.config_data.setdefault("claude_browser", {})["start_page"] = new_cl_url
            if hasattr(self, "claude_browser"):
                self.claude_browser.start_url = new_cl_url
        if hasattr(self, "entry_gemini_start_url"):
            new_gm_url = self.entry_gemini_start_url.get().strip() or "https://gemini.google.com/devmode?hl=en"
            self.config_data.setdefault("gemini_browser", {})["start_page"] = new_gm_url
            if hasattr(self, "gemini_browser"):
                self.gemini_browser.start_url = new_gm_url
        if hasattr(self, "entry_gemini_language"):
            new_gm_lang = self.entry_gemini_language.get().strip() or "en-US"
            self.config_data.setdefault("gemini_browser", {})["language"] = new_gm_lang
            if hasattr(self, "gemini_browser"):
                self.gemini_browser.browser_language = new_gm_lang
        if hasattr(self, "entry_browser_start_url"):
            new_url = self.entry_browser_start_url.get().strip() or "https://mammouth.ai"
            self.config_data.setdefault("embedded_browser", {})["start_page"] = new_url
            if hasattr(self, "mammouth_browser"):
                self.mammouth_browser.start_url = new_url

        if hasattr(self, "var_auto_check_updates"):
            self.config_data.setdefault("server", {})["auto_check_updates"] = self.var_auto_check_updates.get()

        if hasattr(self, "var_start_in_web_tab"):
            self.config_data.setdefault("server", {})["start_in_web_tab"] = self.var_start_in_web_tab.get()

        if hasattr(self, "var_global_hotkey"):
            self.config_data.setdefault("server", {})["global_hotkey_enabled"] = self.var_global_hotkey.get()
        if hasattr(self, "entry_global_hotkey"):
            self.config_data.setdefault("server", {})["global_hotkey"] = self.entry_global_hotkey.get().strip() or "Ctrl+Shift+M"

        if hasattr(self, "var_screen_copilot_hotkey"):
            self.config_data.setdefault("server", {})["screen_copilot_hotkey_enabled"] = self.var_screen_copilot_hotkey.get()
        if hasattr(self, "entry_screen_copilot_hotkey"):
            self.config_data.setdefault("server", {})["screen_copilot_hotkey"] = self.entry_screen_copilot_hotkey.get().strip() or "Ctrl+Shift+Space"

        if hasattr(self, "var_smart_clipboard_hotkey"):
            self.config_data.setdefault("server", {})["smart_clipboard_hotkey_enabled"] = self.var_smart_clipboard_hotkey.get()
        if hasattr(self, "entry_smart_clipboard_hotkey"):
            self.config_data.setdefault("server", {})["smart_clipboard_hotkey"] = self.entry_smart_clipboard_hotkey.get().strip() or "Ctrl+Shift+K"

        if hasattr(self, "var_browser_agent_headless"):
            self.config_data.setdefault("browser_agent", {})["headless"] = self.var_browser_agent_headless.get()

        if hasattr(self, "_apply_provider_tab_visibility"):
            self._refresh_agent_hub_selector()
            self._apply_provider_tab_visibility()
        save_config(self.config_data)
        self.dash_mode_menu.set(self.opt_tunnel_mode.get())
        self.dash_path_menu.set(self.opt_endpoint_path.get())
        self._refresh_all_endpoint_labels()
        self._reinit_global_hotkeys()
        self._log("Updated settings in config.json.")
        messagebox.showinfo("Saved", "Settings saved successfully!", parent=self)

    def _reinit_global_hotkeys(self):
        """Unregister active hotkeys and re-register based on current configuration."""
        try:
            from modules.global_hotkey import unregister_global_hotkey
            unregister_global_hotkey()
            self._init_global_hotkey()
            self._log("[HOTKEYS] Hotkeys refreshed and rebound successfully.")
        except Exception as e:
            self._log(f"[HOTKEYS ERROR] Error refreshing hotkeys: {e}")

    # ---------------------------------------------------------
    # IN-PROCESS SERVER LIFECYCLE (THREAD-BASED)
    # ---------------------------------------------------------
    def toggle_server(self):
        if not self.is_server_running:
            self._start_server()
        else:
            self._stop_server()

    def _start_server(self):
        if self.is_server_running:
            return

        if self.config_data.get("server", {}).get("enforce_auth", True):
            token = self.config_data.get("server", {}).get("api_token", "").strip()
            if not token:
                token = generate_secure_token()
                self.config_data["server"]["api_token"] = token
                save_config(self.config_data)
                if hasattr(self, "entry_token"):
                    self.entry_token.delete(0, "end")
                    self.entry_token.insert(0, token)
                self._refresh_all_endpoint_labels()
                self._log("[SECURITY] Generated new secure Bearer token because auth is enabled.")
        else:
            token = ""

        host = str(self.config_data.get("server", {}).get("host", "127.0.0.1")).strip() or "127.0.0.1"
        try:
            port = int(self.config_data.get("server", {}).get("port", 8742))
        except (ValueError, TypeError):
            port = 8742

        # Check if port is already bound by an existing process
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.3)
        check_ip = host if host not in ("0.0.0.0", "") else "127.0.0.1"
        port_in_use = (sock.connect_ex((check_ip, port)) == 0)
        sock.close()

        if port_in_use:
            owner_info = ""
            blocking_pid = None
            try:
                import psutil
                for conn in psutil.net_connections(kind="inet"):
                    if conn.laddr and conn.laddr.port == port and conn.status == psutil.CONN_LISTEN:
                        blocking_pid = conn.pid
                        if blocking_pid:
                            p = psutil.Process(blocking_pid)
                            owner_info = f" (PID {blocking_pid}: {p.name()})"
                        break
            except Exception:
                pass

            err_msg = f"Port {port} is already in use by another application{owner_info}!"
            self._log(f"[PORT CONFLICT] {err_msg}")
            
            if blocking_pid and ("defrostr" in owner_info.lower() or "mammouth" in owner_info.lower()) and blocking_pid != os.getpid():
                ask_kill = messagebox.askyesno(
                    "Port In Use",
                    f"Port {port} is currently occupied by a previous Defrostr instance{owner_info}.\n\nWould you like to terminate the previous instance and free the port?",
                    parent=self
                )
                if ask_kill:
                    try:
                        import psutil
                        psutil.Process(blocking_pid).terminate()
                        time.sleep(0.5)
                        self._log(f"[PORT] Terminated previous instance PID {blocking_pid}. Port {port} is now free.")
                    except Exception as k_err:
                        self._log(f"[PORT WARNING] Could not terminate PID {blocking_pid}: {k_err}")
                else:
                    return
            else:
                messagebox.showerror(
                    "Port Conflict",
                    f"{err_msg}\n\nPlease close the blocking application or run 'stop_server.bat' before starting.",
                    parent=self
                )
                return

        self._log(f"Starting in-process FastMCP server on {host}:{port}...")

        # Activate public tunnel in background only if auto_tunnel is enabled
        server_cfg = self.config_data.get("server", {})
        if server_cfg.get("auto_tunnel", False):
            tunnel_choice = server_cfg.get("tunnel_mode")
            self._start_tunnel_for_mode(tunnel_choice, port)
        else:
            self._log("[NETWORK] Public exposure tunnel inactive (auto_tunnel=false). Local access only.")

        try:
            import uvicorn

            enable_tls = bool(self.config_data.get("server", {}).get("enable_tls", False))
            cert_file = self.config_data.get("server", {}).get("ssl_certfile")
            key_file = self.config_data.get("server", {}).get("ssl_keyfile")

            if enable_tls and (not cert_file or not os.path.exists(str(cert_file))):
                default_cert = str(BASE_DIR / "cert.pem")
                default_key = str(BASE_DIR / "key.pem")
                if not os.path.exists(default_cert):
                    self._log("[TLS] Generating self-signed TLS certificate for local network security...")
                    generate_self_signed_cert(default_cert, default_key, host)
                cert_file = default_cert
                key_file = default_key

            if not enable_tls and host not in ("127.0.0.1", "localhost"):
                self._log("[SECURITY WARNING] Server is bound to external interface without TLS! LAN traffic is unencrypted.")

            server_app = build_app(token=token)
            uvicorn_kwargs = {
                "app": server_app,
                "host": host,
                "port": port,
                "log_level": "info",
                "use_colors": False,
                "log_config": None
            }
            if enable_tls and cert_file and os.path.exists(cert_file):
                uvicorn_kwargs["ssl_certfile"] = cert_file
                uvicorn_kwargs["ssl_keyfile"] = key_file

            uvicorn_cfg = uvicorn.Config(**uvicorn_kwargs)
            self.uvicorn_server = uvicorn.Server(uvicorn_cfg)

            def run_server():
                try:
                    self.uvicorn_server.run()
                except Exception as ex:
                    self.after(0, self._log, f"[SERVER CRASH] {ex}")
                finally:
                    self.after(0, self._handle_server_stopped)

            self.server_thread = threading.Thread(target=run_server, daemon=True)
            self.server_thread.start()

            self.is_server_running = True
            self.server_start_time = time.time()
            self.status_badge.configure(text=f"● ONLINE (Port {port})", text_color="#10B981")
            self.btn_toggle_server.configure(text="⏹ STOP SERVER", fg_color="#EF4444", hover_color="#DC2626")
            self._refresh_all_endpoint_labels()
            self._log(f"Server is LIVE! Active Endpoint: {self._calculate_active_endpoint_url()}")
            self._push_modern_state()
            try:
                self._schedule_startup_tab_restore()
            except Exception:
                pass
            if time.time() < float(self.__dict__.get("_startup_view_lock_until", 0.0) or 0.0):
                # The configured startup tab (e.g. Agent Hub) wins over the auto-open of the first server start
                self._startup_view_lock_until = 0.0
            elif self.config_data.get("embedded_browser", {}).get("auto_open_on_server_start", True):
                def_tab = str(self.config_data.get("embedded_browser", {}).get("default_chat_tab", "")).strip().lower()
                if any(self._is_provider_tab_enabled(k) for k in ("chatgpt", "claude", "gemini", "mammouth", "agent_hub")):
                    if any(k in self.__dict__ for k in ("chatgpt_browser", "claude_browser", "gemini_browser", "agent_hub_frame")) or def_tab in ("chatgpt", "claude", "gemini", "agent_hub"):
                        self.after(500, self._switch_to_active_chat_tab)
                    else:
                        self.after(500, self._switch_to_mammouth_tab)
        except Exception as e:

            self._log(f"[ERROR] Failed to start server: {e}")
            messagebox.showerror("Start Error", f"Failed to start server:\n\n{e}", parent=self)

    # ---------------------------------------------------------
    # TUNNEL LIFECYCLE
    # Every start captures the current generation; _stop_all_tunnels() bumps it, so a tunnel
    # thread that only reaches Popen after a stop kills its own process instead of leaving the
    # port publicly exposed.
    # ---------------------------------------------------------
    def _tunnel_state_lock(self) -> threading.Lock:
        lock = self.__dict__.get("_tunnel_lock")
        if lock is None:
            lock = self.__dict__.setdefault("_tunnel_lock", threading.Lock())
        return lock

    def _tunnel_generation(self) -> int:
        return self.__dict__.get("_tunnel_gen", 0)

    def _register_tunnel_proc(self, attr: str, proc: subprocess.Popen, gen: int) -> bool:
        """Store a freshly started tunnel process unless a stop happened meanwhile."""
        with self._tunnel_state_lock():
            if gen == self._tunnel_generation():
                setattr(self, attr, proc)
                return True
        try:
            proc.terminate()
        except Exception:
            pass
        return False

    def _start_tunnel_for_mode(self, mode: str | None, port: int):
        if mode == "Tailscale Funnel":
            self._start_tailscale_funnel(port)
        elif mode == "Cloudflare Tunnel":
            self._start_cloudflare_tunnel(port)
        elif mode == "Serveo (Public SSH Tunnel)":
            self._start_serveo_tunnel(port)
        elif mode == "ngrok":
            self._start_ngrok_tunnel(port)

    def _enqueue_funnel_op(self, op):
        """Run funnel on/off commands strictly in order on one worker, so an earlier
        "off" can never land after a later "on" (e.g. when switching TO Funnel)."""
        with self._tunnel_state_lock():
            q = self.__dict__.get("_funnel_queue")
            if q is None:
                q = self._funnel_queue = queue.Queue()

                def worker():
                    while True:
                        fn = q.get()
                        try:
                            fn()
                        except Exception as e:
                            self._log(f"[NETWORK WARNING] Tailscale funnel worker: {e}")

                threading.Thread(target=worker, daemon=True, name="TailscaleFunnelWorker").start()
        q.put(op)

    def _start_tailscale_funnel(self, port: int):
        gen = self._tunnel_generation()
        ts_path = self.config_data.get("server", {}).get("tailscale_path", r"C:\Program Files\Tailscale\tailscale.exe")

        def run_funnel():
            if gen != self._tunnel_generation():
                return  # superseded by a stop before this op got its turn
            ts_bin = find_tailscale_binary(ts_path)
            if not ts_bin:
                return
            try:
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                res = subprocess.run(
                    [ts_bin, "funnel", "--bg", "--yes", str(port)],
                    capture_output=True, text=True, timeout=10, creationflags=flags
                )
                if res.returncode == 0:
                    with self._tunnel_state_lock():
                        still_wanted = gen == self._tunnel_generation()
                        self._funnel_active = True
                    if not still_wanted:
                        self._disable_tailscale_funnel()
                        return
                    self._log("[NETWORK] Tailscale Funnel background proxy activated.")
                    try:
                        from modules.claude_code import save_active_tunnel_info, get_tailscale_public_domain
                        ts_url = get_tailscale_public_domain(ts_path)
                        save_active_tunnel_info(ts_url, "Tailscale Funnel")
                    except Exception:
                        pass
                    try:
                        self.after(0, self._persist_public_mcp_url)
                    except Exception:
                        pass
                    self.after(0, self._refresh_all_endpoint_labels)
                else:
                    err = res.stderr.strip() or res.stdout.strip()
                    self._log(f"[NETWORK WARNING] Tailscale funnel: {err}")
            except Exception as e:
                self._log(f"[NETWORK WARNING] Tailscale funnel trigger: {e}")

        # `tailscale funnel` can take up to 10s: keep it off the UI thread
        self._enqueue_funnel_op(run_funnel)

    def _disable_tailscale_funnel(self):
        ts_path = self.config_data.get("server", {}).get("tailscale_path", r"C:\Program Files\Tailscale\tailscale.exe")
        ts_bin = find_tailscale_binary(ts_path)
        if not ts_bin:
            return
        try:
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            subprocess.run([ts_bin, "funnel", "--https=443", "off"], capture_output=True, timeout=5, creationflags=flags)
            self._funnel_active = False
            try:
                from modules.claude_code import save_active_tunnel_info, get_active_tunnel_info
                info = get_active_tunnel_info()
                if info.get("tunnel_mode") == "Tailscale Funnel":
                    save_active_tunnel_info(None, "")
            except Exception:
                pass
            self._log("[NETWORK] Tailscale Funnel proxy disabled.")
        except Exception:
            pass

    def _stop_all_tunnels(self):
        """Close every tunnel that may currently expose the port, regardless of the selected mode."""
        with self._tunnel_state_lock():
            self._tunnel_gen = self._tunnel_generation() + 1
            procs = [
                ("Serveo Tunnel", self.__dict__.get("serveo_proc")),
                ("Cloudflare Tunnel", self.__dict__.get("cf_proc")),
                ("ngrok Tunnel", self.__dict__.get("ngrok_proc")),
            ]
            self.serveo_proc = None
            self.cf_proc = None
            self.ngrok_proc = None
            funnel_was_active = bool(self.__dict__.get("_funnel_active", False))
        for label, proc in procs:
            if proc is not None:
                try:
                    proc.terminate()
                    self._log(f"[NETWORK] {label} closed.")
                except Exception:
                    pass
        # Reset stale public URLs so dashboard / "Copy MCP Config" never show a dead tunnel
        self.dynamic_tunnel_url = None
        self.serveo_url = None
        try:
            from modules.claude_code import save_active_tunnel_info
            save_active_tunnel_info(None, "")
        except Exception:
            pass
        auto_tunnel_managed = (
            bool(self.config_data.get("server", {}).get("auto_tunnel", False))
            and self.config_data.get("server", {}).get("tunnel_mode") == "Tailscale Funnel"
        )
        if funnel_was_active or auto_tunnel_managed:
            self._enqueue_funnel_op(self._disable_tailscale_funnel)

    def _start_cloudflare_tunnel(self, port: int):
        if self.__dict__.get("cf_proc", None) and self.cf_proc.poll() is None:
            return
        if self.__dict__.get("_cf_starting"):
            return  # a start is already in flight (binary lookup can be slow)
        self._cf_starting = True
        gen = self._tunnel_generation()

        self.dynamic_tunnel_url = None
        def run_cloudflare():
            try:
                cf_path_cfg = self.config_data.get("server", {}).get("cloudflared_path", "")
                cf_bin = find_cloudflared_binary(cf_path_cfg)
                if not cf_bin:
                    self._log("[NETWORK WARNING] cloudflared binary not found on system or app directory. Automatic tunnel aborted.")
                    return

                self._log(f"[NETWORK] Found cloudflared: {cf_bin}")
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                proc = subprocess.Popen(
                    [cf_bin, "tunnel", "--url", f"http://127.0.0.1:{port}"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1, creationflags=flags
                )
                if not self._register_tunnel_proc("cf_proc", proc, gen):
                    self._log("[NETWORK] Cloudflare tunnel start cancelled (server stopped meanwhile).")
                    return
                self._cf_starting = False
                self._log("[NETWORK] Starting Cloudflare Quick Tunnel (trycloudflare.com)...")
                found = False
                while proc.poll() is None:
                    line = proc.stdout.readline()
                    if not line:
                        break
                    line = line.strip()
                    if "trycloudflare.com" in line:
                        match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", line)
                        if match:
                            url = match.group(0)
                            if gen != self._tunnel_generation():
                                return
                            self.dynamic_tunnel_url = url
                            try:
                                from modules.claude_code import save_active_tunnel_info
                                save_active_tunnel_info(url, "Cloudflare Tunnel")
                            except Exception:
                                pass
                            self._log(f"[NETWORK] Cloudflare Tunnel Active: {url}")
                            self.after(0, self._refresh_all_endpoint_labels)
                            found = True
                            break

                if not found and proc.poll() is not None:
                    self._log(f"[NETWORK WARNING] cloudflared process exited with code {proc.poll()}.")

                # Keep reading output so buffer does not block
                while proc.poll() is None:
                    line = proc.stdout.readline()
                    if not line:
                        break
            except Exception as e:
                self._log(f"[NETWORK WARNING] Cloudflare tunnel trigger: {e}")
            finally:
                self._cf_starting = False

        threading.Thread(target=run_cloudflare, daemon=True).start()

    def _start_serveo_tunnel(self, port: int):
        if self.__dict__.get("serveo_proc", None) and self.serveo_proc.poll() is None:
            return
        self.serveo_url = None
        gen = self._tunnel_generation()
        def run_serveo():
            try:
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                # accept-new pins serveo's host key on first use instead of accepting any key (MITM)
                proc = subprocess.Popen(
                    ["ssh", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=30",
                     "-R", f"80:127.0.0.1:{port}", "serveo.net"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, creationflags=flags
                )
                if not self._register_tunnel_proc("serveo_proc", proc, gen):
                    return
                self._log("[NETWORK] Starting Serveo SSH Tunnel...")
                for line in proc.stdout:
                    line = line.strip()
                    if "Forwarding HTTP traffic from" in line and gen == self._tunnel_generation():
                        url = line.split("from")[-1].strip()
                        self.serveo_url = url
                        self.dynamic_tunnel_url = url
                        try:
                            from modules.claude_code import save_active_tunnel_info
                            save_active_tunnel_info(url, "Serveo (Public SSH Tunnel)")
                        except Exception:
                            pass
                        self._log(f"[NETWORK] Serveo Tunnel Active: {url}")
                        self.after(0, self._refresh_all_endpoint_labels)
                        break
                # Keep draining stdout, otherwise ssh blocks once the pipe buffer is full
                for _ in proc.stdout:
                    pass
            except Exception as e:
                self._log(f"[NETWORK WARNING] Serveo tunnel trigger: {e}")
        threading.Thread(target=run_serveo, daemon=True).start()

    def _start_ngrok_tunnel(self, port: int):
        if self.__dict__.get("ngrok_proc", None) and self.ngrok_proc.poll() is None:
            return
        self.dynamic_tunnel_url = None
        gen = self._tunnel_generation()
        def run_ngrok():
            try:
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                proc = subprocess.Popen(
                    ["ngrok", "http", str(port)],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags
                )
                if not self._register_tunnel_proc("ngrok_proc", proc, gen):
                    return
                self._log("[NETWORK] Starting ngrok Tunnel...")
                for _ in range(10):
                    time.sleep(1)
                    try:
                        resp = httpx.get("http://127.0.0.1:4040/api/tunnels", timeout=2)
                        if resp.status_code == 200:
                            tunnels = resp.json().get("tunnels", [])
                            for t in tunnels:
                                if t.get("public_url", "").startswith("https://"):
                                    if gen != self._tunnel_generation():
                                        return
                                    url = t["public_url"]
                                    self.dynamic_tunnel_url = url
                                    try:
                                        from modules.claude_code import save_active_tunnel_info
                                        save_active_tunnel_info(url, "ngrok")
                                    except Exception:
                                        pass
                                    self._log(f"[NETWORK] ngrok Tunnel Active: {url}")
                                    self.after(0, self._refresh_all_endpoint_labels)
                                    return
                    except Exception:
                        pass
                self._log("[NETWORK WARNING] Could not fetch ngrok URL from local API after 10s.")
            except Exception as e:
                self._log(f"[NETWORK WARNING] ngrok tunnel trigger: {e}")
        threading.Thread(target=run_ngrok, daemon=True).start()

    def _stop_server(self):
        if not self.is_server_running:
            return

        self._log("Stopping MCP server...")
        if self.uvicorn_server:
            self.uvicorn_server.should_exit = True
        else:
            self._handle_server_stopped()
            
        self._stop_all_tunnels()
        self.after(0, self._refresh_all_endpoint_labels)

    def _handle_server_stopped(self):
        if not self.is_server_running:
            return
        self.is_server_running = False
        self.server_start_time = None
        self._tab_restore_started = False
        self.status_badge.configure(text="● Server Stopped", text_color="#EF4444")
        self.btn_toggle_server.configure(text="▶ START SERVER", fg_color=("#059669", "#10B981"), hover_color=("#047857", "#059669"))
        self._log("Server shutdown complete.")
        self._push_modern_state()

    def _pump_bg_after_queue(self):
        """Drain UI callbacks queued from background threads safely on the Tkinter main thread."""
        if self.__dict__.get("_is_destroyed", False):
            return
        q = self.__dict__.get("_bg_after_queue")
        if q is not None:
            while True:
                try:
                    ms, func, args = q.get_nowait()
                except Exception:
                    break
                try:
                    self.after(ms, func, *args)
                except Exception:
                    pass
        if "tk" in self.__dict__ and self.tk:
            try:
                self.after(50, self._pump_bg_after_queue)
            except Exception:
                pass

    def after(self, ms, func=None, *args):
        """Schedule a callback and track its ID for cleanup on destruction.

        Safe to call from non-UI threads: background calls are queued into
        _bg_after_queue and marshalled onto the Tk main thread via _pump_bg_after_queue.
        """
        if self.__dict__.get("_is_destroyed", False):
            return None
        if threading.current_thread() is not threading.main_thread() and "tk" in self.__dict__ and self.tk:
            q = self.__dict__.get("_bg_after_queue")
            if q is None:
                import queue as _queue_mod
                q = self.__dict__.setdefault("_bg_after_queue", _queue_mod.SimpleQueue())
            q.put((ms, func, args))
            return None
        if "_scheduled_after_ids" not in self.__dict__:
            self._scheduled_after_ids = set()

        if func is None:
            if "tk" in self.__dict__ and self.tk:
                try:
                    return super().after(ms)
                except Exception:
                    return None
            return None

        after_id = None

        if callable(func):
            def wrapped_cb(*cb_args):
                if "_scheduled_after_ids" in self.__dict__:
                    self._scheduled_after_ids.discard(after_id)
                if self.__dict__.get("_is_destroyed", False):
                    return None
                if "tk" in self.__dict__ and self.tk:
                    try:
                        if not self.winfo_exists():
                            return None
                    except Exception:
                        return None
                try:
                    return func(*cb_args)
                except Exception as e:
                    err_msg = str(e).lower()
                    if "application has been destroyed" in err_msg or "can't invoke" in err_msg:
                        return None
                    raise
            cb = wrapped_cb
        else:
            cb = func

        if "tk" in self.__dict__ and self.tk:
            try:
                after_id = super().after(ms, cb, *args)
                if "_scheduled_after_ids" in self.__dict__:
                    self._scheduled_after_ids.add(after_id)
                return after_id
            except Exception:
                return None
        return None

    def after_cancel(self, id):
        """Cancel a scheduled after callback and remove from tracked IDs."""
        if id is None:
            return
        if "_scheduled_after_ids" in self.__dict__:
            self._scheduled_after_ids.discard(id)
        if "tk" in self.__dict__ and self.tk:
            try:
                return super().after_cancel(id)
            except Exception:
                pass

    def cancel_scheduled_afters(self):
        """Cancel all pending after() callbacks scheduled on this window and Tk interpreter."""
        after_ids = self.__dict__.get("_scheduled_after_ids")
        if after_ids:
            for aid in list(after_ids):
                if aid is not None and "tk" in self.__dict__ and self.tk:
                    try:
                        super().after_cancel(aid)
                    except Exception:
                        pass
            after_ids.clear()

        try:
            if "tk" in self.__dict__ and self.tk:
                for aid in list(self.tk.call("after", "info")):
                    try:
                        self.tk.call("after", "cancel", aid)
                    except Exception:
                        pass
        except Exception:
            pass

    def destroy(self):
        """Clean up all pending after() timers and child resources before destroying window."""
        self._is_destroyed = True
        try:
            from modules.screen_capture import set_consent_prompt_callback
            set_consent_prompt_callback(None)
        except Exception:
            pass
        scheduler = self.__dict__.get("scheduler_engine")
        if scheduler and hasattr(scheduler, "unregister_listener"):
            try:
                on_sched = self.__dict__.get("_on_scheduler_changed")
                if on_sched:
                    scheduler.unregister_listener(on_sched)
            except Exception:
                pass
        if scheduler and isinstance(getattr(scheduler, "_handlers", None), dict):
            try:
                with scheduler._lock:
                    for key, handler in list(scheduler._handlers.items()):
                        if getattr(handler, "__self__", None) is self:
                            scheduler._handlers.pop(key, None)
            except Exception:
                pass
        if scheduler and self.__dict__.get("_owns_scheduler_loop", False) and hasattr(scheduler, "stop_background_loop"):
            try:
                scheduler.stop_background_loop()
            except Exception:
                pass
        if self.__dict__.get("_kanban_listener_registered", False):
            try:
                from modules.tasks_kanban import unregister_listener as unregister_kanban_listener

                unregister_kanban_listener(self._on_kanban_changed)
            except Exception:
                pass
        host = self.__dict__.get("_tab_host")
        if host is not None:
            try:
                hub = get_tab_control_hub()
                hub.set_task_observer(None)
                hub.detach_host(host)
            except Exception:
                pass
        try:
            self.cancel_scheduled_afters()
        except Exception:
            pass
        if "tk" in self.__dict__ and self.tk:
            try:
                super().destroy()
            except Exception:
                pass

    def _on_close(self, force: bool = False) -> bool:
        """Close the cockpit. Returns False if the user cancelled (app keeps running)."""
        if self.is_server_running:
            if not force and not messagebox.askyesno("Exit Cockpit", "The MCP server is currently running. Stop server and exit?", parent=self):
                return False  # keep running — hotkey stays registered
            self._stop_server()
            # os._exit below kills background threads, so turn the public funnel off synchronously
            if self.__dict__.get("_funnel_active", False):
                self._disable_tailscale_funnel()
        try:
            self.cancel_scheduled_afters()
        except Exception:
            pass
        host = self.__dict__.get("_tab_host")
        if host is not None:
            try:
                hub = get_tab_control_hub()
                hub.set_task_observer(None)
                hub.detach_host(host)
            except Exception:
                pass
        try:
            unregister_global_hotkey()
        except Exception:
            pass
        self.destroy()
        os._exit(0)

    def report_callback_exception(self, exc, val, tb):
        import traceback
        traceback.print_exception(exc, val, tb)
        if getattr(self, "splash", None) is not None:
            try:
                self.splash.close()
            except Exception:
                pass
            self.splash = None
        if hasattr(self, "_log"):
            try:
                self._log(f"[ERROR] UI callback error: {val}")
            except Exception:
                pass


# Backward-compatibility alias for older tests and callers
MammouthControlCenter = DefrostrControlCenter


def main():
    try:
        _boot_step(0.44, "Creating cockpit window...")
        _close_boot_splash()
        app = DefrostrControlCenter()
        app.mainloop()
    except Exception as e:
        _close_boot_splash()
        import traceback
        traceback.print_exc()
        crash_log = BASE_DIR / "gui_crash.log"
        try:
            with open(crash_log, "a", encoding="utf-8") as f:
                f.write(f"\n=== {datetime.now().isoformat()} ===\n{traceback.format_exc()}")
        except Exception:
            pass
        # Tear down the half-built root (and its topmost splash) so the error dialog is not hidden behind it
        try:
            if tk._default_root is not None:
                for child in list(tk._default_root.winfo_children()):
                    try:
                        child.destroy()
                    except Exception:
                        pass
                tk._default_root.destroy()
                tk._default_root = None
        except Exception:
            pass
        try:
            err_root = tk.Tk()
            err_root.withdraw()
            err_root.attributes("-topmost", True)
            messagebox.showerror(
                "Defrostr Error",
                f"An unexpected error occurred during startup:\n\n{e}\n\nCrash log written to:\n{crash_log}",
                parent=err_root
            )
            err_root.destroy()
        except Exception:
            try:
                messagebox.showerror("Defrostr Error", f"An unexpected error occurred:\n{e}\n\nDetails: {crash_log}")
            except Exception:
                pass
    finally:
        os._exit(0)


if __name__ == "__main__":
    main()
