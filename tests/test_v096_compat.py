"""v0.9.6 compatibility: the token diet must not change which tools clients can call or how they call them.

Covers old call shapes per tool family, `defroster_execute_tool` with dict / JSON-string arguments and legacy tool
names, the profile gate on direct calls, `tools/list_changed` after a profile switch, schema validity of the slimmed
`tools/list` (MCP SDK client + JSON-Schema validator) and the opt-in `structuredContent` path."""
import asyncio
import copy
import json
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch

SRC_DIR = Path(__file__).parent.parent.resolve()
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import server  # noqa: E402
from modules import task_scheduler  # noqa: E402

warnings.filterwarnings("ignore")


def _cfg(profile: str = "all", listing: str = "compact", **server_over) -> dict:
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    for mod in cfg.get("modules", {}).values():
        mod["enabled"] = True
    srv = cfg.setdefault("server", {})
    srv["tool_profile"] = profile
    srv["tool_listing"] = listing
    srv.update(server_over)
    return cfg


def _dump(model):
    return model.model_dump(mode="json", by_alias=True, exclude_none=True)


def _run(cfg: dict, work, **client_kwargs):
    """Run `work(client)` against the in-process server with `cfg` as the live configuration."""
    from fastmcp import Client

    async def go():
        with patch("server.load_config", return_value=cfg):
            server.register_active_tools()
            async with Client(server.mcp, **client_kwargs) as client:
                return await work(client)

    return asyncio.run(go())


def _call(cfg: dict, name: str, args: dict | None = None) -> dict:
    async def work(client):
        return _dump(await client.call_tool_mcp(name, args or {}))

    return _run(cfg, work)


def _text(res: dict) -> str:
    return res["content"][0]["text"]


def _body(res: dict):
    return json.loads(_text(res))


def _names(cfg: dict) -> list[str]:
    async def work(client):
        return [t.name for t in await client.list_tools()]

    return _run(cfg, work)


class TestOldCallShapesStillWork(unittest.TestCase):
    def test_file_tools_accept_null_optionals_and_return_the_same_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            with patch("modules.file_ops._get_sandbox_config", return_value=(True, ws)):
                cfg = _cfg("all")
                res = _call(cfg, "file_write", {"file_path": "sub/demo.txt", "content": "alpha\nbeta\ngamma"})
                self.assertFalse(res["isError"])
                self.assertIn("Successfully", _text(res))
                # explicit nulls for optional parameters (what generated clients send) are accepted
                res = _call(cfg, "file_read", {"file_path": "sub/demo.txt", "start_line": None, "end_line": None})
                self.assertFalse(res["isError"])
                self.assertEqual(_text(res), "alpha\nbeta\ngamma")
                res = _call(cfg, "file_read", {"file_path": "sub/demo.txt", "start_line": 2, "end_line": 2})
                self.assertEqual(_text(res), "beta")
                res = _call(cfg, "file_search_text", {"directory_path": ".", "search_query": "gamma"})
                hits = _body(res)
                self.assertEqual(len(hits), 1)
                res = _call(cfg, "directory_list", {"directory_path": ".", "recursive": False})
                self.assertIsInstance(_body(res), list)
                res = _call(cfg, "file_replace_chunk", {"file_path": "sub/demo.txt", "target_chunk": "beta", "replacement_chunk": "DELTA"})
                self.assertFalse(res["isError"])

    def test_memory_tools_keep_their_parameters(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("modules.memory.DB_PATH", Path(tmp) / "mem.db"):
                cfg = _cfg("all")
                res = _call(cfg, "memory_save", {"key": "k1", "content": "value_one", "category": "compat"})
                self.assertIn("saved", _text(res).lower())
                for args in ({"query": "k1"}, {"query": "value_one"}, {"key": "k1"}, {"category": "compat", "limit": 5}, {}):
                    rows = _body(_call(cfg, "memory_recall", args))
                    first = rows[0] if isinstance(rows, list) else rows
                    self.assertEqual(first["key"], "k1", args)
                self.assertEqual(_body(_call(cfg, "memory_recall", {"key": "k1"}))["content"], "value_one")
                self.assertIn("deleted", _text(_call(cfg, "memory_delete", {"key": "k1"})).lower())

    def test_scheduler_manage_keeps_every_action_and_the_old_full_record_on_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(task_scheduler, "DB_PATH", Path(tmp) / "tasks.db"):
                created = task_scheduler.scheduler_create_task(
                    name="Compat task", prompt="Say hello", interval_seconds=600, target="notification")
                cfg = _cfg("all")
                rows = _body(_call(cfg, "task_schedule_manage", {"action": "list", "status": None, "task_id": None}))
                self.assertEqual(len(rows), 1)
                task_id = rows[0]["id"]
                self.assertTrue(created)
                self.assertEqual(_body(_call(cfg, "task_schedule_manage", {"action": "get", "task_id": task_id}))["prompt"], "Say hello")
                full = _body(_call(cfg, "task_schedule_manage", {"action": "list", "full": True}))
                self.assertEqual(full[0]["prompt"], "Say hello")  # old shape: complete records
                self.assertIsInstance(_body(_call(cfg, "task_schedule_manage", {"action": "presets"})), list)
                self.assertFalse(_call(cfg, "task_schedule_manage", {"action": "pause", "task_id": task_id})["isError"])
                self.assertFalse(_call(cfg, "task_schedule_manage", {"action": "resume", "task_id": task_id})["isError"])
                self.assertFalse(_call(cfg, "task_schedule_manage", {"action": "delete", "task_id": task_id})["isError"])
                self.assertEqual(_body(_call(cfg, "task_schedule_manage", {"action": "list"})), [])

    def test_catalog_keeps_every_parameter(self):
        cfg = _cfg("mammouth_safe")
        self.assertEqual(_body(_call(cfg, "defroster_catalog", {"category": "memory"}))["status"], "success")
        self.assertEqual(_body(_call(cfg, "defroster_catalog", {"category": "all"}))["status"], "success")
        self.assertGreater(_body(_call(cfg, "defroster_catalog", {"search": "memory"}))["matches"], 0)
        self.assertEqual(_body(_call(cfg, "defroster_catalog", {"tool_schema": "file_read"}))["tool_name"], "file_read")
        detailed = _body(_call(cfg, "defroster_catalog", {"detailed": True}))
        self.assertIn("available_profiles", detailed)
        with_schemas = _body(_call(cfg, "defroster_catalog", {"category": "memory", "include_schemas": True}))
        self.assertIn("schema", with_schemas["categories"]["memory"]["tools"][0])
        self.assertEqual(_body(_call(cfg, "defroster_catalog", {"category": None, "search": None, "switch_profile": None}))["status"], "success")

    def test_health_check_still_reports_and_uses_the_runtime_estimate(self):
        res = _call(_cfg("all"), "defroster_health_check")
        self.assertFalse(res["isError"])
        self.assertNotIn("exceeds platform limit", _text(res))


class TestExecuteToolCompat(unittest.TestCase):
    def test_arguments_as_object_and_as_json_string_give_the_same_result(self):
        cfg = _cfg("mammouth_safe")
        as_dict = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "defroster_catalog", "arguments": {"category": "memory"}}))
        as_text = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "defroster_catalog", "arguments": '{"category": "memory"}'}))
        self.assertEqual(as_dict["status"], "success")
        self.assertEqual(as_dict, as_text)
        self.assertEqual(len(as_dict["result"]["categories"]["memory"]["tools"]), 3)
        blank = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "defroster_catalog", "arguments": "  "}))
        self.assertEqual(blank["status"], "success")
        bad = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "defroster_catalog", "arguments": "{not json"}))
        self.assertEqual(bad["status"], "error")
        self.assertIn("Invalid 'arguments'", bad["error"])
        listish = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "defroster_catalog", "arguments": "[1, 2]"}))
        self.assertEqual(listish["status"], "error")

    def test_text_only_inner_results_are_still_parsed_into_result(self):
        # the inner tool no longer sends structuredContent; the outer tool must still hand back parsed JSON / text
        with tempfile.TemporaryDirectory() as tmp:
            with patch("modules.memory.DB_PATH", Path(tmp) / "mem.db"), \
                    patch("modules.file_ops._get_sandbox_config", return_value=(True, Path(tmp).resolve())):
                cfg = _cfg("mammouth_safe")
                saved = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "memory_save", "arguments": {"key": "a", "content": "b"}}))
                self.assertEqual(saved["status"], "success")
                self.assertIn("saved", saved["result"].lower())
                rows = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "memory_recall", "arguments": {"query": "a"}}))
                self.assertEqual(rows["result"][0]["key"], "a")
                # a retired alias maps onto the same canonical tool
                legacy = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "memory_get", "arguments": {"key": "a"}}))
                self.assertEqual(legacy["result"]["content"], "b")
                (Path(tmp) / "t.txt").write_text("plain text", encoding="utf-8")
                text = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "file_read", "arguments": {"file_path": "t.txt"}}))
                self.assertEqual(text["result"], "plain text")

    def test_legacy_tool_names_still_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(task_scheduler, "DB_PATH", Path(tmp) / "tasks.db"), \
                    patch("modules.memory.DB_PATH", Path(tmp) / "mem.db"):
                task_scheduler.scheduler_create_task(name="Legacy", prompt="p", interval_seconds=900, target="notification")
                cfg = _cfg("all")
                listed = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "task_schedule_list", "arguments": {}}))
                self.assertEqual(listed["status"], "success")
                self.assertEqual(listed["result"][0]["name"], "Legacy")
                _call(cfg, "memory_save", {"key": "legacy-key", "content": "legacy content"})
                mem = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "memory_list", "arguments": {"limit": 5}}))
                self.assertEqual(mem["status"], "success")
                self.assertEqual(mem["result"][0]["key"], "legacy-key")
                # empty answers are pruned from the envelope (v0.9.6): `result` is simply absent, status stays "success"
                empty = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "memory_list", "arguments": {"category": "no-such-category"}}))
                self.assertEqual(empty["status"], "success")
                self.assertEqual(empty.get("result", []), [])

    def test_execute_tool_refuses_tools_outside_the_profile_and_itself(self):
        cfg = _cfg("mammouth_safe")
        res = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "tabs_list", "arguments": {}}))
        self.assertEqual(res["status"], "error")
        self.assertIn("not in active profile", res["error"])
        res = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "defroster_execute_tool", "arguments": {}}))
        self.assertEqual(res["status"], "error")

    def test_execute_tool_with_structured_content_enabled(self):
        cfg = _cfg("mammouth_safe", structured_content=True)
        res = _body(_call(cfg, "defroster_execute_tool", {"tool_name": "defroster_catalog", "arguments": {"category": "memory"}}))
        self.assertEqual(res["status"], "success")
        self.assertEqual(len(res["result"]["categories"]["memory"]["tools"]), 3)


class TestProfileGateIsUnchanged(unittest.TestCase):
    def test_tab_tool_outside_the_profile_is_refused_on_direct_calls(self):
        refused = _call(_cfg("mammouth_safe"), "tabs_list")
        self.assertTrue(refused["isError"], "tabs_list must stay refused when the profile does not contain it")
        allowed = _call(_cfg("all"), "tabs_list")
        self.assertFalse(allowed["isError"])

    def test_lazy_listing_does_not_widen_or_narrow_what_can_be_called(self):
        lazy_safe = _cfg("mammouth_safe", "lazy")
        self.assertTrue(_call(lazy_safe, "tabs_list")["isError"])  # still gated by the profile
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            (ws / "x.txt").write_text("hello", encoding="utf-8")
            with patch("modules.file_ops._get_sandbox_config", return_value=(True, ws)):
                names = _names(lazy_safe)
                self.assertNotIn("file_read", names)  # not advertised in lazy mode ...
                res = _call(lazy_safe, "file_read", {"file_path": "x.txt"})  # ... but callable exactly as before
                self.assertEqual(_text(res), "hello")
                via = _body(_call(lazy_safe, "defroster_execute_tool", {"tool_name": "file_read", "arguments": '{"file_path": "x.txt"}'}))
                self.assertEqual(via["result"], "hello")

    def test_unadvertised_tools_stay_callable_unless_direct_call_enforcement_is_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch("modules.memory.DB_PATH", Path(tmp) / "mem.db"):
                self.assertNotIn("memory_delete", config.TOOL_PROFILES["mammouth_safe"]["tools"])
                open_cfg = _cfg("mammouth_safe")
                self.assertFalse(_call(open_cfg, "memory_delete", {"key": "none"})["isError"])
                strict = _cfg("mammouth_safe", enforce_profile_on_direct_calls=True)
                self.assertTrue(_call(strict, "memory_delete", {"key": "none"})["isError"])

    def test_disabled_modules_fail_closed(self):
        cfg = _cfg("all")
        cfg["modules"]["memory"]["enabled"] = False
        self.assertTrue(_call(cfg, "memory_recall", {"query": "x"})["isError"])


class TestToolListChanged(unittest.TestCase):
    def test_switch_profile_broadcasts_and_the_new_listing_follows(self):
        cfg = _cfg("mammouth_safe")
        before = len(_names(cfg))
        with patch("server.save_config") as save, patch("server.broadcast_tool_list_changed") as broadcast:
            body = _body(_call(cfg, "defroster_catalog", {"switch_profile": "all"}))
        save.assert_called_once()
        broadcast.assert_called_once()
        self.assertEqual(body["active_tool_profile"]["id"], "all")
        self.assertIn("Switched to 'all'", body["profile_switch_status"])
        self.assertTrue(body["tools_auto_refreshed"])
        self.assertGreater(len(_names(cfg)), before)  # same config object -> the next tools/list shows the new profile

    def test_unknown_profile_is_reported_and_nothing_is_broadcast(self):
        cfg = _cfg("mammouth_safe")
        with patch("server.save_config") as save, patch("server.broadcast_tool_list_changed") as broadcast:
            body = _body(_call(cfg, "defroster_catalog", {"switch_profile": "does_not_exist"}))
        save.assert_not_called()
        broadcast.assert_not_called()
        self.assertIn("Unknown profile", body["profile_switch_status"])
        self.assertEqual(body["active_tool_profile"]["id"], "mammouth_safe")

    def test_registered_sessions_receive_the_notification(self):
        sent = []

        class FakeSession:
            async def send_tool_list_changed(self):
                sent.append(1)

        session = FakeSession()
        server.register_active_mcp_session(session)
        try:
            asyncio.run(server.notify_all_mcp_sessions_tools_changed())
        finally:
            server._ACTIVE_MCP_SESSIONS.discard(session)
        self.assertEqual(sent, [1])

    def test_the_calling_session_is_registered_through_the_result_wrapper(self):
        # the central result wrapper must keep the `ctx` injection of defroster_catalog, otherwise the session that
        # switched the profile would never be told about the new tools/list
        cfg = _cfg("mammouth_safe")
        before = set(server._ACTIVE_MCP_SESSIONS)
        try:
            with patch("server.save_config"), patch("server.broadcast_tool_list_changed"):
                _call(cfg, "defroster_catalog", {"switch_profile": "developer"})
            self.assertGreater(len(set(server._ACTIVE_MCP_SESSIONS) - before), 0)
        finally:
            server._ACTIVE_MCP_SESSIONS.intersection_update(before)


class TestListingIsValidForClients(unittest.TestCase):
    @staticmethod
    def _sample_args(schema: dict) -> dict:
        samples = {"string": "x", "integer": 1, "number": 1, "boolean": True, "array": [], "object": {}}
        args = {}
        props = schema.get("properties", {})
        for name in schema.get("required", []):
            prop = props[name]
            if "enum" in prop:
                args[name] = prop["enum"][0]
            else:
                args[name] = samples.get(prop.get("type"), "x")
        return args

    def test_every_tool_schema_is_valid_json_schema_in_all_listing_modes(self):
        from jsonschema import Draft202012Validator

        for listing in ("full", "compact", "lazy"):
            for profile in ("all", "mammouth_safe"):
                async def work(client):
                    return await client.list_tools()

                tools = _run(_cfg(profile, listing), work)
                self.assertGreater(len(tools), 0)
                for tool in tools:
                    schema = _dump(tool)["inputSchema"]
                    with self.subTest(listing=listing, profile=profile, tool=tool.name):
                        Draft202012Validator.check_schema(schema)
                        self.assertEqual(schema.get("type"), "object")
                        self.assertTrue(Draft202012Validator(schema).is_valid(self._sample_args(schema)),
                                        f"minimal call is not valid against the advertised schema of {tool.name}")
                        self.assertTrue(tool.description, f"{tool.name} lost its description")

    def test_listing_parses_with_the_mcp_sdk_and_declares_no_output_schema(self):
        from mcp.types import ListToolsResult

        async def work(client):
            return await client.list_tools()

        tools = _run(_cfg("all"), work)
        parsed = ListToolsResult.model_validate({"tools": [_dump(t) for t in tools]})
        self.assertEqual(len(parsed.tools), 49)
        for tool in tools:
            self.assertNotIn("outputSchema", _dump(tool), f"{tool.name} still advertises an outputSchema")

    def test_required_parameters_keep_their_json_types(self):
        async def work(client):
            return await client.list_tools()

        full = {t.name: _dump(t) for t in _run(_cfg("all", "full"), work)}
        compact = {t.name: _dump(t) for t in _run(_cfg("all", "compact"), work)}
        for name, old in full.items():
            for pname, pdef in old["inputSchema"].get("properties", {}).items():
                new_def = compact[name]["inputSchema"]["properties"][pname]
                old_types = {pdef.get("type")} | {b.get("type") for b in pdef.get("anyOf", [])}
                old_types.discard("null")
                old_types.discard(None)
                new_types = {new_def.get("type")} | {b.get("type") for b in new_def.get("anyOf", [])}
                new_types.discard("null")
                new_types.discard(None)
                self.assertEqual(old_types, new_types, f"{name}.{pname} changed its type")
                if "enum" in pdef:
                    self.assertEqual(pdef["enum"], new_def.get("enum"), f"{name}.{pname} lost its enum")


class TestStructuredContentOptIn(unittest.TestCase):
    def test_flag_restores_structured_content_for_dict_results(self):
        on = _call(_cfg("mammouth_safe", structured_content=True), "defroster_catalog", {"category": "memory"})
        self.assertEqual(on["structuredContent"], _body(on))
        off = _call(_cfg("mammouth_safe"), "defroster_catalog", {"category": "memory"})
        self.assertFalse(off.get("structuredContent"))
        self.assertEqual(_body(off), _body(on))

    def test_max_result_chars_zero_disables_the_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp).resolve()
            (ws / "big.txt").write_text("line\n" * 10000, encoding="utf-8")
            with patch("modules.file_ops._get_sandbox_config", return_value=(True, ws)):
                capped = _call(_cfg("all", max_result_chars=2000), "file_search_text",
                               {"directory_path": ".", "search_query": "line", "max_matches": 5000})
                self.assertLessEqual(len(_text(capped)), 2000)
                self.assertTrue(_body(capped)["truncated"])
                uncapped = _call(_cfg("all", max_result_chars=0), "file_search_text",
                                 {"directory_path": ".", "search_query": "line", "max_matches": 5000})
                self.assertGreater(len(_text(uncapped)), 2000)
                self.assertNotIn("truncated", _text(uncapped)[:200])


if __name__ == "__main__":
    unittest.main()
