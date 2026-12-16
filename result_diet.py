"""v0.9.6 token diet for MCP tool results.

One central serializer used by every registered tool (see ``server.register``):

* compact JSON (no whitespace, UTF-8 kept readable),
* keys whose value is ``None``, ``""``, ``[]`` or ``{}`` are dropped (``False`` and ``0`` stay),
* the JSON goes out ONCE as text content; ``structuredContent`` is only added when
  ``server.structured_content`` is enabled (the MCP spec makes it optional for tools without an
  ``outputSchema``; the text block is the spec's backwards-compatible channel),
* answers above ``server.max_result_chars`` are shortened with an explicit marker
  (``truncated: true``, ``total_chars``, ``truncated_fields``/``truncated_items``, ``hint``) and never cut silently.

Binary/media results (images, ``ToolResult`` objects, content blocks) pass through untouched.
"""
from __future__ import annotations

import functools
import inspect
import json
from typing import Any

DEFAULT_MAX_RESULT_CHARS = 20000
_MIN_KEEP = 120  # never shrink a string below this many characters


def _tool_result_types() -> tuple[type, ...]:
    types: list[type] = []
    try:
        from fastmcp.tools import ToolResult

        types.append(ToolResult)
    except Exception:
        pass
    try:
        import mcp.types as mcp_types

        # ``ContentBlock`` is a typing union, not a class, so every concrete block type is listed explicitly.
        for name in ("CallToolResult", "TextContent", "ImageContent", "AudioContent", "EmbeddedResource", "ResourceLink"):
            cls = getattr(mcp_types, name, None)
            if isinstance(cls, type):
                types.append(cls)
    except Exception:
        pass
    try:
        from fastmcp.utilities.types import File, Image

        types.extend([Image, File])
    except Exception:
        pass
    return tuple(types)


_PASSTHROUGH = _tool_result_types()


def _is_passthrough(raw: Any) -> bool:
    if isinstance(raw, (bytes, bytearray)):
        return True
    if _PASSTHROUGH and isinstance(raw, _PASSTHROUGH):
        return True
    if isinstance(raw, (list, tuple)) and raw and _PASSTHROUGH and any(isinstance(i, _PASSTHROUGH) for i in raw):
        return True
    return False


def prune(obj: Any) -> Any:
    """Drop dict entries that are None, empty string, empty list or empty dict (recursively)."""
    if isinstance(obj, dict):
        out: dict[Any, Any] = {}
        for key, val in obj.items():
            val = prune(val)
            if val is None or val == "" or (isinstance(val, (list, dict)) and not val):
                continue
            out[key] = val
        return out
    if isinstance(obj, (list, tuple)):
        return [prune(v) for v in obj]
    return obj


def compact_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str)


def _jsonable(raw: Any) -> Any:
    """Best-effort conversion of pydantic models / odd objects to plain JSON data."""
    if hasattr(raw, "model_dump"):
        try:
            return raw.model_dump(mode="json")
        except Exception:
            pass
    return json.loads(json.dumps(raw, ensure_ascii=False, default=str))


def _longest_string(obj: Any, path: tuple = ()) -> tuple[int, tuple]:
    best = (0, ())
    if isinstance(obj, str):
        return (len(obj), path)
    if isinstance(obj, dict):
        for k, v in obj.items():
            cand = _longest_string(v, path + (k,))
            if cand[0] > best[0]:
                best = cand
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            cand = _longest_string(v, path + (i,))
            if cand[0] > best[0]:
                best = cand
    return best


def _longest_list(obj: Any, path: tuple = ()) -> tuple[int, tuple]:
    best = (0, ())
    if isinstance(obj, list):
        best = (len(obj), path)
        for i, v in enumerate(obj):
            cand = _longest_list(v, path + (i,))
            if cand[0] > best[0]:
                best = cand
    elif isinstance(obj, dict):
        for k, v in obj.items():
            cand = _longest_list(v, path + (k,))
            if cand[0] > best[0]:
                best = cand
    return best


def _get(obj: Any, path: tuple) -> Any:
    for p in path:
        obj = obj[p]
    return obj


def _set(obj: Any, path: tuple, value: Any) -> None:
    parent = _get(obj, path[:-1])
    parent[path[-1]] = value


def _path_str(path: tuple) -> str:
    return ".".join(str(p) for p in path) or "$"


def truncate_to_cap(data: Any, cap: int) -> tuple[Any, str, bool]:
    """Shrink ``data`` until its compact JSON fits ``cap`` chars; returns (data, text, truncated)."""
    text = compact_json(data)
    total = len(text)
    if cap <= 0 or total <= cap:
        return data, text, False

    if not isinstance(data, dict):
        data = {"items": data} if isinstance(data, list) else {"value": data}
    fields: dict[str, dict[str, int]] = {}
    items_cut: dict[str, dict[str, int]] = {}
    hint = f"Result exceeded max_result_chars={cap}; narrow the request (limit/max_chars/path/offset) or raise server.max_result_chars."

    def shrink(target: int) -> None:
        for _ in range(400):
            size = len(compact_json(data))
            if size <= target:
                return
            length, spath = _longest_string(data)
            if length > _MIN_KEEP * 2:
                excess = size - target
                keep = max(_MIN_KEEP, length - excess - 40)
                original = _get(data, spath)
                fields[_path_str(spath)] = {"total": int(fields.get(_path_str(spath), {}).get("total", length)), "kept": keep}
                _set(data, spath, original[:keep] + f"...[+{length - keep} chars cut]")
                continue
            count, lpath = _longest_list(data)
            if count > 1:
                lst = _get(data, lpath) if lpath else data
                new_len = max(1, int(count * max(0.1, min(0.9, target / max(size, 1)))))
                if new_len >= count:
                    new_len = count - 1
                key = _path_str(lpath)
                items_cut[key] = {"total": int(items_cut.get(key, {}).get("total", count)), "returned": new_len}
                del lst[new_len:]
                continue
            return

    def assemble() -> dict:
        out = dict(data)
        out["truncated"] = True
        out["total_chars"] = total
        if fields:
            if len(fields) <= 4:
                out["truncated_fields"] = dict(fields)
            else:  # many fields were shortened: summarize instead of listing every path
                out["truncated_fields"] = {"count": len(fields), "chars_cut": sum(f["total"] - f["kept"] for f in fields.values())}
            if len(fields) == 1:
                out["next_offset"] = next(iter(fields.values()))["kept"]
        if items_cut:
            out["truncated_items"] = dict(items_cut)
        out["hint"] = hint
        return out

    target = max(cap - 420, 200)  # first guess for the room the marker keys need
    out = assemble()
    for _ in range(8):
        shrink(target)
        out = assemble()
        text = compact_json(out)
        if len(text) <= cap:
            return out, text, True
        target = max(target - (len(text) - cap) - 32, 120)

    # Nothing left to cut structurally: fall back to an explicit, bounded preview. The cap always holds.
    preview_len = max(cap - 400, 0)
    out = {"truncated": True, "total_chars": total, "next_offset": preview_len, "hint": hint,
           "preview": compact_json(data)[:preview_len]}
    return out, compact_json(out), True


def _cap_text(text: str, cap: int) -> str:
    if cap <= 0 or len(text) <= cap:
        return text
    keep = max(cap - 160, _MIN_KEEP)
    return text[:keep] + f"\n...[truncated: total_chars={len(text)}, shown={keep}, next_offset={keep}; narrow the request or raise server.max_result_chars]"


def finalize(raw: Any, cap: int = DEFAULT_MAX_RESULT_CHARS, structured: bool = False) -> Any:
    """Convert a raw tool return value into the slim wire result (or pass it through)."""
    if _is_passthrough(raw):
        return raw
    from fastmcp.tools import ToolResult
    from mcp.types import TextContent

    if isinstance(raw, str):
        return ToolResult(content=[TextContent(type="text", text=_cap_text(raw, cap))])
    if raw is None:
        return ToolResult(content=[TextContent(type="text", text="null")])
    try:
        data = prune(_jsonable(raw))
    except Exception:
        return ToolResult(content=[TextContent(type="text", text=_cap_text(str(raw), cap))])
    data, text, _truncated = truncate_to_cap(data, cap)
    return ToolResult(
        content=[TextContent(type="text", text=text)],
        structured_content=data if (structured and isinstance(data, dict)) else None,
    )


def wrap_tool(fn: Any, settings: Any) -> Any:
    """Wrap a tool function so its return value goes through ``finalize``.

    ``settings`` is a zero-arg callable returning ``(max_result_chars, structured_content)``.
    The wrapper keeps the original signature (``functools.wraps``) so FastMCP builds the same input schema.
    """
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def async_wrapper(*args, **kwargs):
            cap, structured = settings()
            return finalize(await fn(*args, **kwargs), cap, structured)

        return async_wrapper

    @functools.wraps(fn)
    def sync_wrapper(*args, **kwargs):
        cap, structured = settings()
        return finalize(fn(*args, **kwargs), cap, structured)

    return sync_wrapper
