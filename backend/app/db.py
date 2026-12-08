from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """Thread-safe SQLite store for JARVIS tasks, memories, sessions, and audit logs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                PRAGMA journal_mode=WAL;

                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    steps_json TEXT NOT NULL DEFAULT '[]',
                    provider TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    priority TEXT NOT NULL DEFAULT 'medium',
                    due_at TEXT,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind TEXT NOT NULL DEFAULT 'fact',
                    content TEXT NOT NULL,
                    keywords_json TEXT NOT NULL DEFAULT '[]',
                    importance INTEGER NOT NULL DEFAULT 3,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    tool_name TEXT NOT NULL,
                    risk_level TEXT NOT NULL,
                    arguments_json TEXT NOT NULL,
                    approval_status TEXT NOT NULL,
                    status TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # --- Sessions & Messages ---
    def ensure_session(self, session_id: str, title: str = "JARVIS Session") -> dict:
        now = utc_now()
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if row is None:
                self._conn.execute(
                    "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (session_id, title, now, now),
                )
                self._conn.commit()
                row = self._conn.execute(
                    "SELECT * FROM sessions WHERE id = ?", (session_id,)
                ).fetchone()
            return dict(row)

    def list_sessions(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT 30"
            ).fetchall()
            return [dict(r) for r in rows]

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        steps: Optional[list[dict[str, Any]]] = None,
        provider: str = "",
    ) -> int:
        now = utc_now()
        self.ensure_session(session_id)
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO messages (session_id, role, content, steps_json, provider, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (session_id, role, content, json.dumps(steps or []), provider, now),
            )
            self._conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id)
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_messages(self, session_id: str, limit: int = 30) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM (
                    SELECT * FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?
                ) ORDER BY id ASC
                """,
                (session_id, limit),
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["steps"] = json.loads(d.pop("steps_json", "[]"))
                result.append(d)
            return result

    # --- Tasks ---
    def create_task(
        self,
        title: str,
        description: str = "",
        priority: str = "medium",
        due_at: Optional[str] = None,
        tags: Optional[list[str]] = None,
    ) -> dict:
        now = utc_now()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO tasks (title, description, status, priority, due_at, tags_json, created_at, updated_at)
                VALUES (?, ?, 'pending', ?, ?, ?, ?, ?)
                """,
                (title, description, priority, due_at, json.dumps(tags or []), now, now),
            )
            self._conn.commit()
            return self.get_task(int(cur.lastrowid))  # type: ignore

    def get_task(self, task_id: int) -> Optional[dict]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if not row:
                return None
            return self._row_to_task(row)

    def list_tasks(self, status: Optional[str] = None) -> list[dict]:
        with self._lock:
            if status:
                rows = self._conn.execute(
                    "SELECT * FROM tasks WHERE status = ? ORDER BY id DESC", (status,)
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM tasks ORDER BY CASE status WHEN 'in_progress' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END, id DESC"
                ).fetchall()
            return [self._row_to_task(r) for r in rows]

    def update_task(self, task_id: int, **fields: Any) -> Optional[dict]:
        existing = self.get_task(task_id)
        if not existing:
            return None
        allowed = {"title", "description", "status", "priority", "due_at", "tags"}
        updates = {}
        for k, v in fields.items():
            if k in allowed and v is not None:
                if k == "tags":
                    updates["tags_json"] = json.dumps(v)
                else:
                    updates[k] = v
        if not updates:
            return existing
        updates["updated_at"] = utc_now()
        cols = ", ".join(f"{k} = ?" for k in updates.keys())
        vals = list(updates.values()) + [task_id]
        with self._lock:
            self._conn.execute(f"UPDATE tasks SET {cols} WHERE id = ?", vals)
            self._conn.commit()
        return self.get_task(task_id)

    def delete_task(self, task_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            self._conn.commit()
            return cur.rowcount > 0

    @staticmethod
    def _row_to_task(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["tags"] = json.loads(d.pop("tags_json", "[]"))
        return d

    # --- Contextual Memory ---
    def add_memory(
        self,
        content: str,
        kind: str = "fact",
        keywords: Optional[list[str]] = None,
        importance: int = 3,
    ) -> dict:
        now = utc_now()
        inferred_keywords = keywords or [
            w.strip(".,!?:;\"'()").lower()
            for w in content.split()
            if len(w.strip(".,!?:;\"'()")) >= 4
        ][:10]
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO memories (kind, content, keywords_json, importance, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (kind, content, json.dumps(inferred_keywords), importance, now),
            )
            self._conn.commit()
            row = self._conn.execute(
                "SELECT * FROM memories WHERE id = ?", (int(cur.lastrowid),)
            ).fetchone()
            return self._row_to_memory(row)

    def list_memories(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM memories ORDER BY importance DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_memory(r) for r in rows]

    def search_memories(self, query: str, limit: int = 8) -> list[dict]:
        tokens = [
            t.strip(".,!?:;\"'()").lower()
            for t in query.split()
            if len(t.strip(".,!?:;\"'()")) >= 2
        ]
        all_memories = self.list_memories(limit=200)
        if not tokens:
            return all_memories[:limit]

        scored: list[tuple[float, dict]] = []
        for mem in all_memories:
            haystack = (
                mem["content"].lower()
                + " "
                + " ".join(k.lower() for k in mem["keywords"])
                + " "
                + mem["kind"].lower()
            )
            hits = sum(1 for tok in tokens if tok in haystack)
            if hits > 0:
                score = hits * 2.0 + mem["importance"] * 0.4
                scored.append((score, mem))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [m for _, m in scored[:limit]]

    def delete_memory(self, memory_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM memories WHERE id = ?", (memory_id,)
            )
            self._conn.commit()
            return cur.rowcount > 0

    @staticmethod
    def _row_to_memory(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["keywords"] = json.loads(d.pop("keywords_json", "[]"))
        return d

    # --- Audit Logs ---
    def add_audit_log(
        self,
        session_id: str,
        tool_name: str,
        risk_level: str,
        arguments: dict[str, Any],
        approval_status: str,
        status: str,
        summary: str = "",
    ) -> int:
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO audit_logs (session_id, tool_name, risk_level, arguments_json, approval_status, status, summary, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    tool_name,
                    risk_level,
                    json.dumps(arguments),
                    approval_status,
                    status,
                    summary[:500],
                    utc_now(),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def list_audit_logs(self, limit: int = 40) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["arguments"] = json.loads(d.pop("arguments_json", "{}"))
                out.append(d)
            return out
