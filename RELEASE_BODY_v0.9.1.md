# ❄️ Defrostr (Mammouth Defroster 9000) — v0.9.1

> **Every AI. One Local Bridge. Zero Lock-In.**  
> **Target OS:** Windows 10 / Windows 11 (x64) · **Release:** `v0.9.1 - Mammouth Defroster 9000`

---

## ✨ What's New in v0.9.1

| Improvement | Details |
| :--- | :--- |
| 💡 **Inline Gemini Unlock Header Banner** | Added a dismissible instruction banner directly above the **`✨ Gemini Web`** viewport explaining that **no separate Google Developer account is needed** — any personal 18+ Google account works by enabling *Gemini Apps Activity* (`⚙️ Settings → Activity`) and *Gemini Apps Developer Mode* (`?hl=en`). |
| 🌍 **Clear Global `"Some Countries"` Wording** | Replaced narrow `EU / DE` / `German` phrasing across the `✨ Gemini Web` banner, `✨ Gemini URL` setup dialog, Settings locale hint, `README.md`, `CHANGELOG.md`, and `RELEASE_NOTES.md` with clear `"some countries"` / localized UI guidance. |

---

## 🚀 Unlocking Custom MCP in Google Gemini (For All Users)
1. Sign in with a **personal 18+ Google account** (Google Workspace/school accounts may restrict custom apps unless enabled by an administrator).
2. In Gemini bottom-left **⚙️ Settings → Activity**, turn **ON** **Gemini Apps Activity** (*Keep Activity*).
3. Open **⚙️ Settings → Gemini Apps Developer Mode** (or click **`🧪 DevMode`** / **`🌐 Open in Browser`** in Defrostr's `✨ Gemini Web` tab to load `https://gemini.google.com/devmode?hl=en`).
4. In **Choose an app**, click **`+ Create new`**, paste your own public `/mcp` endpoint URL, leave OAuth **Client ID & Secret** blank (Defrostr handles RFC 7591 DCR + PKCE `S256` automatically), and authorize with your Bearer API Key.

---

## 📦 Release Assets & Verification

- Self-contained Windows x64 package scrubbed of personal configs, tokens, and local databases (`config.json` matches `config.example.json`).
- Verified with **447 passing unit/integration tests (+ 82 subtests)** and all **4 compiled runtime security gates** (`verify_compiled_runtime.py`).

| File | Platform | Size | SHA-256 Checksum |
| :--- | :--- | :--- | :--- |
| **`MammouthDefroster9000-v0.9.1-windows-x64.zip`** | Windows 10/11 x64 | 133,747,240 bytes | `7b605700058dbfa1f8d66b890781cd4babf353c32e18a40e852297af671cb59b` |
