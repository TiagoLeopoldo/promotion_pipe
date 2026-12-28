"""Persistência SQLite isolada para fila de publicação e calendário editorial (Feature 6)."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from automation.core.state_store import StateStore


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class PublishingStore:
    """Gerencia a tabela publishing_queue no business.db sem alterar state_store.py."""

    def __init__(self, store: StateStore) -> None:
        self.store = store

    def _connect(self, db_path: Path) -> sqlite3.Connection:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self, project_slug: str) -> Path:
        db_path = self.store._db_path(project_slug)
        with closing(self._connect(db_path)) as conn:
            with conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS publishing_queue (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        queue_id TEXT NOT NULL,
                        piece_id TEXT NOT NULL,
                        content_format TEXT NOT NULL,
                        channel TEXT NOT NULL,
                        target_account_id TEXT NOT NULL,
                        scheduled_at TEXT NOT NULL,
                        status TEXT NOT NULL,
                        idempotency_key TEXT,
                        media_hashes_json TEXT NOT NULL,
                        plan_json TEXT,
                        evidence_json TEXT,
                        failure_reason TEXT,
                        cadence_warning_json TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE (project_slug, queue_id)
                    );

                    CREATE TABLE IF NOT EXISTS publishing_idempotency_keys (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        idempotency_key TEXT NOT NULL,
                        queue_id TEXT NOT NULL,
                        recorded_at TEXT NOT NULL,
                        UNIQUE (project_slug, idempotency_key)
                    );
                    """
                )
        return db_path

    def _row_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "queue_id": row["queue_id"],
            "project_slug": row["project_slug"],
            "piece_id": row["piece_id"],
            "content_format": row["content_format"],
            "channel": row["channel"],
            "target_account_id": row["target_account_id"],
            "scheduled_at": row["scheduled_at"],
            "status": row["status"],
            "idempotency_key": row["idempotency_key"],
            "media_hashes": json.loads(row["media_hashes_json"]),
            "plan": json.loads(row["plan_json"]) if row["plan_json"] else None,
            "evidence": json.loads(row["evidence_json"]) if row["evidence_json"] else None,
            "failure_reason": row["failure_reason"],
            "cadence_warning": (
                json.loads(row["cadence_warning_json"]) if row["cadence_warning_json"] else None
            ),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def is_idempotency_key_used(self, project_slug: str, idempotency_key: str) -> bool:
        if self.store.has_idempotency_key(project_slug, idempotency_key):
            return True
        db_path = self._ensure_schema(project_slug)
        with closing(self._connect(db_path)) as conn:
            row_hist = conn.execute(
                """
                SELECT 1 FROM publishing_idempotency_keys
                WHERE project_slug = ? AND idempotency_key = ?
                LIMIT 1
                """,
                (project_slug, idempotency_key),
            ).fetchone()
            if row_hist is not None:
                return True
            row_queue = conn.execute(
                """
                SELECT 1 FROM publishing_queue
                WHERE project_slug = ? AND idempotency_key = ?
                LIMIT 1
                """,
                (project_slug, idempotency_key),
            ).fetchone()
            return row_queue is not None

    def create_queue_item(
        self,
        *,
        project_slug: str,
        queue_id: str,
        piece_id: str,
        content_format: str,
        channel: str,
        target_account_id: str,
        scheduled_at: str,
        media_hashes: dict[str, str],
        cadence_warning: dict[str, Any] | None,
    ) -> dict[str, Any]:
        db_path = self._ensure_schema(project_slug)
        now = _utc_now_iso()
        with closing(self._connect(db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO publishing_queue (
                        project_slug, queue_id, piece_id, content_format,
                        channel, target_account_id, scheduled_at, status,
                        idempotency_key, media_hashes_json, plan_json,
                        evidence_json, failure_reason, cadence_warning_json,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'scheduled', NULL, ?, NULL, NULL, NULL, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        queue_id,
                        piece_id,
                        content_format,
                        channel,
                        target_account_id,
                        scheduled_at,
                        json.dumps(media_hashes, ensure_ascii=False),
                        json.dumps(cadence_warning, ensure_ascii=False)
                        if cadence_warning is not None
                        else None,
                        now,
                        now,
                    ),
                )
        item = self.get_queue_item(project_slug, queue_id)
        assert item is not None
        return item

    def get_queue_item(self, project_slug: str, queue_id: str) -> dict[str, Any] | None:
        db_path = self._ensure_schema(project_slug)
        with closing(self._connect(db_path)) as conn:
            row = conn.execute(
                """
                SELECT * FROM publishing_queue
                WHERE project_slug = ? AND queue_id = ?
                """,
                (project_slug, queue_id),
            ).fetchone()
        return self._row_to_dict(row) if row is not None else None

    def list_queue_items(
        self,
        project_slug: str,
        *,
        statuses: tuple[str, ...] | None = None,
        channel: str | None = None,
        target_account_id: str | None = None,
    ) -> list[dict[str, Any]]:
        db_path = self._ensure_schema(project_slug)
        clauses = ["project_slug = ?"]
        params: list[Any] = [project_slug]
        if statuses:
            placeholders = ",".join("?" for _ in statuses)
            clauses.append(f"status IN ({placeholders})")
            params.extend(statuses)
        if channel is not None:
            clauses.append("channel = ?")
            params.append(channel)
        if target_account_id is not None:
            clauses.append("target_account_id = ?")
            params.append(target_account_id)

        where_sql = " AND ".join(clauses)
        with closing(self._connect(db_path)) as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM publishing_queue
                WHERE {where_sql}
                ORDER BY scheduled_at ASC, id ASC
                """,
                tuple(params),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def mark_planned(
        self,
        *,
        project_slug: str,
        queue_id: str,
        idempotency_key: str,
        plan: dict[str, Any],
    ) -> dict[str, Any]:
        db_path = self._ensure_schema(project_slug)
        now = _utc_now_iso()
        with closing(self._connect(db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO publishing_idempotency_keys (
                        project_slug, idempotency_key, queue_id, recorded_at
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (project_slug, idempotency_key, queue_id, now),
                )
                conn.execute(
                    """
                    UPDATE publishing_queue
                    SET status = 'planned',
                        idempotency_key = ?,
                        plan_json = ?,
                        updated_at = ?
                    WHERE project_slug = ? AND queue_id = ?
                    """,
                    (
                        idempotency_key,
                        json.dumps(plan, ensure_ascii=False),
                        now,
                        project_slug,
                        queue_id,
                    ),
                )
        item = self.get_queue_item(project_slug, queue_id)
        assert item is not None
        return item

    def confirm_queue_item(
        self,
        *,
        project_slug: str,
        queue_id: str,
        status: str,
        evidence: dict[str, Any] | None,
        failure_reason: str | None,
    ) -> dict[str, Any]:
        db_path = self._ensure_schema(project_slug)
        now = _utc_now_iso()
        with closing(self._connect(db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE publishing_queue
                    SET status = ?,
                        evidence_json = ?,
                        failure_reason = ?,
                        updated_at = ?
                    WHERE project_slug = ? AND queue_id = ?
                    """,
                    (
                        status,
                        json.dumps(evidence, ensure_ascii=False)
                        if evidence is not None
                        else None,
                        failure_reason,
                        now,
                        project_slug,
                        queue_id,
                    ),
                )
        item = self.get_queue_item(project_slug, queue_id)
        assert item is not None
        return item

    def cancel_queue_item(
        self,
        *,
        project_slug: str,
        queue_id: str,
        reason: str,
    ) -> dict[str, Any]:
        db_path = self._ensure_schema(project_slug)
        now = _utc_now_iso()
        with closing(self._connect(db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE publishing_queue
                    SET status = 'canceled',
                        failure_reason = ?,
                        updated_at = ?
                    WHERE project_slug = ? AND queue_id = ?
                    """,
                    (reason, now, project_slug, queue_id),
                )
        item = self.get_queue_item(project_slug, queue_id)
        assert item is not None
        return item

    def reschedule_queue_item(
        self,
        *,
        project_slug: str,
        queue_id: str,
        scheduled_at: str,
        cadence_warning: dict[str, Any] | None,
    ) -> dict[str, Any]:
        db_path = self._ensure_schema(project_slug)
        now = _utc_now_iso()
        with closing(self._connect(db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    UPDATE publishing_queue
                    SET status = 'scheduled',
                        scheduled_at = ?,
                        idempotency_key = NULL,
                        plan_json = NULL,
                        evidence_json = NULL,
                        failure_reason = NULL,
                        cadence_warning_json = ?,
                        updated_at = ?
                    WHERE project_slug = ? AND queue_id = ?
                    """,
                    (
                        scheduled_at,
                        json.dumps(cadence_warning, ensure_ascii=False)
                        if cadence_warning is not None
                        else None,
                        now,
                        project_slug,
                        queue_id,
                    ),
                )
        item = self.get_queue_item(project_slug, queue_id)
        assert item is not None
        return item
