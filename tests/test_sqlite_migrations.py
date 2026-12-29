"""Testes TDD para migrações SQLite versionadas, paridade estrutural e concorrência."""

from __future__ import annotations

import contextlib
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import pytest

from automation.core._dashboard_collector import DashboardCollector, FreshnessThresholds
from automation.core._publishing_store import PublishingStore
from automation.core.config import save_project_config
from automation.core.contracts import (
    ConnectorName,
    MigrationError,
    ProjectBinding,
    SchemaVersionError,
    WorkspaceMode,
)
from automation.core.sqlite_migrations import (
    DEFAULT_BUSY_TIMEOUT_MS,
    configure_sqlite_connection,
    migrate_database,
    read_user_version,
)
from automation.core.state_store import StateStore
from automation.core.versioning import SQLITE_SCHEMA_VERSION, WORKSPACE_SCHEMA_VERSION


def _make_binding(slug: str = "loja_tech") -> ProjectBinding:
    return ProjectBinding(
        project_slug=slug,
        mode=WorkspaceMode.ZERO,
        connector_accounts={ConnectorName.INSTAGRAM: ("ig_100",)},
    )


def _schema_signature(db_path: Path) -> tuple[dict[str, list[str]], set[str]]:
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
        ]
        cols_by_table: dict[str, list[str]] = {}
        for tbl in tables:
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({tbl})").fetchall()]
            cols_by_table[tbl] = cols
        triggers = {
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='trigger' ORDER BY name"
            ).fetchall()
        }
    return cols_by_table, triggers


def _create_legacy_v0_workspace(root_dir: Path, slug: str = "loja_legada") -> Path:
    ws_dir = root_dir / "workspaces" / slug
    ws_dir.mkdir(parents=True, exist_ok=True)
    (ws_dir / "quarantine").mkdir(exist_ok=True)
    save_project_config(ws_dir / "config.json", _make_binding(slug))

    db_path = ws_dir / "business.db"
    now = "2026-12-28T12:00:00+00:00"
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.executescript(
                """
                CREATE TABLE project_metadata (
                    project_slug TEXT PRIMARY KEY,
                    mode TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE research_consents (
                    consent_id TEXT PRIMARY KEY,
                    project_slug TEXT NOT NULL,
                    source TEXT NOT NULL,
                    query_scope TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    approved_by_user INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_slug TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE strategy_dimensions (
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
                CREATE TABLE social_metric_snapshots (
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
                CREATE TABLE product_dossiers (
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
                );
                CREATE TABLE content_pieces (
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
                );
                CREATE TABLE publishing_queue (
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
                """
            )
            conn.execute(
                "INSERT INTO project_metadata VALUES (?, 'zero', ?, ?)",
                (slug, now, now),
            )
            conn.execute(
                "INSERT INTO research_consents VALUES ('c_1', ?, 'instagram', 'bench', 'pesquisa', 1, ?, ?)",
                (slug, now, "2026-12-30T12:00:00+00:00"),
            )
            conn.execute(
                "INSERT INTO audit_log (project_slug, event_type, details_json, created_at) VALUES (?, 'LEGACY_EVENT', '{}', ?)",
                (slug, now),
            )
            conn.execute(
                "INSERT INTO strategy_dimensions (project_slug, dimension, version, status, payload_json, created_at, updated_at) VALUES (?, 'niche', 1, 'approved', '{}', ?, ?)",
                (slug, now, now),
            )
            conn.execute(
                "INSERT INTO social_metric_snapshots (project_slug, channel, account_id, period_start, period_end, reach, impressions, views, retention_pct, bio_link_clicks, engagement, created_at) VALUES (?, 'instagram', 'ig_100', ?, ?, 100, 200, 150, 45.0, 10, 25, ?)",
                (slug, now, now, now),
            )
            conn.execute(
                "INSERT INTO product_dossiers (project_slug, product_id, model_name, specs_json, physical_traits_json, approx_price_range, honest_limitation, practical_tip, affiliate_url, created_at, updated_at) VALUES (?, 'prod_1', 'Item Demo', '{}', '{}', 'R$ 100', 'Bateria media', 'Usar em casa', 'https://exemplo.com/p', ?, ?)",
                (slug, now, now),
            )
            conn.execute(
                "INSERT INTO content_pieces (project_slug, piece_id, product_id, content_format, status, max_retries_per_scene, payload_json, created_at, updated_at) VALUES (?, 'piece_1', 'prod_1', 'reels_short', 'draft', 2, '{}', ?, ?)",
                (slug, now, now),
            )
            conn.execute(
                "INSERT INTO publishing_queue (project_slug, queue_id, piece_id, content_format, channel, target_account_id, scheduled_at, status, media_hashes_json, created_at, updated_at) VALUES (?, 'q_1', 'piece_1', 'reels_short', 'instagram', 'ig_100', ?, 'scheduled', '[]', ?, ?)",
                (slug, now, now, now),
            )
            conn.execute("PRAGMA user_version = 0")
    return db_path


def test_init_workspace_creates_v1_schema_and_preserves_semver_constant(tmp_path: Path) -> None:
    assert SQLITE_SCHEMA_VERSION == 1
    assert WORKSPACE_SCHEMA_VERSION == "1.0.0"

    store = StateStore(tmp_path)
    ws_dir = store.init_workspace(_make_binding("loja_nova"))
    db_path = ws_dir / "business.db"

    assert read_user_version(db_path) == 1
    cols, triggers = _schema_signature(db_path)
    assert len(cols) == 17
    assert triggers == {"trg_audit_log_no_update", "trg_audit_log_no_delete"}


def test_migrate_legacy_v0_to_v1_preserves_data_and_matches_new_schema(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    new_ws = store.init_workspace(_make_binding("loja_nova"))
    legacy_db = _create_legacy_v0_workspace(tmp_path, "loja_legada")

    assert read_user_version(legacy_db) == 0

    result = migrate_database(legacy_db, correlation_id="corr_mig_1")
    assert result["status"] == "ok"
    assert result["previous_version"] == 0
    assert result["current_version"] == 1
    assert result["migrated"] is True
    assert read_user_version(legacy_db) == 1

    # Paridade estrutural exata (17 tabelas, mesmas colunas e 2 triggers)
    assert _schema_signature(legacy_db) == _schema_signature(new_ws / "business.db")

    # Dados legados preservados integralmente
    with contextlib.closing(sqlite3.connect(legacy_db)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM content_pieces").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM product_dossiers").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM publishing_queue").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM research_consents").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM strategy_dimensions").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM social_metric_snapshots").fetchone()[0] == 1

    # Idempotência na segunda execução
    second = migrate_database(legacy_db, correlation_id="corr_mig_2")
    assert second["migrated"] is False
    assert second["previous_version"] == 1
    assert second["current_version"] == 1


def test_migrate_rolls_back_atomically_on_simulated_failure(tmp_path: Path) -> None:
    legacy_db = _create_legacy_v0_workspace(tmp_path, "loja_falha")
    assert read_user_version(legacy_db) == 0

    def _boom(_version: int) -> None:
        raise RuntimeError("falha simulada antes do commit")

    with pytest.raises(MigrationError):
        migrate_database(legacy_db, on_before_commit=_boom)

    # Nem user_version nem novas tabelas foram persistidas
    assert read_user_version(legacy_db) == 0
    cols, triggers = _schema_signature(legacy_db)
    assert "channel_states" not in cols
    assert triggers == set()


def test_future_user_version_is_rejected_without_modification(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    ws_dir = store.init_workspace(_make_binding("loja_futura"))
    db_path = ws_dir / "business.db"

    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.execute("PRAGMA user_version = 99")

    with pytest.raises(SchemaVersionError):
        migrate_database(db_path)

    assert read_user_version(db_path) == 99


def test_reads_do_not_silently_migrate_legacy_v0(tmp_path: Path) -> None:
    legacy_db = _create_legacy_v0_workspace(tmp_path, "loja_ro")
    store = StateStore(tmp_path)
    assert store.load_binding("loja_ro").project_slug == "loja_ro"
    assert store.read_audit_log("loja_ro")

    collector = DashboardCollector(tmp_path)
    projects, invalid = collector.collect_all(
        datetime.now(timezone.utc), FreshnessThresholds()
    )
    assert len(projects) == 1
    assert invalid == []
    assert read_user_version(legacy_db) == 0


def test_connections_apply_busy_timeout_and_delete_journal_mode(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    ws_dir = store.init_workspace(_make_binding("loja_conn"))
    db_path = ws_dir / "business.db"

    with store._connect(db_path) as conn:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == DEFAULT_BUSY_TIMEOUT_MS
        assert str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower() == "delete"

    pub_store = PublishingStore(store)
    with contextlib.closing(pub_store._connect(db_path)) as conn:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == DEFAULT_BUSY_TIMEOUT_MS

    with DashboardCollector._open_readonly_db(db_path) as conn:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == DEFAULT_BUSY_TIMEOUT_MS

    # configure_sqlite_connection em readonly=True não falha
    with contextlib.closing(
        sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    ) as ro_conn:
        configure_sqlite_connection(ro_conn, readonly=True)
        assert ro_conn.execute("PRAGMA busy_timeout").fetchone()[0] == DEFAULT_BUSY_TIMEOUT_MS
