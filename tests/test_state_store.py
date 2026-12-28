"""Testes TDD para state_store: isolamento, triggers append-only, transações e confinamento."""

from __future__ import annotations

import contextlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import pytest

from automation.core.contracts import (
    ActionClass,
    ConnectorName,
    DuplicateIdempotencyKeyError,
    ExternalActionEnvelope,
    PathTraversalError,
    ProjectBinding,
    QuarantineRecord,
    ResearchConsent,
    WorkspaceConflictError,
    WorkspaceMode,
)
from automation.core.state_store import StateStore, resolve_confined_path


def _make_binding(slug: str = "loja_tech", mode: WorkspaceMode = WorkspaceMode.ZERO) -> ProjectBinding:
    return ProjectBinding(
        project_slug=slug,
        mode=mode,
        connector_accounts={
            ConnectorName.INSTAGRAM: ("ig_100",),
            ConnectorName.CLOUDFLARE: ("cf_200",),
        },
    )


def test_init_workspace_creates_isolated_artifacts(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    ws_path = store.init_workspace(_make_binding())

    assert ws_path == tmp_path / "workspaces" / "loja_tech"
    assert (ws_path / "config.json").is_file()
    assert (ws_path / "business.db").is_file()
    assert (ws_path / "quarantine").is_dir()

    loaded = store.load_binding("loja_tech")
    assert loaded.mode == WorkspaceMode.ZERO
    assert loaded.connector_accounts[ConnectorName.INSTAGRAM] == ("ig_100",)


def test_init_workspace_prevents_conflicting_overwrite(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(_make_binding(mode=WorkspaceMode.ZERO))

    # Reuso idempotente com mesma config funciona
    store.init_workspace(_make_binding(mode=WorkspaceMode.ZERO), idempotent_reuse=True)

    # Config conflitante falha mesmo com idempotent_reuse=True
    with pytest.raises(WorkspaceConflictError):
        store.init_workspace(_make_binding(mode=WorkspaceMode.EXISTING_READONLY), idempotent_reuse=True)

    # Sem idempotent_reuse falha mesmo com config igual
    with pytest.raises(WorkspaceConflictError):
        store.init_workspace(_make_binding(mode=WorkspaceMode.ZERO), idempotent_reuse=False)


def test_resolve_confined_path_blocks_traversal(tmp_path: Path) -> None:
    base = tmp_path / "quarantine"
    base.mkdir()
    safe = resolve_confined_path(base, "item_1.json")
    assert safe == base.resolve() / "item_1.json"

    with pytest.raises(PathTraversalError):
        resolve_confined_path(base, "../config.json")

    with pytest.raises(PathTraversalError):
        resolve_confined_path(base, "/etc/passwd")


def test_audit_log_sqlite_triggers_block_update_and_delete(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    ws_path = store.init_workspace(_make_binding())
    store.append_audit_log("loja_tech", "TEST_EVENT", {"ok": True})

    db_path = ws_path / "business.db"
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("UPDATE audit_log SET event_type = 'HACKED'")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("DELETE FROM audit_log")


def test_save_and_get_active_consent(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(_make_binding())

    now = datetime.now(timezone.utc)
    consent = ResearchConsent(
        consent_id="cons_1",
        source="instagram",
        query_scope="concorrentes_nicho",
        purpose="benchmark",
        approved_by_user=True,
        created_at=now,
        expires_at=now + timedelta(minutes=60),
    )
    store.save_consent("loja_tech", consent)
    fetched = store.get_active_consent("loja_tech", "instagram", "concorrentes_nicho")
    assert fetched is not None
    assert fetched.consent_id == "cons_1"
    assert fetched.approved_by_user is True


def test_save_quarantine_rejects_traversal_and_persists_untrusted(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(_make_binding())

    now = datetime.now(timezone.utc)
    bad_rec = QuarantineRecord(
        record_id="../escape",
        source="web",
        content_hash="h1",
        sanitized_text="ola",
        injection_detected=False,
        trust_level="untrusted",
        ingested_at=now,
    )
    with pytest.raises(PathTraversalError):
        store.save_quarantine("loja_tech", bad_rec, "ola")

    good_rec = QuarantineRecord(
        record_id="q_001",
        source="web",
        content_hash="h1",
        sanitized_text="ola",
        injection_detected=False,
        trust_level="untrusted",
        ingested_at=now,
    )
    q_file = store.save_quarantine("loja_tech", good_rec, "ola")
    assert q_file.is_file()
    loaded = store.get_quarantine_record("loja_tech", "q_001")
    assert loaded is not None
    assert loaded.trust_level == "untrusted"


def test_record_external_action_atomic_and_read_nullable_idempotency(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(_make_binding())

    # Múltiplas ações READ com idempotency_key=None não colidem no UNIQUE
    for idx in range(2):
        env_read = ExternalActionEnvelope(
            action_id=f"read_{idx}",
            project_slug="loja_tech",
            action_class=ActionClass.READ,
            connector=ConnectorName.INSTAGRAM,
            target_account_id="ig_100",
            evidence_ids=(),
            hitl_approved=False,
            idempotency_key=None,
        )
        store.record_external_action(env_read, status="approved")

    # Ação WRITE com idempotency_key duplicada dispara DuplicateIdempotencyKeyError
    env_write_1 = ExternalActionEnvelope(
        action_id="write_1",
        project_slug="loja_tech",
        action_class=ActionClass.WRITE,
        connector=ConnectorName.INSTAGRAM,
        target_account_id="ig_100",
        evidence_ids=("ev_1",),
        hitl_approved=False,
        idempotency_key="idem_unique_1",
    )
    store.record_external_action(env_write_1, status="approved")

    env_write_dup = ExternalActionEnvelope(
        action_id="write_2",
        project_slug="loja_tech",
        action_class=ActionClass.WRITE,
        connector=ConnectorName.INSTAGRAM,
        target_account_id="ig_100",
        evidence_ids=("ev_1",),
        hitl_approved=False,
        idempotency_key="idem_unique_1",
    )
    with pytest.raises(DuplicateIdempotencyKeyError):
        store.record_external_action(env_write_dup, status="approved")
