"""defroster_execute_tool must accept `arguments` as a JSON object string.

Some MCP clients (web chat hosts) serialize nested object parameters as strings.
FastMCP validates the call against the tool schema before the function runs, so
the string form has to be part of the declared type, not only handled in the body.
"""
import asyncio
import copy
import json
import unittest
from unittest.mock import patch

import server
from config import load_config


def _call(arguments):
    """Go through the registered FastMCP tool (schema validation included)."""
    return asyncio.run(server.mcp.call_tool("defroster_execute_tool", arguments))


def _payload(res):
    if getattr(res, "structured_content", None) is not None:
        return res.structured_content
    text = "\n".join(getattr(c, "text", str(c)) for c in res.content)
    return json.loads(text)


class StringArgumentsTests(unittest.TestCase):
    def setUp(self):
        cfg = copy.deepcopy(load_config())
        cfg.setdefault("server", {})["tool_profile"] = "mammouth_safe"
        self._patch = patch("server.load_config", return_value=cfg)
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def test_dict_arguments_still_work(self):
        res = _payload(_call({"tool_name": "desktop_get_screen_info", "arguments": {}}))
        self.assertEqual(res.get("status"), "success", res)

    def test_json_string_arguments_are_accepted(self):
        res = _payload(_call({"tool_name": "desktop_get_screen_info", "arguments": "{}"}))
        self.assertEqual(res.get("status"), "success", res)

    def test_json_string_arguments_reach_the_tool(self):
        parsed = server._coerce_tool_arguments('{"command": "echo hi", "n": 2}')
        self.assertEqual(parsed, {"command": "echo hi", "n": 2})

    def test_invalid_string_is_an_error_not_silently_empty(self):
        for bad in ("not json", "[1, 2]", '"text"', "123"):
            with self.subTest(bad=bad):
                res = _payload(_call({"tool_name": "desktop_get_screen_info", "arguments": bad}))
                self.assertEqual(res.get("status"), "error", res)
                self.assertIn("arguments", str(res.get("error")))

    def test_blank_string_means_no_arguments(self):
        self.assertEqual(server._coerce_tool_arguments("  "), {})
        self.assertEqual(server._coerce_tool_arguments(None), {})
        self.assertEqual(server._coerce_tool_arguments({}), {})

    def test_string_arguments_do_not_bypass_profile_gate(self):
        res = _payload(_call({"tool_name": "mouse_get_position", "arguments": "{}"}))
        self.assertEqual(res.get("status"), "error", res)
        self.assertEqual(res.get("error"), "tool not in active profile")

    def test_recursion_guard_holds_with_string_arguments(self):
        res = _payload(_call({"tool_name": "defroster_execute_tool", "arguments": "{}"}))
        self.assertEqual(res.get("status"), "error", res)


if __name__ == "__main__":
    unittest.main()
