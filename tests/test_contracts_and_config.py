"""Testes TDD para contratos tipados, erros estruturados e configuração de projeto."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import pytest

from automation.core.config import parse_workspace_mode, validate_project_slug
from automation.core.contracts import (
    ActionClass,
    ConnectorName,
    ExternalActionEnvelope,
    ProjectBinding,
    QuarantineRecord,
    ResearchConsent,
    ValidationError,
    WorkspaceMode,
)


@pytest.mark.parametrize(
    "valid_slug",
    ["meu_projeto", "promo_2026", "a", "a1_b2_c3"],
)
def test_validate_project_slug_accepts_snake_case(valid_slug: str) -> None:
    assert validate_project_slug(valid_slug) == valid_slug


@pytest.mark.parametrize(
    "invalid_slug",
    [
        "",
        "MeuProjeto",
        "meu-projeto",
        "meu projeto",
        "../outro",
        "a/b",
        "a\\b",
        "_leading",
        "trailing_",
        "double__underscore",
    ],
)
def test_validate_project_slug_rejects_invalid(invalid_slug: str) -> None:
    with pytest.raises(ValidationError):
        validate_project_slug(invalid_slug)


def test_workspace_mode_accepts_only_zero_and_existing_readonly() -> None:
    assert parse_workspace_mode("zero") == WorkspaceMode.ZERO
    assert parse_workspace_mode("existing_readonly") == WorkspaceMode.EXISTING_READONLY
    with pytest.raises(ValidationError):
        parse_workspace_mode("production")


def test_action_class_and_connector_allowlists() -> None:
    assert {c.value for c in ActionClass} == {"read", "write", "sensitive_write"}
    assert {c.value for c in ConnectorName} == {
        "cloudflare",
        "instagram",
        "facebook_cli",
        "threads",
    }


def test_external_action_envelope_allows_none_idempotency_key_for_read() -> None:
    env = ExternalActionEnvelope(
        action_id="act_1",
        project_slug="loja_tech",
        action_class=ActionClass.READ,
        connector=ConnectorName.INSTAGRAM,
        target_account_id="ig_123",
        evidence_ids=(),
        hitl_approved=False,
        idempotency_key=None,
    )
    assert env.idempotency_key is None
    assert env.source_quarantine_ids == ()


def test_project_binding_roundtrip_preserves_connector_mapping() -> None:
    binding = ProjectBinding(
        project_slug="loja_tech",
        mode=WorkspaceMode.ZERO,
        connector_accounts={
            ConnectorName.INSTAGRAM: ("ig_1", "ig_2"),
            ConnectorName.THREADS: ("th_1",),
        },
    )
    raw = binding.to_dict()
    restored = ProjectBinding.from_dict(raw)
    assert restored == binding


def test_quarantine_record_enforces_untrusted_literal() -> None:
    now = datetime.now(timezone.utc)
    rec = QuarantineRecord(
        record_id="q_1",
        source="instagram_comment",
        content_hash="abc123",
        sanitized_text="texto limpo",
        injection_detected=False,
        trust_level="untrusted",
        ingested_at=now,
    )
    assert rec.trust_level == "untrusted"

    with pytest.raises(ValidationError):
        QuarantineRecord(
            record_id="q_2",
            source="web",
            content_hash="def456",
            sanitized_text="texto",
            injection_detected=False,
            trust_level="trusted",  # type: ignore[arg-type]
            ingested_at=now,
        )


def test_research_consent_dataclass_fields() -> None:
    now = datetime.now(timezone.utc)
    consent = ResearchConsent(
        consent_id="c_1",
        source="instagram",
        query_scope="perfil_concorrente",
        purpose="benchmark",
        approved_by_user=True,
        created_at=now,
        expires_at=now + timedelta(minutes=60),
    )
    assert consent.approved_by_user is True
