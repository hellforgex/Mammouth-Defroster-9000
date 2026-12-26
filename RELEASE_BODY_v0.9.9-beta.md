# ❄️ Defrostr — v0.9.9-beta

> **Target OS:** Windows 10 / Windows 11 (x64) · **Release:** `Defrostr v0.9.9-beta` · **Date:** 2026-12-25

## ✨ What's New in v0.9.9-beta

| Area | Details |
| :--- | :--- |
| 🧩 **Hub MCP Listing Mode** | New `server.tool_listing: "hub"` mode exposes `task_board`, `knowledge_hub`, `defroster_catalog`, `defroster_execute_tool`, and optional `powershell_exec` (`server.hub_include_shell`), sharply reducing initial MCP tool discovery overhead while keeping all enabled tools callable via `defroster_execute_tool`. |
| 🧠 **Bounded Core Memory & Shared Skills** | Persistent `data/memory/USER.md` (`1,375` chars) and `data/memory/MEMORY.md` (`2,200` chars) with strict non-truncating limits, plus a progressive-disclosure `data/skills/<slug>/SKILL.md` library (`modules/skills_store.py`) exposed through `knowledge_hub`. |
| 📋 **Atomic Taskboard Lifecycle** | Added `task_claim`, `task_complete`, `task_block`, and `task_brief` with heartbeat/tool-call tracking on the Kanban board. |
| 🧭 **Workspace Board & Auto-Reconnect** | Workspace agent chat panel, status classification (`working` / `queued` / `blocked` / `failed` / `done`), pixel status figures, done-card pagination, configurable retention (`workspace_ui.done_retention_days`, default `30`), inline approval detection (EN/DE), 300 s checkup loop, stale-fence reconciliation, startup tab restore, and persisted `server.public_mcp_url` / `gemini_browser.devmode_app_name`. |
| 🎨 **ComfyUI Local Link** | Added `modules/comfyui.py` status probe and local host/port auto-discovery (`comfyui.url`, default `http://127.0.0.1:8188`). |
| 🔐 **Security Hardening (Audit Fixes)** | **M1** loopback forwarding-header spoofing fix; **M2** server-generated `/oauth/register` `client_id`; **M4** SSRF shield blocks non-global/unspecified IPs (`100.64.0.0/10`, `0.0.0.0`); **L2** UTF-8 `_const_time_eq` comparisons; **L5** 256-bit `mc_` tokens; **L8** PowerShell single-quote escaping in `qwen_integration.launch_qwen_cli`; **S2** `desktop_open` URI/ADS/dot normalization; **S3** `is_secret_file` ADS/dot stripping. |
| 📦 **Build & Packaging** | Embedded Windows PE version metadata from `pyproject.toml`, disabled UPX (`upx=False`), added an early boot splash, and aligned GUI, server, Cockpit UI, and packaging scripts to `0.9.9-beta`. |

*(Also includes cumulative `v0.9.8` additions: LAN-HTTP Agent Hub tab bridge opt-in, generic/Mammouth/ChatGPT selector updates, and the built-in `buffy_web` chat app.)*

---

## 📦 Release Assets

- Self-contained Windows x64 package scrubbed of personal configs, tokens, and local databases (`config.json` matches `config.example.json`).
- Verify integrity against `Defrostr-v0.9.9-beta-windows-x64.zip.sha256`.

## 📥 Installation
Download `Defrostr-v0.9.9-beta-windows-x64.zip`, verify its SHA-256 checksum, extract anywhere (e.g. `C:\Defrostr`), and run `Defrostr.exe` (or `start_gui.bat`).
