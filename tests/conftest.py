import json
import os
import shutil
import socket
import sys
import tempfile
import tkinter as tk
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# ---------------------------------------------------------------------------
# Test isolation: never use the developer's src/config.json.
#
# That file holds the real server port and public tunnel settings. GUI tests that build the
# cockpit with it can bind the real port or run `tailscale funnel ... off` while a released
# instance is serving through the same tunnel. Every test session therefore runs against a
# throwaway copy of config.example.json with a free local port and no public tunnel.
# ---------------------------------------------------------------------------
_ISOLATION_DIR = Path(tempfile.mkdtemp(prefix="defrostr-tests-"))
ISOLATED_CONFIG_FILE = _ISOLATION_DIR / "config.json"


def _free_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _write_isolated_config() -> Path:
    cfg = json.loads((SRC_DIR / "config.example.json").read_text(encoding="utf-8-sig"))
    srv = cfg.setdefault("server", {})
    srv["host"] = "127.0.0.1"
    srv["port"] = _free_local_port()
    srv["auto_tunnel"] = False
    srv["tunnel_mode"] = "Direct / LAN IP"
    srv["auto_start_server"] = False
    srv["auto_check_updates"] = False
    srv["tailscale_path"] = str(_ISOLATION_DIR / "no-tailscale.exe")
    srv["cloudflared_path"] = str(_ISOLATION_DIR / "no-cloudflared.exe")
    srv["ngrok_path"] = str(_ISOLATION_DIR / "no-ngrok.exe")
    ISOLATED_CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return ISOLATED_CONFIG_FILE


def pytest_configure(config):
    """Runs before test modules are imported: point the config loader at the isolated copy."""
    os.environ["DEFROSTR_TEST_ISOLATION"] = "1"
    import config as defrostr_config

    defrostr_config.CONFIG_FILE = _write_isolated_config()
    with defrostr_config._config_lock:
        defrostr_config._config_cache = None
        defrostr_config._config_cache_stamp = None
    # Tunnel state shared with other processes (read by a running instance) goes to the temp dir too
    try:
        import modules.claude_code as claude_code_mod

        claude_code_mod.TUNNEL_INFO_FILE = _ISOLATION_DIR / "tunnel_info.json"
    except Exception:
        pass


def pytest_unconfigure(config):
    shutil.rmtree(_ISOLATION_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def _no_public_tunnel_binaries(monkeypatch):
    """Belt and braces: the tailscale binary is never found during tests (no real `tailscale funnel` calls).

    Tests that exercise tunnel code patch these functions themselves; their patches apply on top."""
    for mod_name in ("gui", "modules.claude_code"):
        mod = sys.modules.get(mod_name)
        if mod is None:
            continue
        # Only tailscale changes machine-wide state (`tailscale funnel ... off` would cut a running instance's tunnel)
        for fn_name in ("find_tailscale_binary",):
            if hasattr(mod, fn_name):
                monkeypatch.setattr(mod, fn_name, lambda *a, **k: None)
    yield


@pytest.fixture(autouse=True)
def cleanup_tk_after_callbacks():
    """Ensure all pending Tk after callbacks are cancelled after each test."""
    yield
    try:
        root = getattr(tk, "_default_root", None)
        if root is not None:
            if hasattr(root, "cancel_scheduled_afters"):
                try:
                    root.cancel_scheduled_afters()
                except Exception:
                    pass
            if hasattr(root, "tk") and root.tk:
                for aid in list(root.tk.call("after", "info")):
                    try:
                        root.tk.call("after", "cancel", aid)
                    except Exception:
                        pass
    except Exception:
        pass
