# ❄️ Defrostr — v0.9.7

> **Every AI. One Local Bridge. Zero Lock-In.**  
> **Target OS:** Windows 10 / Windows 11 (x64) · **Release:** `Defrostr v0.9.7`

---

## ✨ What's New in v0.9.7

| Area | Details |
| :--- | :--- |
| 🖥️ **Modern WebView2 Cockpit Shell** | New HTML/CSS/JS cockpit UI (`server.modern_ui: true`, classic CustomTkinter fallback via `modern_ui: false`) served over a nonce-scoped loopback server (`modern_cockpit.py`, `cockpit_bridge.py`, `assets/cockpit_ui/`) with command palette (`Ctrl+K`), live telemetry, masked secret snapshots, Kanban board, and built-in chat tabs (**Qwen Chat**, **Mistral Vibe Code Web**, **Grok**, **HuggingChat**). |
| 🎮 **Unreal Engine Viewport Awareness** | New `unreal_viewport` module + `integrations/unreal/ViewportContext` editor plugin (`127.0.0.1:30180` only) exposing `look`, `context`, `screenshot`, `log`, and `status` — bringing Defrostr to **18 modules / 49 streamlined tools**. |
| 🧩 **Qwen Integration & Agent Hub** | Added `qwen_integration.py` (Qwen Desktop `httpStream` & Qwen CLI OAuth 2.1 MCP sync) and explicit `Agent` vs `Web App` entry types in **Agent Hub**. |
| 🔐 **OAuth 2.1 & Streamable HTTP Hardening** | Built-in OAuth support for Qwen, Mistral, Grok, and HuggingFace; exact HTTPS `server.extra_oauth_redirect_hosts` in **Security**; RFC 8252 loopback port rotation; Gemini public-client callback rotation; proper `GET /mcp` Streamable HTTP routing; `oauth_codes.scope` SQLite migration; and external Tailscale Funnel protection. |
| 📋 **Tool Allowlist & Token-Lean Kanban** | Per-tool `server.tool_allowlist` filtering within active profiles and enabled modules, compact `task_board list` responses, automatic chat-task tracking (`auto_track_chat_tasks`), Kanban handoff drafts, and safe completed-card cleanup previews. |

---

## 📦 Release Assets

- Self-contained Windows x64 package scrubbed of personal configs, tokens, and local databases (`config.json` matches `config.example.json`).
- Verify integrity against `Defrostr-v0.9.7-windows-x64.zip.sha256`.

## 📥 Installation
Download `Defrostr-v0.9.7-windows-x64.zip`, verify its SHA-256 checksum, extract anywhere (e.g. `C:\Defrostr`), and run `Defrostr.exe` (or `start_gui.bat`).
