"""Testes TDD da Fase 1 (contratos, persistência infra e trava RN-SEC-04 estendida)."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from automation.core.config import load_project_config
from automation.core.contracts import (
    AccountScopeError,
    ActionClass,
    ConnectorName,
    ExternalActionEnvelope,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore


def _create_workspace(
    tmp_path: Path,
    slug: str = "loja_ergo",
    mode: WorkspaceMode = WorkspaceMode.ZERO,
    pages_name: str | None = None,
) -> tuple[StateStore, SecurityGuard]:
    store = StateStore(tmp_path)
    binding = ProjectBinding(
        project_slug=slug,
        mode=mode,
        connector_accounts={
            ConnectorName.CLOUDFLARE: ("cf_acc_1",),
            ConnectorName.INSTAGRAM: ("ig_1",),
            ConnectorName.FACEBOOK_CLI: ("fb_1",),
            ConnectorName.THREADS: ("th_1",),
        },
        cloudflare_pages_project_name=pages_name,
    )
    store.init_workspace(binding)
    return store, SecurityGuard(store)


def test_project_binding_backward_compatibility_and_pages_regex(tmp_path: Path) -> None:
    legacy_data = {
        "project_slug": "loja_ergo",
        "mode": "zero",
        "connector_accounts": {"cloudflare": ["cf_acc_1"]},
    }
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps(legacy_data), encoding="utf-8")

    binding = load_project_config(cfg_path)
    assert binding.cloudflare_pages_project_name is None
    serialized = binding.to_dict()
    assert "cloudflare_pages_project_name" not in serialized

    valid = ProjectBinding(
        project_slug="loja_ergo",
        mode=WorkspaceMode.ZERO,
        connector_accounts={ConnectorName.CLOUDFLARE: ("cf_acc_1",)},
        cloudflare_pages_project_name="meu-site-123",
    )
    assert valid.to_dict()["cloudflare_pages_project_name"] == "meu-site-123"

    for bad_name in ("", "-abc", "abc-", "MeuSite", "meu_site", "a" * 64, "site.com"):
        with pytest.raises(ValidationError):
            ProjectBinding(
                project_slug="loja_ergo",
                mode=WorkspaceMode.ZERO,
                connector_accounts={ConnectorName.CLOUDFLARE: ("cf_acc_1",)},
                cloudflare_pages_project_name=bad_name,
            )


def test_bind_cloudflare_pages_in_all_modes_and_preserve_on_transition(tmp_path: Path) -> None:
    store, _ = _create_workspace(tmp_path, slug="proj_ro", mode=WorkspaceMode.EXISTING_READONLY)
    bound = store.bind_cloudflare_pages("proj_ro", "ergo-links-prod")
    assert bound.cloudflare_pages_project_name == "ergo-links-prod"
    assert store.load_binding("proj_ro").cloudflare_pages_project_name == "ergo-links-prod"

    audit_events = [ev["event_type"] for ev in store.read_audit_log("proj_ro")]
    assert "CLOUDFLARE_PAGES_BOUND" in audit_events

    transitioned = store.transition_workspace_mode("proj_ro", WorkspaceMode.EXISTING_ACTIVE)
    assert transitioned.mode == WorkspaceMode.EXISTING_ACTIVE
    assert transitioned.cloudflare_pages_project_name == "ergo-links-prod"
    assert store.load_binding("proj_ro").cloudflare_pages_project_name == "ergo-links-prod"


def test_channel_states_and_published_endpoints_transitions(tmp_path: Path) -> None:
    store, _ = _create_workspace(tmp_path)

    # Bloqueia salto direto pending -> applied ou manual_confirmed
    with pytest.raises(ValidationError):
        store.upsert_channel_state(
            project_slug="loja_ergo",
            channel="instagram",
            step_key="update-bio",
            status="applied",
            evidence_ids=("ev_1",),
            plan={},
        )

    # Ciclo válido: pending -> planned -> applied -> planned (re-planeamento)
    st1 = store.upsert_channel_state(
        project_slug="loja_ergo",
        channel="instagram",
        step_key="update-bio",
        status="planned",
        evidence_ids=("ev_plan",),
        plan={"command": "instagram-cli update-bio"},
    )
    assert st1["status"] == "planned"

    st2 = store.upsert_channel_state(
        project_slug="loja_ergo",
        channel="instagram",
        step_key="update-bio",
        status="applied",
        evidence_ids=("ev_done",),
        plan={"command": "instagram-cli update-bio"},
    )
    assert st2["status"] == "applied"

    st3 = store.upsert_channel_state(
        project_slug="loja_ergo",
        channel="instagram",
        step_key="update-bio",
        status="planned",
        evidence_ids=("ev_replan",),
        plan={"command": "instagram-cli update-bio --v2"},
    )
    assert st3["status"] == "planned"

    store.save_published_endpoint(
        project_slug="loja_ergo",
        endpoint_type="cloudflare_pages",
        url="https://ergo-links.pages.dev",
        bundle_sha256="abc123",
    )
    ep = store.get_published_endpoint("loja_ergo", "cloudflare_pages")
    assert ep is not None
    assert ep["url"] == "https://ergo-links.pages.dev"
    assert ep["bundle_sha256"] == "abc123"


def test_security_guard_extended_rn_sec_04_blocks_without_burning_idempotency(
    tmp_path: Path,
) -> None:
    store, guard = _create_workspace(tmp_path, pages_name=None)

    # target_resource=None continua compatível com testes da Feature 1
    env_legacy = ExternalActionEnvelope(
        action_id="act_legacy",
        project_slug="loja_ergo",
        action_class=ActionClass.SENSITIVE_WRITE,
        connector=ConnectorName.CLOUDFLARE,
        target_account_id="cf_acc_1",
        evidence_ids=("ev_1",),
        hitl_approved=True,
        idempotency_key="idem_legacy_1",
    )
    guard.validate_external_action(env_legacy)

    # target_resource="" quando não há vínculo bloqueia com AccountScopeError sem queimar idempotency_key
    env_unbound = ExternalActionEnvelope(
        action_id="act_unbound",
        project_slug="loja_ergo",
        action_class=ActionClass.SENSITIVE_WRITE,
        connector=ConnectorName.CLOUDFLARE,
        target_account_id="cf_acc_1",
        evidence_ids=("ev_bundle",),
        hitl_approved=True,
        idempotency_key="idem_pages_1",
        target_resource="",
    )
    with pytest.raises(AccountScopeError):
        guard.validate_external_action(env_unbound)
    assert not store.has_idempotency_key("loja_ergo", "idem_pages_1")

    # Vincula projeto e testa divergência
    store.bind_cloudflare_pages("loja_ergo", "ergo-links")
    env_mismatch = ExternalActionEnvelope(
        action_id="act_mismatch",
        project_slug="loja_ergo",
        action_class=ActionClass.SENSITIVE_WRITE,
        connector=ConnectorName.CLOUDFLARE,
        target_account_id="cf_acc_1",
        evidence_ids=("ev_bundle",),
        hitl_approved=True,
        idempotency_key="idem_pages_1",
        target_resource="outro-site",
    )
    with pytest.raises(AccountScopeError):
        guard.validate_external_action(env_mismatch)
    assert not store.has_idempotency_key("loja_ergo", "idem_pages_1")

    # Mesmo projeto autorizado passa e consome idempotency_key
    env_ok = ExternalActionEnvelope(
        action_id="act_ok",
        project_slug="loja_ergo",
        action_class=ActionClass.SENSITIVE_WRITE,
        connector=ConnectorName.CLOUDFLARE,
        target_account_id="cf_acc_1",
        evidence_ids=("ev_bundle",),
        hitl_approved=True,
        idempotency_key="idem_pages_1",
        target_resource="ergo-links",
    )
    guard.validate_external_action(env_ok)
    assert store.has_idempotency_key("loja_ergo", "idem_pages_1")
