import logging
import sys
import threading
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

logger = logging.getLogger("tasks_kanban")

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent.resolve()
else:
    BASE_DIR = Path(__file__).parent.parent.resolve()

DB_PATH = BASE_DIR / "tasks.db"

MAX_TITLE_LENGTH = 256
MAX_DESC_LENGTH = 65536  # 64 KB
MAX_SUMMARY_LENGTH = 320
MAX_CHAT_STORED_CHARS = 16384
VALID_STATUSES = {"todo", "in_progress", "done", "blocked"}
VALID_PRIORITIES = {"low", "medium", "high", "urgent"}

_schema_ready_paths = set()  # DB files whose schema was created in this process
_schema_lock = threading.Lock()
_listeners: list[Callable[[], None]] = []
_listeners_lock = threading.Lock()


def register_listener(callback: Callable[[], None]) -> None:
    """Register a callback notified whenever Kanban tasks change."""
    with _listeners_lock:
        if callback not in _listeners:
            _listeners.append(callback)


def unregister_listener(callback: Callable[[], None]) -> None:
    """Unregister a previously registered Kanban listener."""
    with _listeners_lock:
        if callback in _listeners:
            _listeners.remove(callback)


def notify_changed() -> None:
    """Safely notify all registered Kanban listeners."""
    with _listeners_lock:
        callbacks = list(_listeners)
    for cb in callbacks:
        try:
            cb()
        except Exception as exc:
            logger.debug("Kanban listener error: %s", exc)


def _get_db():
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
        # Schema DDL + commit only once per DB file and process instead of on every call
        with _schema_lock:
            needs_schema_locked = (
                db_key not in _schema_ready_paths
                or not db_file.exists()
                or db_file.stat().st_size == 0
            )
            if needs_schema_locked:
                with conn:
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS tasks (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            title TEXT NOT NULL,
                            description TEXT DEFAULT '',
                            status TEXT DEFAULT 'todo',
                            priority TEXT DEFAULT 'medium',
                            source TEXT DEFAULT 'manual',
                            target TEXT DEFAULT '',
                            request_id TEXT DEFAULT '',
                            result_summary TEXT DEFAULT '',
                            artifact_path TEXT DEFAULT '',
                            created_at TEXT NOT NULL,
                            updated_at TEXT NOT NULL
                        )
                    """)
                    cols = {row[1] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
                    for col_name, col_def in (
                        ("source", "TEXT DEFAULT 'manual'"),
                        ("target", "TEXT DEFAULT ''"),
                        ("request_id", "TEXT DEFAULT ''"),
                        ("result_summary", "TEXT DEFAULT ''"),
                        ("artifact_path", "TEXT DEFAULT ''"),
                    ):
                        if col_name not in cols:
                            conn.execute(f"ALTER TABLE tasks ADD COLUMN {col_name} {col_def}")
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status)")
                    conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_request_id ON tasks(request_id)")
                _schema_ready_paths.add(db_key)
    return conn


def _clean_single_line(value: Any, max_len: int) -> str:
    text = " ".join(str(value or "").replace("\x00", "").split())
    if len(text) > max_len:
        return text[: max(1, max_len - 1)].rstrip() + "…"
    return text


def _format_target_label(target: str) -> str:
    raw = str(target or "").strip().lower()
    if not raw:
        return "Chat"
    mapping = {
        "chatgpt_web": "ChatGPT",
        "claude_web": "Claude",
        "gemini_web": "Gemini",
        "mammouth_web": "Mammouth",
        "agent_web": "Agent Hub",
        "powershell": "PowerShell",
        "mammouth_code": "Mammouth Code",
        "claude_code": "Claude Code",
        "notification": "Alert",
    }
    if raw in mapping:
        return mapping[raw]
    if raw.startswith("agent_web:"):
        return f"Agent:{raw.split(':', 1)[1]}"
    return target.strip()


def _make_chat_task_title(target: str, prompt: str, explicit_title: str = "") -> str:
    label = _format_target_label(target)
    base = _clean_single_line(explicit_title, 120) if str(explicit_title or "").strip() else _clean_single_line(prompt, 84)
    if not base:
        base = "Chat task"
    prefix = f"[{label}] "
    if base.lower().startswith(prefix.lower()):
        return base[:MAX_TITLE_LENGTH]
    return f"{prefix}{base}"[:MAX_TITLE_LENGTH]


def task_create(
    title: str,
    description: str = "",
    priority: str = "medium",
    *,
    status: str = "todo",
    source: str = "manual",
    target: str = "",
    request_id: str = "",
    result_summary: str = "",
    artifact_path: str = "",
) -> dict[str, Any]:
    """Create a new task in the persistent todo/Kanban board.

    Args:
        title: Short actionable title of the task (max 256 chars).
        description: Detailed instructions or subtasks (max 64 KB).
        priority: 'low', 'medium', 'high', 'urgent'.
    """
    clean_title = str(title).strip()[:MAX_TITLE_LENGTH]
    if not clean_title:
        return {"error": "Task title cannot be empty."}

    clean_desc = str(description).strip()[:MAX_DESC_LENGTH]
    clean_prio = str(priority).lower().strip()
    if clean_prio not in VALID_PRIORITIES:
        clean_prio = "medium"
    clean_status = str(status or "todo").lower().strip()
    if clean_status not in VALID_STATUSES:
        clean_status = "todo"
    clean_source = str(source or "manual").strip()[:64] or "manual"
    clean_target = str(target or "").strip()[:128]
    clean_req_id = str(request_id or "").strip()[:128]
    clean_summary = str(result_summary or "").strip()[:MAX_SUMMARY_LENGTH]
    clean_artifact = str(artifact_path or "").strip()[:512]

    now = datetime.now().isoformat()
    with closing(_get_db()) as conn:
        with conn:
            cursor = conn.execute("""
                INSERT INTO tasks (title, description, status, priority, source, target, request_id, result_summary, artifact_path, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                clean_title,
                clean_desc,
                clean_status,
                clean_prio,
                clean_source,
                clean_target,
                clean_req_id,
                clean_summary,
                clean_artifact,
                now,
                now,
            ))
            task_id = cursor.lastrowid
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    notify_changed()
    return dict(row) if row is not None else {
        "id": task_id,
        "title": clean_title,
        "description": clean_desc,
        "status": clean_status,
        "priority": clean_prio,
        "source": clean_source,
        "target": clean_target,
        "request_id": clean_req_id,
        "result_summary": clean_summary,
        "artifact_path": clean_artifact,
        "created_at": now,
        "updated_at": now,
    }


def task_get(task_id: int | None = None, id: int | None = None) -> dict[str, Any]:
    """Fetch a single full Kanban task record by ID."""
    effective_id = task_id if task_id is not None else id
    if effective_id is None:
        return {"error": "task_id (or id) parameter is required."}
    try:
        tid = int(effective_id)
    except (TypeError, ValueError):
        return {"error": f"Invalid task_id '{effective_id}'."}
    with closing(_get_db()) as conn:
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (tid,)).fetchone()
    if row is None:
        return {"error": f"Task with ID {tid} not found."}
    return dict(row)


def task_update(
    task_id: int | None = None,
    status: str | None = None,
    title: str | None = None,
    description: str | None = None,
    priority: str | None = None,
    id: int | None = None,
    *,
    source: str | None = None,
    target: str | None = None,
    request_id: str | None = None,
    result_summary: str | None = None,
    artifact_path: str | None = None,
) -> dict[str, Any]:
    """Update task status ('todo', 'in_progress', 'done', 'blocked') or details."""
    updates = []
    params: list[Any] = []

    if status is not None:
        clean_st = str(status).lower().strip()
        if clean_st in VALID_STATUSES:
            updates.append("status = ?")
            params.append(clean_st)

    if title is not None:
        clean_title = str(title).strip()[:MAX_TITLE_LENGTH]
        if clean_title:
            updates.append("title = ?")
            params.append(clean_title)

    if description is not None:
        updates.append("description = ?")
        params.append(str(description).strip()[:MAX_DESC_LENGTH])

    if priority is not None:
        clean_prio = str(priority).lower().strip()
        if clean_prio in VALID_PRIORITIES:
            updates.append("priority = ?")
            params.append(clean_prio)

    if source is not None:
        updates.append("source = ?")
        params.append(str(source).strip()[:64] or "manual")

    if target is not None:
        updates.append("target = ?")
        params.append(str(target).strip()[:128])

    if request_id is not None:
        updates.append("request_id = ?")
        params.append(str(request_id).strip()[:128])

    if result_summary is not None:
        updates.append("result_summary = ?")
        params.append(str(result_summary).strip()[:MAX_SUMMARY_LENGTH])

    if artifact_path is not None:
        updates.append("artifact_path = ?")
        params.append(str(artifact_path).strip()[:512])

    effective_id = task_id if task_id is not None else id
    if effective_id is None:
        return {"error": "task_id (or id) parameter is required."}

    if not updates:
        return {"error": "No valid fields to update."}

    now = datetime.now().isoformat()
    updates.append("updated_at = ?")
    params.append(now)
    params.append(int(effective_id))

    with closing(_get_db()) as conn:
        with conn:
            cursor = conn.execute(f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?", params)
            updated = cursor.rowcount
        if updated == 0:
            return {"error": f"Task with ID {effective_id} not found."}
        row = conn.execute("SELECT * FROM tasks WHERE id = ?", (int(effective_id),)).fetchone()
    notify_changed()
    return dict(row)


def task_list(status: str | None = None, priority: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    """List persistent tasks filtered by status or priority."""
    with closing(_get_db()) as conn:
        cursor = conn.cursor()
        query = "SELECT * FROM tasks"
        conditions = []
        params: list[Any] = []

        if status and str(status).lower().strip() in VALID_STATUSES:
            conditions.append("status = ?")
            params.append(str(status).lower().strip())

        if priority and str(priority).lower().strip() in VALID_PRIORITIES:
            conditions.append("priority = ?")
            params.append(str(priority).lower().strip())

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        clean_limit = max(1, min(int(limit), 200))
        query += " ORDER BY CASE priority WHEN 'urgent' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END, updated_at DESC LIMIT ?"
        params.append(clean_limit)

        cursor.execute(query, params)
        rows = cursor.fetchall()
    return [dict(r) for r in rows]


def task_delete(task_id: int | None = None, id: int | None = None) -> str:
    """Delete a task from the persistent database."""
    effective_id = task_id if task_id is not None else id
    if effective_id is None:
        return "Error: task_id (or id) parameter is required."

    with closing(_get_db()) as conn:
        with conn:
            cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (int(effective_id),))
            deleted = cursor.rowcount > 0
    if deleted:
        notify_changed()
    return f"Successfully deleted task {effective_id}." if deleted else f"Task {effective_id} not found."


def record_chat_task_started(
    target: str,
    prompt: str,
    *,
    source: str = "tab_control",
    request_id: str = "",
    status: str = "in_progress",
    title: str = "",
    priority: str = "medium",
    artifact_path: str = "",
    result_summary: str = "",
) -> dict[str, Any]:
    """Create or update a Kanban task when Defrostr dispatches work to a chat window or runner."""
    clean_req_id = str(request_id or "").strip()[:128]
    clean_target = str(target or "").strip()[:128]
    clean_source = str(source or "tab_control").strip()[:64] or "tab_control"
    clean_status = str(status or "in_progress").lower().strip()
    if clean_status not in VALID_STATUSES:
        clean_status = "in_progress"
    clean_title = _make_chat_task_title(clean_target, prompt, title)
    clean_prompt = str(prompt or "").strip()[:MAX_CHAT_STORED_CHARS]
    clean_summary = _clean_single_line(result_summary, MAX_SUMMARY_LENGTH) if result_summary else ""
    now = datetime.now().isoformat()

    if clean_req_id:
        with closing(_get_db()) as conn:
            existing = conn.execute(
                "SELECT * FROM tasks WHERE request_id = ? ORDER BY id DESC LIMIT 1",
                (clean_req_id,),
            ).fetchone()
            if existing is not None:
                with conn:
                    conn.execute(
                        """
                        UPDATE tasks
                        SET status = ?, target = ?, source = ?, result_summary = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            clean_status,
                            clean_target or existing["target"],
                            clean_source,
                            clean_summary or existing["result_summary"],
                            now,
                            existing["id"],
                        ),
                    )
                row = conn.execute("SELECT * FROM tasks WHERE id = ?", (existing["id"],)).fetchone()
                notify_changed()
                return dict(row)

    return task_create(
        title=clean_title,
        description=clean_prompt,
        priority=priority,
        status=clean_status,
        source=clean_source,
        target=clean_target,
        request_id=clean_req_id,
        result_summary=clean_summary,
        artifact_path=artifact_path,
    )


def record_chat_task_finished(
    request_id: str = "",
    *,
    status: str = "done",
    target: str = "",
    prompt: str = "",
    answer_text: str = "",
    error_text: str = "",
    source: str = "tab_control",
    title: str = "",
    artifact_path: str = "",
) -> dict[str, Any]:
    """Mark a dispatched chat/runner task done or blocked and record a compact summary + stored output."""
    clean_req_id = str(request_id or "").strip()[:128]
    clean_status = str(status or "done").lower().strip()
    if clean_status not in VALID_STATUSES:
        clean_status = "done"
    clean_target = str(target or "").strip()[:128]
    clean_source = str(source or "tab_control").strip()[:64] or "tab_control"
    clean_answer = str(answer_text or "").strip()[:MAX_CHAT_STORED_CHARS]
    clean_error = str(error_text or "").strip()[:2048]
    outcome_raw = clean_answer if clean_status == "done" and clean_answer else (clean_error or clean_answer)
    clean_summary = _clean_single_line(outcome_raw, MAX_SUMMARY_LENGTH)
    clean_artifact = str(artifact_path or "").strip()[:512]
    now = datetime.now().isoformat()

    def _merge_description(base_prompt: str) -> str:
        base = str(base_prompt or "").strip()
        marker = "\n\n--- Output ---\n" if clean_status == "done" else "\n\n--- Error ---\n"
        if "\n\n--- Output ---\n" in base:
            base = base.split("\n\n--- Output ---\n", 1)[0].strip()
        if "\n\n--- Error ---\n" in base:
            base = base.split("\n\n--- Error ---\n", 1)[0].strip()
        payload = clean_answer if clean_status == "done" else clean_error
        if not payload:
            return base[:MAX_DESC_LENGTH]
        if base:
            return f"{base[:MAX_CHAT_STORED_CHARS]}{marker}{payload}"[:MAX_DESC_LENGTH]
        return payload[:MAX_DESC_LENGTH]

    if clean_req_id:
        with closing(_get_db()) as conn:
            existing = conn.execute(
                "SELECT * FROM tasks WHERE request_id = ? ORDER BY id DESC LIMIT 1",
                (clean_req_id,),
            ).fetchone()
            if existing is not None:
                merged_desc = _merge_description(existing["description"] or prompt)
                effective_target = clean_target or existing["target"]
                effective_artifact = clean_artifact or existing["artifact_path"]
                with conn:
                    conn.execute(
                        """
                        UPDATE tasks
                        SET status = ?, target = ?, description = ?, result_summary = ?, artifact_path = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            clean_status,
                            effective_target,
                            merged_desc,
                            clean_summary or existing["result_summary"],
                            effective_artifact,
                            now,
                            existing["id"],
                        ),
                    )
                row = conn.execute("SELECT * FROM tasks WHERE id = ?", (existing["id"],)).fetchone()
                notify_changed()
                return dict(row)

    clean_title = _make_chat_task_title(clean_target, prompt or outcome_raw, title)
    return task_create(
        title=clean_title,
        description=_merge_description(prompt),
        status=clean_status,
        source=clean_source,
        target=clean_target,
        request_id=clean_req_id,
        result_summary=clean_summary,
        artifact_path=clean_artifact,
    )


def _summarize_kanban_task(task: dict[str, Any]) -> dict[str, Any]:
    """Token-lean summary row for MCP task_board(action='list'); full details come from action='get'."""
    desc = str(task.get("description") or "").strip()
    res_sum = str(task.get("result_summary") or "").strip()
    out: dict[str, Any] = {
        "id": task.get("id"),
        "title": _clean_single_line(task.get("title"), 90),
        "status": task.get("status") or "todo",
        "priority": task.get("priority") or "medium",
        "updated_at": str(task.get("updated_at") or "")[:16],
    }
    src = str(task.get("source") or "").strip()
    if src and src != "manual":
        out["source"] = src
    tgt = str(task.get("target") or "").strip()
    if tgt:
        out["target"] = tgt
    art = str(task.get("artifact_path") or "").strip()
    if art:
        out["artifact_path"] = art
    if res_sum:
        out["result_summary"] = _clean_single_line(res_sum, 140)
    elif desc:
        out["summary"] = _clean_single_line(desc, 120)
    if len(desc) > 140:
        out["desc_chars"] = len(desc)
    return out


def _cleanup_cutoff(days: int, now: datetime | None) -> datetime:
    if type(days) is not int or not 1 <= days <= 36500:
        raise ValueError("Enter a whole number of days between 1 and 36500.")
    return (now if now is not None else datetime.now()) - timedelta(days=days)


def _is_older(timestamp: str, cutoff: datetime) -> bool:
    try:
        return datetime.fromisoformat(timestamp) < cutoff
    except (ValueError, TypeError):
        return False


def preview_completed_cleanup(days: int, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """List done cards last updated strictly before the retention cutoff."""
    cutoff = _cleanup_cutoff(days, now)
    with closing(_get_db()) as conn:
        rows = conn.execute("SELECT id, title, updated_at FROM tasks WHERE status = 'done' ORDER BY id")
        return [dict(row) for row in rows if _is_older(row['updated_at'], cutoff)]


def delete_previewed_completed(days: int, preview: list[dict[str, Any]], *, now: datetime | None = None) -> int:
    """Delete only confirmed preview rows still done, old, and unchanged."""
    cutoff = _cleanup_cutoff(days, now)
    with closing(_get_db()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        deleted = sum(
            conn.execute(
                "DELETE FROM tasks WHERE id = ? AND status = 'done' AND updated_at = ? AND title = ?",
                (row['id'], row['updated_at'], row['title']),
            ).rowcount
            for row in preview if _is_older(row['updated_at'], cutoff)
        )
    if deleted:
        notify_changed()
    return deleted


def format_handoff(task: dict[str, Any], *, include_description: bool = False) -> str:
    """Draft an editable local note without copying or sending it."""
    title = ' '.join(task['title'].split())[:MAX_TITLE_LENGTH]
    status = {
        'todo': "This is still open.",
        'in_progress': "Work has started, but it isn't finished yet.",
        'done': "This is marked as done.",
        'blocked': "This is currently blocked.",
    }.get(task.get('status'), "Please check its current status before continuing.")
    draft = f"A quick handoff for task #{task['id']}: {title}\n{status}"
    if include_description:
        if target := str(task.get('target') or '').strip():
            draft += f"\nTarget: {_format_target_label(target)} ({target})"
        if res := str(task.get('result_summary') or '').strip():
            draft += f"\nLatest outcome: {res}"
        if artifact := str(task.get('artifact_path') or '').strip():
            draft += f"\nReference: {artifact}"
        if description := (task.get('description') or '').strip():
            draft += "\n\nNotes from the card:\n" + description[:4000] + ('…' if len(description) > 4000 else '')
    return draft


def task_board(
    action: Literal["list", "get", "create", "update", "delete"] = "list",
    task_id: int | None = None,
    title: str = "",
    description: str = "",
    status: str = "",
    priority: str = "",
    limit: int = 50
) -> dict[str, Any] | list[dict[str, Any]] | str:
    """Manage persistent Kanban tasks (list, get, create, update, delete).

    Args:
        action: 'list' (compact rows), 'get' (one full card), 'create', 'update', or 'delete'.
        task_id: Task ID for 'get', 'update', or 'delete'.
        title: Task title for 'create' or 'update'.
        description: Task description for 'create' or 'update'.
        status: 'todo', 'in_progress', 'done', or 'blocked'.
        priority: 'low', 'medium', 'high', or 'urgent'.
        limit: Max tasks returned for 'list' (default 50).
    """
    act = str(action or "list").strip().lower()
    if act == "list":
        if task_id is not None:
            return task_get(task_id=task_id)
        rows = task_list(status=status or None, priority=priority or None, limit=limit)
        return [_summarize_kanban_task(r) for r in rows]
    if act in ("get", "inspect"):
        return task_get(task_id=task_id)
    if act == "create":
        return task_create(
            title=title,
            description=description,
            priority=priority or "medium",
            status=status or "todo",
            source="mcp",
        )
    if act == "update":
        return task_update(
            task_id=task_id,
            status=status or None,
            title=title or None,
            description=description if description else None,
            priority=priority or None,
        )
    if act == "delete":
        return task_delete(task_id=task_id)
    return {"error": f"Unknown task_board action '{action}'. Valid: 'list', 'get', 'create', 'update', 'delete'."}
