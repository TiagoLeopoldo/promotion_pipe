"""Testes de contrato 100% offline para conectores sociais, Cloudflare, WhatsApp e Marketplaces."""

from __future__ import annotations

from pathlib import Path
import struct
import pytest

from automation.core import cli
from automation.core.analytics_engine import AnalyticsEngine
from automation.core.contracts import (
    ConnectorName,
    MissingEvidenceError,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)
from automation.core.infra_channels_engine import InfraChannelsEngine
from automation.core.publishing_engine import PublishingEngine
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore


def _minimal_png_bytes(width: int, height: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def _minimal_mp4_bytes(timescale: int = 1000, duration: int = 15000) -> bytes:
    ftyp = struct.pack(">I", 12) + b"ftyp" + b"isom"
    mvhd_body = struct.pack(">B3sIIII", 0, b"\x00\x00\x00", 0, 0, timescale, duration) + (b"\x00" * 80)
    mvhd = struct.pack(">I", 8 + len(mvhd_body)) + b"mvhd" + mvhd_body
    moov = struct.pack(">I", 8 + len(mvhd)) + b"moov" + mvhd
    return ftyp + moov


def _setup_contract_project(tmp_path: Path) -> tuple[StateStore, SecurityGuard, PublishingEngine, InfraChannelsEngine, AnalyticsEngine, str, str]:
    store = StateStore(tmp_path)
    slug = "proj_contrato"
    store.init_workspace(
        ProjectBinding(
            project_slug=slug,
            mode=WorkspaceMode.ZERO,
            connector_accounts={
                ConnectorName.INSTAGRAM: ("ig_acc_1",),
                ConnectorName.FACEBOOK_CLI: ("fb_acc_1",),
                ConnectorName.THREADS: ("th_acc_1",),
                ConnectorName.CLOUDFLARE: ("cf_acc_1",),
            },
            cloudflare_pages_project_name="proj-contrato-pages",
        )
    )
    guard = SecurityGuard(store)
    infra = InfraChannelsEngine(store, guard)
    pub = PublishingEngine(store, guard)
    analytics = AnalyticsEngine(store, guard)

    store.save_strategy_dimension(
        project_slug=slug,
        dimension="business_core",
        status="approved",
        payload={"niche": "Utilidades domésticas", "subniche": "Garrafas térmicas"},
    )
    store.save_strategy_dimension(
        project_slug=slug,
        dimension="audience_profile",
        status="approved",
        payload={"language_dictionary": {"termos_usar": ["praticidade"], "cliches_banir": ["milagroso"]}},
    )
    store.save_strategy_dimension(
        project_slug=slug,
        dimension="voice_and_compliance",
        status="approved",
        payload={"tone": "direto e honesto", "disclosures": ["Contém link de afiliado."]},
    )
    store.save_strategy_dimension(
        project_slug=slug,
        dimension="editorial_and_goals",
        status="approved",
        payload={"weekly_cadence": {"instagram": 5, "facebook_cli": 5, "threads": 5}},
    )
    store.save_strategy_dimension(
        project_slug=slug,
        dimension="brand_identity",
        status="approved",
        payload={
            "selected_name": "Casa Prática",
            "instagram_bio": "Dicas e achados testados.",
            "facebook_description": "Achados verificados para o dia a dia.",
            "palette": {
                "primary": "#111111",
                "secondary": "#FFFFFF",
                "bg_light": "#FFFFFF",
                "text_primary": "#111111",
                "cta_bg": "#111111",
                "cta_text": "#FFFFFF",
            },
            "link_page_slug": "casa-pratica",
        },
    )
    store.save_published_endpoint(
        project_slug=slug,
        endpoint_type="cloudflare_pages",
        url="https://casa-pratica.pages.dev",
        bundle_sha256="a" * 64,
    )
    ws_dir = store.workspace_dir(slug)
    assets_dir = ws_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    avatar_rel = "avatar.png"
    (assets_dir / avatar_rel).write_bytes(_minimal_png_bytes(400, 400))
    from automation.core.media_inspect import VisualAssetManager

    vam = VisualAssetManager(store)
    vam.create_briefing(slug, "profile_picture", {"style": "clean"})
    vam.register_generated(slug, "profile_picture", avatar_rel)
    vam.review_asset(slug, "profile_picture", "approved")

    banner_rel = "banner.png"
    (assets_dir / banner_rel).write_bytes(_minimal_png_bytes(1200, 400))
    vam.create_briefing(slug, "link_page_banner", {"style": "clean"})
    vam.register_generated(slug, "link_page_banner", banner_rel)
    vam.review_asset(slug, "link_page_banner", "approved")

    pub.content.save_product_dossier(
        slug,
        {
            "product_id": "prod_1",
            "model_name": "Garrafa Térmica",
            "specs": {"capacity_ml": 500},
            "physical_traits": {"cor": "preta", "formato": "cilindrico"},
            "approx_price_range": "R$ 80 a R$ 120",
            "honest_limitation": "Não vai ao micro-ondas.",
            "practical_tip": "Pré-resfriar antes de usar.",
            "affiliate_url": "https://example.com/p/garrafa",
        },
    )
    reel = pub.content.create_content_piece(
        slug,
        "prod_1",
        "reels_short",
        {
            "piece_id": "reel_contrato_1",
            "title": "Teste Garrafa",
            "target_duration_sec": 10,
            "audio_direction": "Voz limpa em primeiro plano.",
            "conar_ai_disclosure": "Publicidade | Conteúdo com apoio de IA.",
            "cta_text": "Veja os detalhes em casa-pratica.pages.dev.",
            "funnel_url": "https://casa-pratica.pages.dev",
            "narrative_blocks": {
                "hook_0_3s": "Segura gelo mesmo?",
                "product_value": "Mantém bebida gelada por horas.",
                "physical_demo": "Corpo preto cilindrico.",
                "specs_benefit": "Capacidade 500ml.",
                "honesty_emotion": "Não vai ao micro-ondas.",
                "verdict_cta": "Veja no link da bio.",
            },
            "overlays": [
                {
                    "beat": 1,
                    "text": "500ml térmica",
                    "fg_color": "#111111",
                    "bg_color": "#FFFFFF",
                    "safe_zone_9_16": True,
                }
            ],
            "caption": {
                "text": "Teste prático da garrafa.\n#publicidade Conteúdo com apoio de IA.",
                "seo_keywords": ["garrafa", "térmica"],
                "has_low_friction_cta": True,
            },
            "scenes": [
                {
                    "scene_index": 1,
                    "narrative_block": "hook_0_3s",
                    "physical_anchor": "cilindrico",
                    "referenced_specs": ["capacity_ml"],
                    "keyframe_prompt": "Garrafa preta sobre mesa.",
                    "video_prompt": "Garrafa preta em mesa.",
                }
            ],
            "comment_automation": {
                "provider": "manychat_free",
                "activation_mode": "post_publish_specific_reel",
                "keyword": "GARRAFA",
                "target_url": "https://example.com/p/garrafa",
                "dm_message": "Publicidade: confira o link da garrafa térmica!",
            },
        },
    )
    media_dir = ws_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    (media_dir / "s1.png").write_bytes(_minimal_png_bytes(1080, 1920))
    (media_dir / "s1.mp4").write_bytes(_minimal_mp4_bytes())
    (media_dir / "reel_final.mp4").write_bytes(_minimal_mp4_bytes())
    m1 = pub.content.register_media_layer(
        project_slug=slug,
        piece_id=reel["piece_id"],
        layer="scene_image",
        scene_index=1,
        relative_path="media/s1.png",
        checklist={"product_fidelity": True},
    )
    pub.content.review_media_layer(project_slug=slug, piece_id=reel["piece_id"], media_id=m1["media_id"], decision="approved")
    m2 = pub.content.register_media_layer(
        project_slug=slug,
        piece_id=reel["piece_id"],
        layer="scene_clip",
        scene_index=1,
        relative_path="media/s1.mp4",
        checklist={"real_use": True, "artifact_free": True},
    )
    pub.content.review_media_layer(project_slug=slug, piece_id=reel["piece_id"], media_id=m2["media_id"], decision="approved")
    m3 = pub.content.register_media_layer(
        project_slug=slug,
        piece_id=reel["piece_id"],
        layer="final_video",
        scene_index=None,
        relative_path="media/reel_final.mp4",
        checklist={"safe_zones_ok": True, "conar_ai_disclosure": True},
    )
    pub.content.review_media_layer(project_slug=slug, piece_id=reel["piece_id"], media_id=m3["media_id"], decision="approved")
    pub.content.transition_piece(project_slug=slug, piece_id=reel["piece_id"], decision="approved")

    post_text = pub.content.create_content_piece(
        slug,
        "prod_1",
        "threads_post",
        {
            "piece_id": "text_contrato_1",
            "title": "Nota Rápida",
            "cta_text": "Veja mais em casa-pratica.pages.dev.",
            "funnel_url": "https://casa-pratica.pages.dev",
            "conar_ai_disclosure": "Publicidade.",
            "text": "Resumo objetivo do teste. #publicidade",
            "overlays": [
                {
                    "beat": 1,
                    "text": "Resumo do teste",
                    "fg_color": "#111111",
                    "bg_color": "#FFFFFF",
                    "safe_zone_9_16": True,
                }
            ],
            "caption": {
                "text": "Resumo objetivo do teste. #publicidade",
                "seo_keywords": ["garrafa"],
                "has_low_friction_cta": True,
            },
        },
    )
    pub.content.transition_piece(project_slug=slug, piece_id=post_text["piece_id"], decision="approved")

    return store, guard, pub, infra, analytics, slug, reel["piece_id"], post_text["piece_id"]


def test_social_connectors_valid_malformed_failures_and_post_publish_contracts(
    tmp_path: Path,
) -> None:
    _store, _guard, pub, _infra, _analytics, slug, reel_id, text_id = _setup_contract_project(tmp_path)

    # 1. Instagram: publicação válida com pós-publicação pendente (comentário -> DM e rótulo IA ausentes)
    q_ig = pub.schedule_publication(
        slug,
        piece_id=reel_id,
        channel="instagram",
        target_account_id="ig_acc_1",
        scheduled_at="2027-01-10T10:00:00-03:00",
    )
    pub.generate_publish_plan(
        slug,
        queue_id=q_ig["queue_id"],
        idempotency_key="idem_ig_1",
        hitl_approved=True,
    )
    confirmed_ig = pub.confirm_publication(
        slug,
        queue_id=q_ig["queue_id"],
        status="published",
        evidence={"post_id": "ig_post_1", "url": "https://example.com/reel/1"},
    )
    assert confirmed_ig["status"] == "published"
    ev_ig = confirmed_ig["evidence"]
    assert ev_ig["automation_status"] == "pending_manual_action"
    assert ev_ig["native_ai_label_status"] == "pending_manual_app"
    alert_codes = {a["code"] for a in ev_ig["alerts"]}
    assert "POST_PUBLISH_AUTOMATION_PENDING" in alert_codes
    assert "POST_PUBLISH_NATIVE_AI_LABEL_PENDING" in alert_codes

    # Duplicidade/transição inválida após published bloqueada
    with pytest.raises(ValidationError, match="Confirmação permitida apenas a partir de 'planned'"):
        pub.confirm_publication(
            slug,
            queue_id=q_ig["queue_id"],
            status="published",
            evidence={"post_id": "ig_post_1_dup"},
        )

    # 2. Facebook: rejeição de confirmação sem evidência, payload ambíguo e JSON malformado na CLI
    q_fb = pub.schedule_publication(
        slug,
        piece_id=reel_id,
        channel="facebook_cli",
        target_account_id="fb_acc_1",
        scheduled_at="2027-01-11T10:00:00-03:00",
    )
    pub.generate_publish_plan(
        slug,
        queue_id=q_fb["queue_id"],
        idempotency_key="idem_fb_1",
        hitl_approved=True,
    )
    with pytest.raises(MissingEvidenceError):
        pub.confirm_publication(slug, queue_id=q_fb["queue_id"], status="published", evidence={})

    with pytest.raises(ValidationError, match="Conflito"):
        pub.confirm_publication(
            slug,
            queue_id=q_fb["queue_id"],
            status="published",
            evidence={"post_id": "fb_1", "automation_status": "active_verified"},
            automation_status="pending_manual_action",
        )

    assert (
        cli.main(
            [
                "--root-dir",
                str(tmp_path),
                "publish-confirm",
                "--project-slug",
                slug,
                "--queue-id",
                q_fb["queue_id"],
                "--status",
                "published",
                "--evidence-json",
                "{json-malformado",
            ]
        )
        != 0
    )

    # 3. Falhas determinísticas via status='failed' + reason (rate limit terminal, auth, permissão, timeout)
    for idx, reason in enumerate(
        (
            "connector_rate_limited: terminal_for_attempt=true",
            "auth_expired: token expirado",
            "permission_denied: escopo ausente",
            "timeout: conector sem resposta",
        )
    ):
        q_item = pub.schedule_publication(
            slug,
            piece_id=text_id,
            channel="threads",
            target_account_id="th_acc_1",
            scheduled_at=f"2027-01-{12 + idx:02d}T10:00:00-03:00",
        )
        pub.generate_publish_plan(
            slug,
            queue_id=q_item["queue_id"],
            idempotency_key=f"idem_th_fail_{idx}",
            hitl_approved=True,
        )
        failed = pub.confirm_publication(
            slug,
            queue_id=q_item["queue_id"],
            status="failed",
            reason=reason,
        )
        assert failed["status"] == "failed"
        assert failed["failure_reason"] == reason
        assert failed["evidence"]["alerts"] == []


def test_cloudflare_whatsapp_and_marketplace_contracts_offline(tmp_path: Path) -> None:
    store, _guard, _pub, infra, analytics, slug, _reel_id, _text_id = _setup_contract_project(tmp_path)

    # Cloudflare Pages: pré-condição ausente antes do deploy
    with pytest.raises(ValidationError, match="Pré-condição ausente"):
        infra.register_published_url(slug, "https://casa-pratica.pages.dev")

    infra.build_cloudflare_bundle(
        slug,
        links=[{"label": "Garrafa", "url": "https://example.com/p/garrafa"}],
        social_links={"instagram": "https://example.com/ig"},
    )
    deploy_res = infra.plan_cloudflare_deploy(
        slug,
        account_id="cf_acc_1",
        idempotency_key="idem_cf_1",
        hitl_approved=True,
    )
    assert deploy_res["channel_state"]["status"] == "planned"

    with pytest.raises(ValidationError):
        infra.register_published_url(slug, "http://inseguro.pages.dev")

    reg = infra.register_published_url(slug, "https://casa-pratica.pages.dev")
    assert reg["url"] == "https://casa-pratica.pages.dev"

    with pytest.raises(ValidationError):
        infra.confirm_channel_step(slug, "cloudflare_pages", "deploy", "invalid_status", ("ev_1",))
    with pytest.raises(ValidationError):
        infra.confirm_channel_step(slug, "cloudflare_pages", "deploy", "applied", ())

    confirmed_cf = infra.confirm_channel_step(
        slug, "cloudflare_pages", "deploy", "applied", ("deploy:ok_1",)
    )
    assert confirmed_cf["status"] == "applied"

    # WhatsApp: modo guiado (setup_kit) funciona; envio direto não suportado é bloqueado
    wa = infra.plan_channel_setup(slug, "whatsapp")
    assert wa["channel_state"]["step_key"] == "setup_kit"
    with pytest.raises(ValidationError, match="step_key"):
        infra.plan_channel_setup(slug, "whatsapp", step_key="send_direct_message")

    # Marketplaces: CSV válido e múltiplos CSV/JSON inválidos
    ws_dir = store.workspace_dir(slug)
    imp_dir = ws_dir / "imports"
    imp_dir.mkdir(parents=True, exist_ok=True)

    valid_csv = imp_dir / "mkt_ok.csv"
    valid_csv.write_text(
        "date,program,clicks,orders,gross_revenue,net_commission\n"
        "2026-12-01,prog_a,100,5,500.00,50.00\n",
        encoding="utf-8",
    )
    res_ok = analytics.import_marketplace_report(slug, "mkt_demo", "imports/mkt_ok.csv")
    assert res_ok["totals"]["orders"] == 5

    # Duplicata SHA-256 bloqueada
    with pytest.raises(ValidationError, match="já importado"):
        analytics.import_marketplace_report(slug, "mkt_demo", "imports/mkt_ok.csv")

    bad_cases = [
        ("empty.csv", b"", "sem cabeçalho"),
        ("missing_cols.csv", b"date,clicks\n2026-12-01,10\n", "Colunas obrigatórias ausentes"),
        ("bad_utf8.csv", b"\xff\xfe\x00\x00", "UTF-8"),
        ("neg.csv", b"date,clicks,orders,gross_revenue,net_commission\n2026-12-01,-1,0,10,1\n", "não negativo"),
        ("nan_val.csv", b"date,clicks,orders,gross_revenue,net_commission\n2026-12-01,abc,0,10,1\n", "malformado"),
        ("ambig.csv", b'date,clicks,orders,gross_revenue,net_commission\n2026-12-01,10,1,"1.234,56",1\n', "ambíguo"),
        ("bad.json", b"{not_json", "JSON inválido"),
        ("obj.json", b'{"clicks": 1}', "lista de registros"),
        ("bad.txt", b"date,clicks\n", "não suportado"),
    ]
    for fname, raw_bytes, expected_msg in bad_cases:
        (imp_dir / fname).write_bytes(raw_bytes)
        with pytest.raises(ValidationError, match=expected_msg):
            analytics.import_marketplace_report(slug, "mkt_demo", f"imports/{fname}")
