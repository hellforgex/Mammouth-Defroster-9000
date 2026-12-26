"""Defrostr - Hermes-style persistent procedural Skills store.

Stores skills atomically in `memory.db` (`skills` table) so multiple harnesses
(Gemini, Buffy, Hermes, Agent Zero, ChatGPT, Claude, Qwen) can safely learn,
query, and refine shared procedures concurrently, while mirroring readable
`SKILL.md` files (YAML frontmatter + Markdown body) under `data/skills/<slug>/`.

Progressive disclosure levels:
  - Level 0 (`skill_list`): compact index (`slug`, `name`, 1-line `description`, stats)
  - Level 1 (`skill_get`): full `SKILL.md` body + metadata + `last_lesson`
  - Level 2 (`references`): filenames under `data/skills/<slug>/references/`
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import sqlite3
import sys
import threading
from collections.abc import Callable
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("skills_store")

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent.resolve()
else:
    BASE_DIR = Path(__file__).parent.parent.resolve()

DB_PATH = BASE_DIR / "memory.db"
SKILLS_DIR = BASE_DIR / "data" / "skills"

MAX_SLUG_LENGTH = 80
MAX_NAME_LENGTH = 128
MAX_DESC_LENGTH = 240
MAX_TAGS_LENGTH = 256
MAX_TRIGGERS_LENGTH = 256
MAX_BODY_LENGTH = 65536
MAX_LESSON_LENGTH = 1024

_schema_ready_paths: set[str] = set()
_schema_lock = threading.Lock()
_listeners: list[Callable[[], None]] = []
_listeners_lock = threading.Lock()


def register_listener(callback: Callable[[], None]) -> None:
    with _listeners_lock:
        if callback not in _listeners:
            _listeners.append(callback)


def unregister_listener(callback: Callable[[], None]) -> None:
    with _listeners_lock:
        if callback in _listeners:
            _listeners.remove(callback)


def notify_changed() -> None:
    with _listeners_lock:
        callbacks = list(_listeners)
    for cb in callbacks:
        try:
            cb()
        except Exception as exc:
            logger.debug("Skills listener error: %s", exc)


def _skills_config() -> dict[str, Any]:
    try:
        from config import load_config

        cfg = load_config()
        section = (cfg.get("modules") or {}).get("skills")
        return section if isinstance(section, dict) else {}
    except Exception:
        return {}


def resolve_skills_dir() -> Path:
    if SKILLS_DIR != BASE_DIR / "data" / "skills":
        return Path(SKILLS_DIR).resolve()
    raw = str(_skills_config().get("dir") or "").strip()
    if raw:
        p = Path(raw)
        return p.resolve() if p.is_absolute() else (BASE_DIR / p).resolve()
    return SKILLS_DIR.resolve()


def _mirror_enabled() -> bool:
    return bool(_skills_config().get("mirror_markdown", True))


def slugify_skill(raw: str) -> str:
    text = str(raw or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:MAX_SLUG_LENGTH]


def _clean_line(value: Any, max_len: int) -> str:
    text = " ".join(str(value or "").replace("\x00", "").split())
    if len(text) > max_len:
        return text[: max(1, max_len - 1)].rstrip() + "…"
    return text


def _get_db() -> sqlite3.Connection:
    db_file = Path(DB_PATH)
    db_key = str(db_file)
    needs_schema = (
        db_key not in _schema_ready_paths
        or not db_file.exists()
        or db_file.stat().st_size == 0
    )
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    if needs_schema:
        with _schema_lock:
            needs_locked = (
                db_key not in _schema_ready_paths
                or not db_file.exists()
                or db_file.stat().st_size == 0
            )
            if needs_locked:
                with conn:
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS skills (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            slug TEXT UNIQUE NOT NULL,
                            name TEXT NOT NULL,
                            description TEXT NOT NULL,
                            tags TEXT DEFAULT '',
                            triggers TEXT DEFAULT '',
                            body TEXT NOT NULL,
                            source_agent TEXT DEFAULT '',
                            version INTEGER DEFAULT 1,
                            use_count INTEGER DEFAULT 0,
                            success_count INTEGER DEFAULT 0,
                            fail_count INTEGER DEFAULT 0,
                            last_lesson TEXT DEFAULT '',
                            last_used_at TEXT DEFAULT '',
                            created_at TEXT NOT NULL,
                            updated_at TEXT NOT NULL
                        )
                    """)
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_skills_slug ON skills(slug)")
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_skills_updated ON skills(updated_at)")
                _schema_ready_paths.add(db_key)
    return conn


def _skill_folder(slug: str) -> Path:
    root = resolve_skills_dir()
    safe_slug = slugify_skill(slug)
    if not safe_slug:
        raise ValueError("Invalid skill slug.")
    folder = (root / safe_slug).resolve()
    try:
        folder.relative_to(root)
    except ValueError as exc:
        raise ValueError("Skill path escapes skills directory.") from exc
    return folder


def _yaml_scalar(value: str) -> str:
    clean = str(value or "").replace("\r", " ").replace("\n", " ").strip()
    escaped = clean.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _write_skill_markdown(row: dict[str, Any]) -> str:
    if not _mirror_enabled():
        return ""
    try:
        folder = _skill_folder(row["slug"])
        folder.mkdir(parents=True, exist_ok=True)
        md_path = folder / "SKILL.md"
        lines = [
            "---",
            f"name: {_yaml_scalar(row['name'])}",
            f"slug: {_yaml_scalar(row['slug'])}",
            f"description: {_yaml_scalar(row['description'])}",
            f"tags: {_yaml_scalar(row.get('tags') or '')}",
            f"triggers: {_yaml_scalar(row.get('triggers') or '')}",
            f"version: {int(row.get('version') or 1)}",
            f"source_agent: {_yaml_scalar(row.get('source_agent') or '')}",
            f"use_count: {int(row.get('use_count') or 0)}",
            f"success_count: {int(row.get('success_count') or 0)}",
            f"fail_count: {int(row.get('fail_count') or 0)}",
            f"updated_at: {_yaml_scalar(row.get('updated_at') or '')}",
            "---",
            "",
            str(row.get("body") or "").strip(),
            "",
        ]
        lesson = str(row.get("last_lesson") or "").strip()
        if lesson:
            lines.extend(["## Latest Lesson", "", lesson, ""])
        content = "\n".join(lines)
        tmp = folder / f".SKILL.md.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, md_path)
        return str(md_path)
    except Exception as exc:
        logger.debug("Could not mirror SKILL.md for %s: %s", row.get("slug"), exc)
        return ""


def _list_references(slug: str) -> list[str]:
    try:
        ref_dir = _skill_folder(slug) / "references"
        if not ref_dir.is_dir():
            return []
        return sorted(p.name for p in ref_dir.iterdir() if p.is_file())[:20]
    except Exception:
        return []


def _format_level0(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    uses = int(d.get("use_count") or 0)
    succ = int(d.get("success_count") or 0)
    out: dict[str, Any] = {
        "slug": d["slug"],
        "name": d["name"],
        "description": _clean_line(d.get("description") or "", 140),
        "version": int(d.get("version") or 1),
    }
    tags = str(d.get("tags") or "").strip()
    if tags:
        out["tags"] = tags
    if uses > 0:
        out["uses"] = uses
        out["success_rate"] = f"{int(round((succ / uses) * 100))}%"
    return out


def skill_list(query: str = "", tag: str = "", limit: int = 30) -> list[dict[str, Any]]:
    """Level 0 compact skill index for progressive disclosure."""
    clean_limit = max(1, min(int(limit or 30), 100))
    clean_q = str(query or "").strip()[:128]
    clean_tag = str(tag or "").strip()[:64]
    clauses: list[str] = []
    params: list[Any] = []
    if clean_q:
        like = f"%{clean_q}%"
        clauses.append("(slug LIKE ? OR name LIKE ? OR description LIKE ? OR tags LIKE ? OR triggers LIKE ? OR body LIKE ?)")
        params.extend([like, like, like, like, like, like])
    if clean_tag:
        clauses.append("LOWER(tags) LIKE ?")
        params.append(f"%{clean_tag.lower()}%")
    sql = "SELECT * FROM skills"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY use_count DESC, updated_at DESC LIMIT ?"
    params.append(clean_limit)
    with closing(_get_db()) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_format_level0(r) for r in rows]


def skill_get_all(limit: int = 200) -> list[dict[str, Any]]:
    """Full skill rows for Cockpit UI management."""
    clean_limit = max(1, min(int(limit or 200), 500))
    with closing(_get_db()) as conn:
        rows = conn.execute(
            "SELECT * FROM skills ORDER BY use_count DESC, updated_at DESC LIMIT ?",
            (clean_limit,),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        d["body_chars"] = len(str(d.get("body") or ""))
        d["references"] = _list_references(d["slug"])
        out.append(d)
    return out


def skill_match(query: str = "", limit: int = 8) -> list[dict[str, Any]]:
    """Compact Level 0 matches for `task_board(action='brief')`."""
    clean_limit = max(1, min(int(limit or 8), 25))
    q = str(query or "").strip()
    if not q:
        return skill_list(limit=clean_limit)
    tokens = [t for t in re.split(r"[\s,;/]+", q.lower()) if len(t) >= 2][:6]
    if not tokens:
        return skill_list(limit=clean_limit)
    with closing(_get_db()) as conn:
        rows = conn.execute("SELECT * FROM skills ORDER BY use_count DESC, updated_at DESC LIMIT 200").fetchall()
    scored: list[tuple[int, sqlite3.Row]] = []
    for r in rows:
        hay = f"{r['slug']} {r['name']} {r['description']} {r['tags']} {r['triggers']}".lower()
        body_low = str(r["body"] or "").lower()
        score = sum(3 if tok in hay else (1 if tok in body_low else 0) for tok in tokens)
        if score > 0:
            scored.append((score, r))
    scored.sort(key=lambda item: (-item[0], -int(item[1]["use_count"] or 0), item[1]["updated_at"]))
    picked = [r for _, r in scored[:clean_limit]]
    if not picked:
        return skill_list(limit=min(clean_limit, 5))
    return [_format_level0(r) for r in picked]


def skill_get(slug: str) -> dict[str, Any]:
    """Level 1 full skill content (plus Level 2 reference filenames)."""
    clean_slug = slugify_skill(slug)
    if not clean_slug:
        return {"error": "Skill slug is required."}
    with closing(_get_db()) as conn:
        row = conn.execute("SELECT * FROM skills WHERE slug = ?", (clean_slug,)).fetchone()
    if row is None:
        return {"error": f"Skill '{clean_slug}' not found."}
    out = dict(row)
    out["references"] = _list_references(clean_slug)
    try:
        md_path = _skill_folder(clean_slug) / "SKILL.md"
        if md_path.is_file():
            out["markdown_path"] = str(md_path)
    except Exception:
        pass
    return out


def skill_save(
    name: str,
    description: str,
    body: str,
    *,
    slug: str = "",
    tags: str = "",
    triggers: str = "",
    source_agent: str = "",
) -> dict[str, Any]:
    """Create or update a reusable Hermes-style skill atomically (increments version on update)."""
    clean_name = _clean_line(name, MAX_NAME_LENGTH)
    clean_slug = slugify_skill(slug or clean_name)
    if not clean_slug:
        return {"error": "Skill name or slug cannot be empty."}
    if not clean_name:
        clean_name = clean_slug.replace("-", " ").title()
    clean_desc = _clean_line(description, MAX_DESC_LENGTH)
    if not clean_desc:
        return {"error": "Skill description is required (used for Level 0 progressive-disclosure index)."}
    clean_body = str(body or "").strip()[:MAX_BODY_LENGTH]
    if not clean_body:
        return {"error": "Skill body cannot be empty."}
    clean_tags = _clean_line(tags, MAX_TAGS_LENGTH)
    clean_triggers = _clean_line(triggers, MAX_TRIGGERS_LENGTH)
    clean_agent = _clean_line(source_agent, 64)
    now = datetime.now().isoformat()

    with closing(_get_db()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM skills WHERE slug = ?", (clean_slug,)).fetchone()
        if existing is not None:
            next_version = int(existing["version"] or 1) + 1
            conn.execute(
                """
                UPDATE skills
                SET name = ?, description = ?, tags = ?, triggers = ?, body = ?,
                    source_agent = ?, version = ?, updated_at = ?
                WHERE slug = ?
                """,
                (
                    clean_name,
                    clean_desc,
                    clean_tags or existing["tags"],
                    clean_triggers or existing["triggers"],
                    clean_body,
                    clean_agent or existing["source_agent"],
                    next_version,
                    now,
                    clean_slug,
                ),
            )
        else:
            conn.execute(
                """
                INSERT INTO skills (slug, name, description, tags, triggers, body, source_agent, version, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (clean_slug, clean_name, clean_desc, clean_tags, clean_triggers, clean_body, clean_agent, now, now),
            )
        row = dict(conn.execute("SELECT * FROM skills WHERE slug = ?", (clean_slug,)).fetchone())

    md_path = _write_skill_markdown(row)
    notify_changed()
    return {
        "status": "saved",
        "slug": row["slug"],
        "name": row["name"],
        "version": row["version"],
        "markdown_path": md_path,
    }


def skill_record_outcome(
    slug: str,
    outcome: str = "success",
    *,
    lesson: str = "",
    agent: str = "",
) -> dict[str, Any]:
    """Record skill usage outcome and optional compact lesson (self-improvement loop)."""
    clean_slug = slugify_skill(slug)
    if not clean_slug:
        return {"error": "Skill slug is required."}
    clean_out = str(outcome or "success").strip().lower()
    is_success = clean_out in ("success", "ok", "done", "pass", "passed", "true")
    clean_lesson = _clean_line(lesson, MAX_LESSON_LENGTH)
    clean_agent = _clean_line(agent, 64)
    now = datetime.now().isoformat()

    with closing(_get_db()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT * FROM skills WHERE slug = ?", (clean_slug,)).fetchone()
        if existing is None:
            return {"error": f"Skill '{clean_slug}' not found."}
        uses = int(existing["use_count"] or 0) + 1
        succ = int(existing["success_count"] or 0) + (1 if is_success else 0)
        fail = int(existing["fail_count"] or 0) + (0 if is_success else 1)
        next_lesson = clean_lesson or str(existing["last_lesson"] or "")
        next_agent = clean_agent or str(existing["source_agent"] or "")
        conn.execute(
            """
            UPDATE skills
            SET use_count = ?, success_count = ?, fail_count = ?,
                last_lesson = ?, source_agent = ?, last_used_at = ?, updated_at = ?
            WHERE slug = ?
            """,
            (uses, succ, fail, next_lesson, next_agent, now, now, clean_slug),
        )
        row = dict(conn.execute("SELECT * FROM skills WHERE slug = ?", (clean_slug,)).fetchone())

    _write_skill_markdown(row)
    notify_changed()
    return {
        "status": "recorded",
        "slug": row["slug"],
        "use_count": row["use_count"],
        "success_count": row["success_count"],
        "fail_count": row["fail_count"],
        "last_lesson": row["last_lesson"],
    }


def skill_delete(slug: str) -> dict[str, Any]:
    clean_slug = slugify_skill(slug)
    if not clean_slug:
        return {"error": "Skill slug is required."}
    with closing(_get_db()) as conn, conn:
        cursor = conn.execute("DELETE FROM skills WHERE slug = ?", (clean_slug,))
        deleted = cursor.rowcount > 0
    if deleted and _mirror_enabled():
        try:
            folder = _skill_folder(clean_slug)
            if folder.is_dir():
                shutil.rmtree(folder)
        except Exception as exc:
            logger.debug("Could not remove mirrored skill folder %s: %s", clean_slug, exc)
    if deleted:
        notify_changed()
        return {"status": "deleted", "slug": clean_slug}
    return {"error": f"Skill '{clean_slug}' not found."}


def skills_stats() -> dict[str, Any]:
    with closing(_get_db()) as conn:
        row = conn.execute(
            "SELECT count(*), coalesce(sum(use_count), 0), coalesce(sum(success_count), 0), coalesce(sum(fail_count), 0) FROM skills"
        ).fetchone()
    return {
        "total": int(row[0] or 0) if row else 0,
        "uses": int(row[1] or 0) if row else 0,
        "successes": int(row[2] or 0) if row else 0,
        "failures": int(row[3] or 0) if row else 0,
        "dir": str(resolve_skills_dir()),
    }
