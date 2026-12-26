<p align="center">
  <img src="assets/banner.png" alt="Defrostr Banner" width="100%">
</p>

<p align="center">
  <a href="https://github.com/hellforgex/Mammouth-Defroster-9000/releases"><img src="https://img.shields.io/github/v/release/hellforgex/Mammouth-Defroster-9000?include_prereleases&label=Release&color=blueviolet" alt="Release"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Platform">
  <img src="https://img.shields.io/badge/Tools-49%20Streamlined%20in%2018%20Modules-0284C7" alt="Tools">
  <img src="https://img.shields.io/badge/MCP-FastMCP%20%7C%20SSE%20%2B%20HTTP-purple" alt="MCP">
  <img src="https://img.shields.io/badge/License-MIT-F59E0B" alt="License">
</p>

<h3 align="center">❄️ Thawing 10,000 years of frozen Windows automation power for ChatGPT, Claude, Gemini, &amp; <a href="https://mammouth.ai">Mammouth.ai</a>. 🔥</h3>

**Defrostr** is a multi-provider desktop cockpit and MCP server that connects **ChatGPT**, **Claude**, **Google Gemini**, and **[Mammouth.ai](https://mammouth.ai)** to your Windows PC. Your assistant can look at your screen (with your consent), drive mouse and keyboard, work on files in a sandboxed workspace, automate a browser, manage SSH hosts, check your hardware and run CLI coding agents — and you choose in **Settings** which provider tabs appear in the cockpit and manage all security controls in the dedicated **Security** tab.

<p align="center">
  <img src="assets/cockpit_dark.png" alt="Cockpit dashboard (dark mode)" width="95%">
</p>

**Contents:** [Quickstart](#-quickstart) · [Connect to ChatGPT, Claude, Gemini or Mammouth.ai](#-connect-to-chatgpt-claude-gemini-or-mammouthai) · [Exposure modes](#-exposure-modes) · [Safety defaults](#%EF%B8%8F-safety-defaults) · [What's new](#-whats-new-in-v099-beta) · [Modules](#%EF%B8%8F-modules--tools) · [FAQ](#-faq) · [Developers](#-for-developers) · [Disclaimer](#%EF%B8%8F-disclaimer)

---

## 🚀 Quickstart

No Python, Git or terminal needed — the release is a self-contained package.

For an AI assistant joining your session, share the [Defrostr quick start for AI assistants](assets/DEFROSTR_QUICKSTART.md). Review it before sharing; there is no need to attach account credentials or copy your configuration.

1. **Download** [`Defrostr-v0.9.9-beta-windows-x64.zip`](https://github.com/hellforgex/Mammouth-Defroster-9000/releases/latest) (~133 MB).
2. **Extract** it anywhere, e.g. `C:\Defrostr`.
3. **Start** `start_gui.bat` (or `Defrostr.exe`).
4. **Pick an exposure mode** ([see below](#-exposure-modes)) and click **`▶ Start Server`**.

---

## Cockpit shortcuts and task handoffs

- **Chat apps** opens enabled embedded providers or built-in internal WebView2 chat tabs (**Qwen Chat**, **Mistral Vibe Code Web**, **Grok**, **HuggingChat**, and **Buffy**). Embedded third-party web-app tabs use isolated profiles and do not expose MCP automation or automatic MCP setup.
- **Sections → Show shortcuts** saves which optional sections and built-in web-app tabs appear. Dashboard, Settings, and Security stay accessible. Existing embedded provider settings are unchanged.
- **Sections → MCP tool selection** restricts the server to checked tools already allowed by the active profile and enabled modules. An empty selection disables all MCP tools. Use **Use profile defaults** to remove the restriction. Refresh the tool list in clients that cache it.
- **Sections → Kanban handoff & cleanup** creates an editable draft for manual sharing and previews cleanup of done cards last updated more than your chosen number of days ago. Nothing is sent automatically, and deletion requires confirmation.

## 🔗 Connect to ChatGPT, Claude, Gemini or Mammouth.ai

### Google Gemini (Developer Mode / OAuth 2.1 — Works in Some Countries via English Profile)
> **Important for users in some countries (no separate Dev Account required):** Google hides custom MCP connectors on localized Gemini UIs in some countries. Defrostr's built-in **✨ Gemini Web** tab runs in an isolated English (`en-US`) WebView2 profile pointing directly to `https://gemini.google.com/devmode?hl=en` — and automatically locks Gemini UI routes to `?hl=en` — so MCP connectors stay unlocked for any personal 18+ Google account!

**Unlock prerequisites (one-time in Google Gemini):**
- Use a **personal 18+ Google account** (Work/School Google Workspace accounts may restrict custom apps unless enabled by an admin).
- Turn **ON** **Gemini Apps Activity** (*Keep Activity*): Gemini bottom-left **⚙️ Settings → Activity → Turn on**.
- Enable **Gemini Apps Developer Mode** via **⚙️ Settings → Gemini Apps Developer Mode** (or go straight to `https://gemini.google.com/devmode?hl=en`).

1. Start a public HTTPS tunnel (e.g., **Tailscale Funnel** or **Cloudflare Tunnel**) and click **`✨ Gemini URL`** on the Dashboard.
2. Open the built-in **✨ Gemini Web** tab (or click **`🌐 Open in Browser`** on its toolbar if you are already signed into Google in your regular desktop browser — that opens [`https://gemini.google.com/devmode?hl=en`](https://gemini.google.com/devmode?hl=en) immediately; inside Defrostr, you can also click **`🧪 DevMode`** anytime).
3. In **Choose an app**, click **`+ Create new`**, paste the copied `/mcp` URL, and leave **OAuth Client ID & Secret** blank (Defrostr uses Dynamic Client Registration + PKCE `S256`).
4. Click **Connect**, enter your **Bearer API Key** from the Dashboard on Defrostr's OAuth dialog, and click **Allow Access**.

### Claude (Web Connectors / OAuth 2.1)
1. Start a public HTTPS tunnel (e.g., **Tailscale Funnel** or **Cloudflare Tunnel**) and click **`🟠 Claude URL`** on the Dashboard.
2. In [Claude](https://claude.ai) open **Settings → Connectors → Add custom connector** and paste the copied `/mcp` URL (leave **OAuth Client ID & Secret** blank — Defrostr uses Dynamic Client Registration + PKCE `S256`).
3. Click **Connect**, enter your **Bearer API Key** from the Dashboard on Defrostr's OAuth dialog, and click **Allow Access**.
4. Use the built-in **🟠 Claude Web** tab directly in the Cockpit with screenshots (`Ctrl+V`), global hotkeys, and scheduled tasks!

### ChatGPT (Developer Mode / MCP Connectors)
1. Start a public HTTPS tunnel (e.g., **Tailscale Funnel** or **Cloudflare Tunnel**) and click **`🤖 ChatGPT URL`** on the Dashboard.
2. In [ChatGPT](https://chatgpt.com) open **Settings → Apps & Connectors → Advanced settings → Developer mode** and create a new MCP Connector.
3. Paste the copied `/mcp` URL and choose **OAuth** authentication — Defrostr handles Dynamic Client Registration and OAuth 2.1 + PKCE (`S256`) automatically.
4. Use the built-in **🤖 ChatGPT Web** tab directly in the Cockpit with screenshots (`Ctrl+V`), global hotkeys, and scheduled tasks!

### Mammouth.ai
1. In the cockpit, click **`📋 Copy URL`** (e.g. `https://your-pc.ts.net/sse`) and **`📋 Copy Key`** (your Bearer token).
2. In [Mammouth.ai](https://mammouth.ai) open **Settings ⚙️ → Custom MCP Servers → Add MCP Server**:

   | Field | Value |
   | :--- | :--- |
   | Name | `Defrostr` |
   | Type | `SSE` (recommended) or `Streamable HTTP` |
   | URL | your endpoint, ending in `/sse` (or `/mcp` for Streamable HTTP) |
   | Bearer Token | your copied key |

3. Save, start a new chat — Mammouth discovers the enabled tools automatically.

---

## 🌐 Exposure Modes

Mammouth.ai runs in the cloud, so it has to reach your PC. Every mode except LAN makes the server reachable **from the public internet**; it is then protected by the Bearer token only. Use the least exposure that works for you.

| Mode | Reachable from | Setup | Notes |
| :--- | :--- | :---: | :--- |
| **Tailscale Funnel** ⭐ | Public internet | Easy | Stable `https://<node>.ts.net/sse` address, TLS by Tailscale. Recommended for everyday use. |
| **Cloudflare Quick Tunnel** | Public internet | None | Bundled `cloudflared`, temporary `https://<id>.trycloudflare.com/sse` address. Good for a quick test. |
| **ngrok** | Public internet | Easy | Needs your ngrok authtoken; supports custom domains. |
| **Direct LAN IP** | Your local network only | None | `http://192.168.x.x:8742/sse`. Only works if the client is in your network. |

Tunnels are **never started automatically** unless you enable `auto_tunnel` yourself.

---

## 🛡️ Safety Defaults

<p align="center">
  <img src="assets/cockpit_light.png" alt="Security & settings (light mode)" width="95%">
</p>

| Default | What it means |
| :--- | :--- |
| **Bearer token required** | Every endpoint enforces token authentication (`enforce_auth`). |
| **Bound to `127.0.0.1`** | The server only listens locally until you choose an exposure mode (default port `8742`). |
| **Workspace sandbox** | File tools are confined to `./workspace`. |
| **Secret-file shield** | `file_read` and `file_search_text` block/skip `.env`, tokens, SSH keys, `oauth.db`, and Defrostr `config.json` / `hosts.json` by default (`protect_secret_files`). |
| **PowerShell & daemons off** | Shell execution is disabled until you switch it on in the GUI (`allow_shell_downloads` stays off unless explicitly enabled). |
| **Web scraper off** | Disabled by default; when enabled, an SSRF shield blocks private networks and cloud metadata endpoints. |
| **Screen consent gate** | Every screenshot needs your approval (once / session / revoke). The model cannot grant consent itself — those functions are not exposed as tools. |
| **Admin shell off** | `allow_admin_shell` is `false` by default. |
| **Encrypted secrets** | SSH hosts, OAuth tokens, and API tokens are stored with Windows DPAPI. |

> ⚠️ Once you enable **PowerShell & daemons**, commands run with your user rights **outside** the workspace sandbox. Only enable it if you trust the prompts you send.

---

## ✨ What's New in v0.9.9-beta

- **Hub MCP Listing Mode (`server.tool_listing: "hub"`):** Exposes a token-lean core toolset — `task_board`, `knowledge_hub`, `defroster_catalog`, and `defroster_execute_tool` (plus optional `powershell_exec` controlled by `server.hub_include_shell`, default `true`) — keeping initial MCP tool discovery minimal while every enabled tool remains callable through `defroster_execute_tool`.
- **Bounded Core Memory & Shared Skills (`modules/memory.py`, `modules/skills_store.py`):** Adds persistent `data/memory/USER.md` (`1,375` chars) and `data/memory/MEMORY.md` (`2,200` chars) with strict non-truncating limits, alongside a progressive-disclosure `data/skills/<slug>/SKILL.md` library exposed via `knowledge_hub` (`core_read`, `core_update`, `memory_search`, `memory_save`, `memory_delete`, `skill_list`, `skill_get`, `skill_save`, `skill_delete`, `skill_record_outcome`).
- **Atomic Taskboard Lifecycle:** Adds `task_claim`, `task_complete`, `task_block`, and `task_brief` with heartbeat/tool-call tracking on the Kanban board for safer multi-agent coordination.
- **Workspace Status Board, ComfyUI Link & Auto-Reconnect:**
  - Workspace agent chat panel, status board (`working` / `queued` / `blocked` / `failed` / `done`), pixel status figures, done-card pagination, and configurable completed-card retention (`workspace_ui.done_retention_days`, default `30`).
  - Inline approval prompt detection (English and German) transitioning active tasks through `blocked` → `in_progress` → `done`, plus a 300 s checkup loop.
  - ComfyUI status probe and local auto-discovery (`modules/comfyui.py`, `comfyui.url`, default `http://127.0.0.1:8188`).
  - Automatic tab recovery, stale-fence reconciliation, startup tab restore, and persisted `server.public_mcp_url` / `gemini_browser.devmode_app_name` so connectors survive restarts.
- **Build & Packaging Hardening (`Defrostr.spec`, `build.bat`):** Embeds Windows PE version info (`FileVersion` / `ProductVersion` read from `pyproject.toml`), disables UPX packing (`upx=False`), adds an early boot splash, and aligns version metadata across the GUI, server, Cockpit UI, and packaging scripts to `0.9.9-beta`.
- **Security Hardening (Audit Fixes):**
  - **M1:** Tunnel forwarding headers (`CF-Connecting-IP`, `X-Forwarded-For`) claiming loopback IPs are downgraded to `tunnel-unknown` and never inherit the loopback lockout exemption.
  - **M2:** Unauthenticated `/oauth/register` always generates `client_id` server-side (`mcp_<hex>`), preventing overwriting existing clients.
  - **M4:** SSRF validation now blocks all non-global and unspecified IPs (`not ip.is_global`, `is_unspecified`), including CGNAT/Tailscale `100.64.0.0/10` and `0.0.0.0`.
  - **L2:** Constant-time comparisons (`_const_time_eq`) encode UTF-8 bytes so non-ASCII tokens/secrets fail cleanly with `401` and preserve lockout accounting.
  - **L5:** `generate_secure_token()` now produces 256-bit tokens (`mc_` + 64 hex chars).
  - **L8:** Proper PowerShell single-quote escaping in `qwen_integration.launch_qwen_cli`.
  - **S2:** `desktop_open` normalizes `file://` URIs, NTFS ADS suffixes, and trailing dots/spaces before enforcing Read-Only extension and workspace boundary checks.
  - **S3:** `is_secret_file` strips NTFS alternate data streams (`::...`) and Windows trailing dots/spaces before matching secret patterns.

### New configuration keys (v0.9.9-beta)

| Key | Default | Purpose |
| :--- | :--- | :--- |
| `server.tool_listing` | `"compact"` | `"full"`, `"compact"`, `"lazy"`, or `"hub"`. |
| `server.hub_include_shell` | `true` | Advertise `powershell_exec` separately in `"hub"` mode (only when PowerShell is enabled). |
| `server.public_mcp_url` | `""` | Persisted last-known public `/mcp` URL reused across restarts. |
| `modules.memory.user_char_limit` | `1375` | Hard character cap for `data/memory/USER.md`. |
| `modules.memory.memory_char_limit` | `2200` | Hard character cap for `data/memory/MEMORY.md`. |
| `modules.memory.core_memory_dir` | `"./data/memory"` | Directory for bounded core memory files. |
| `modules.skills.enabled` | `true` | Enables the shared `SKILL.md` library. |
| `modules.skills.mirror_markdown` | `true` | Mirrors skill records to `SKILL.md` files on disk. |
| `modules.skills.dir` | `"./data/skills"` | Root directory for `SKILL.md` packages. |
| `gemini_browser.devmode_app_name` | `""` | Saved Gemini DevMode app name re-selected after restart. |
| `comfyui.url` | `"http://127.0.0.1:8188"` | Base URL for the Workspace ComfyUI status probe. |
| `workspace_ui.done_retention_days` | `30` | Automatic retention window for completed Workspace cards. |

## ✨ What's New in v0.9.8

- **Buffy Chat App (`buffy_web`):** Built-in embedded chat app for the Freebuff web assistant ([freebuff.com/?mode=buffy](https://freebuff.com/?mode=buffy)) with an isolated WebView2 profile (`data/web_app_profiles/buffy`). Open it from **Chat apps**, the sidebar/rail or the Modern Cockpit, or address it with Chat Tab Control and the scheduler target `buffy_web` (`tab_send`, `tab_read`, `broadcast`, `relay`). Sign in to Freebuff inside the tab; Defrostr stores no Freebuff credential. Design note: Defrostr has no OpenAI-compatible provider layer, so Buffy uses the existing built-in embedded chat app pattern.
- **Agent Hub Tab Bridge for LAN HTTP:** Embedded Agent Hub agent tabs on a plain-HTTP local-network address now get the page bridge, so `tab_send` and `tab_read` work with them. The bridge accepts only the exact configured origin and current document; other plain-HTTP non-loopback pages stay refused. Generic selectors also cover common self-hosted chat layouts.
- **Chat Tab Bridge Selectors:** Agent Hub / generic embedded chat tabs now bind the page bridge to the chat panel instead of the first `<main>` element. Textarea composers, aria-label send buttons, message and stop selectors are covered, so `tab_send`, `tab_read` and response waiting work with self-hosted agent UIs.
- **Mammouth.ai & ChatGPT Web:** Added a dedicated Mammouth bridge profile for the current textarea composer and message markup, localized send/stop selectors, and updated ChatGPT Web composer/send selectors for the current editor and localized labels.
- **Scheduler Path:** The legacy web-chat prompt sender uses the same selector fallbacks.

## ✨ What's New in v0.9.7

- **Modern WebView2 Cockpit Shell (`server.modern_ui: true`):** New HTML/CSS/JS cockpit interface (`modern_cockpit.py`, `cockpit_bridge.py`, `assets/cockpit_ui/`) with command palette (`Ctrl+K`), live telemetry, masked secret snapshots, Kanban board, and built-in chat apps (**Qwen Chat**, **Mistral Vibe Code Web**, **Grok**, **HuggingChat**). Classic CustomTkinter UI stays available via `modern_ui: false`.
- **Unreal Engine Viewport Awareness (`unreal_viewport`):** New `integrations/unreal/ViewportContext` editor plugin and `unreal_viewport` MCP tool (`look`, `context`, `screenshot`, `log`, `status`, `127.0.0.1` only) — **18 modules / 49 streamlined tools**.
- **OAuth 2.1 & Streamable HTTP Hardening:** Built-in OAuth support for Qwen, Mistral, Grok, and HuggingFace; exact HTTPS `server.extra_oauth_redirect_hosts` in **Security**; RFC 8252 loopback port rotation; proper `GET /mcp` Streamable HTTP routing; Qwen Desktop & CLI MCP sync (`qwen_integration.py`); and external Tailscale Funnel protection.
- **MCP Tool Allowlist & Token-Lean Kanban:** Per-tool `server.tool_allowlist` filtering within active profiles/modules, compact `task_board` lists, automatic chat-task tracking, handoff drafts, and safe completed-card cleanup previews.

## ✨ What's New in v0.9.6 (Cumulative since v0.8.2)

- **Token Diet (v0.9.6):**
  - `tools/list` is about 40 % smaller (same tools, names and parameters). `server.tool_listing` selects `compact` (default), `lazy` (only the catalog, `defroster_execute_tool` and the chat tab tools are advertised: 2.5 KB instead of 35 KB for the profile `all`; every tool stays callable) or `full` (previous schemas).
  - `defroster_catalog {}` answers in about 1.5 KB (was 9.6 KB); `category`, `search`, `tool_schema` and `detailed` return more on request.
  - Tool answers are sent once as compact JSON text (no second `structuredContent` copy unless `server.structured_content` is `true`), empty fields are dropped, and answers above `server.max_result_chars` (default 20,000) are shortened with explicit `truncated` markers.
  - Summary-by-default for `task_schedule_manage list` (26 tasks: 39 KB → 2.8 KB; `get` or `full: true` for details) and `tabs_list`; optional `max_chars` on chat tab answers.

## ✨ What's New in v0.9.5

- **Scrollable top bar (v0.9.5):** the header scrolls horizontally with a thin scrollbar when the window is too narrow for all of its buttons, so nothing is cut off on small windows or at high display scaling.
- **String tool arguments (v0.9.5):** `defroster_execute_tool` accepts `arguments` as a JSON object string for MCP clients that serialize nested parameters as strings.

## ✨ What's New in v0.9.4


- **Chat Tab Control Fixes (v0.9.4):**
  - One central check (module enabled **and** tool listed in the active profile) for every Chat Tab Control call; hidden tab tools can no longer be called directly.
  - The page bridge is bound to the tab's own origin and to the current page document; navigation invalidates everything, and every action is re-checked right before it happens.
  - No late sends: deadlines start at enqueue, results say `not_sent` / `possibly_sent` / `confirmed_sent`, and an unconfirmed submission blocks further sends until `tab_read` has looked at the page.
  - Reading real chat pages uses provider-specific selectors and only reports an answer when a new assistant turn has finished streaming; otherwise `unknown` / `unsupported_page` with selector diagnostics.

## ✨ What's New in v0.9.3

- **Chat Tab Control & Agent Hub First (v0.9.3):**
  - Six new MCP tools in the opt-in **Chat Tab Control** module (off by default): `tabs_list`, `tab_send`, `tab_wait_response`, `tab_read`, `broadcast` and `relay`. MCP clients can now send a prompt to an embedded chat tab (ChatGPT, Claude, Gemini, Mammouth or an Agent Hub agent), wait for the finished answer and read it back. One prompt per tab at a time (others queue), idempotent `request_id`, clear errors for signed-out tabs and timeouts.
  - Answers are untrusted page text: size-capped, stripped of control characters, never executed, and marked as tab output in every result. A page bridge only accepts messages from the tab's own start origin; no remote debugging port is opened.
  - The **🧭 Agent Hub** is now the first web tab, and Defrostr starts on it (**⚙️ Settings → Start on**, default *Agent Hub*; falls back to the default chat tab while the hub is off or has no agent).
  - Dialogs, the navigation rail and the settings pages scroll (scrollbar and mouse wheel) and fit small screens and high DPI scaling.
- **Agent Hub — Embed Any Self-Hosted Agent Web UI (v0.9.2):**
  - A new **`🧭 Agent Hub`** tab embeds any self-hosted agent web UI (for example Hermes Agent, OpenClaw, LM Studio or Bionic GPT). Pick an agent from the dropdown; each one runs in its own isolated WebView2 profile (`./data/agent_profiles/<id>`).
  - Manage agents under **⚙️ Settings → 🧭 Agent Hub** (name, URL, optional sign-in command, optional composer/send CSS selectors). The tab is hidden until enabled via **Visible Provider Tabs** (adding the first agent enables it).
  - Optional loopback sign-in command: an argument list run without a shell (30 s timeout). Its first http(s) link is opened only when the host matches the agent URL, and it is never logged or stored.
  - New scheduler targets: `agent_web` (active agent) and `agent_web:<id>` (a specific agent).
- **Gemini Unlock Header Banner & Global "Some Countries" Onboarding (v0.9.1):**
  - Added an inline dismissible setup guide right inside the `✨ Gemini Web` header banner (`gemini_hint_bar`) and `✨ Gemini URL` dialog clarifying that no separate Google Developer account is required — any personal 18+ Google account works by enabling *Gemini Apps Activity* (`⚙️ Settings → Activity`) and *Gemini Apps Developer Mode* (`⚙️ Settings → Gemini Apps Developer Mode` at `?hl=en`).
  - Replaced region-specific wording (`EU/DE`) across the app and docs with clear `"some countries"` guidance covering all localized Gemini regions.
- **Built-In Google Gemini WebApp (`✨ Gemini Web`) & English Profile (v0.9.0):**
  - Added a dedicated **✨ Gemini Web** cockpit tab with an isolated `en-US` WebView2 profile (`./data/gemini_browser_profile`), launching directly at `https://gemini.google.com/devmode?hl=en` with sticky `?hl=en` routing and a toolbar **`🧪 DevMode`** shortcut so users in some countries with localized UI restrictions can unlock Gemini Developer Mode MCP connectors effortlessly.
  - Added exact Google Gemini OAuth 2.1 callback validation (`oauth-redirect.googleusercontent.com`, `oauth-redirect-sandbox.googleusercontent.com`, `oauth-redirect-test.googleusercontent.com`, `vertexaisearch.cloud.google.com`, `gemini.google.com`), CORS/CSP `frame-ancestors`, a **`✨ Gemini URL`** 1-click onboarding dialog, Quill editor prompt injection, and `gemini_web` scheduled task support.

Since `v0.7.5`, Defrostr has expanded into a multi-assistant cockpit with a streamlined tool architecture and tighter secret hygiene:

- **Claude Connector Ergonomics & Secret Hygiene (v0.8.2):**
  - **Secret-file read protection (`protect_secret_files: true`):** `file_read` refuses credential/token files (`.env`, `credentials.json`, `gdrive_token.json`, `oauth.db`, SSH private keys, `config.json`, `hosts.json`) and `file_search_text` skips them while keeping `*.example` / `*.sample` templates readable.
  - **Optional MCP tool annotations (`expose_tool_annotations`):** Adds `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint` metadata when enabled (`false` by default for strict MCP 2024-11-05 clients).
  - **Windows `known_folders` & bounded listings:** `system_get_specs` reports OneDrive-aware shell folders (`desktop`, `documents`, `downloads`, etc.) and `directory_list` bounds flat listings via `max_entries` (default `500`).
  - **New default port `8742` & opt-in shell downloads (`allow_shell_downloads`):** Avoids port 8000 collisions on fresh installs and lets elevated shell users explicitly opt into `irm`/`iwr`/`curl`/`wget` downloads while keeping stagers/LOLBins permanently blocked.
- **Embedded Claude WebApp & Streamlined 42-Tool Architecture (v0.8.1):**
  - Parallel **🟠 Claude Web** (`claude.ai`) tab alongside **🤖 ChatGPT Web** and **💬 Mammouth AI Web** with isolated WebView2 profiles, OAuth 2.1 DCR onboarding, and `claude_web` task triggers.
  - Consolidated 106 MCP tools into **42 canonical action-dispatched tools** (-47% wire tokens) with transparent legacy aliases in `defroster_execute_tool`.
- **ChatGPT Integration & Task Scheduler Reliability (v0.8.0):**
  - Embedded **🤖 ChatGPT Web** tab (`chatgpt.com`), OpenAI OAuth 2.1 redirect/DCR/PKCE `S256` support, and background `TaskSchedulerEngine` execution loop.

Full history: [`CHANGELOG.md`](CHANGELOG.md) · [`RELEASE_NOTES.md`](RELEASE_NOTES.md)

---

## 🛠️ Modules & Tools

<p align="center">
  <img src="assets/cockpit_tools.png" alt="Module overview in the cockpit" width="95%">
</p>

18 switchable modules (46 module tools) plus 3 always-on core hub tools (`defroster_catalog`, `defroster_health_check`, `defroster_execute_tool`) = **49 streamlined tools**. In `server.tool_listing: "hub"` mode, `knowledge_hub` is additionally advertised as a compact facade for core memory, archive recall, and shared `SKILL.md` skills. Defaults as shipped in `config.example.json`.

| Module | Default | Tools | What it does | Canonical tools |
| :--- | :---: | :---: | :--- | :--- |
| 🌐 Browser Agent | ✅ on | 5 | Playwright automation: navigate, DOM/screenshot inspect, click/fill/scroll, JS eval, tabs & engines | `browser_navigate`, `browser_inspect`, `browser_interact`, `browser_evaluate`, `browser_session` |
| 📁 File & Code Ops | ✅ on | 5 | Read, write, patch, search and list files inside `./workspace` with secret-file protection | `file_read`, `file_write`, `file_replace_chunk`, `file_search_text`, `directory_list` |
| ☁️ Google Drive | ✅ on | 4 | List, search, read, download, write, upload and manage Drive files (OAuth2 or service account) | `gdrive_list`, `gdrive_read`, `gdrive_write`, `gdrive_manage` |
| 🖱️ Mouse & Keyboard | ✅ on | 3 | Screen geometry, Win32 mouse moves/clicks/drag/scroll, Unicode typing and hotkeys | `desktop_get_screen_info`, `desktop_mouse`, `desktop_keyboard` |
| 📊 System Diagnostics | ✅ on | 3 | CPU, RAM, disks, GPU, `known_folders`, top processes and Windows event logs | `system_get_specs`, `system_get_processes`, `system_event_logs` |
| 🧠 Long-Term Memory | ✅ on | 3 | Notes and semantic recall that survive across chats; Knowledge Vault tab in the GUI | `memory_save`, `memory_recall`, `memory_delete` |
| 👁️ Desktop Vision | ✅ on | 2 | Multi-monitor and window screenshots, tracked window, hotkey `Ctrl+Shift+Space` — behind the consent gate | `screen_capture`, `screen_windows` |
| ⏱️ Task Scheduler | ✅ on | 2 | Recurring prompts for ChatGPT, Claude, Mammouth chat, CLI or local scripts | `task_schedule_create`, `task_schedule_manage` |
| 🔎 Workspace Search | ✅ on | 1 | Local SQLite FTS5 index of your code, symbol search, incremental updates | `workspace_code_search` |
| 📑 Smart Clipboard | ✅ on | 1 | Clipboard read/write/clean and AI quick actions, hotkey `Ctrl+Shift+K` | `clipboard_manage` |
| 📋 Tasks & Kanban | ✅ on | 1 | Task board with `todo` / `in_progress` / `done` / `blocked` | `task_board` |
| 🤖 Claude Code CLI | ✅ on | 1 | Claude Code CLI & cloud sessions status, `.mcp.json` sync, terminal launcher and task runner | `claude_code` |
| 🎮 Unreal Viewport | ✅ on | 1 | Camera, crosshair target, selected actors, warnings & screenshot from Unreal Editor (`127.0.0.1` only) | `unreal_viewport` |
| 💻 PowerShell & Daemons | ⛔ off | 3 | PowerShell / cmd execution, `desktop_open`, and background processes — **not sandboxed** | `powershell_exec`, `desktop_open`, `process_manage` |
| 🔑 PuTTY & SSH | ⛔ off | 3 | Run commands and transfer files on saved SSH hosts (plink / pscp), DPAPI-encrypted host store | `ssh_hosts`, `ssh_exec_command`, `ssh_transfer_file` |
| 💻 Mammouth Code CLI | ⛔ off | 1 | Install/update, sync MCP config, launch terminal and run headless tasks with Mammouth Code CLI | `mammouth_code` |
| 🌐 Web Scraper | ⛔ off | 1 | Fetch pages as Markdown and check endpoint status (SSRF shield) | `web_fetch` |
| 🗂️ Chat Tab Control | ⛔ off | 6 | Send prompts to the embedded chat tabs and read the answers back (answers are untrusted text); included in the *Tasks & Automation* and *Full* profiles | `tabs_list`, `tab_send`, `tab_wait_response`, `tab_read`, `broadcast`, `relay` |

Global hotkey to summon the cockpit: `Ctrl+Shift+M`.

---

## ❓ FAQ

<details>
<summary><b>Do I need Python?</b></summary>
<p>No. The release ZIP contains everything. Python is only needed if you run from source.</p>
</details>

<details>
<summary><b>How do I enable PowerShell?</b></summary>
<p>In the cockpit, open <b>Capabilities / Skills</b> and switch on <b>PowerShell &amp; Background Daemons</b>. Commands then run with your user rights outside the workspace sandbox.</p>
</details>

<details>
<summary><b>Where does my data go?</b></summary>
<p>Defrostr has no telemetry and no server of its own. Tool results — including screenshots you approve — go only to the assistant you connected (ChatGPT, Claude, Gemini, or Mammouth.ai) and from there to its model provider. With a tunnel, traffic also passes through that tunnel provider (Tailscale, Cloudflare or ngrok).</p>
</details>

<details>
<summary><b><code>/sse</code> or <code>/mcp</code>?</b></summary>
<p><code>/sse</code> is the default for Mammouth.ai; <code>/mcp</code> (Streamable HTTP + OAuth 2.1) is recommended for ChatGPT and Claude connectors. Both enforce authentication.</p>
</details>

<details>
<summary><b>How do I stop the server?</b></summary>
<p>Click <b><code>⏹ Stop Server</code></b> or close the cockpit window.</p>
</details>

---

## 💻 For Developers

```bash
# Run from source
git clone https://github.com/hellforgex/Mammouth-Defroster-9000.git
cd Mammouth-Defroster-9000
uv run gui.py

# Headless server (console with live logs)
.\Defrostr-server.exe   # or .\start_server.bat

# Build GUI + CLI binaries and the release ZIP
.\build.bat
```

### Project structure

```
├── server.py              # FastMCP server: auth, OAuth 2.1, CORS, tool registration
├── gui.py                 # CustomTkinter cockpit host
├── config.py              # Config manager, DPAPI token encryption
├── result_diet.py         # Compact JSON serializer & result truncation
├── tray_manager.py        # System tray integration
├── modules/
│   ├── modern_cockpit.py  # Modern WebView2 Cockpit Shell host
│   ├── cockpit_bridge.py  # Loopback bridge for modern cockpit UI
│   ├── agent_hub.py       # Self-hosted Agent Hub manager
│   ├── comfyui.py         # ComfyUI status probe & local auto-discovery
│   ├── skills_store.py    # Shared progressive-disclosure SKILL.md library
│   ├── browser_agent.py   # Playwright multi-browser agent
│   ├── screen_capture.py  # Desktop vision + consent gate
│   ├── desktop_input.py   # Win32 mouse & keyboard
│   ├── claude_code.py     # Claude Code CLI & cloud session sync
│   ├── mammouth_code.py   # Mammouth Code CLI integration
│   ├── qwen_integration.py # Qwen Desktop & CLI OAuth MCP sync
│   ├── google_drive.py    # Google Drive
│   ├── unreal_viewport.py # Unreal Engine ViewportContext client
│   ├── workspace_indexer.py  # Local FTS5 code search
│   ├── smart_clipboard.py # Clipboard + quick actions
│   ├── memory.py          # Long-term memory (SQLite)
│   ├── tasks_kanban.py    # Tasks & Kanban (SQLite)
│   ├── task_scheduler.py  # Recurring automations
│   ├── file_ops.py        # Sandboxed file operations
│   ├── shell_processes.py # PowerShell & background daemons
│   ├── putty_ssh.py       # PuTTY / plink / pscp
│   ├── system_monitor.py  # Hardware & event logs
│   ├── web_tools.py       # Web scraper with SSRF shield
│   ├── embedded_browser.py  # WebView2 AI provider tabs in the cockpit
│   ├── tab_control.py     # Chat tab bridge & answer reader
│   ├── global_hotkey.py   # Win32 global hotkeys
│   └── updater.py         # Update check
├── integrations/unreal/   # ViewportContext Unreal Editor plugin
├── config.example.json    # Template configuration (copy to config.json)
├── hosts.example.json     # Template SSH hosts
├── build.bat · Defrostr.spec   # PyInstaller build
├── start_gui.bat · start_server.bat
└── assets/                # Banner, screenshots, icons, cockpit_ui/
```

Security reports: see [`SECURITY.md`](SECURITY.md).

---

## ⚠️ Disclaimer

> [!CAUTION]
> **Vibecoded by noskillz — with great agentic power comes great responsibility.**
>
> You are handing an AI assistant real keys to your machine: file changes, desktop input, remote SSH servers and — if you enable it — PowerShell. Never expose the server to the internet without the Bearer token. Test your prompts, keep your workspace sandboxed, and remember: if you tell an AI to *"clean up everything"* and it deletes your favorite meme stash, that is between you, the AI and the cosmos. 🚀

## ⚖️ Legal Disclaimer & Limitation of Liability

> [!IMPORTANT]
> **Please read carefully before deploying or operating this software:**
>
> 1. **Gratuitous Provision ("As-Is" / Statutory Basis)**:  
>    This software is provided as an open-source project entirely free of charge on an **"as-is"** and **"as-available"** basis without warranties of any kind, either express or implied. Under governing statutory law for gratuitous software provision (including Section 521 of the German Civil Code / BGB), the legal liability of the author and developer (**noskillz / hellforgex**) is strictly limited to **intentional misconduct** (*Vorsatz*) and **gross negligence** (*grobe Fahrlässigkeit*). Any liability for ordinary, slight, or simple negligence is expressly excluded to the fullest extent permitted by applicable law.
>
> 2. **Sole Risk and Operator Responsibility**:  
>    The execution and utilization of all functions within this software—specifically modules executing local **PowerShell commands**, **file system modifications (writing, modifying, deleting)**, **system diagnostics**, **desktop input/vision automation**, and **remote SSH/VPS server operations (PuTTY / Plink / PSCP)**—is undertaken strictly at the user's sole risk. The operator assumes full and exclusive liability for all actions, scripts, and operations initiated by themselves or triggered by connected AI models and autonomous agents.
>
> 3. **Exclusion of Consequential Damages & Data Loss**:  
>    The author/developer shall not be held liable for any direct, indirect, incidental, special, consequential, or punitive damages, including but not limited to loss of data, corrupted databases, hardware damage, operating system crashes, downtime, security breaches, unauthorized third-party access, or financial losses resulting from the installation, execution, or network exposure of this software.
>
> 4. **Network and Tunnel Security**:  
>    The operator is solely responsible for properly configuring and securing all network interfaces, reverse proxies, and tunnel endpoints (e.g. via Tailscale VPN, private network isolation, firewalls, or token authentication). Exposing this server to the public internet without adequate authentication is performed entirely at the user's own peril.

---

## 📄 License

MIT License — Copyright (c) 2026 **noskillz** ([hellforgex](https://github.com/hellforgex)). See [`LICENSE`](LICENSE) and the legal disclaimer above.
