"""Testes de regressão para lacunas reais de isolamento, RN-SEC-04 cross-project e CLI."""

from __future__ import annotations

from pathlib import Path
import pytest

from automation.core import cli
from automation.core.contracts import (
    AccountScopeError,
    ActionClass,
    ConnectorName,
    ConsentRequiredError,
    ExternalActionEnvelope,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore


def _setup_two_projects(tmp_path: Path) -> tuple[StateStore, SecurityGuard]:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(
            project_slug="proj_a",
            mode=WorkspaceMode.ZERO,
            connector_accounts={
                ConnectorName.INSTAGRAM: ("ig_a",),
                ConnectorName.THREADS: ("th_a",),
            },
        )
    )
    store.init_workspace(
        ProjectBinding(
            project_slug="proj_b",
            mode=WorkspaceMode.ZERO,
            connector_accounts={
                ConnectorName.INSTAGRAM: ("ig_b",),
                ConnectorName.THREADS: ("th_b",),
            },
        )
    )
    return store, SecurityGuard(store)


def test_rn_sec_04_cross_project_account_isolation(tmp_path: Path) -> None:
    store, guard = _setup_two_projects(tmp_path)

    env_cross_project = ExternalActionEnvelope(
        action_id="act_cross_proj",
        project_slug="proj_b",
        action_class=ActionClass.SENSITIVE_WRITE,
        connector=ConnectorName.INSTAGRAM,
        target_account_id="ig_a",
        evidence_ids=("ev_1",),
        hitl_approved=True,
        idempotency_key="idem_cross_1",
    )

    with pytest.raises(AccountScopeError):
        guard.validate_external_action(env_cross_project)

    assert store.has_idempotency_key("proj_b", "idem_cross_1") is False
    audit_events = [entry["event_type"] for entry in store.read_audit_log("proj_b")]
    assert "SECURITY_BLOCKED" in audit_events


def test_workspace_state_isolation_between_concurrent_projects(tmp_path: Path) -> None:
    store, guard = _setup_two_projects(tmp_path)

    consent_a = guard.build_research_consent(
        source="instagram",
        query_scope="nicho_generico",
        purpose="benchmark",
        approved_by_user=True,
    )
    guard.record_research_consent("proj_a", consent_a)
    guard.ingest_quarantine(
        "proj_a",
        record_id="q_a",
        source="instagram_comment",
        raw_text="Comentário genérico de produto",
    )
    guard.validate_external_action(
        ExternalActionEnvelope(
            action_id="act_a_1",
            project_slug="proj_a",
            action_class=ActionClass.WRITE,
            connector=ConnectorName.INSTAGRAM,
            target_account_id="ig_a",
            evidence_ids=("ev_a_1",),
            hitl_approved=True,
            idempotency_key="idem_shared",
        )
    )

    # proj_b não herda consentimento, quarentena, idempotency_key nem audit_log de proj_a
    with pytest.raises(ConsentRequiredError):
        guard.check_research_consent(
            "proj_b",
            source="instagram",
            query_scope="nicho_generico",
            purpose="benchmark",
        )

    assert store.get_quarantine_record("proj_b", "q_a") is None
    assert store.has_idempotency_key("proj_b", "idem_shared") is False

    # Mesma idempotency_key pode ser usada legitimamente em proj_b sem colisão
    guard.validate_external_action(
        ExternalActionEnvelope(
            action_id="act_b_1",
            project_slug="proj_b",
            action_class=ActionClass.WRITE,
            connector=ConnectorName.INSTAGRAM,
            target_account_id="ig_b",
            evidence_ids=("ev_b_1",),
            hitl_approved=True,
            idempotency_key="idem_shared",
        )
    )
    assert store.has_idempotency_key("proj_b", "idem_shared") is True
    audit_b = store.read_audit_log("proj_b")
    assert all(entry.get("project_slug") == "proj_b" for entry in audit_b)


def test_mode_regression_blocked_and_invalid_cli_fails_nonzero(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(
            project_slug="proj_mode",
            mode=WorkspaceMode.EXISTING_READONLY,
            connector_accounts={ConnectorName.INSTAGRAM: ("ig_m",)},
        )
    )
    store.save_strategy_dimension(
        project_slug="proj_mode",
        dimension="existing_account_audit",
        status="approved",
        payload={
            "current_positioning": "Catálogo genérico",
            "bio_gaps": ["Sem link"],
            "transition_plan": ["Atualizar bio"],
        },
    )
    guard = SecurityGuard(store)
    updated = guard.transition_to_existing_active("proj_mode", operator_confirmed=True)
    assert updated.mode == WorkspaceMode.EXISTING_ACTIVE

    # Impede reinicialização / regressão para zero ou existing_readonly
    for target_mode in (WorkspaceMode.ZERO, WorkspaceMode.EXISTING_READONLY):
        with pytest.raises(ValidationError):
            store.init_workspace(
                ProjectBinding(
                    project_slug="proj_mode",
                    mode=target_mode,
                    connector_accounts={ConnectorName.INSTAGRAM: ("ig_m",)},
                )
            )
    assert store.load_binding("proj_mode").mode == WorkspaceMode.EXISTING_ACTIVE

    with pytest.raises(ValidationError):
        guard.transition_to_existing_active("proj_mode", operator_confirmed=True)

    # CLI falha com exit code != 0 para subcomando inexistente e JSON malformado
    assert cli.main(["--root-dir", str(tmp_path), "comando-inexistente"]) != 0
    assert (
        cli.main(
            [
                "--root-dir",
                str(tmp_path),
                "init-workspace",
                "--project-slug",
                "proj_cli",
                "--mode",
                "zero",
                "--accounts-json",
                "{json-invalido",
            ]
        )
        != 0
    )
