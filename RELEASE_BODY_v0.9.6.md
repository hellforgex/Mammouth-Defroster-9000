# ❄️ Defrostr (Mammouth Defroster 9000) — v0.9.6

> **Every AI. One Local Bridge. Zero Lock-In.**  
> **Target OS:** Windows 10 / Windows 11 (x64) · **Release:** `v0.9.6 - Mammouth Defroster 9000`

---

## ✨ What's New in v0.9.6 — Token Diet

Every MCP call costs context: the tool list the client loads, the catalog, and each tool answer. `v0.9.6` cuts all three without renaming a tool or a parameter.

| Improvement | Details |
| :--- | :--- |
| 📋 **Slimmer `tools/list`** | Same 48 tools, same names, same parameters, same required lists. Redundant schema parts (`null` unions, zero defaults, titles, descriptions that only repeat the parameter name) are dropped and descriptions are shortened: about **−40 %** (`server.tool_listing: "compact"`, default). |
| 🪶 **Lazy listing (opt-in)** | `server.tool_listing: "lazy"` advertises only `defroster_catalog`, `defroster_execute_tool` and the chat tab tools (as far as the profile allows): **2.5 KB** for profile `all`, **0.8 KB** for `mammouth_safe`. Every tool stays callable by name and through `defroster_execute_tool`; the profile gate is unchanged. `"full"` restores the old schemas. |
| 📚 **Catalog in 1.5 KB** | `defroster_catalog {}` answers with one line per category (tool names only). `category` / `search` add short descriptions, `tool_schema` returns the slim schema of one tool, `detailed: true` returns everything. |
| 1️⃣ **Answers sent once** | Tool results go out as compact JSON text only; `structuredContent` (a second copy of every answer) is off by default. Empty values (`null`, `""`, `[]`, `{}`) are dropped; `false` and `0` stay. |
| ✂️ **Result cap with markers** | `server.max_result_chars` (default 20,000, `0` = off) shortens oversized answers and says so: `truncated`, `total_chars`, `truncated_fields` / `truncated_items`, `next_offset` (single cut text) and a `hint`. Nothing is cut silently. Tools with their own limits (`file_read`, tab answers) are exempt. |
| 🗂️ **Summaries by default** | `task_schedule_manage list` returns one short row per task (`get` for one full record, `full: true` for the old shape); `tabs_list` rows drop redundant and empty fields; tab answers accept `max_chars`; `system_event_logs` cuts messages at 400 characters (`max_message_chars`); `file_search_text` marks a reached match limit. |
| 🔢 **Honest token numbers** | The profile token estimate shown by `defroster_health_check`, `defroster_catalog {detailed: true}` and the cockpit is computed from the list the server really advertises (bytes ÷ 4). |

### Audit: before / after (bytes on the wire)

Measured in-process against a throw-away configuration (example config, 5 simulated chat tabs, 26 scheduled tasks); one MCP response includes about 150 bytes of fixed framework envelope. **Measured** = v0.9.5 run of the same harness. **Reconstructed** = the same answer sent through the framework's default result pipeline (indented text + `structuredContent`), which is how v0.9.5 sent it; this is conservative because it cannot know about fields the new serializer pruned.

| Item | Before | After | Change | Before is |
| :--- | ---: | ---: | ---: | :--- |
| `tools/list`, profile `all`, 34 tools (chat tabs off) | 25,597 | 15,365 | −40 % | measured |
| `tools/list`, profile `mammouth_safe`, 20 tools | 14,846 | 8,637 | −42 % | measured |
| `tools/list`, profile `all`, all 48 tools | 35,310 | 20,871 | −41 % | legacy listing (`tool_listing: "full"`) |
| `tools/list`, profile `mammouth_safe`, 22 tools | 16,661 | 9,310 | −44 % | legacy listing (`tool_listing: "full"`) |
| `tools/list`, `lazy`, profile `all` / `mammouth_safe` | – | 2,479 / 813 | −93 % / −95 % | vs. legacy listing |
| `defroster_catalog {}` | 9,649 | 1,479 | −85 % | measured |
| `defroster_catalog {category: "files"}` (5 tools) | 4,303 | 820 | −81 % | measured |
| `defroster_catalog {category: "chat_tabs"}` (6 tools) | 4,637 | 892 | −81 % | measured |
| `defroster_catalog {search: "pdf"}` | 2,213 | 351 | −84 % | measured |
| `defroster_catalog {tool_schema: "file_read"}` | 1,852 | 755 | −59 % | measured |
| `defroster_catalog {detailed: true}` | 23,226 | 12,253 | −47 % | reconstructed |
| `defroster_health_check` | 1,839 | 1,027 | −44 % | measured |
| `task_schedule_manage {action: "list"}`, 26 tasks | 39,470 | 2,834 | −93 % | measured |
| `task_schedule_manage {action: "get"}`, one task | 3,106 | 1,645 | −47 % | reconstructed |
| `task_schedule_manage {action: "presets"}` | 2,147 | 2,147 | unchanged | measured (already text only) |
| `tabs_list`, 5 tabs | 2,725 | 980 | −64 % | reconstructed |
| `system_get_specs` | 2,353 | 1,329 | −44 % | measured |
| `file_read` (40 lines) | 890 | 493 | −45 % | reconstructed |
| `workspace_code_search` (default 20 hits) | 322 | 236 | −27 % | reconstructed |
| `system_get_processes` (default 20) | 2,653 | 2,650 | unchanged | reconstructed |
| `system_event_logs` (default 10 events) | 4,110 | 4,107 | unchanged here¹ | reconstructed |
| `directory_list` (default 500 entries) | 514 | 514 | unchanged | measured |
| `file_search_text` (default 50 matches) | 528 | 525 | unchanged² | reconstructed |
| `memory_recall`, `task_board` (empty result) | 142 | 166 | envelope only | reconstructed |
| `process_manage` | – | – | not measured³ | – |

¹ Long messages are now cut at 400 characters (marked with `MessageTruncated` / `MessageChars`); the ten messages of the measuring machine were already short.  
² A reached match limit is now marked with a final `{"truncated": true, …}` entry.  
³ Not part of the measuring configuration. Bounded by `max_lines` (default 100), at most 10 background processes, and the central result cap.

**Small tools stay as they were:** the audit found `directory_list`, `file_search_text`, `workspace_code_search`, `system_get_processes` and `process_manage` already bounded by a default limit; they only gained the central cap and the single-copy answer.

### Where the targets are met

| Target | Result |
| :--- | :--- |
| `defroster_catalog {}` ≤ 1,500 B | ✅ 1,479 B (`all`), 1,489 B (`mammouth_safe`) |
| Category call ≤ 1,200 B | ✅ 820 – 892 B |
| `task_schedule_manage list`, 26 tasks ≤ 3,000 B | ✅ 2,834 B |
| `tabs_list`, 5 tabs ≤ 1,000 B | ✅ 980 B |
| Tool and parameter names unchanged | ✅ checked by test against the legacy listing |
| `tools/list` ≤ 12,000 B (`all`) and ≤ 5,000 B (`mammouth_safe`) | ⚠️ **Only with `tool_listing: "lazy"`.** The default `compact` listing keeps every tool visible and ends at about 21 KB (48 tools) / 9 KB (`mammouth_safe`): tool names, the JSON skeleton and the parameter names alone take about 10 KB. |

---

## 🔄 Upgrade notes

- **`structuredContent` is off by default.** Clients that read `structuredContent` instead of the text block should set `server.structured_content` to `true`; the text block is unchanged either way.
- **`defroster_catalog` default answer** lists tool names per category. Use `category`, `search`, `tool_schema` or `detailed: true` for descriptions and schemas.
- **`task_schedule_manage list`** returns summary rows. `action: "get"` (with `task_id`) or `full: true` returns the complete records.
- **Large answers** are shortened at `server.max_result_chars` and marked; raise or disable the limit in `config.json` if you need unbounded answers.
- **Lazy listing** suits clients that load the whole tool list into every prompt. Clients that never call `tools/list` again after the first load should keep `compact`.
- Chat Tab Control stays opt-in; its safety rules are unchanged.

---

## 📥 Installation
Download `MammouthDefroster9000-v0.9.6-windows-x64.zip`, verify it against the `.sha256` file, unpack and run `MammouthDefroster9000.exe`.
