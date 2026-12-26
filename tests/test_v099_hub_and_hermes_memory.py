"""Tests for Defrostr v0.9.9-beta: Hub MCP listing mode, Hermes-style core memory,
progressive-disclosure SKILL.md library, and atomic multi-harness taskboard lifecycle."""

import asyncio
import copy
import json
import sys
import threading
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parent.parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import config  # noqa: E402
import server  # noqa: E402
from modules import cockpit_bridge as cb  # noqa: E402
from modules import memory  # noqa: E402
from modules import skills_store  # noqa: E402
from modules import tasks_kanban as kanban  # noqa: E402


@pytest.fixture()
def isolated_hub(tmp_path, monkeypatch):
    cfg = copy.deepcopy(config.DEFAULT_CONFIG)
    cfg["server"]["api_token"] = "mc_hub_beta_token_1234567890"
    cfg["server"]["tool_profile"] = "all"
    cfg["server"]["tool_listing"] = "hub"
    cfg["server"]["hub_include_shell"] = True
    cfg["server"]["tool_allowlist"] = None
    cfg["modules"]["shell_processes"]["enabled"] = True
    cfg["modules"]["memory"]["enabled"] = True
    cfg["modules"]["memory"]["user_char_limit"] = 1375
    cfg["modules"]["memory"]["memory_char_limit"] = 2200
    cfg["modules"]["skills"]["enabled"] = True
    cfg["modules"]["skills"]["mirror_markdown"] = True
    cfg["modules"]["tasks_kanban"]["enabled"] = True

    monkeypatch.setattr(memory, "DB_PATH", tmp_path / "memory.db")
    monkeypatch.setattr(memory, "CORE_MEMORY_DIR", tmp_path / "data" / "memory")
    memory._schema_ready_paths.discard(str(tmp_path / "memory.db"))

    monkeypatch.setattr(skills_store, "DB_PATH", tmp_path / "memory.db")
    monkeypatch.setattr(skills_store, "SKILLS_DIR", tmp_path / "data" / "skills")
    skills_store._schema_ready_paths.discard(str(tmp_path / "memory.db"))

    monkeypatch.setattr(kanban, "DB_PATH", tmp_path / "tasks.db")
    kanban._schema_ready_paths.discard(str(tmp_path / "tasks.db"))

    monkeypatch.setattr(server, "load_config", lambda: cfg)
    monkeypatch.setattr(config, "load_config", lambda: cfg)
    server.register_active_tools()
    yield cfg, tmp_path


def _ser_tool(t):
    if hasattr(t, "to_mcp_tool"):
        return t.to_mcp_tool().model_dump(mode="json", by_alias=True, exclude_none=True)
    return {"name": t.name, "description": t.description, "inputSchema": t.parameters}


# ---------------------------------------------------------------------------
# Hub MCP listing mode & token budget
# ---------------------------------------------------------------------------

def test_hub_mode_advertises_lean_tool_set_with_and_without_shell(isolated_hub):
    cfg, _ = isolated_hub

    tools_with_shell = asyncio.run(server.mcp.list_tools())
    names_with = {t.name for t in tools_with_shell}
    assert names_with == {
        "task_board", "knowledge_hub", "defroster_catalog", "defroster_execute_tool", "powershell_exec",
    }
    raw_bytes = len(json.dumps([_ser_tool(t) for t in tools_with_shell], separators=(",", ":")).encode("utf-8"))
    est_tokens = round(raw_bytes / 4)
    print(f"[hub budget] with shell (5 tools): {raw_bytes} B (~{est_tokens} tok)")
    assert est_tokens < 1000

    # Without shell popup
    cfg["server"]["hub_include_shell"] = False
    tools_no_shell = asyncio.run(server.mcp.list_tools())
    names_no = {t.name for t in tools_no_shell}
    assert names_no == {"task_board", "knowledge_hub", "defroster_catalog", "defroster_execute_tool"}

    # Even under mammouth_safe, hub mode must still expose task_board + knowledge_hub.
    cfg["server"]["tool_profile"] = "mammouth_safe"
    tools_safe = asyncio.run(server.mcp.list_tools())
    assert {"task_board", "knowledge_hub", "defroster_catalog", "defroster_execute_tool"} <= {t.name for t in tools_safe}


def test_compact_mode_hides_knowledge_hub_to_preserve_legacy_count(isolated_hub):
    cfg, _ = isolated_hub
    cfg["server"]["tool_listing"] = "compact"
    tools = asyncio.run(server.mcp.list_tools())
    assert "knowledge_hub" not in {t.name for t in tools}


# ---------------------------------------------------------------------------
# Hermes-style bounded Core Memory (USER.md & MEMORY.md)
# ---------------------------------------------------------------------------

def test_core_memory_enforces_hard_char_limits_without_truncating(isolated_hub):
    _, tmp_path = isolated_hub
    # Append and read
    r1 = memory.core_memory_update("user", "Prefers concise German answers", mode="append")
    assert r1["status"] == "saved"
    assert r1["chars"] <= 1375
    r2 = memory.core_memory_update("memory", "Repo lives at C:/Projects/Defrostr", mode="append")
    assert r2["status"] == "saved"
    snap = memory.core_memory_read("both")
    assert "German answers" in snap["user"]
    assert "Defrostr" in snap["memory"]
    assert (tmp_path / "data" / "memory" / "USER.md").is_file()
    assert (tmp_path / "data" / "memory" / "MEMORY.md").is_file()

    # Over-limit write MUST fail closed and keep previous text intact.
    over = memory.core_memory_update("user", "x" * 1376, mode="replace")
    assert over["status"] == "error"
    assert "nothing was truncated" in over["error"].lower()
    assert "German answers" in memory.core_memory_read("user")["content"]

    over_mem = memory.core_memory_update("memory", "y" * 2201, mode="replace")
    assert over_mem["status"] == "error"
    assert "Defrostr" in memory.core_memory_read("memory")["content"]

    # Remove line
    rem = memory.core_memory_update("user", "german answers", mode="remove_line")
    assert rem["status"] == "saved"
    assert memory.core_memory_read("user")["content"] == ""


# ---------------------------------------------------------------------------
# Hermes-style Skills store (Level 0/1/2 + SKILL.md mirror + outcomes)
# ---------------------------------------------------------------------------

def test_skills_store_progressive_disclosure_mirror_and_outcomes(isolated_hub):
    _, tmp_path = isolated_hub
    saved = skills_store.skill_save(
        name="Blender Headless Render",
        description="Run Cycles GPU renders without hanging on AMD HIP.",
        body="# Steps\n1. Run blender -b\n2. Check VRAM release.",
        tags="blender,gpu,render",
        triggers="blender,cycles,render",
        source_agent="gemini_web",
    )
    assert saved["status"] == "saved"
    assert saved["slug"] == "blender-headless-render"
    assert saved["version"] == 1
    md = tmp_path / "data" / "skills" / "blender-headless-render" / "SKILL.md"
    assert md.is_file()
    md_text = md.read_text(encoding="utf-8")
    assert 'name: "Blender Headless Render"' in md_text
    assert "1. Run blender -b" in md_text

    # Level 0 stays compact (no body!)
    idx = skills_store.skill_list(query="blender")
    assert len(idx) == 1
    assert idx[0]["slug"] == "blender-headless-render"
    assert "body" not in idx[0]

    # Level 1 returns full procedure + reference list
    ref_dir = tmp_path / "data" / "skills" / "blender-headless-render" / "references"
    ref_dir.mkdir(parents=True, exist_ok=True)
    (ref_dir / "hip_notes.md").write_text("AMD HIP flags", encoding="utf-8")
    full = skills_store.skill_get("blender-headless-render")
    assert "1. Run blender -b" in full["body"]
    assert full["references"] == ["hip_notes.md"]

    # Outcome tracking + lesson + version bump on update
    out = skills_store.skill_record_outcome("blender-headless-render", "success", lesson="Wait 3s for VRAM release.", agent="hermes")
    assert out["use_count"] == 1 and out["success_count"] == 1
    assert "Wait 3s" in out["last_lesson"]
    assert "Wait 3s" in md.read_text(encoding="utf-8")

    upd = skills_store.skill_save(
        name="Blender Headless Render",
        description="Updated Cycles GPU procedure.",
        body="# Steps\n1. Wait 3s\n2. Run blender -b",
        slug="blender-headless-render",
    )
    assert upd["version"] == 2

    # Delete removes DB row & mirrored folder
    deleted = skills_store.skill_delete("blender-headless-render")
    assert deleted["status"] == "deleted"
    assert not md.exists()
    assert skills_store.skill_list() == []


# ---------------------------------------------------------------------------
# knowledge_hub MCP tool + atomic multi-harness task_board
# ---------------------------------------------------------------------------

def test_knowledge_hub_and_atomic_task_board_brief_flow(isolated_hub):
    # Save core memory + archive + skill through knowledge_hub
    assert server.knowledge_hub(action="core_update", slot="user", mode="append", content="Speaks German")["status"] == "saved"
    assert "Successfully saved memory" in server.knowledge_hub(action="memory_save", key="pc_gpu", content="RX 9070 XT")
    sk = server.knowledge_hub(
        action="skill_save",
        name="UE Build Fix",
        description="Fix Unreal 5.9 build errors cleanly.",
        content="Run UnrealBuildTool with clean cache.",
        tags="ue5,build",
        agent="buffy",
    )
    assert sk["status"] == "saved"

    # Create task & test concurrent claim atomicity
    card = kanban.task_board(action="create", title="Fix roof shader", description="UE 5.9 roof material", owner="hermes")
    tid = card["id"]
    results = []
    barrier = threading.Barrier(4)

    def _claim(who):
        barrier.wait()
        results.append((who, kanban.task_board(action="claim", task_id=tid, owner=who)))

    threads = [threading.Thread(target=_claim, args=(f"agent-{i}",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    winners = [who for who, res in results if "error" not in res]
    assert len(winners) == 1
    winner = winners[0]

    # Heartbeat via task_record_tool_call & defroster_execute_tool
    res = asyncio.run(server.defroster_execute_tool("defroster_catalog", {"category": "memory"}, task_id=tid))
    assert res["status"] == "success"
    assert kanban.task_get(tid)["tool_calls"] == 1

    # One-shot brief returns open tasks + core memory + Level 0 skills
    brief = kanban.task_board(action="brief", query="UE build", owner=winner)
    assert brief["open_count"] >= 1
    assert "Speaks German" in brief["core_memory"]["user"]
    assert any(s["slug"] == "ue-build-fix" for s in brief["skills_index"])

    # Block then complete with skills_used
    blk = kanban.task_board(action="block", task_id=tid, result_summary="Needs approval", owner=winner)
    assert blk["status"] == "blocked"
    done = kanban.task_board(action="complete", task_id=tid, result_summary="Fixed shader", artifact_path="Roof.uasset", skills_used="ue-build-fix", owner=winner)
    assert done["status"] == "done"
    assert done["skills_used"] == "ue-build-fix"
    assert done["artifact_path"] == "Roof.uasset"


def test_cockpit_ui_and_bridge_wire_hub_core_memory_and_skills():
    app_js = (SRC_DIR / "assets" / "cockpit_ui" / "app.js").read_text(encoding="utf-8")
    bridge_src = (SRC_DIR / "modules" / "cockpit_bridge.py").read_text(encoding="utf-8")
    for marker in ("renderSkillsSub", "core-mem-save", "skill-save", "set-listing", "USER.md", "MEMORY.md", "skills-open-folder"):
        assert marker in app_js, marker
    for marker in ('"set_tool_listing"', '"core_memory_save"', '"skill_save"', '"skill_delete"', '"skills_open_folder"', '"core_memory"', '"skills"'):
        assert marker in bridge_src, marker
