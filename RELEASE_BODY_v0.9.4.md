# ❄️ Defrostr (Mammouth Defroster 9000) — v0.9.4

> **Every AI. One Local Bridge. Zero Lock-In.**  
> **Target OS:** Windows 10 / Windows 11 (x64) · **Release:** `v0.9.4 - Mammouth Defroster 9000`

---

## ✨ What's New in v0.9.4 — Chat Tab Control Fixes

| Improvement | Details |
| :--- | :--- |
| 🛡️ **Central tool gate** | Every Chat Tab Control call must pass the module switch and the active tool profile, also when called directly. `server.enforce_profile_on_direct_calls` extends this to all modules. |
| 🔒 **Origin and navigation binding** | The page bridge works only on the tab's own origin (HTTPS, or HTTP on loopback) and for the page document it was prepared for; every action is re-checked right before it runs. |
| ⏱️ **No late sends** | Deadlines start at enqueue; timed-out host calls are cancelled; exactly one submit with full-prompt verification; `delivery` reports `not_sent` / `possibly_sent` / `confirmed_sent` and ambiguous submissions fence the tab. |
| 📖 **Real chat pages** | Provider-specific selectors for ChatGPT, Claude and Gemini; an answer needs a new assistant turn, ended streaming and stable text; otherwise `unknown` / `unsupported_page` with selector diagnostics. |
| ✍️ **Drafts stay yours** | A composer that already contains text is never cleared. |

Chat Tab Control stays **opt-in** (off by default). Answers remain untrusted page text.

---

## 📥 Installation
Download `MammouthDefroster9000-v0.9.4-windows-x64.zip`, verify it against the `.sha256` file, unpack and run `MammouthDefroster9000.exe`.
