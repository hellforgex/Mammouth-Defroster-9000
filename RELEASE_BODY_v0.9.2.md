# ❄️ Defrostr (Mammouth Defroster 9000) — v0.9.2

> **Every AI. One Local Bridge. Zero Lock-In.**  
> **Target OS:** Windows 10 / Windows 11 (x64) · **Release:** `v0.9.2 - Mammouth Defroster 9000`

---

## ✨ What's New in v0.9.2 — Agent Hub

**Agent Hub: embed any self-hosted agent web UI, with optional loopback sign-in command.**

| Improvement | Details |
| :--- | :--- |
| 🧭 **`🧭 Agent Hub` tab** | Embed any self-hosted agent web UI (for example Hermes Agent, OpenClaw, LM Studio or Bionic GPT) in one cockpit tab. Switch agents with a dropdown; every agent gets its own lazily created WebView2 with an isolated browser profile (`./data/agent_profiles/<id>`), plus `🔄 Reload` and `🔑 Sign in`. |
| ⚙️ **Agent editor** | Add, edit and remove agents in **⚙️ Settings → 🧭 Agent Hub** (name, URL, optional sign-in command, optional composer/send CSS selectors). Only `http://` / `https://` URLs are accepted; plain `http://` to a non-loopback host shows a warning. Hidden by default — enable it under **Visible Provider Tabs** or choose it as **Default Chat Tab**. |
| 🔑 **Optional loopback sign-in** | A sign-in command is an argument list run without a shell (30 s timeout, no console window). Defrostr opens the first http(s) link it prints only when the link's host equals the agent URL's host. The link is a credential: it is never logged, stored or displayed. |
| ⏱️ **Scheduler target `agent_web`** | `agent_web` sends to the hub's active agent and `agent_web:<id>` to a specific configured agent (unknown ids are rejected). `task_schedule_create(target="auto")` maps to `agent_web` when the Agent Hub is the default chat tab. |
| 🛠️ **Build script** | `build.bat` honors `DEFROSTR_KEEP_RUNNING=1` to build without stopping a running installed instance. |

---

## 🚀 Adding an Agent
1. Start your agent's web UI (e.g. on `http://127.0.0.1:<port>/`).
2. Open **⚙️ Settings → 🧭 Agent Hub → ➕ Add Agent**, enter a name and the URL, and save. The first agent enables the tab.
3. If the agent prints a one-use sign-in link from a CLI command, enter that command as **Sign-in command** and click **`🔑 Sign in`** in the Agent Hub tab.
4. Optional: set composer/send CSS selectors if the generic prompt injection does not find the chat input.

---

## 📦 Release Assets & Verification

- Self-contained Windows x64 package scrubbed of personal configs, tokens, and local databases (`config.json` matches `config.example.json`; ships with no agents configured).
- Verified with **459 passing unit/integration tests (+ 102 subtests)** and all **4 compiled runtime security gates** (`verify_compiled_runtime.py`).

| File | Platform | Size | SHA-256 Checksum |
| :--- | :--- | :--- | :--- |
| **`MammouthDefroster9000-v0.9.2-windows-x64.zip`** | Windows 10/11 x64 | 134,187,367 bytes | `b82534e2e3044363ac8b6e3688cceed0dcfe282498bd14cdb7348b688bd4df76` |
