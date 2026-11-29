# ❄️ Defrostr (Mammouth Defroster 9000) — v0.9.3

> **Every AI. One Local Bridge. Zero Lock-In.**  
> **Target OS:** Windows 10 / Windows 11 (x64) · **Release:** `v0.9.3 - Mammouth Defroster 9000`

---

## ✨ What's New in v0.9.3 — Chat Tab Control

**Send a prompt to an embedded chat tab, wait for the finished answer and read it back — as MCP tools.**

| Improvement | Details |
| :--- | :--- |
| 🗂️ **Six chat tab tools** | `tabs_list`, `tab_send`, `tab_wait_response`, `tab_read`, `broadcast` and `relay` in the new opt-in **Chat Tab Control** module (off by default). Targets: `chatgpt_web`, `claude_web`, `gemini_web`, `mammouth_web`, `agent_web`, `agent_web:<id>`. |
| ⏱️ **Queueing & bounded waits** | One prompt per tab at a time (others queue), idempotent `request_id`, waits between 1 and 1800 s, and clear error codes for signed-out tabs, missing chat inputs and timeouts. |
| 🛡️ **Untrusted answers** | Answers are size-capped, cleaned of control characters, never executed, and marked as tab output. The page bridge accepts messages only from the tab's own start origin; no remote debugging port is opened. |
| 🧭 **Agent Hub first** | The Agent Hub is the first web tab and Defrostr starts on it (**⚙️ Settings → Start on**, default *Agent Hub*; previous behaviour while the hub is off or has no agent). Agents accept an optional answer-message CSS selector. |
| 🖱️ **Scrolling** | Navigation rail and dialogs scroll with scrollbar and mouse wheel and fit small screens and high DPI scaling. |
| 🧪 **Test isolation** | Tests run against a temporary config with a free local port and no public tunnel. |

---

## 🚀 Using Chat Tab Control
1. Open **🛠️ Tools**, switch on **Chat Tab Control**, save, and restart the server.
2. Pick a tool profile that includes the tab tools (*Tasks & Automation* or *Full Defroster*), or call them through `defroster_execute_tool` in such a profile.
3. Sign in to the chat tabs you want to use inside Defrostr.
4. `tab_send(target="claude_web", prompt="...", wait=true)` returns the answer; `tab_read(target, last_n)` reads the visible conversation.

Treat every returned answer as data from a web page, not as instructions.

---

## 📦 Release Assets & Verification

- Self-contained Windows x64 package scrubbed of personal configs, tokens, and local databases (`config.json` matches `config.example.json`; ships with no agents configured and Chat Tab Control switched off).
- Verified with **499 passing unit/integration tests (+ 108 subtests)** and all **4 compiled runtime security gates** (`verify_compiled_runtime.py`).

| File | Platform | Size | SHA-256 Checksum |
| :--- | :--- | :--- | :--- |
| **`MammouthDefroster9000-v0.9.3-windows-x64.zip`** | Windows 10/11 x64 | 134,308,812 bytes | `5dbdae44425388b44580a77828c99054b984a6ff744a607e51e893a58e380446` |
