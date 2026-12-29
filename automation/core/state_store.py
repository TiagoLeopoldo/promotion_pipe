"""Persistência isolada por projeto (workspaces/<project_slug>/) com SQLite auditável."""

from __future__ import annotations

import contextlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from typing import Any

from automation.core._content_store import ContentStoreMixin
from automation.core.config import load_project_config, save_project_config, validate_project_slug
from automation.core.versioning import WORKSPACE_SCHEMA_VERSION
from automation.core.contracts import (
    DuplicateIdempotencyKeyError,
    ExternalActionEnvelope,
    PathTraversalError,
    ProjectBinding,
    QuarantineRecord,
    ResearchConsent,
    ValidationError,
    WorkspaceConflictError,
    WorkspaceMode,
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


class StateStore(ContentStoreMixin):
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

                    CREATE TABLE IF NOT EXISTS strategy_dimensions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        dimension TEXT NOT NULL,
                        version INTEGER NOT NULL,
                        status TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(project_slug, dimension, version)
                    );

                    CREATE TABLE IF NOT EXISTS visual_assets (
                        asset_type TEXT NOT NULL,
                        project_slug TEXT NOT NULL,
                        status TEXT NOT NULL,
                        briefing_json TEXT NOT NULL,
                        relative_path TEXT,
                        sha256 TEXT,
                        width INTEGER,
                        height INTEGER,
                        rejection_reason TEXT,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (project_slug, asset_type)
                    );

                    CREATE TABLE IF NOT EXISTS social_metric_snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        channel TEXT NOT NULL,
                        account_id TEXT NOT NULL,
                        period_start TEXT NOT NULL,
                        period_end TEXT NOT NULL,
                        reach INTEGER NOT NULL,
                        impressions INTEGER NOT NULL,
                        views INTEGER NOT NULL,
                        retention_pct REAL NOT NULL,
                        bio_link_clicks INTEGER NOT NULL,
                        engagement INTEGER NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS marketplace_imports (
                        import_id TEXT PRIMARY KEY,
                        project_slug TEXT NOT NULL,
                        marketplace TEXT NOT NULL,
                        source_relpath TEXT NOT NULL,
                        file_sha256 TEXT NOT NULL,
                        row_count INTEGER NOT NULL,
                        totals_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(project_slug, file_sha256)
                    );

                    CREATE TABLE IF NOT EXISTS marketplace_metrics (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        import_id TEXT NOT NULL,
                        project_slug TEXT NOT NULL,
                        marketplace TEXT NOT NULL,
                        metric_date TEXT,
                        program TEXT,
                        clicks INTEGER NOT NULL,
                        orders INTEGER NOT NULL,
                        gross_revenue REAL NOT NULL,
                        net_commission REAL NOT NULL,
                        created_at TEXT NOT NULL
                    );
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

    def _ensure_strategy_schema(self, db_path: Path) -> None:
        with self._connect(db_path) as conn:
            with conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS strategy_dimensions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        dimension TEXT NOT NULL,
                        version INTEGER NOT NULL,
                        status TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(project_slug, dimension, version)
                    );

                    CREATE TABLE IF NOT EXISTS visual_assets (
                        asset_type TEXT NOT NULL,
                        project_slug TEXT NOT NULL,
                        status TEXT NOT NULL,
                        briefing_json TEXT NOT NULL,
                        relative_path TEXT,
                        sha256 TEXT,
                        width INTEGER,
                        height INTEGER,
                        rejection_reason TEXT,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (project_slug, asset_type)
                    );

                    CREATE TABLE IF NOT EXISTS social_metric_snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        channel TEXT NOT NULL,
                        account_id TEXT NOT NULL,
                        period_start TEXT NOT NULL,
                        period_end TEXT NOT NULL,
                        reach INTEGER NOT NULL,
                        impressions INTEGER NOT NULL,
                        views INTEGER NOT NULL,
                        retention_pct REAL NOT NULL,
                        bio_link_clicks INTEGER NOT NULL,
                        engagement INTEGER NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS marketplace_imports (
                        import_id TEXT PRIMARY KEY,
                        project_slug TEXT NOT NULL,
                        marketplace TEXT NOT NULL,
                        source_relpath TEXT NOT NULL,
                        file_sha256 TEXT NOT NULL,
                        row_count INTEGER NOT NULL,
                        totals_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(project_slug, file_sha256)
                    );

                    CREATE TABLE IF NOT EXISTS marketplace_metrics (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        import_id TEXT NOT NULL,
                        project_slug TEXT NOT NULL,
                        marketplace TEXT NOT NULL,
                        metric_date TEXT,
                        program TEXT,
                        clicks INTEGER NOT NULL,
                        orders INTEGER NOT NULL,
                        gross_revenue REAL NOT NULL,
                        net_commission REAL NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    """
                )

    def save_strategy_dimension(
        self,
        project_slug: str,
        dimension: str,
        status: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        """Persiste dimensão estratégica preservando versões approved anteriores."""
        if status not in ("draft", "approved"):
            raise ValidationError(f"Status estratégico inválido: '{status}'.")
        db_path = self._db_path(project_slug)
        self._ensure_strategy_schema(db_path)
        now = _utc_now_iso()
        payload_text = json.dumps(payload, ensure_ascii=False)

        with self._connect(db_path) as conn:
            with conn:
                latest = conn.execute(
                    """
                    SELECT id, version, status FROM strategy_dimensions
                    WHERE project_slug = ? AND dimension = ?
                    ORDER BY version DESC
                    LIMIT 1
                    """,
                    (project_slug, dimension),
                ).fetchone()

                if latest is None:
                    version = 1
                    conn.execute(
                        """
                        INSERT INTO strategy_dimensions (
                            project_slug, dimension, version, status, payload_json, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (project_slug, dimension, version, status, payload_text, now, now),
                    )
                    event_type = "STRATEGY_DIMENSION_APPROVED" if status == "approved" else "STRATEGY_DRAFT_CREATED"
                elif latest["status"] == "draft":
                    version = int(latest["version"])
                    conn.execute(
                        """
                        UPDATE strategy_dimensions
                        SET status = ?, payload_json = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (status, payload_text, now, latest["id"]),
                    )
                    event_type = "STRATEGY_DIMENSION_APPROVED" if status == "approved" else "STRATEGY_DRAFT_UPDATED"
                else:
                    # Versão anterior está approved: nunca sobrescreve; cria v+1
                    version = int(latest["version"]) + 1
                    conn.execute(
                        """
                        INSERT INTO strategy_dimensions (
                            project_slug, dimension, version, status, payload_json, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (project_slug, dimension, version, status, payload_text, now, now),
                    )
                    event_type = "STRATEGY_DIMENSION_APPROVED" if status == "approved" else "STRATEGY_NEW_DRAFT_VERSION"

                conn.execute(
                    """
                    INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        event_type,
                        json.dumps({"dimension": dimension, "version": version, "status": status}, ensure_ascii=False),
                        now,
                    ),
                )

        return {
            "project_slug": project_slug,
            "dimension": dimension,
            "version": version,
            "status": status,
            "payload": payload,
            "updated_at": now,
        }

    def get_dimension_versions(
        self, project_slug: str, dimension: str
    ) -> dict[str, Any]:
        """Retorna latest_approved e active_draft separados para uma dimensão."""
        db_path = self._db_path(project_slug)
        self._ensure_strategy_schema(db_path)
        with self._connect(db_path) as conn:
            rows = conn.execute(
                """
                SELECT version, status, payload_json, created_at, updated_at
                FROM strategy_dimensions
                WHERE project_slug = ? AND dimension = ?
                ORDER BY version ASC
                """,
                (project_slug, dimension),
            ).fetchall()

        latest_approved: dict[str, Any] | None = None
        active_draft: dict[str, Any] | None = None
        history: list[dict[str, Any]] = []
        for row in rows:
            item = {
                "dimension": dimension,
                "version": int(row["version"]),
                "status": row["status"],
                "payload": json.loads(row["payload_json"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            history.append(item)
            if item["status"] == "approved":
                latest_approved = item
            elif item["status"] == "draft":
                active_draft = item

        return {
            "latest_approved": latest_approved,
            "active_draft": active_draft,
            "history": history,
        }

    def list_strategy_dimensions(self, project_slug: str) -> list[str]:
        db_path = self._db_path(project_slug)
        self._ensure_strategy_schema(db_path)
        with self._connect(db_path) as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT dimension FROM strategy_dimensions
                WHERE project_slug = ?
                ORDER BY dimension ASC
                """,
                (project_slug,),
            ).fetchall()
        return [str(r["dimension"]) for r in rows]

    def get_visual_asset(self, project_slug: str, asset_type: str) -> dict[str, Any] | None:
        db_path = self._db_path(project_slug)
        self._ensure_strategy_schema(db_path)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT asset_type, project_slug, status, briefing_json,
                       relative_path, sha256, width, height, rejection_reason, updated_at
                FROM visual_assets
                WHERE project_slug = ? AND asset_type = ?
                """,
                (project_slug, asset_type),
            ).fetchone()
        if row is None:
            return None
        return {
            "asset_type": row["asset_type"],
            "project_slug": row["project_slug"],
            "status": row["status"],
            "briefing": json.loads(row["briefing_json"]),
            "relative_path": row["relative_path"],
            "sha256": row["sha256"],
            "width": row["width"],
            "height": row["height"],
            "rejection_reason": row["rejection_reason"],
            "updated_at": row["updated_at"],
        }

    def upsert_visual_asset(
        self,
        *,
        project_slug: str,
        asset_type: str,
        status: str,
        briefing: dict[str, Any],
        relative_path: str | None,
        sha256: str | None,
        width: int | None,
        height: int | None,
        rejection_reason: str | None,
        audit_event: str,
        audit_details: dict[str, Any],
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_strategy_schema(db_path)
        now = _utc_now_iso()
        briefing_text = json.dumps(briefing, ensure_ascii=False)
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO visual_assets (
                        asset_type, project_slug, status, briefing_json,
                        relative_path, sha256, width, height, rejection_reason, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(project_slug, asset_type) DO UPDATE SET
                        status = excluded.status,
                        briefing_json = excluded.briefing_json,
                        relative_path = excluded.relative_path,
                        sha256 = excluded.sha256,
                        width = excluded.width,
                        height = excluded.height,
                        rejection_reason = excluded.rejection_reason,
                        updated_at = excluded.updated_at
                    """,
                    (
                        asset_type,
                        project_slug,
                        status,
                        briefing_text,
                        relative_path,
                        sha256,
                        width,
                        height,
                        rejection_reason,
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        audit_event,
                        json.dumps(audit_details, ensure_ascii=False),
                        now,
                    ),
                )
        return {
            "asset_type": asset_type,
            "project_slug": project_slug,
            "status": status,
            "briefing": briefing,
            "relative_path": relative_path,
            "sha256": sha256,
            "width": width,
            "height": height,
            "rejection_reason": rejection_reason,
            "updated_at": now,
        }

    def transition_workspace_mode(
        self, project_slug: str, new_mode: WorkspaceMode
    ) -> ProjectBinding:
        """Atualiza config.json e project_metadata atomicamente com rollback em falha."""
        ws_dir = self.workspace_dir(project_slug)
        config_path = resolve_confined_path(ws_dir, "config.json")
        db_path = self._db_path(project_slug)
        old_binding = self.load_binding(project_slug)
        old_raw = config_path.read_text(encoding="utf-8")
        new_binding = ProjectBinding(
            project_slug=old_binding.project_slug,
            mode=new_mode,
            connector_accounts=old_binding.connector_accounts,
            cloudflare_pages_project_name=old_binding.cloudflare_pages_project_name,
        )
        new_raw = json.dumps(new_binding.to_dict(), indent=2, ensure_ascii=False) + "\n"

        # Escrita atômica via arquivo temporário no mesmo diretório
        fd, tmp_name = tempfile.mkstemp(dir=ws_dir, prefix=".config_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(new_raw)
            os.replace(tmp_name, config_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

        now = _utc_now_iso()
        try:
            with self._connect(db_path) as conn:
                with conn:
                    conn.execute(
                        """
                        UPDATE project_metadata
                        SET mode = ?, updated_at = ?
                        WHERE project_slug = ?
                        """,
                        (new_mode.value, now, project_slug),
                    )
                    conn.execute(
                        """
                        INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            project_slug,
                            "WORKSPACE_MODE_TRANSITIONED",
                            json.dumps(
                                {
                                    "from_mode": old_binding.mode.value,
                                    "to_mode": new_mode.value,
                                },
                                ensure_ascii=False,
                            ),
                            now,
                        ),
                    )
        except Exception:
            # Rollback determinístico de config.json caso SQLite falhe
            config_path.write_text(old_raw, encoding="utf-8", newline="\n")
            raise

        return new_binding

    def _ensure_infra_schema(self, db_path: Path) -> None:
        """Migração idempotente das tabelas de Feature 3 em workspaces existentes."""
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS channel_states (
                        project_slug TEXT NOT NULL,
                        channel TEXT NOT NULL,
                        step_key TEXT NOT NULL,
                        status TEXT NOT NULL,
                        evidence_ids_json TEXT NOT NULL,
                        plan_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (project_slug, channel, step_key)
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS published_endpoints (
                        project_slug TEXT NOT NULL,
                        endpoint_type TEXT NOT NULL,
                        url TEXT NOT NULL,
                        bundle_sha256 TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (project_slug, endpoint_type)
                    )
                    """
                )

    def bind_cloudflare_pages(
        self, project_slug: str, pages_project_name: str
    ) -> ProjectBinding:
        """Vincula ou atualiza cloudflare_pages_project_name em config.json e audita no audit_log."""
        ws_dir = self.workspace_dir(project_slug)
        config_path = resolve_confined_path(ws_dir, "config.json")
        old_binding = self.load_binding(project_slug)
        old_raw = config_path.read_text(encoding="utf-8")
        new_binding = ProjectBinding(
            project_slug=old_binding.project_slug,
            mode=old_binding.mode,
            connector_accounts=old_binding.connector_accounts,
            cloudflare_pages_project_name=pages_project_name,
        )
        new_raw = json.dumps(new_binding.to_dict(), indent=2, ensure_ascii=False) + "\n"

        fd, tmp_name = tempfile.mkstemp(dir=ws_dir, prefix=".config_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(new_raw)
            os.replace(tmp_name, config_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

        db_path = self._db_path(project_slug)
        now = _utc_now_iso()
        try:
            with self._connect(db_path) as conn:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            project_slug,
                            "CLOUDFLARE_PAGES_BOUND",
                            json.dumps(
                                {
                                    "previous_pages_project_name": old_binding.cloudflare_pages_project_name,
                                    "cloudflare_pages_project_name": pages_project_name,
                                },
                                ensure_ascii=False,
                            ),
                            now,
                        ),
                    )
        except Exception:
            config_path.write_text(old_raw, encoding="utf-8", newline="\n")
            raise

        return new_binding

    def save_published_endpoint(
        self,
        *,
        project_slug: str,
        endpoint_type: str,
        url: str,
        bundle_sha256: str,
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_infra_schema(db_path)
        now = _utc_now_iso()
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO published_endpoints (
                        project_slug, endpoint_type, url, bundle_sha256, updated_at
                    ) VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(project_slug, endpoint_type) DO UPDATE SET
                        url = excluded.url,
                        bundle_sha256 = excluded.bundle_sha256,
                        updated_at = excluded.updated_at
                    """,
                    (project_slug, endpoint_type, url, bundle_sha256, now),
                )
                conn.execute(
                    """
                    INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        "PUBLISHED_URL_REGISTERED",
                        json.dumps(
                            {
                                "endpoint_type": endpoint_type,
                                "url": url,
                                "bundle_sha256": bundle_sha256,
                            },
                            ensure_ascii=False,
                        ),
                        now,
                    ),
                )
        return {
            "project_slug": project_slug,
            "endpoint_type": endpoint_type,
            "url": url,
            "bundle_sha256": bundle_sha256,
            "updated_at": now,
        }

    def get_published_endpoint(
        self, project_slug: str, endpoint_type: str
    ) -> dict[str, Any] | None:
        db_path = self._db_path(project_slug)
        self._ensure_infra_schema(db_path)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT project_slug, endpoint_type, url, bundle_sha256, updated_at
                FROM published_endpoints
                WHERE project_slug = ? AND endpoint_type = ?
                """,
                (project_slug, endpoint_type),
            ).fetchone()
        if row is None:
            return None
        return {
            "project_slug": row["project_slug"],
            "endpoint_type": row["endpoint_type"],
            "url": row["url"],
            "bundle_sha256": row["bundle_sha256"],
            "updated_at": row["updated_at"],
        }

    def get_channel_state(
        self, project_slug: str, channel: str, step_key: str
    ) -> dict[str, Any] | None:
        db_path = self._db_path(project_slug)
        self._ensure_infra_schema(db_path)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT project_slug, channel, step_key, status,
                       evidence_ids_json, plan_json, updated_at
                FROM channel_states
                WHERE project_slug = ? AND channel = ? AND step_key = ?
                """,
                (project_slug, channel, step_key),
            ).fetchone()
        if row is None:
            return None
        return {
            "project_slug": row["project_slug"],
            "channel": row["channel"],
            "step_key": row["step_key"],
            "status": row["status"],
            "evidence_ids": json.loads(row["evidence_ids_json"]),
            "plan": json.loads(row["plan_json"]),
            "updated_at": row["updated_at"],
        }

    def list_channel_states(self, project_slug: str) -> list[dict[str, Any]]:
        db_path = self._db_path(project_slug)
        self._ensure_infra_schema(db_path)
        with self._connect(db_path) as conn:
            rows = conn.execute(
                """
                SELECT project_slug, channel, step_key, status,
                       evidence_ids_json, plan_json, updated_at
                FROM channel_states
                WHERE project_slug = ?
                ORDER BY channel ASC, step_key ASC
                """,
                (project_slug,),
            ).fetchall()
        return [
            {
                "project_slug": r["project_slug"],
                "channel": r["channel"],
                "step_key": r["step_key"],
                "status": r["status"],
                "evidence_ids": json.loads(r["evidence_ids_json"]),
                "plan": json.loads(r["plan_json"]),
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def upsert_channel_state(
        self,
        *,
        project_slug: str,
        channel: str,
        step_key: str,
        status: str,
        evidence_ids: tuple[str, ...],
        plan: dict[str, Any],
    ) -> dict[str, Any]:
        valid_channels = {"cloudflare_pages", "instagram", "facebook", "threads", "whatsapp"}
        valid_statuses = {"pending", "planned", "applied", "manual_confirmed"}
        if channel not in valid_channels:
            raise ValidationError(f"Canal inválido: '{channel}'.")
        if status not in valid_statuses:
            raise ValidationError(f"Status de canal inválido: '{status}'.")

        clean_evidences = [str(ev).strip() for ev in evidence_ids if str(ev).strip()]
        if status in ("applied", "manual_confirmed") and not clean_evidences:
            raise ValidationError(
                f"Transição para '{status}' exige evidence_ids não vazio."
            )

        existing = self.get_channel_state(project_slug, channel, step_key)
        current_status = existing["status"] if existing is not None else "pending"
        allowed_transitions: dict[str, set[str]] = {
            "pending": {"planned"},
            "planned": {"planned", "applied", "manual_confirmed"},
            "applied": {"planned"},
            "manual_confirmed": {"planned"},
        }
        if status not in allowed_transitions.get(current_status, set()):
            raise ValidationError(
                f"Transição inválida para {channel}/{step_key}: '{current_status}' -> '{status}'."
            )

        db_path = self._db_path(project_slug)
        self._ensure_infra_schema(db_path)
        now = _utc_now_iso()
        with self._connect(db_path) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO channel_states (
                        project_slug, channel, step_key, status,
                        evidence_ids_json, plan_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(project_slug, channel, step_key) DO UPDATE SET
                        status = excluded.status,
                        evidence_ids_json = excluded.evidence_ids_json,
                        plan_json = excluded.plan_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        project_slug,
                        channel,
                        step_key,
                        status,
                        json.dumps(clean_evidences, ensure_ascii=False),
                        json.dumps(plan, ensure_ascii=False),
                        now,
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        "CHANNEL_STATE_UPDATED",
                        json.dumps(
                            {
                                "channel": channel,
                                "step_key": step_key,
                                "from_status": current_status,
                                "to_status": status,
                                "evidence_ids": clean_evidences,
                            },
                            ensure_ascii=False,
                        ),
                        now,
                    ),
                )
        return {
            "project_slug": project_slug,
            "channel": channel,
            "step_key": step_key,
            "status": status,
            "evidence_ids": clean_evidences,
            "plan": plan,
            "updated_at": now,
        }

    def _ensure_analytics_schema(self, db_path: Path) -> None:
        """Cria tabelas de analytics de forma idempotente para workspaces existentes."""
        with self._connect(db_path) as conn:
            with conn:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS social_metric_snapshots (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        project_slug TEXT NOT NULL,
                        channel TEXT NOT NULL,
                        account_id TEXT NOT NULL,
                        period_start TEXT NOT NULL,
                        period_end TEXT NOT NULL,
                        reach INTEGER NOT NULL,
                        impressions INTEGER NOT NULL,
                        views INTEGER NOT NULL,
                        retention_pct REAL NOT NULL,
                        bio_link_clicks INTEGER NOT NULL,
                        engagement INTEGER NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS marketplace_imports (
                        import_id TEXT PRIMARY KEY,
                        project_slug TEXT NOT NULL,
                        marketplace TEXT NOT NULL,
                        source_relpath TEXT NOT NULL,
                        file_sha256 TEXT NOT NULL,
                        row_count INTEGER NOT NULL,
                        totals_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(project_slug, file_sha256)
                    );

                    CREATE TABLE IF NOT EXISTS marketplace_metrics (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        import_id TEXT NOT NULL,
                        project_slug TEXT NOT NULL,
                        marketplace TEXT NOT NULL,
                        metric_date TEXT,
                        program TEXT,
                        clicks INTEGER NOT NULL,
                        orders INTEGER NOT NULL,
                        gross_revenue REAL NOT NULL,
                        net_commission REAL NOT NULL,
                        created_at TEXT NOT NULL
                    );
                    """
                )

    def save_social_snapshot(
        self,
        *,
        project_slug: str,
        channel: str,
        account_id: str,
        period_start: str,
        period_end: str,
        reach: int,
        impressions: int,
        views: int,
        retention_pct: float,
        bio_link_clicks: int,
        engagement: int,
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_analytics_schema(db_path)
        now = _utc_now_iso()
        with self._connect(db_path) as conn:
            with conn:
                cur = conn.execute(
                    """
                    INSERT INTO social_metric_snapshots (
                        project_slug, channel, account_id, period_start, period_end,
                        reach, impressions, views, retention_pct, bio_link_clicks,
                        engagement, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        channel,
                        account_id,
                        period_start,
                        period_end,
                        reach,
                        impressions,
                        views,
                        retention_pct,
                        bio_link_clicks,
                        engagement,
                        now,
                    ),
                )
                snapshot_id = int(cur.lastrowid)
                conn.execute(
                    """
                    INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        project_slug,
                        "SOCIAL_SNAPSHOT_INGESTED",
                        json.dumps(
                            {
                                "snapshot_id": snapshot_id,
                                "channel": channel,
                                "account_id": account_id,
                                "period_start": period_start,
                                "period_end": period_end,
                            },
                            ensure_ascii=False,
                        ),
                        now,
                    ),
                )
        return {
            "id": snapshot_id,
            "project_slug": project_slug,
            "channel": channel,
            "account_id": account_id,
            "period_start": period_start,
            "period_end": period_end,
            "reach": reach,
            "impressions": impressions,
            "views": views,
            "retention_pct": retention_pct,
            "bio_link_clicks": bio_link_clicks,
            "engagement": engagement,
            "created_at": now,
        }

    def list_social_snapshots(
        self,
        project_slug: str,
        period_start: str | None = None,
        period_end: str | None = None,
    ) -> list[dict[str, Any]]:
        db_path = self._db_path(project_slug)
        self._ensure_analytics_schema(db_path)
        clauses = ["project_slug = ?"]
        params: list[Any] = [project_slug]
        if period_start is not None:
            clauses.append("period_start >= ?")
            params.append(period_start)
        if period_end is not None:
            clauses.append("period_end <= ?")
            params.append(period_end)
        where_sql = " AND ".join(clauses)
        with self._connect(db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT id, project_slug, channel, account_id, period_start, period_end,
                       reach, impressions, views, retention_pct, bio_link_clicks,
                       engagement, created_at
                FROM social_metric_snapshots
                WHERE {where_sql}
                ORDER BY period_start ASC, id ASC
                """,
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def has_marketplace_import_sha256(self, project_slug: str, file_sha256: str) -> bool:
        db_path = self._db_path(project_slug)
        self._ensure_analytics_schema(db_path)
        with self._connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT 1 FROM marketplace_imports
                WHERE project_slug = ? AND file_sha256 = ?
                """,
                (project_slug, file_sha256),
            ).fetchone()
        return row is not None

    def save_marketplace_import(
        self,
        *,
        import_id: str,
        project_slug: str,
        marketplace: str,
        source_relpath: str,
        file_sha256: str,
        rows: list[dict[str, Any]],
        totals: dict[str, Any],
    ) -> dict[str, Any]:
        db_path = self._db_path(project_slug)
        self._ensure_analytics_schema(db_path)
        now = _utc_now_iso()
        try:
            with self._connect(db_path) as conn:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO marketplace_imports (
                            import_id, project_slug, marketplace, source_relpath,
                            file_sha256, row_count, totals_json, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            import_id,
                            project_slug,
                            marketplace,
                            source_relpath,
                            file_sha256,
                            len(rows),
                            json.dumps(totals, ensure_ascii=False),
                            now,
                        ),
                    )
                    conn.executemany(
                        """
                        INSERT INTO marketplace_metrics (
                            import_id, project_slug, marketplace, metric_date,
                            program, clicks, orders, gross_revenue, net_commission,
                            created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                import_id,
                                project_slug,
                                marketplace,
                                r.get("metric_date"),
                                r.get("program"),
                                r["clicks"],
                                r["orders"],
                                r["gross_revenue"],
                                r["net_commission"],
                                now,
                            )
                            for r in rows
                        ],
                    )
                    conn.execute(
                        """
                        INSERT INTO audit_log (project_slug, event_type, details_json, created_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            project_slug,
                            "MARKETPLACE_REPORT_IMPORTED",
                            json.dumps(
                                {
                                    "import_id": import_id,
                                    "marketplace": marketplace,
                                    "source_relpath": source_relpath,
                                    "file_sha256": file_sha256,
                                    "row_count": len(rows),
                                    "totals": totals,
                                },
                                ensure_ascii=False,
                            ),
                            now,
                        ),
                    )
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                f"Arquivo já importado anteriormente (file_sha256={file_sha256}).",
                code="DUPLICATE_IMPORT",
                details={"file_sha256": file_sha256},
            ) from exc
        return {
            "import_id": import_id,
            "project_slug": project_slug,
            "marketplace": marketplace,
            "source_relpath": source_relpath,
            "file_sha256": file_sha256,
            "row_count": len(rows),
            "totals": totals,
            "created_at": now,
        }

    def list_marketplace_metrics(
        self,
        project_slug: str,
        period_start: str | None = None,
        period_end: str | None = None,
    ) -> list[dict[str, Any]]:
        db_path = self._db_path(project_slug)
        self._ensure_analytics_schema(db_path)
        clauses = ["project_slug = ?"]
        params: list[Any] = [project_slug]
        if period_start is not None or period_end is not None:
            clauses.append("metric_date IS NOT NULL")
        if period_start is not None:
            clauses.append("metric_date >= ?")
            params.append(period_start)
        if period_end is not None:
            clauses.append("metric_date <= ?")
            params.append(period_end)
        where_sql = " AND ".join(clauses)
        with self._connect(db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT id, import_id, project_slug, marketplace, metric_date, program,
                       clicks, orders, gross_revenue, net_commission, created_at
                FROM marketplace_metrics
                WHERE {where_sql}
                ORDER BY id ASC
                """,
                params,
            ).fetchall()
        return [dict(r) for r in rows]
