"""Fonte única de DDL baseline v1, configuração segura de conexão e migrações SQLite."""

from __future__ import annotations

import contextlib
from pathlib import Path
import sqlite3
from typing import Any, Callable, Sequence

from automation.core.contracts import MigrationError, SchemaVersionError, ValidationError
from automation.core.structured_log import emit_structured_log, new_correlation_id
from automation.core.versioning import SQLITE_SCHEMA_VERSION

DEFAULT_BUSY_TIMEOUT_MS: int = 5000
DEFAULT_JOURNAL_MODE: str = "DELETE"

BASELINE_CORE_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS project_metadata (
        project_slug TEXT PRIMARY KEY,
        mode TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS research_consents (
        consent_id TEXT PRIMARY KEY,
        project_slug TEXT NOT NULL,
        source TEXT NOT NULL,
        query_scope TEXT NOT NULL,
        purpose TEXT NOT NULL,
        approved_by_user INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL
    )
    """,
    """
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
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        event_type TEXT NOT NULL,
        details_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_update
    BEFORE UPDATE ON audit_log
    BEGIN
        SELECT RAISE(ABORT, 'audit_log is append-only');
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS trg_audit_log_no_delete
    BEFORE DELETE ON audit_log
    BEGIN
        SELECT RAISE(ABORT, 'audit_log is append-only');
    END
    """,
)

BASELINE_STRATEGY_STATEMENTS: tuple[str, ...] = (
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
    )
    """,
    """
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
    )
    """,
)

BASELINE_ANALYTICS_STATEMENTS: tuple[str, ...] = (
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
    )
    """,
    """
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
    )
    """,
    """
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
    )
    """,
)

BASELINE_INFRA_STATEMENTS: tuple[str, ...] = (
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
    """,
    """
    CREATE TABLE IF NOT EXISTS published_endpoints (
        project_slug TEXT NOT NULL,
        endpoint_type TEXT NOT NULL,
        url TEXT NOT NULL,
        bundle_sha256 TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (project_slug, endpoint_type)
    )
    """,
)

BASELINE_CONTENT_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS product_dossiers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        product_id TEXT NOT NULL,
        model_name TEXT NOT NULL,
        specs_json TEXT NOT NULL,
        physical_traits_json TEXT NOT NULL,
        approx_price_range TEXT NOT NULL,
        honest_limitation TEXT NOT NULL,
        practical_tip TEXT NOT NULL,
        affiliate_url TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (project_slug, product_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS content_pieces (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        piece_id TEXT NOT NULL,
        product_id TEXT NOT NULL,
        content_format TEXT NOT NULL,
        status TEXT NOT NULL,
        max_retries_per_scene INTEGER NOT NULL,
        payload_json TEXT NOT NULL,
        rejection_reason TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (project_slug, piece_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS content_scenes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        piece_id TEXT NOT NULL,
        scene_index INTEGER NOT NULL,
        narrative_block TEXT NOT NULL,
        retry_count INTEGER NOT NULL DEFAULT 0,
        is_blocked INTEGER NOT NULL DEFAULT 0,
        unblock_reason TEXT,
        payload_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (project_slug, piece_id, scene_index)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS content_media_layers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        piece_id TEXT NOT NULL,
        media_id TEXT NOT NULL,
        layer TEXT NOT NULL,
        scene_index INTEGER,
        relative_path TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        media_format TEXT NOT NULL,
        width INTEGER,
        height INTEGER,
        duration_sec REAL,
        status TEXT NOT NULL,
        checklist_json TEXT NOT NULL,
        rejection_reason TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (project_slug, piece_id, media_id)
    )
    """,
)

BASELINE_PUBLISHING_STATEMENTS: tuple[str, ...] = (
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
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS publishing_idempotency_keys (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        project_slug TEXT NOT NULL,
        idempotency_key TEXT NOT NULL,
        queue_id TEXT NOT NULL,
        recorded_at TEXT NOT NULL,
        UNIQUE (project_slug, idempotency_key)
    )
    """,
)

BASELINE_ALL_STATEMENTS: tuple[str, ...] = (
    BASELINE_CORE_STATEMENTS
    + BASELINE_STRATEGY_STATEMENTS
    + BASELINE_ANALYTICS_STATEMENTS
    + BASELINE_INFRA_STATEMENTS
    + BASELINE_CONTENT_STATEMENTS
    + BASELINE_PUBLISHING_STATEMENTS
)

CORE_REQUIRED_TABLES: tuple[str, ...] = (
    "project_metadata",
    "research_consents",
    "external_actions",
    "audit_log",
)

OPTIONAL_FEATURE_TABLES: tuple[str, ...] = (
    "strategy_dimensions",
    "visual_assets",
    "social_metric_snapshots",
    "marketplace_imports",
    "marketplace_metrics",
    "channel_states",
    "published_endpoints",
    "product_dossiers",
    "content_pieces",
    "content_scenes",
    "content_media_layers",
    "publishing_queue",
    "publishing_idempotency_keys",
)


def configure_sqlite_connection(
    conn: sqlite3.Connection,
    *,
    readonly: bool = False,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
) -> sqlite3.Connection:
    """Aplica busy_timeout e política journal_mode=DELETE (somente escrita) fora de transação."""
    conn.execute(f"PRAGMA busy_timeout = {int(busy_timeout_ms)}")
    if not readonly:
        conn.execute(f"PRAGMA journal_mode = {DEFAULT_JOURNAL_MODE}")
    return conn


def ensure_statements(conn: sqlite3.Connection, statements: Sequence[str]) -> None:
    """Executa instruções DDL individuais sem usar executescript()."""
    for stmt in statements:
        conn.execute(stmt)


def read_user_version(db_path: Path) -> int:
    """Lê PRAGMA user_version em modo estritamente somente leitura."""
    if not db_path.is_file():
        raise ValidationError(f"Banco SQLite não encontrado: {db_path}")
    with contextlib.closing(
        sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    ) as conn:
        configure_sqlite_connection(conn, readonly=True)
        row = conn.execute("PRAGMA user_version").fetchone()
        return int(row[0]) if row else 0


def check_sqlite_schema_compatible(db_path: Path) -> int:
    """Valida que PRAGMA user_version não é mais novo que SQLITE_SCHEMA_VERSION."""
    version = read_user_version(db_path)
    if version > SQLITE_SCHEMA_VERSION:
        raise SchemaVersionError(
            f"Schema SQLite versão {version} é mais novo que o suportado ({SQLITE_SCHEMA_VERSION}).",
            details={
                "db_user_version": version,
                "supported_user_version": SQLITE_SCHEMA_VERSION,
            },
        )
    return version


def _apply_v1_baseline(conn: sqlite3.Connection) -> None:
    ensure_statements(conn, BASELINE_ALL_STATEMENTS)


_MIGRATIONS: dict[int, Callable[[sqlite3.Connection], None]] = {
    1: _apply_v1_baseline,
}


def migrate_database(
    db_path: Path,
    *,
    target_version: int | None = None,
    correlation_id: str | None = None,
    on_before_commit: Callable[[int], None] | None = None,
) -> dict[str, Any]:
    """Promove business.db de forma transacional, idempotente e sem executescript()."""
    cid = correlation_id or new_correlation_id()
    effective_target = SQLITE_SCHEMA_VERSION if target_version is None else int(target_version)
    if effective_target < 1 or effective_target > SQLITE_SCHEMA_VERSION:
        raise SchemaVersionError(
            f"Versão alvo de migração inválida: {effective_target} (máximo {SQLITE_SCHEMA_VERSION}).",
            details={"target_version": effective_target, "max_supported": SQLITE_SCHEMA_VERSION},
        )

    current_version = check_sqlite_schema_compatible(db_path)
    if current_version == effective_target:
        emit_structured_log(
            "sqlite_migration_noop",
            correlation_id=cid,
            details={"previous_version": current_version, "current_version": current_version},
        )
        return {
            "status": "ok",
            "correlation_id": cid,
            "previous_version": current_version,
            "current_version": current_version,
            "migrated": False,
            "applied_versions": [],
        }

    applied_versions: list[int] = []
    emit_structured_log(
        "sqlite_migration_started",
        correlation_id=cid,
        details={"previous_version": current_version, "target_version": effective_target},
    )

    with contextlib.closing(sqlite3.connect(db_path, isolation_level=None)) as conn:
        configure_sqlite_connection(conn, readonly=False)
        try:
            conn.execute("BEGIN IMMEDIATE")
            for next_ver in range(current_version + 1, effective_target + 1):
                handler = _MIGRATIONS.get(next_ver)
                if handler is None:
                    raise MigrationError(f"Migração ausente para versão {next_ver}.")
                handler(conn)
                conn.execute(f"PRAGMA user_version = {next_ver}")
                applied_versions.append(next_ver)
            if on_before_commit is not None:
                on_before_commit(effective_target)
            conn.execute("COMMIT")
        except Exception as exc:
            with contextlib.suppress(sqlite3.Error):
                conn.execute("ROLLBACK")
            emit_structured_log(
                "sqlite_migration_failed",
                level="ERROR",
                correlation_id=cid,
                details={"error_type": type(exc).__name__, "message": str(exc)},
            )
            if isinstance(exc, (SchemaVersionError, MigrationError)):
                raise
            raise MigrationError(
                f"Falha ao migrar banco SQLite para versão {effective_target}: {exc}",
                details={"previous_version": current_version, "target_version": effective_target},
            ) from exc

    emit_structured_log(
        "sqlite_migration_completed",
        correlation_id=cid,
        details={
            "previous_version": current_version,
            "current_version": effective_target,
            "applied_versions": applied_versions,
        },
    )
    return {
        "status": "ok",
        "correlation_id": cid,
        "previous_version": current_version,
        "current_version": effective_target,
        "migrated": True,
        "applied_versions": applied_versions,
    }
