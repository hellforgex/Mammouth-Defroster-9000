# ❄️ Defrostr — v0.9.8

> **Target OS:** Windows 10 / Windows 11 (x64) · **Release:** `Defrostr v0.9.8` · **Date:** 2026-12-17

## ✨ What's New in v0.9.8

| Area | What changed for you |
| :--- | :--- |
| 🧭 **Agent Hub Tab Bridge** | Embedded Agent Hub agent tabs on a plain-HTTP local-network address now report ready, so `tab_send` and `tab_read` work with them. The bridge accepts only the exact configured scheme, host and port and the current document; other plain-HTTP non-loopback pages stay refused. Generic chat selectors also cover common self-hosted web UIs. |
| 💬 **Buffy Chat App** | Added **Buffy** (the Freebuff web assistant) as a built-in embedded chat app with an isolated WebView2 profile. Open it from **Chat apps**, the sidebar/rail or the Modern Cockpit, or address it as `buffy_web` in Chat Tab Control and the task scheduler. Sign in to Freebuff inside the tab; Defrostr stores no Freebuff credential. |
| 🧪 **Tests** | Added `tests/test_v098_features.py`; version alignment checks updated to v0.9.8. |

---

## 📦 Release Assets

- Self-contained Windows x64 package scrubbed of personal configs, tokens, and local databases (`config.json` matches `config.example.json`).
- Verify integrity against `Defrostr-v0.9.8-windows-x64.zip.sha256`.

## 📥 Installation
Download `Defrostr-v0.9.8-windows-x64.zip`, verify its SHA-256 checksum, extract anywhere (e.g. `C:\Defrostr`), and run `Defrostr.exe` (or `start_gui.bat`).
