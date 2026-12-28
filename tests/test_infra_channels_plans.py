"""Testes TDD da Fase 3 (deploy Cloudflare, canais Meta, kit WhatsApp e confirmação)."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import pytest

from automation.core.contracts import (
    AccountScopeError,
    ConnectorName,
    HitlApprovalRequiredError,
    ProjectBinding,
    ReadOnlyModeError,
    ValidationError,
    WorkspaceMode,
)
from automation.core.infra_channels_engine import InfraChannelsEngine
from automation.core.media_inspect import VisualAssetManager
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from tests.test_infra_bundle_engine import _make_png, _register_and_approve_asset, _seed_approved_strategy


def _setup_ready_project(
    tmp_path: Path,
    *,
    mode: WorkspaceMode = WorkspaceMode.ZERO,
    pages_name: str | None = "ergo-links",
) -> tuple[StateStore, SecurityGuard, InfraChannelsEngine]:
    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    store.init_workspace(
        ProjectBinding(
            project_slug="loja_ergo",
            mode=mode,
            connector_accounts={
                ConnectorName.CLOUDFLARE: ("cf_1",),
                ConnectorName.INSTAGRAM: ("ig_1",),
                ConnectorName.FACEBOOK_CLI: ("fb_1",),
                ConnectorName.THREADS: ("th_1",),
            },
            cloudflare_pages_project_name=pages_name,
        )
    )
    _seed_approved_strategy(store, guard)
    _register_and_approve_asset(
        store, "loja_ergo", "link_page_banner", "banner.png", _make_png(1200, 600)
    )
    _register_and_approve_asset(
        store, "loja_ergo", "profile_picture", "avatar.png", _make_png(512, 512)
    )
    _register_and_approve_asset(
        store, "loja_ergo", "facebook_cover", "fb_cover.png", _make_png(820, 312)
    )
    infra = InfraChannelsEngine(store, guard)
    infra.build_cloudflare_bundle(
        "loja_ergo",
        links=[{"label": "Cadeira Ergo", "url": "https://parceiro.example.com/cadeira"}],
    )
    return store, guard, infra


def test_cloudflare_deploy_plan_security_and_bundle_integrity(tmp_path: Path) -> None:
    store, _, infra = _setup_ready_project(tmp_path, pages_name=None)

    # Sem vínculo Pages -> AccountScopeError sem queimar idempotency_key
    with pytest.raises(AccountScopeError):
        infra.plan_cloudflare_deploy(
            "loja_ergo",
            account_id="cf_1",
            idempotency_key="idem_cf_1",
            hitl_approved=True,
        )
    assert not store.has_idempotency_key("loja_ergo", "idem_cf_1")

    store.bind_cloudflare_pages("loja_ergo", "ergo-links")

    # Nome divergente -> AccountScopeError sem queimar idempotency_key
    with pytest.raises(AccountScopeError):
        infra.plan_cloudflare_deploy(
            "loja_ergo",
            account_id="cf_1",
            idempotency_key="idem_cf_1",
            hitl_approved=True,
            pages_project_name="outro-projeto",
        )
    assert not store.has_idempotency_key("loja_ergo", "idem_cf_1")

    # Sem HITL -> HitlApprovalRequiredError sem queimar idempotency_key
    with pytest.raises(HitlApprovalRequiredError):
        infra.plan_cloudflare_deploy(
            "loja_ergo",
            account_id="cf_1",
            idempotency_key="idem_cf_1",
            hitl_approved=False,
        )
    assert not store.has_idempotency_key("loja_ergo", "idem_cf_1")

    # Ficheiro extra/intruso no bundle -> bloqueia antes de chamar SecurityGuard
    bundle_dir = store.workspace_dir("loja_ergo") / "deploy" / "cloudflare_pages"
    rogue = bundle_dir / "rogue.js"
    rogue.write_text("alert(1)", encoding="utf-8")
    with pytest.raises(ValidationError) as exc_rogue:
        infra.plan_cloudflare_deploy(
            "loja_ergo",
            account_id="cf_1",
            idempotency_key="idem_cf_1",
            hitl_approved=True,
        )
    assert exc_rogue.value.code == "BUNDLE_INTEGRITY_MISMATCH"
    assert not store.has_idempotency_key("loja_ergo", "idem_cf_1")
    rogue.unlink()

    # Adulteração de index.html -> bloqueia
    index_path = bundle_dir / "index.html"
    orig_html = index_path.read_text(encoding="utf-8")
    index_path.write_text(orig_html + "<!-- tampered -->", encoding="utf-8")
    with pytest.raises(ValidationError) as exc_tamper:
        infra.plan_cloudflare_deploy(
            "loja_ergo",
            account_id="cf_1",
            idempotency_key="idem_cf_1",
            hitl_approved=True,
        )
    assert exc_tamper.value.code == "BUNDLE_INTEGRITY_MISMATCH"
    index_path.write_text(orig_html, encoding="utf-8")

    # Plano válido
    plan = infra.plan_cloudflare_deploy(
        "loja_ergo",
        account_id="cf_1",
        idempotency_key="idem_cf_1",
        hitl_approved=True,
    )
    assert plan["status"] == "ok"
    assert plan["channel_state"]["status"] == "planned"
    assert plan["plan"]["pages_project_name"] == "ergo-links"
    assert "/opt/hatch/bin/cloudflare" in plan["plan"]["connector_binary"]

    # Registo de URL publicada
    reg = infra.register_published_url("loja_ergo", "https://ergo-links.pages.dev")
    assert reg["url"] == "https://ergo-links.pages.dev"


def test_readonly_blocks_sensitive_writes_but_allows_facebook_threads_read_checklists(
    tmp_path: Path,
) -> None:
    store, _, infra = _setup_ready_project(tmp_path, mode=WorkspaceMode.EXISTING_READONLY)

    # Deploy Cloudflare bloqueado em existing_readonly
    with pytest.raises(ReadOnlyModeError):
        infra.plan_cloudflare_deploy(
            "loja_ergo",
            account_id="cf_1",
            idempotency_key="idem_ro_cf",
            hitl_approved=True,
        )

    # Instagram update-bio bloqueado em existing_readonly
    with pytest.raises(ReadOnlyModeError):
        infra.plan_channel_setup(
            "loja_ergo",
            "instagram",
            account_id="ig_1",
            step_key="update-bio",
            idempotency_key="idem_ro_ig",
            hitl_approved=True,
        )

    # Facebook e Threads usam ActionClass.READ e funcionam em existing_readonly
    fb_res = infra.plan_channel_setup(
        "loja_ergo",
        "facebook",
        account_id="fb_1",
        step_key="setup_checklist",
    )
    assert Path(fb_res["json_path"]).is_file()
    assert Path(fb_res["markdown_path"]).is_file()
    assert fb_res["channel_state"]["status"] == "planned"

    th_res = infra.plan_channel_setup(
        "loja_ergo",
        "threads",
        account_id="th_1",
        step_key="setup_checklist",
    )
    assert Path(th_res["json_path"]).is_file()
    assert Path(th_res["markdown_path"]).is_file()

    # Confirmação manual
    conf = infra.confirm_channel_step(
        "loja_ergo",
        "facebook",
        "setup_checklist",
        "manual_confirmed",
        ("ev_fb_manual",),
    )
    assert conf["status"] == "manual_confirmed"


def test_instagram_steps_and_whatsapp_kit_require_published_url(tmp_path: Path) -> None:
    store, _, infra = _setup_ready_project(tmp_path, mode=WorkspaceMode.ZERO)

    # Sem URL publicada -> update-link e whatsapp bloqueiam antes de queimar idempotency_key
    with pytest.raises(ValidationError) as exc_ig:
        infra.plan_channel_setup(
            "loja_ergo",
            "instagram",
            account_id="ig_1",
            step_key="update-link",
            idempotency_key="idem_ig_link",
            hitl_approved=True,
        )
    assert exc_ig.value.code == "PRECONDITION_NOT_MET"
    assert not store.has_idempotency_key("loja_ergo", "idem_ig_link")

    with pytest.raises(ValidationError) as exc_wa:
        infra.plan_channel_setup("loja_ergo", "whatsapp", step_key="setup_kit")
    assert exc_wa.value.code == "PRECONDITION_NOT_MET"

    # Faz deploy plan + registra URL publicada
    infra.plan_cloudflare_deploy(
        "loja_ergo",
        account_id="cf_1",
        idempotency_key="idem_cf_ok",
        hitl_approved=True,
    )
    infra.register_published_url("loja_ergo", "https://ergo-links.pages.dev")

    ig_bio = infra.plan_channel_setup(
        "loja_ergo",
        "instagram",
        account_id="ig_1",
        step_key="update-bio",
        idempotency_key="idem_ig_bio",
        hitl_approved=True,
    )
    assert ig_bio["plan"]["step_key"] == "update-bio"

    ig_link = infra.plan_channel_setup(
        "loja_ergo",
        "instagram",
        account_id="ig_1",
        step_key="update-link",
        idempotency_key="idem_ig_link",
        hitl_approved=True,
    )
    assert ig_link["plan"]["url"] == "https://ergo-links.pages.dev"

    ig_pic = infra.plan_channel_setup(
        "loja_ergo",
        "instagram",
        account_id="ig_1",
        step_key="set-profile-picture",
        idempotency_key="idem_ig_pic",
        hitl_approved=True,
    )
    assert "avatar.png" in ig_pic["plan"]["asset_relative_path"]

    wa_kit = infra.plan_channel_setup("loja_ergo", "whatsapp", step_key="setup_kit")
    wa_json = json.loads(Path(wa_kit["json_path"]).read_text(encoding="utf-8"))
    assert wa_json["published_url"] == "https://ergo-links.pages.dev"
    assert wa_json["channel_name"] == "ErgoFoco"
    assert "ErgoFoco" in wa_json["welcome_message"]
