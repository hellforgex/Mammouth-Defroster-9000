"""v0.9.6 token diet: byte budgets for tools/list, the catalog and tool results.

Sizes are UTF-8 bytes of the JSON payload that goes over the wire (about 4 bytes per token). The numbers in the
assertion messages are the measured values, so a failing budget tells you exactly how far off it is.

Spec budgets (ORDER_v0.9.6): tools/list <= 12,000 B for profile `all`, <= 5,000 B for `mammouth_safe`;
catalog default <= 1,500 B; 3-tool category <= 1,200 B; 26-task list <= 3,000 B; 5-tab list <= 1,000 B.
The spec budgets for tools/list are met by `server.tool_listing = "lazy"`. The default `compact` listing keeps
every tool, so it is bounded by the measured ceilings below (about -40% against the 0.9.5 listing)."""
import asyncio
import copy
import json
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import result_diet  # noqa: E402
import server  # noqa: E402
from modules import task_scheduler  # noqa: E402
from modules import tab_control as tc  # noqa: E402

warnings.filterwarnings("ignore")

SPEC_ALL = 12_000
SPEC_SAFE = 5_000
# Measured ceilings for the default `compact` listing (49 tools / 20 tools of mammouth_safe), with a small margin.
COMPACT_ALL_MAX = 21_500
COMPACT_SAFE_MAX = 9_800
CATALOG_DEFAULT_MAX = 1_500
CATALOG_CATEGORY_MAX = 1_200
TASK_LIST_MAX = 3_000
TABS_LIST_MAX = 1_000


def _cfg(profile: str = "all", listing: str = "compact", **server_over) -> dict:
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    for mod in cfg.get("modules", {}).values():
        mod["enabled"] = True
    srv = cfg.setdefault("server", {})
    srv["tool_profile"] = profile
    srv["tool_listing"] = listing
    srv.update(server_over)
    return cfg


def _size(obj) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _dump(model):
    return model.model_dump(mode="json", by_alias=True, exclude_none=True)


def _listing(cfg: dict) -> tuple[int, list[dict]]:
    from fastmcp import Client

    async def run():
        with patch("server.load_config", return_value=cfg):
            server.register_active_tools()
            async with Client(server.mcp) as client:
                return [_dump(t) for t in await client.list_tools()]

    tools = asyncio.run(run())
    return _size({"tools": tools}), tools


def _call(cfg: dict, name: str, args: dict | None = None) -> tuple[int, dict]:
    from fastmcp import Client

    async def run():
        with patch("server.load_config", return_value=cfg):
            server.register_active_tools()
            async with Client(server.mcp) as client:
                return _dump(await client.call_tool_mcp(name, args or {}))

    res = asyncio.run(run())
    return _size(res), res


def _text_json_raw(res: dict) -> str:
    return res["content"][0]["text"]


def _text_json(res: dict):
    return json.loads(_text_json_raw(res))


class _FakeHost:
    def __init__(self, targets):
        self.targets = targets

    def describe_tabs(self):
        return [{"target": t, "provider": t.split("_")[0], "enabled": True, "opened": True} for t in self.targets]


class TestToolsListBudget(unittest.TestCase):
    def test_compact_listing_all_profile(self):
        size, tools = _listing(_cfg("all"))
        self.assertEqual(len(tools), 49)
        print(f"[token budget] tools/list all (compact, 49 tools): {size} B (spec {SPEC_ALL})")
        self.assertLessEqual(size, COMPACT_ALL_MAX, f"compact tools/list for 'all' is {size} B")

    def test_compact_listing_mammouth_safe(self):
        size, tools = _listing(_cfg("mammouth_safe"))
        print(f"[token budget] tools/list mammouth_safe (compact, {len(tools)} tools): {size} B (spec {SPEC_SAFE})")
        self.assertLessEqual(size, COMPACT_SAFE_MAX, f"compact tools/list for 'mammouth_safe' is {size} B")

    def test_compact_is_much_smaller_than_the_legacy_listing(self):
        for profile in ("all", "mammouth_safe"):
            legacy, _ = _listing(_cfg(profile, "full"))
            compact, _ = _listing(_cfg(profile, "compact"))
            print(f"[token budget] {profile}: full {legacy} B -> compact {compact} B")
            self.assertLess(compact, legacy * 0.7, f"{profile}: compact {compact} B vs full {legacy} B")

    def test_lazy_listing_meets_the_spec_budgets(self):
        size_all, tools_all = _listing(_cfg("all", "lazy"))
        size_safe, tools_safe = _listing(_cfg("mammouth_safe", "lazy"))
        print(f"[token budget] lazy: all {size_all} B ({len(tools_all)} tools), mammouth_safe {size_safe} B ({len(tools_safe)} tools)")
        self.assertLessEqual(size_all, SPEC_ALL, f"lazy 'all' is {size_all} B")
        self.assertLessEqual(size_safe, SPEC_SAFE, f"lazy 'mammouth_safe' is {size_safe} B")
        names = {t["name"] for t in tools_all}
        self.assertEqual(names, set(server._LAZY_LISTED_TOOLS))
        self.assertTrue({"defroster_catalog", "defroster_execute_tool"} <= {t["name"] for t in tools_safe})

    def test_tool_and_parameter_names_are_unchanged(self):
        _, legacy = _listing(_cfg("all", "full"))
        _, compact = _listing(_cfg("all", "compact"))
        self.assertEqual([t["name"] for t in legacy], [t["name"] for t in compact])
        for old, new in zip(legacy, compact):
            old_params = set(old["inputSchema"].get("properties", {}))
            new_params = set(new["inputSchema"].get("properties", {}))
            self.assertEqual(old_params, new_params, f"parameter names of {old['name']} changed")
            self.assertEqual(old["inputSchema"].get("required", []), new["inputSchema"].get("required", []),
                             f"required list of {old['name']} changed")

    def test_runtime_token_estimate_matches_the_advertised_list(self):
        cfg = _cfg("all")
        size, _ = _listing(cfg)
        with patch("server.load_config", return_value=cfg):
            server._TOKEN_ESTIMATE_CACHE.clear()
            est = server.runtime_token_estimate("all")
            self.assertEqual(est, server.runtime_token_estimate("all"))  # cached
        self.assertAlmostEqual(est, size // 4, delta=max(10, size // 100))
        # the static profile numbers (cockpit fallback) were refreshed for the compact listing and must not drift
        static = config.TOOL_PROFILES["all"]["token_estimate"]
        self.assertLessEqual(abs(est - static), static * 0.05, f"runtime {est} vs static {static}")
        safe_cfg = _cfg("mammouth_safe")
        with patch("server.load_config", return_value=safe_cfg):
            server.register_active_tools()
            server._TOKEN_ESTIMATE_CACHE.clear()
            safe_est = server.runtime_token_estimate("mammouth_safe")
        safe_static = config.TOOL_PROFILES["mammouth_safe"]["token_estimate"]
        self.assertLessEqual(abs(safe_est - safe_static), safe_static * 0.05, f"runtime {safe_est} vs static {safe_static}")


class TestCatalogBudget(unittest.TestCase):
    def test_default_catalog_fits_1500_bytes_on_the_wire(self):
        size, res = _call(_cfg("mammouth_safe"), "defroster_catalog")
        print(f"[token budget] defroster_catalog {{}}: {size} B (spec {CATALOG_DEFAULT_MAX})")
        self.assertLessEqual(size, CATALOG_DEFAULT_MAX, f"default catalog is {size} B")
        self.assertFalse(res.get("structuredContent"), "the answer must not be sent twice")
        body = _text_json(res)
        self.assertEqual(body["status"], "success")
        self.assertEqual(len(body["categories"]), 17)
        self.assertNotIn("exceeds platform limit", json.dumps(body))
        for key in ("execution_guidance", "dynamic_tooling_advice", "available_categories", "available_profiles"):
            self.assertNotIn(key, body)

    def test_three_tool_category_fits_1200_bytes(self):
        size, res = _call(_cfg("mammouth_safe"), "defroster_catalog", {"category": "memory"})
        body = _text_json(res)
        self.assertEqual(len(body["categories"]["memory"]["tools"]), 3)
        print(f"[token budget] defroster_catalog category=memory (3 tools): {size} B (spec {CATALOG_CATEGORY_MAX})")
        self.assertLessEqual(size, CATALOG_CATEGORY_MAX)
        for tool in body["categories"]["memory"]["tools"]:
            self.assertLessEqual(len(tool["desc"]), 60)

    def test_search_returns_only_matching_tools_with_short_descriptions(self):
        size, res = _call(_cfg("mammouth_safe"), "defroster_catalog", {"search": "navigate"})
        body = _text_json(res)
        names = [t["name"] for c in body["categories"].values() for t in c["tools"]]
        self.assertIn("browser_navigate", names)
        self.assertNotIn("file_read", names)
        self.assertLessEqual(size, CATALOG_CATEGORY_MAX)
        self.assertNotIn("dynamic_tooling_advice", body)
        for c in body["categories"].values():
            for t in c["tools"]:
                self.assertLessEqual(len(t["desc"]), 60)
        # a search without a match says so explicitly instead of returning an empty object
        _, none = _call(_cfg("mammouth_safe"), "defroster_catalog", {"search": "zzz-no-such-tool"})
        self.assertEqual(_text_json(none)["matches"], 0)

    def test_tool_schema_returns_the_slimmed_schema_of_one_tool(self):
        size, res = _call(_cfg("mammouth_safe"), "defroster_catalog", {"tool_schema": "file_read"})
        body = _text_json(res)
        self.assertEqual(body["tool_name"], "file_read")
        props = body["schema"]["parameters"]["properties"]
        self.assertIn("file_path", props)
        self.assertNotIn("additionalProperties", body["schema"]["parameters"])
        for prop in props.values():
            self.assertNotIn("title", prop)
            self.assertNotEqual(prop.get("default", 0), None)
        self.assertLess(size, 1_500)

    def test_detailed_catalog_reports_the_runtime_estimate_only_on_request(self):
        _, res = _call(_cfg("all"), "defroster_catalog", {"detailed": True})
        body = _text_json(res)
        self.assertIsInstance(body["active_tool_profile"]["token_estimate"], int)
        self.assertGreater(body["active_tool_profile"]["token_estimate"], 0)
        _, plain = _call(_cfg("all"), "defroster_catalog")
        self.assertNotIn("token_estimate", json.dumps(_text_json(plain)))


class TestListToolBudgets(unittest.TestCase):
    def test_task_list_for_26_tasks_fits_3000_bytes_and_get_returns_the_full_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(task_scheduler, "DB_PATH", Path(tmp) / "tasks.db"):
                for i in range(26):
                    task_scheduler.scheduler_create_task(
                        name=f"Measure task {i:02d}", prompt=("Check component %d and report anomalies. " % i) * 18,
                        interval_seconds=300 + i, target="notification")
                size, res = _call(_cfg("all"), "task_schedule_manage", {"action": "list"})
                rows = _text_json(res)
                self.assertEqual(len(rows), 26)
                print(f"[token budget] task_schedule_manage list (26 tasks): {size} B (spec {TASK_LIST_MAX})")
                self.assertLessEqual(size, TASK_LIST_MAX, f"task list is {size} B")
                self.assertTrue({"id", "name", "target", "next_run"} <= set(rows[0]))
                self.assertNotIn("prompt", rows[0])
                _, one = _call(_cfg("all"), "task_schedule_manage", {"action": "get", "task_id": rows[0]["id"]})
                self.assertIn("prompt", _text_json(one))
                # legacy full records are ~54 KB for 26 tasks: the default result cap shortens them with a marker
                _, full = _call(_cfg("all"), "task_schedule_manage", {"action": "list", "full": True})
                capped = _text_json(full)
                self.assertTrue(capped["truncated"])
                self.assertGreater(capped["total_chars"], 20000)
                self.assertLessEqual(len(_text_json_raw(full)), 20000)
                self.assertIn("hint", capped)
                self.assertIn("prompt", capped["items"][0])
                # either the long prompts were shortened (fields) or the list was cut (items): never silently
                self.assertTrue(capped.get("truncated_fields") or capped.get("truncated_items"))
                if capped.get("truncated_items"):
                    self.assertEqual(capped["truncated_items"]["items"]["total"], 26)
                else:
                    self.assertEqual(len(capped["items"]), 26)
                _, paused = _call(_cfg("all"), "task_schedule_manage", {"action": "pause", "task_id": rows[0]["id"]})
                _, listed = _call(_cfg("all"), "task_schedule_manage", {"action": "list", "status": "paused"})
                self.assertEqual(_text_json(listed)[0]["status"], "paused")

    def test_tabs_list_for_5_tabs_fits_1000_bytes(self):
        targets = ["chatgpt_web", "claude_web", "gemini_web", "mammouth_web", "agent_web:alpha"]
        titles = ["ChatGPT - Plan the release notes for the next Defrostr version", "Claude - Token diet review",
                  "Gemini - Untitled conversation", "Mammouth - a very long conversation title that keeps going on and on",
                  "Agent Hub - alpha"]
        hub = tc.get_hub()
        hub.reset()
        self.addCleanup(hub.reset)
        hub.attach_host(_FakeHost(targets))
        for t, title in zip(targets, titles):
            ch = hub.channel(t)
            ch.state = "idle"
            ch.title = title
            ch.last_activity = time.time()
        size, res = _call(_cfg("all"), "tabs_list")
        body = _text_json(res)
        self.assertEqual(len(body["tabs"]), 5)
        print(f"[token budget] tabs_list (5 tabs): {size} B (spec {TABS_LIST_MAX})")
        self.assertLessEqual(size, TABS_LIST_MAX, f"tabs_list is {size} B")
        row = body["tabs"][0]
        self.assertIn("target", row)
        self.assertIn("state", row)
        for key in ("in_flight", "fenced", "detail"):
            self.assertNotIn(key, row)  # empty fields are dropped

    def test_tab_answers_accept_max_chars_and_report_truncation(self):
        result = {"status": "success", "answer": {"text": "x" * 500, "chars": 500, "truncated": False}}
        out = tc.limit_answer_chars(copy.deepcopy(result), 100)
        self.assertEqual(len(out["answer"]["text"]), 100)
        self.assertTrue(out["answer"]["truncated"])
        self.assertEqual(out["answer"]["total_chars"], 500)
        self.assertEqual(out["answer"]["next_offset"], 100)
        read = {"status": "success", "messages": [{"text": "a" * 300, "chars": 300, "truncated": False},
                                                   {"text": "short", "chars": 5, "truncated": False}]}
        out = tc.limit_answer_chars(read, 50)
        self.assertTrue(out["messages"][0]["truncated"])
        self.assertFalse(out["messages"][1]["truncated"])
        untouched = {"a": 1}
        self.assertIs(tc.limit_answer_chars(untouched, None), untouched)
        self.assertIs(tc.limit_answer_chars(untouched, 0), untouched)


class TestAuditedTools(unittest.TestCase):
    """Work package E audit: tools that return lists/logs have a default bound and say so when they cut."""

    def test_event_log_messages_are_cut_with_a_visible_marker(self):
        from modules import system_monitor

        events = [{"EventID": 1, "Message": "m" * 1000}, {"EventID": 2, "Message": "short"}]
        with patch("modules.system_monitor.system_get_event_logs", return_value=copy.deepcopy(events)):
            out = system_monitor.system_event_logs(action="query")
        self.assertEqual(len(out[0]["Message"]), 401)  # 400 characters plus the ellipsis
        self.assertTrue(out[0]["MessageTruncated"])
        self.assertEqual(out[0]["MessageChars"], 1000)
        self.assertNotIn("MessageTruncated", out[1])
        with patch("modules.system_monitor.system_get_event_logs", return_value=copy.deepcopy(events)):
            full = system_monitor.system_event_logs(action="query", max_message_chars=0)
        self.assertEqual(len(full[0]["Message"]), 1000)
        self.assertNotIn("MessageTruncated", full[0])
        with patch("modules.system_monitor.system_get_event_logs", return_value=[{"error": "x"}]):
            self.assertEqual(system_monitor.system_event_logs(action="query"), [{"error": "x"}])

    def test_file_search_text_marks_the_match_limit(self):
        from modules import file_ops

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            (ws / "a.txt").write_text("needle\n" * 20, encoding="utf-8")
            with patch("modules.file_ops._get_sandbox_config", return_value=(True, ws)):
                limited = file_ops.file_search_text(directory_path=".", search_query="needle", max_matches=5)
                self.assertEqual(len(limited), 6)
                self.assertEqual(limited[-1]["truncated"], True)
                self.assertEqual(limited[-1]["max_matches"], 5)
                self.assertIn("max_matches", limited[-1]["hint"])
                complete = file_ops.file_search_text(directory_path=".", search_query="needle", max_matches=50)
                self.assertEqual(len(complete), 20)
                self.assertTrue(all("truncated" not in m for m in complete))

    def test_directory_list_and_default_bounds_are_documented_in_the_signatures(self):
        import inspect

        from modules import file_ops, system_monitor, workspace_indexer

        self.assertEqual(inspect.signature(file_ops.directory_list).parameters["max_entries"].default, 500)
        self.assertEqual(inspect.signature(file_ops.file_search_text).parameters["max_matches"].default, 50)
        self.assertEqual(inspect.signature(system_monitor.system_get_processes).parameters["limit"].default, 20)
        self.assertEqual(inspect.signature(system_monitor.system_event_logs).parameters["count"].default, 10)
        self.assertEqual(inspect.signature(workspace_indexer.workspace_code_search).parameters["limit"].default, 20)

    def test_oversized_default_answers_are_capped_centrally(self):
        # a 500-entry directory listing would exceed the cap; the central serializer shortens it and says so
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            for i in range(500):
                (ws / ("a_rather_long_file_name_to_make_the_listing_big_%04d.txt" % i)).write_text("x", encoding="utf-8")
            with patch("modules.file_ops._get_sandbox_config", return_value=(True, ws)):
                _, res = _call(_cfg("all", max_result_chars=6000), "directory_list", {"directory_path": "."})
                self.assertLessEqual(len(_text_json_raw(res)), 6000)
                body = _text_json(res)
                self.assertTrue(body["truncated"])
                self.assertIn("hint", body)


class TestResultSerializer(unittest.TestCase):
    def test_pruning_keeps_false_and_zero(self):
        data = {"a": None, "b": "", "c": [], "d": {}, "e": False, "f": 0, "g": {"h": None, "i": 1}, "j": [{"k": "", "l": 2}]}
        self.assertEqual(result_diet.prune(data), {"e": False, "f": 0, "g": {"i": 1}, "j": [{"l": 2}]})

    def test_compact_json_has_no_whitespace(self):
        self.assertEqual(result_diet.compact_json({"a": [1, 2], "b": "x y"}), '{"a":[1,2],"b":"x y"}')

    def test_default_result_is_text_only_and_structured_is_opt_in(self):
        res = result_diet.finalize({"status": "success", "n": 1, "empty": ""}, 20000, False)
        self.assertIsNone(res.structured_content)
        self.assertEqual(json.loads(res.content[0].text), {"status": "success", "n": 1})
        res = result_diet.finalize({"status": "success"}, 20000, True)
        self.assertEqual(res.structured_content, {"status": "success"})

    def test_long_string_is_cut_with_an_explicit_marker(self):
        big = {"status": "success", "stdout": "line\n" * 20000}
        res = result_diet.finalize(big, 5000, False)
        body = json.loads(res.content[0].text)
        self.assertLessEqual(len(res.content[0].text), 5000)
        self.assertTrue(body["truncated"])
        self.assertEqual(body["total_chars"], len(result_diet.compact_json(big)))
        self.assertIn("stdout", body["truncated_fields"])
        self.assertEqual(body["next_offset"], body["truncated_fields"]["stdout"]["kept"])
        self.assertIn("max_result_chars", body["hint"])
        self.assertIn("chars cut", body["stdout"])

    def test_long_list_is_shortened_with_an_explicit_marker(self):
        res = result_diet.finalize([{"id": i, "name": "item %d" % i} for i in range(2000)], 3000, False)
        body = json.loads(res.content[0].text)
        self.assertTrue(body["truncated"])
        self.assertLessEqual(len(res.content[0].text), 3000)
        info = body["truncated_items"]["items"]
        self.assertEqual(info["total"], 2000)
        self.assertEqual(info["returned"], len(body["items"]))

    def test_small_results_and_cap_zero_are_never_marked(self):
        res = result_diet.finalize({"status": "success", "text": "ok"}, 20000, False)
        self.assertNotIn("truncated", json.loads(res.content[0].text))
        big = {"text": "y" * 100000}
        res = result_diet.finalize(big, 0, False)
        self.assertEqual(json.loads(res.content[0].text), big)

    def test_plain_text_result_is_cut_with_a_visible_marker(self):
        res = result_diet.finalize("z" * 50000, 1000, False)
        text = res.content[0].text
        self.assertIn("truncated: total_chars=50000", text)
        self.assertLess(len(text), 1100)

    def test_media_and_tool_results_pass_through(self):
        from fastmcp.tools import ToolResult
        from mcp.types import TextContent
        tr = ToolResult(content=[TextContent(type="text", text="keep")])
        self.assertIs(result_diet.finalize(tr, 10, False), tr)
        self.assertEqual(result_diet.finalize(b"\x89PNG", 10, False), b"\x89PNG")
        # require_module turns an empty list into [TextContent("[]")]; that must reach the client as "[]", not as repr text
        blocks = [TextContent(type="text", text="[]")]
        self.assertIs(result_diet.finalize(blocks, 10, False), blocks)

    def test_registered_tool_applies_the_cap_but_self_bounded_tools_are_exempt(self):
        cfg = _cfg("all", max_result_chars=2000)
        with patch("server.load_config", return_value=cfg):
            self.assertEqual(server._result_settings("powershell_exec")[0], 2000)
            for name in ("file_read", "tab_read", "tab_send", "tab_wait_response"):
                self.assertEqual(server._result_settings(name)[0], 0)
        self.assertEqual(server._result_settings("x")[1], False)

    def test_server_option_turns_structured_content_back_on(self):
        size_off, res_off = _call(_cfg("mammouth_safe"), "defroster_catalog")
        size_on, res_on = _call(_cfg("mammouth_safe", structured_content=True), "defroster_catalog")
        self.assertFalse(res_off.get("structuredContent"))
        self.assertEqual(res_on["structuredContent"], _text_json(res_on))
        self.assertGreater(size_on, size_off * 1.8)


if __name__ == "__main__":
    unittest.main()
