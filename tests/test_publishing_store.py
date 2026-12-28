"""Testes unitários de persistência SQLite para a fila de publicação (Feature 6)."""

from __future__ import annotations

from contextlib import closing
import sqlite3

from automation.core._publishing_store import PublishingStore
from automation.core.contracts import (
    ActionClass,
    ConnectorName,
    ExternalActionEnvelope,
    ProjectBinding,
    WorkspaceMode,
)
from automation.core.state_store import StateStore


def _init_project(tmp_path) -> StateStore:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(
            project_slug="loja_ergo",
            mode=WorkspaceMode.ZERO,
            connector_accounts={
                ConnectorName.INSTAGRAM: ("ig_1",),
                ConnectorName.FACEBOOK_CLI: ("fb_1",),
                ConnectorName.THREADS: ("th_1",),
            },
        )
    )
    return store


def test_publishing_store_crud_and_idempotency_across_tables(tmp_path) -> None:
    store = _init_project(tmp_path)
    pub_store = PublishingStore(store)

    item = pub_store.create_queue_item(
        project_slug="loja_ergo",
        queue_id="pub_001",
        piece_id="reels_01",
        content_format="reels_short",
        channel="instagram",
        target_account_id="ig_1",
        scheduled_at="2026-12-29T18:00:00-03:00",
        media_hashes={"final_video": "abc123"},
        cadence_warning=None,
    )
    assert item["status"] == "scheduled"
    assert item["queue_id"] == "pub_001"
    assert item["media_hashes"] == {"final_video": "abc123"}

    fetched = pub_store.get_queue_item("loja_ergo", "pub_001")
    assert fetched is not None
    assert fetched["piece_id"] == "reels_01"

    active = pub_store.list_queue_items(
        "loja_ergo",
        statuses=("scheduled", "planned"),
        channel="instagram",
        target_account_id="ig_1",
    )
    assert len(active) == 1

    # Planejamento registra idempotency_key na publishing_queue
    planned = pub_store.mark_planned(
        project_slug="loja_ergo",
        queue_id="pub_001",
        idempotency_key="idem_wa_or_ig_001",
        plan={"connector": "instagram", "command_hint": "/opt/hatch/bin/instagram-cli"},
    )
    assert planned["status"] == "planned"
    assert planned["idempotency_key"] == "idem_wa_or_ig_001"
    assert pub_store.is_idempotency_key_used("loja_ergo", "idem_wa_or_ig_001") is True

    # Chave registrada em external_actions também deve ser detectada
    store.record_external_action(
        ExternalActionEnvelope(
            action_id="act_ext_1",
            project_slug="loja_ergo",
            action_class=ActionClass.SENSITIVE_WRITE,
            connector=ConnectorName.INSTAGRAM,
            target_account_id="ig_1",
            evidence_ids=("piece:reels_01",),
            hitl_approved=True,
            idempotency_key="idem_ext_only",
        ),
        status="approved",
    )
    assert pub_store.is_idempotency_key_used("loja_ergo", "idem_ext_only") is True

    # Confirmação final
    confirmed = pub_store.confirm_queue_item(
        project_slug="loja_ergo",
        queue_id="pub_001",
        status="published",
        evidence={"post_id": "ig_post_999"},
        failure_reason=None,
    )
    assert confirmed["status"] == "published"
    assert confirmed["evidence"] == {"post_id": "ig_post_999"}

    # Verifica tabela criada e conexões fecháveis sem lock no SQLite
    db_path = store._db_path("loja_ergo")
    with closing(sqlite3.connect(db_path)) as conn:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='publishing_queue'"
        ).fetchone()
        assert row is not None
