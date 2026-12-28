"""Persistência isolada por projeto (workspaces/<project_slug>/) com SQLite auditável."""

from __future__ import annotations

import contextlib
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from automation.core.config import load_project_config, save_project_config, validate_project_slug
from automation.core.contracts import (
    DuplicateIdempotencyKeyError,
    ExternalActionEnvelope,
    PathTraversalError,
    ProjectBinding,
    QuarantineRecord,
    ResearchConsent,
    ValidationError,
    WorkspaceConflictError,
)


def resolve_confined_path(base_dir: Path, relative_target: str | Path) -> Path:
    """Resolve caminho garantindo confinamento estrito ao diretório base."""
    resolved_base = base_dir.resolve()
    candidate = Path(relative_target)
    if candidate.is_absolute():
        raise PathTraversalError(
            f"Caminho absoluto não permitido fora do confinamento: '{relative_target}'."
        )
    resolved_target = (resolved_base / candidate).resolve()
    if not resolved_target.is_relative_to(resolved_base):
        raise PathTraversalError(
            f"Tentativa de path traversal bloqueada para '{relative_target}'."
        )
    return resolved_target


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StateStore:
    """Gerencia estado isolado de projetos em workspaces/<project_slug>/."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.workspaces_dir = self.root_dir / "workspaces"

    def workspace_dir(self, project_slug: str) -> Path:
        slug = validate_project_slug(project_slug)
        return resolve_confined_path(self.workspaces_dir, slug)

    def workspace_exists(self, project_slug: str) -> bool:
        try:
            ws = self.workspace_dir(project_slug)
        except ValidationError:
            return False
        return (ws / "config.json").is_file() and (ws / "business.db").is_file()

    def _db_path(self, project_slug: str) -> Path:
        ws = self.workspace_dir(project_slug)
        db_path = ws / "business.db"
        if not db_path.is_file():
            raise ValidationError(f"Workspace não inicializado para '{project_slug}'.")
        return db_path

    def _connect(self, db_path: Path) -> contextlib.closing[sqlite3.Connection]:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        return contextlib.closing(conn)

    def _init_schema(self, db_path: Path, binding: ProjectBinding) -> None:
        now = _utc_now_iso()
        with self._connect(db_path) as conn:
            with conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS project_metadata (
                        project_slug TEXT PRIMARY KEY,
                        mode TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS research_consents (
                        consent_id TEXT PRIMARY KEY,
                        project_slug TEXT NOT NULL,
                        source TEXT NOT NULL,
                        query_scope TEXT NOT NULL,
                        purpose TEXT NOT NULL,
                        approved_by_user INTEGER NOT NULL,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS external_actions (
                        action_id TEXT PRIMARY KEY,
                        project_slug TEXT NOT NULL,
                        idempotency_key TEXT UNIQUE,
                        action_class TEXT NOT NULL,
                        connector TEXT NOT NULL,
                        target_account_id TEXT NOT NULL,
                        evidence_ids_json TEXT NOT NULL,
                        hitl_approved INTEGER NOT NULL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS audit_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        details_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_update
                    BEFORE UPDATE ON audit_log
                    BEGIN
                        SELECT RAISE(ABORT, 'audit_log is append-only');
                    END;

                    CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_delete
                    BEFORE DELETE ON audit_log
                    BEGIN
                        SELECT RAISE(ABORT, 'audit_log is append-only');
                    END;
                    """
                )
                conn.execute(
                    """
                    INSERT OR IGNORE INTO project_metadata (project_slug, mode, created_at, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (binding.project_slug, binding.mode.value, now, now),
                )
                conn.execute(
                    """
                    INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        binding.project_slug,
                        "WORKSPACE_INITIALIZED",
                        json.dumps({"mode": binding.mode.value}, ensure_ascii=False),
                        now,
                    ),
                )

    def init_workspace(
        self, binding: ProjectBinding, idempotent_reuse: bool = False
    ) -> Path:
        self.workspaces_dir.mkdir(parents=True, exist_ok=True)
        ws_dir = self.workspace_dir(binding.project_slug)
        config_path = resolve_confined_path(ws_dir, "config.json")
        db_path = resolve_confined_path(ws_dir, "business.db")
        quarantine_dir = resolve_confined_path(ws_dir, "quarantine")

        if config_path.exists():
            if not idempotent_reuse:
                raise WorkspaceConflictError(
                    f"Workspace '{binding.project_slug}' já existe; reuso idempotente não autorizado."
                )
            existing = load_project_config(config_path)
            if existing != binding:
                raise WorkspaceConflictError(
                    f"Workspace '{binding.project_slug}' já existe com configuração divergente."
                )
            quarantine_dir.mkdir(parents=True, exist_ok=True)
            if not db_path.exists():
                self._init_schema(db_path, binding)
            return ws_dir

        ws_dir.mkdir(parents=True, exist_ok=True)
        quarantine_dir.mkdir(parents=True, exist_ok=True)
        save_project_config(config_path, binding)
        self._init_schema(db_path, binding)
        return ws_dir

    def load_binding(self, project_slug: str) -> ProjectBinding:
        ws_dir = self.workspace_dir(project_slug)
        config_path = resolve_confined_path(ws_dir, "config.json")
        return load_project_config(config_path)

    def save_consent(self, project_slug: str, consent: ResearchConsent) -> None:
        db_path = self._db_path(project_slug)
        now = _utc_now_iso()
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO research_consents (
                        consent_id, project_slug, source, query_scope, purpose,
                        approved_by_user, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        consent.consent_id,
                        project_slug,
                        consent.source,
                        consent.query_scope,
                        consent.purpose,
                        1 if consent.approved_by_user else 0,
                        consent.created_at.isoformat(),
                        consent.expires_at.isoformat(),
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        "RESEARCH_CONSENT_RECORDED",
                        json.dumps(
                            {
                                "consent_id": consent.consent_id,
                                "source": consent.source,
                                "query_scope": consent.query_scope,
                                "approved_by_user": consent.approved_by_user,
                                "expires_at": consent.expires_at.isoformat(),
                            },
                            ensure_ascii=False,
                        ),
                        now,
                    ),
                )

    def get_active_consent(
        self, project_slug: str, source: str, query_scope: str
    ) -> ResearchConsent | None:
        db_path = self._db_path(project_slug)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT consent_id, source, query_scope, purpose,
                       approved_by_user, created_at, expires_at
                FROM research_consents
                WHERE project_slug = ? AND source = ? AND query_scope = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (project_slug, source, query_scope),
            ).fetchone()
        if row is None:
            return None
        return ResearchConsent(
            consent_id=row["consent_id"],
            source=row["source"],
            query_scope=row["query_scope"],
            purpose=row["purpose"],
            approved_by_user=bool(row["approved_by_user"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            expires_at=datetime.fromisoformat(row["expires_at"]),
        )

    def save_quarantine(
        self, project_slug: str, record: QuarantineRecord, raw_payload: str
    ) -> Path:
        ws_dir = self.workspace_dir(project_slug)
        quarantine_dir = resolve_confined_path(ws_dir, "quarantine")
        quarantine_dir.mkdir(parents=True, exist_ok=True)
        target_file = resolve_confined_path(quarantine_dir, f"{record.record_id}.json")
        payload = {
            "record_id": record.record_id,
            "source": record.source,
            "content_hash": record.content_hash,
            "sanitized_text": record.sanitized_text,
            "injection_detected": record.injection_detected,
            "trust_level": record.trust_level,
            "ingested_at": record.ingested_at.isoformat(),
            "raw_payload_length": len(raw_payload),
        }
        target_file.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        self.append_audit_log(
            project_slug,
            "QUARANTINE_INGESTED",
            {
                "record_id": record.record_id,
                "source": record.source,
                "injection_detected": record.injection_detected,
                "trust_level": record.trust_level,
            },
        )
        return target_file

    def get_quarantine_record(
        self, project_slug: str, record_id: str
    ) -> QuarantineRecord | None:
        ws_dir = self.workspace_dir(project_slug)
        quarantine_dir = resolve_confined_path(ws_dir, "quarantine")
        target_file = resolve_confined_path(quarantine_dir, f"{record_id}.json")
        if not target_file.is_file():
            return None
        data = json.loads(target_file.read_text(encoding="utf-8"))
        return QuarantineRecord(
            record_id=data["record_id"],
            source=data["source"],
            content_hash=data["content_hash"],
            sanitized_text=data["sanitized_text"],
            injection_detected=bool(data["injection_detected"]),
            trust_level=data["trust_level"],
            ingested_at=datetime.fromisoformat(data["ingested_at"]),
        )

    def has_idempotency_key(self, project_slug: str, idempotency_key: str) -> bool:
        db_path = self._db_path(project_slug)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT 1 FROM external_actions
                WHERE project_slug = ? AND idempotency_key = ?
                LIMIT 1
                """,
                (project_slug, idempotency_key),
            ).fetchone()
        return row is not None

    def record_external_action(
        self, envelope: ExternalActionEnvelope, status: str
    ) -> None:
        db_path = self._db_path(envelope.project_slug)
        now = _utc_now_iso()
        try:
            with self._connect(db_path) as conn:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO external_actions (
                            action_id, project_slug, idempotency_key, action_class,
                            connector, target_account_id, evidence_ids_json,
                            hitl_approved, status, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            envelope.action_id,
                            envelope.project_slug,
                            envelope.idempotency_key,
                            envelope.action_class.value,
                            envelope.connector.value,
                            envelope.target_account_id,
                            json.dumps(list(envelope.evidence_ids), ensure_ascii=False),
                            1 if envelope.hitl_approved else 0,
                            status,
                            now,
                        ),
                    )
                    conn.execute(
                        """
                        INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            envelope.project_slug,
                            "EXTERNAL_ACTION_VALIDATED",
                            json.dumps(
                                {
                                    "action_id": envelope.action_id,
                                    "action_class": envelope.action_class.value,
                                    "connector": envelope.connector.value,
                                    "target_account_id": envelope.target_account_id,
                                    "idempotency_key": envelope.idempotency_key,
                                    "status": status,
                                },
                                ensure_ascii=False,
                            ),
                            now,
                        ),
                    )
        except sqlite3.IntegrityError as exc:
            raise DuplicateIdempotencyKeyError(
                f"idempotency_key duplicada para '{envelope.project_slug}': '{envelope.idempotency_key}'.",
                details={"idempotency_key": envelope.idempotency_key},
            ) from exc

    def append_audit_log(
        self, project_slug: str, event_type: str, details: dict[str, Any]
    ) -> None:
        db_path = self._db_path(project_slug)
        now = _utc_now_iso()
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        event_type,
                        json.dumps(details, ensure_ascii=False),
                        now,
                    ),
                )

    def read_audit_log(self, project_slug: str) -> list[dict[str, Any]]:
        db_path = self._db_path(project_slug)
        with self._connect(db_path) as conn:
            rows = conn.execute(
                """
                SELECT id, project_slug, event_type, details_json, created_at
                FROM audit_log
                WHERE project_slug = ?
                ORDER BY id ASC
                """,
                (project_slug,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "project_slug": row["project_slug"],
                "event_type": row["event_type"],
                "details": json.loads(row["details_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]
