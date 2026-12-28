"""Testes TDD completos para PublishingEngine (Tasks 2.1 a 3.2)."""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3
import struct
import zlib

import pytest

from automation.core.content_engine import ContentProductionEngine
from automation.core.contracts import (
    AccountScopeError,
    ConnectorName,
    DuplicateIdempotencyKeyError,
    HitlApprovalRequiredError,
    ProjectBinding,
    ReadOnlyModeError,
    ValidationError,
    WorkspaceMode,
)
from automation.core.publishing_engine import PublishingEngine
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from automation.core.strategy_engine import StrategyEngine


def _make_png_bytes(width: int, height: int) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00" + (b"\x00\x00\x00" * width))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _make_mp4_bytes(duration_sec: float, timescale: int = 1000) -> bytes:
    def box(tag: bytes, payload: bytes) -> bytes:
        return struct.pack(">I", 8 + len(payload)) + tag + payload

    dur_units = int(round(duration_sec * timescale))
    ftyp = box(b"ftyp", b"isom" + struct.pack(">I", 0) + b"isom")
    mvhd_payload = (
        struct.pack(">IIII", 0, 0, 0, timescale)
        + struct.pack(">I", dur_units)
        + (b"\x00" * 80)
    )
    moov = box(b"moov", box(b"mvhd", mvhd_payload))
    return ftyp + moov


def _seed_workspace(
    tmp_path: Path,
    slug: str = "loja_ergo",
    *,
    mode: WorkspaceMode = WorkspaceMode.ZERO,
    weekly_cadence: dict[str, int] | None = None,
) -> tuple[StateStore, SecurityGuard, ContentProductionEngine, PublishingEngine]:
    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    strategy = StrategyEngine(store, guard)

    store.init_workspace(
        ProjectBinding(
            project_slug=slug,
            mode=mode,
            connector_accounts={
                ConnectorName.INSTAGRAM: ("ig_1",),
                ConnectorName.FACEBOOK_CLI: ("fb_1",),
                ConnectorName.THREADS: ("th_1",),
            },
        )
    )

    strategy.save_draft(
        slug,
        "business_core",
        {
            "niche": "Ergonomia para home office",
            "subniche": "Cadeiras e mesas ergonômicas",
            "micro_positioning": "Análises técnicas práticas para devs",
            "unique_value_proposition": "Conforto postural real sem exageros",
            "price_disclosure_rules": "Sempre informar faixa aproximada sem prometer preço fixo",
            "funnel_architecture": "Reels -> Bio -> Página de Links Cloudflare",
            "affiliate_programs": ["Amazon"],
            "estimated_avg_commission_pct": 8.0,
            "attribution_window_days": 30,
            "ticket_min": 200,
            "ticket_max": 2000,
            "min_acceptable_commission": 40,
        },
    )
    strategy.approve_dimension(slug, "business_core")

    strategy.save_draft(
        slug,
        "audience_profile",
        {
            "primary_persona": {"name": "Dev Remoto", "context": "Trabalha 8h sentado"},
            "secondary_persona": {"name": "Designer", "context": "Busca postura"},
            "pains": ["Dor lombar"],
            "desires": ["Conforto contínuo"],
            "objections": ["Preço alto"],
            "convincing_proofs": ["Testes reais"],
            "language_dictionary": {
                "termos_usar": ["apoio lombar"],
                "cliches_banir": ["milagroso", "imperdível"],
            },
        },
    )
    strategy.approve_dimension(slug, "audience_profile")

    strategy.save_draft(
        slug,
        "voice_and_compliance",
        {
            "archetype": "Consultor Técnico Direto",
            "formality_level": 3,
            "narration_ppm": 140,
            "do_rules": ["Mostrar limitações reais"],
            "dont_rules": ["Prometer cura médica"],
            "compliance": {
                "conar_disclosure": True,
                "no_unverified_claims": True,
                "ai_media_labeling": True,
                "product_factual_fidelity": True,
            },
        },
    )
    strategy.approve_dimension(slug, "voice_and_compliance")

    strategy.save_draft(
        slug,
        "brand_identity",
        {
            "name_candidates": [
                {"name": "ErgoLab", "rationale": "Foco técnico"},
                {"name": "PosturaPro", "rationale": "Direto"},
                {"name": "MesaFirme", "rationale": "Concreto"},
            ],
            "selected_name": "ErgoLab",
            "instagram_bio": "Ergonomia real para seu setup. Veja os testes e links no perfil.",
            "threads_bio": "Testes reais de ergonomia.",
            "facebook_description": "Análises honestas de cadeiras e mesas.",
            "whatsapp_guided_texts": ["Olá! Confira o link da análise."],
            "typography_guidelines": "Inter Bold + Regular",
            "visual_direction": "Limpo e editorial",
            "palette": {
                "primary": "#111827",
                "secondary": "#374151",
                "bg_light": "#FFFFFF",
                "bg_dark": "#111827",
                "text_primary": "#111827",
                "text_on_dark": "#FFFFFF",
                "cta_bg": "#1D4ED8",
                "cta_text": "#FFFFFF",
            },
        },
    )
    strategy.approve_dimension(slug, "brand_identity")

    if weekly_cadence is not None:
        strategy.save_draft(
            slug,
            "editorial_and_goals",
            {
                "pillars": [{"name": "Review Técnico", "weight_pct": 100}],
                "weekly_cadence": weekly_cadence,
                "goals": {
                    "30_days": {"top": 100, "middle": 20, "bottom": 5},
                    "60_days": {"top": 200, "middle": 40, "bottom": 10},
                    "90_days": {"top": 300, "middle": 60, "bottom": 15},
                },
                "alert_thresholds": {"ctr_min": 0.01},
            },
        )
        strategy.approve_dimension(slug, "editorial_and_goals")

    store.save_published_endpoint(
        project_slug=slug,
        endpoint_type="cloudflare_pages",
        url="https://ergolab.pages.dev",
        bundle_sha256="b" * 64,
    )

    content = ContentProductionEngine(store, guard)
    content.save_product_dossier(
        slug,
        {
            "product_id": "ergo_x1",
            "model_name": "Cadeira Ergo X1",
            "specs": {
                "apoio_lombar": "ajustavel_em_altura",
                "peso_suportado_kg": 130,
                "revestimento": "tela_mesh",
            },
            "physical_traits": {
                "cor": "preta",
                "formato": "encosto_mesh_alto",
                "portas_botoes": "alavanca_lateral_direita",
            },
            "approx_price_range": "R$ 850 a R$ 1.150 (varia conforme loja)",
            "honest_limitation": "O apoio de braço não possui ajuste de profundidade.",
            "practical_tip": "Regule o assento para manter os pés totalmente apoiados no chão.",
            "affiliate_url": "https://loja.exemplo.com/ergo-x1",
        },
    )

    pub = PublishingEngine(store, guard, content_engine=content)
    return store, guard, content, pub


def _create_approved_reels(
    store: StateStore,
    content: ContentProductionEngine,
    slug: str = "loja_ergo",
    piece_id: str = "reels_01",
) -> Path:
    ws_dir = store.workspace_dir(slug)
    media_dir = ws_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    img_path = media_dir / f"{piece_id}_s1.png"
    clip_path = media_dir / f"{piece_id}_s1.mp4"
    final_path = media_dir / f"{piece_id}_final.mp4"
    img_path.write_bytes(_make_png_bytes(1080, 1920))
    clip_path.write_bytes(_make_mp4_bytes(25.0))
    final_path.write_bytes(_make_mp4_bytes(25.0))

    content.create_content_piece(
        slug,
        "ergo_x1",
        "reels_short",
        {
            "piece_id": piece_id,
            "title": "Review honesto Cadeira Ergo X1",
            "target_duration_sec": 25,
            "audio_direction": "Trilha lo-fi discreta -18dB com voz limpa em primeiro plano.",
            "conar_ai_disclosure": "Publicidade | Conteúdo com apoio de IA.",
            "cta_text": "Confira a análise completa no link da bio em ergolab.pages.dev.",
            "funnel_url": "https://ergolab.pages.dev",
            "narrative_blocks": {
                "hook_0_3s": "Você sente dor lombar depois de horas na cadeira?",
                "product_value": "A Cadeira Ergo X1 entrega ajuste lombar consistente no dia a dia.",
                "physical_demo": "Veja o encosto em tela mesh preta e a alavanca lateral funcionando.",
                "specs_benefit": "Com suporte até cento e trinta quilos, mantém firmeza estável.",
                "honesty_emotion": "Ponto de atenção: o braço não desliza para frente.",
                "verdict_cta": "Vale pelo equilíbrio; veja os links na bio.",
            },
            "overlays": [
                {
                    "beat": 1,
                    "text": "Dor lombar no setup?",
                    "fg_color": "#111827",
                    "bg_color": "#FFFFFF",
                    "safe_zone_9_16": True,
                }
            ],
            "caption": {
                "text": (
                    "Dor lombar no fim do expediente? Testei a Cadeira Ergo X1 no uso real.\n"
                    "Palavras-chave: ergonomia, cadeira ergonômica, apoio lombar.\n"
                    "Veja o comparativo completo no link da bio.\n"
                    "#publicidade Conteúdo com apoio de IA."
                ),
                "seo_keywords": ["ergonomia", "cadeira ergonômica", "apoio lombar"],
                "has_low_friction_cta": True,
            },
            "scenes": [
                {
                    "scene_index": 1,
                    "narrative_block": "hook_0_3s",
                    "physical_anchor": "encosto_mesh_alto",
                    "referenced_specs": ["apoio_lombar"],
                    "keyframe_prompt": "Foto realista de cadeira preta em escritório.",
                    "video_prompt": "Cadeira preta em escritório real.",
                }
            ],
        },
    )
    m1 = content.register_media_layer(
        project_slug=slug,
        piece_id=piece_id,
        layer="scene_image",
        scene_index=1,
        relative_path=f"media/{piece_id}_s1.png",
        checklist={"product_fidelity": True},
    )
    content.review_media_layer(project_slug=slug, piece_id=piece_id, media_id=m1["media_id"], decision="approved")
    m2 = content.register_media_layer(
        project_slug=slug,
        piece_id=piece_id,
        layer="scene_clip",
        scene_index=1,
        relative_path=f"media/{piece_id}_s1.mp4",
        checklist={"real_use": True, "artifact_free": True},
    )
    content.review_media_layer(project_slug=slug, piece_id=piece_id, media_id=m2["media_id"], decision="approved")
    m3 = content.register_media_layer(
        project_slug=slug,
        piece_id=piece_id,
        layer="final_video",
        scene_index=None,
        relative_path=f"media/{piece_id}_final.mp4",
        checklist={"safe_zones_ok": True, "conar_ai_disclosure": True},
    )
    content.review_media_layer(project_slug=slug, piece_id=piece_id, media_id=m3["media_id"], decision="approved")
    content.transition_piece(project_slug=slug, piece_id=piece_id, decision="approved")
    return final_path


def _create_approved_threads(
    content: ContentProductionEngine,
    slug: str = "loja_ergo",
    piece_id: str = "th_01",
    *,
    approve: bool = True,
) -> None:
    content.create_content_piece(
        slug,
        "ergo_x1",
        "threads_post",
        {
            "piece_id": piece_id,
            "title": "Thread Ergo X1",
            "conar_ai_disclosure": "Publicidade | Conteúdo com apoio de IA.",
            "cta_text": "Veja o comparativo completo no link da bio em ergolab.pages.dev.",
            "funnel_url": "https://ergolab.pages.dev",
            "caption": {
                "text": (
                    "3 pontos sobre a Cadeira Ergo X1 no uso real.\n"
                    "Palavras-chave: ergonomia, cadeira ergonômica.\n"
                    "Veja os links na bio.\n"
                    "#publicidade Conteúdo com apoio de IA."
                ),
                "seo_keywords": ["ergonomia", "cadeira ergonômica"],
                "has_low_friction_cta": True,
            },
            "overlays": [
                {
                    "beat": 1,
                    "text": "Ergonomia real",
                    "fg_color": "#111827",
                    "bg_color": "#FFFFFF",
                    "safe_zone_9_16": True,
                }
            ],
            "posts": ["Post 1 sobre apoio lombar ajustavel_em_altura e tela mesh preta."],
        },
    )
    if approve:
        content.transition_piece(project_slug=slug, piece_id=piece_id, decision="approved")


def test_only_approved_pieces_and_media_sha256_gate(tmp_path) -> None:
    store, _guard, content, pub = _seed_workspace(tmp_path)
    _create_approved_threads(content, piece_id="th_draft", approve=False)
    content.transition_piece(project_slug="loja_ergo", piece_id="th_draft", decision="rejected", reason="Ajustar texto")

    with pytest.raises(ValidationError) as exc_rej:
        pub.schedule_publication(
            "loja_ergo",
            piece_id="th_draft",
            channel="threads",
            target_account_id="th_1",
            scheduled_at="2026-12-29T18:00:00-03:00",
        )
    assert exc_rej.value.code == "PIECE_NOT_APPROVED"

    with pytest.raises(ValidationError):
        pub.schedule_publication(
            "loja_ergo",
            piece_id="inexistente",
            channel="threads",
            target_account_id="th_1",
            scheduled_at="2026-12-29T18:00:00-03:00",
        )

    final_path = _create_approved_reels(store, content, piece_id="reels_01")
    scheduled = pub.schedule_publication(
        "loja_ergo",
        piece_id="reels_01",
        channel="instagram",
        target_account_id="ig_1",
        scheduled_at="2026-12-29T18:00:00-03:00",
    )

    # Adultera arquivo em disco após agendamento e antes do plano
    final_path.write_bytes(b"corrupted")
    with pytest.raises(ValidationError) as exc_media:
        pub.generate_publish_plan(
            "loja_ergo",
            queue_id=scheduled["queue_id"],
            idempotency_key="idem_tamper_1",
            hitl_approved=True,
        )
    assert exc_media.value.code == "MEDIA_INTEGRITY_ERROR"

    with closing(sqlite3.connect(store._db_path("loja_ergo"))) as conn:
        row = conn.execute(
            "SELECT event_type FROM audit_log WHERE event_type = 'MEDIA_INTEGRITY_FAILED'"
        ).fetchone()
        assert row is not None


def test_timezone_compatibility_anticollision_and_cadence(tmp_path) -> None:
    store, _guard, content, pub = _seed_workspace(
        tmp_path,
        weekly_cadence={"threads": 1, "instagram": 5},
    )
    _create_approved_threads(content, piece_id="th_01")
    _create_approved_reels(store, content, piece_id="reels_01")

    # UTC (+00:00) ou sem timezone deve falhar
    for bad_ts in ("2026-12-29T18:00:00", "2026-12-29T18:00:00+00:00", "invalido"):
        with pytest.raises(ValidationError) as exc_tz:
            pub.schedule_publication(
                "loja_ergo",
                piece_id="th_01",
                channel="threads",
                target_account_id="th_1",
                scheduled_at=bad_ts,
            )
        assert exc_tz.value.code == "INVALID_TIMEZONE"

    # Incompatibilidade canal x formato
    with pytest.raises(ValidationError) as exc_compat:
        pub.schedule_publication(
            "loja_ergo",
            piece_id="reels_01",
            channel="threads",
            target_account_id="th_1",
            scheduled_at="2026-12-29T18:00:00-03:00",
        )
    assert exc_compat.value.code == "INCOMPATIBLE_CHANNEL_FORMAT"

    # Primeiro agendamento Threads (meta semanal = 1)
    first = pub.schedule_publication(
        "loja_ergo",
        piece_id="th_01",
        channel="threads",
        target_account_id="th_1",
        scheduled_at="2026-12-29T18:00:00-03:00",
    )
    assert first["cadence_warning"] is None

    # Colisão dentro da janela de 15 min
    with pytest.raises(ValidationError) as exc_col:
        pub.schedule_publication(
            "loja_ergo",
            piece_id="th_01",
            channel="threads",
            target_account_id="th_1",
            scheduled_at="2026-12-29T18:10:00-03:00",
        )
    assert exc_col.value.code == "SCHEDULE_COLLISION"

    # Fora da janela de 15 min, mas excede cadência semanal (1 -> 2): aviso sem bloquear
    second = pub.schedule_publication(
        "loja_ergo",
        piece_id="th_01",
        channel="threads",
        target_account_id="th_1",
        scheduled_at="2026-12-29T18:30:00-03:00",
    )
    assert second["cadence_warning"] is not None
    assert second["cadence_warning"]["weekly_limit"] == 1

    # Com strict_cadence=True deve bloquear
    with pytest.raises(ValidationError) as exc_cad:
        pub.schedule_publication(
            "loja_ergo",
            piece_id="th_01",
            channel="threads",
            target_account_id="th_1",
            scheduled_at="2026-12-29T19:00:00-03:00",
            strict_cadence=True,
        )
    assert exc_cad.value.code == "CADENCE_EXCEEDED"


def test_native_and_whatsapp_plans_readonly_hitl_and_reschedule_idempotency(tmp_path) -> None:
    # Modo existing_readonly bloqueia geração de planos sensitive_write
    store_ro, _g, content_ro, pub_ro = _seed_workspace(
        tmp_path / "ro", mode=WorkspaceMode.EXISTING_READONLY
    )
    _create_approved_threads(content_ro, piece_id="th_ro")
    q_ro = pub_ro.schedule_publication(
        "loja_ergo",
        piece_id="th_ro",
        channel="threads",
        target_account_id="th_1",
        scheduled_at="2026-12-29T18:00:00-03:00",
    )
    with pytest.raises(ReadOnlyModeError):
        pub_ro.generate_publish_plan(
            "loja_ergo",
            queue_id=q_ro["queue_id"],
            idempotency_key="idem_ro_1",
            hitl_approved=True,
        )

    q_wa_ro = pub_ro.schedule_publication(
        "loja_ergo",
        piece_id="th_ro",
        channel="whatsapp",
        target_account_id="wa_vip",
        scheduled_at="2026-12-29T19:00:00-03:00",
    )
    with pytest.raises(ReadOnlyModeError):
        pub_ro.generate_publish_plan(
            "loja_ergo",
            queue_id=q_wa_ro["queue_id"],
            idempotency_key="idem_wa_ro_1",
            hitl_approved=True,
            group_name="Grupo VIP",
        )

    # Modo ativo: fluxo completo IG, WhatsApp, confirm, cancel, reschedule e export
    store, _guard, content, pub = _seed_workspace(tmp_path / "active")
    _create_approved_reels(store, content, piece_id="reels_01")
    _create_approved_threads(content, piece_id="th_01")

    # Conta fora do ProjectBinding -> AccountScopeError
    q_bad_acc = pub.schedule_publication(
        "loja_ergo",
        piece_id="reels_01",
        channel="instagram",
        target_account_id="ig_intruder",
        scheduled_at="2026-12-29T18:00:00-03:00",
    )
    with pytest.raises(AccountScopeError):
        pub.generate_publish_plan(
            "loja_ergo",
            queue_id=q_bad_acc["queue_id"],
            idempotency_key="idem_bad_acc",
            hitl_approved=True,
        )

    # Instagram válido
    q_ig = pub.schedule_publication(
        "loja_ergo",
        piece_id="reels_01",
        channel="instagram",
        target_account_id="ig_1",
        scheduled_at="2026-12-29T18:00:00-03:00",
    )
    with pytest.raises(HitlApprovalRequiredError):
        pub.generate_publish_plan(
            "loja_ergo",
            queue_id=q_ig["queue_id"],
            idempotency_key="idem_ig_no_hitl",
            hitl_approved=False,
        )

    planned_ig = pub.generate_publish_plan(
        "loja_ergo",
        queue_id=q_ig["queue_id"],
        idempotency_key="idem_ig_1",
        hitl_approved=True,
    )
    assert planned_ig["status"] == "planned"
    assert "/opt/hatch/bin/instagram-cli --account-id ig_1" in planned_ig["plan"]["command_hint"]

    # Confirmação como failed e reagendamento exigindo NOVA idempotency_key
    failed_ig = pub.confirm_publication(
        "loja_ergo",
        queue_id=q_ig["queue_id"],
        status="failed",
        reason="Timeout na API",
    )
    assert failed_ig["status"] == "failed"

    rescheduled = pub.reschedule_publication(
        "loja_ergo",
        queue_id=q_ig["queue_id"],
        scheduled_at="2026-12-30T18:00:00-03:00",
    )
    assert rescheduled["status"] == "scheduled"

    with pytest.raises(DuplicateIdempotencyKeyError):
        pub.generate_publish_plan(
            "loja_ergo",
            queue_id=q_ig["queue_id"],
            idempotency_key="idem_ig_1",
            hitl_approved=True,
        )

    replanned_ig = pub.generate_publish_plan(
        "loja_ergo",
        queue_id=q_ig["queue_id"],
        idempotency_key="idem_ig_2",
        hitl_approved=True,
    )
    confirmed_ig = pub.confirm_publication(
        "loja_ergo",
        queue_id=replanned_ig["queue_id"],
        status="published",
        evidence={"post_id": "ig_999", "post_url": "https://instagram.com/p/999"},
    )
    assert confirmed_ig["status"] == "published"

    # WhatsApp Browser Package + fallback manual_confirmed
    q_wa = pub.schedule_publication(
        "loja_ergo",
        piece_id="reels_01",
        channel="whatsapp",
        target_account_id="wa_vip",
        scheduled_at="2026-12-30T19:00:00-03:00",
    )
    planned_wa = pub.generate_publish_plan(
        "loja_ergo",
        queue_id=q_wa["queue_id"],
        idempotency_key="idem_wa_1",
        hitl_approved=True,
        group_name="Ofertas Ergo VIP",
    )
    assert planned_wa["plan"]["execution_mode"] == "muse_browser_whatsapp_web"
    assert planned_wa["plan"]["fallback_status"] == "manual_confirmed"
    assert planned_wa["plan"]["validated_link"] == "https://ergolab.pages.dev"
    assert len(planned_wa["plan"]["browser_steps"]) >= 3

    confirmed_wa = pub.confirm_publication(
        "loja_ergo",
        queue_id=q_wa["queue_id"],
        status="manual_confirmed",
        evidence={"receipt": "Sessão WA Web desconectada; enviado manualmente pelo operador"},
    )
    assert confirmed_wa["status"] == "manual_confirmed"

    # Cancelamento
    q_th = pub.schedule_publication(
        "loja_ergo",
        piece_id="th_01",
        channel="threads",
        target_account_id="th_1",
        scheduled_at="2026-12-30T20:00:00-03:00",
    )
    canceled = pub.cancel_publication("loja_ergo", queue_id=q_th["queue_id"], reason="Mudança de pauta")
    assert canceled["status"] == "canceled"

    # Exportação
    exported = pub.export_publishing_calendar("loja_ergo")
    json_path = Path(exported["json_path"])
    md_path = Path(exported["markdown_path"])
    assert json_path.is_file()
    assert md_path.is_file()
    assert "exports/publishing/calendar.json" in str(json_path)
    assert "Ergo" in md_path.read_text(encoding="utf-8") or "reels_01" in md_path.read_text(encoding="utf-8")


def test_schedule_blocks_legacy_keyword_reels_without_contract_and_plan_post_publish(
    tmp_path: Path,
) -> None:
    store, _guard, content, pub = _seed_workspace(tmp_path)

    # 1. Peça reels_short legada aprovada diretamente no store com CTA de palavra-chave sem contrato
    ws_dir = store.workspace_dir("loja_ergo")
    media_dir = ws_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    img_path = media_dir / "legacy_kw_s1.png"
    final_path = media_dir / "legacy_kw_final.mp4"
    img_path.write_bytes(_make_png_bytes(1080, 1920))
    final_path.write_bytes(_make_mp4_bytes(25.0))

    legacy_payload = {
        "title": "Legado sem contrato",
        "target_duration_sec": 25,
        "audio_direction": "Lo-fi 50%.",
        "conar_ai_disclosure": "#publi | IA.",
        "cta_text": "Comente GUIA para receber o link.",
        "funnel_url": "https://ergolab.pages.dev",
        "narrative_blocks": {
            "hook_0_3s": "Você sente dor lombar depois de horas sentado na cadeira?",
            "product_value": "A Cadeira Ergo X1 entrega ajuste lombar consistente no dia a dia.",
            "physical_demo": "Veja o encosto em tela mesh preta e a alavanca lateral funcionando.",
            "specs_benefit": "Com suporte até cento e trinta quilos, mantém firmeza estável.",
            "honesty_emotion": "Ponto de atenção: o braço não desliza para frente.",
            "verdict_cta": "Vale pelo equilíbrio; comente GUIA para receber o link.",
        },
        "overlays": [{"beat": 1, "text": "#publi", "fg_color": "#111827", "bg_color": "#FFFFFF", "safe_zone_9_16": True}],
        "caption": {"text": "Comente GUIA.\n#publi", "seo_keywords": ["ergo"], "has_low_friction_cta": True},
        "scenes": [{"scene_index": 1, "narrative_block": "hook_0_3s", "physical_anchor": "preta", "referenced_specs": ["apoio_lombar"], "keyframe_prompt": "Foto", "video_prompt": "Zoom"}],
    }
    store.create_content_piece_record(
        project_slug="loja_ergo",
        piece_id="reels_legacy_bad",
        product_id="ergo_x1",
        content_format="reels_short",
        max_retries_per_scene=2,
        payload=legacy_payload,
    )
    store.save_content_scenes(
        project_slug="loja_ergo",
        piece_id="reels_legacy_bad",
        scenes=legacy_payload["scenes"],
    )
    m_img = content.register_media_layer(
        "loja_ergo",
        "reels_legacy_bad",
        "scene_image",
        1,
        "media/legacy_kw_s1.png",
        {"product_fidelity": True},
    )
    content.review_media_layer("loja_ergo", "reels_legacy_bad", m_img["media_id"], "approved")
    m_fin = content.register_media_layer(
        "loja_ergo",
        "reels_legacy_bad",
        "final_video",
        None,
        "media/legacy_kw_final.mp4",
        {"safe_zones_ok": True, "conar_ai_disclosure": True},
    )
    content.review_media_layer("loja_ergo", "reels_legacy_bad", m_fin["media_id"], "approved")
    store.update_content_piece_status(project_slug="loja_ergo", piece_id="reels_legacy_bad", status="approved", rejection_reason=None)

    with pytest.raises(ValidationError, match="comment_automation"):
        pub.schedule_publication(
            "loja_ergo",
            piece_id="reels_legacy_bad",
            channel="instagram",
            target_account_id="ig_1",
            scheduled_at="2026-12-29T18:00:00-03:00",
        )

    # 2. Peça com contrato pago pre_publish exige trava dupla também em generate_publish_plan
    paid_img = media_dir / "paid_s1.png"
    paid_fin = media_dir / "paid_final.mp4"
    paid_img.write_bytes(_make_png_bytes(1080, 1920))
    paid_fin.write_bytes(_make_mp4_bytes(25.0))
    paid_payload = {
        **legacy_payload,
        "piece_id": "reels_paid_01",
        "comment_automation": {
            "keyword": "GUIA",
            "target_url": "https://ergolab.pages.dev",
            "dm_message": "#publi Link oficial de afiliado: https://ergolab.pages.dev",
            "provider": "manychat_pro",
            "activation_mode": "pre_publish",
            "allow_paid_pre_publish": True,
            "operator_confirmed_paid_plan": True,
        },
    }
    content.create_content_piece("loja_ergo", "ergo_x1", "reels_short", paid_payload)
    m1 = content.register_media_layer("loja_ergo", "reels_paid_01", "scene_image", 1, "media/paid_s1.png", {"product_fidelity": True})
    content.review_media_layer("loja_ergo", "reels_paid_01", m1["media_id"], "approved")
    mf = content.register_media_layer("loja_ergo", "reels_paid_01", "final_video", None, "media/paid_final.mp4", {"safe_zones_ok": True, "conar_ai_disclosure": True})
    content.review_media_layer("loja_ergo", "reels_paid_01", mf["media_id"], "approved")
    content.transition_piece("loja_ergo", "reels_paid_01", "approved")

    q_paid = pub.schedule_publication(
        "loja_ergo",
        piece_id="reels_paid_01",
        channel="instagram",
        target_account_id="ig_1",
        scheduled_at="2026-12-29T19:00:00-03:00",
    )
    with pytest.raises(ValidationError, match="pre_publish"):
        pub.generate_publish_plan(
            "loja_ergo",
            queue_id=q_paid["queue_id"],
            idempotency_key="idem_paid_block",
            hitl_approved=True,
        )

    planned_paid = pub.generate_publish_plan(
        "loja_ergo",
        queue_id=q_paid["queue_id"],
        idempotency_key="idem_paid_ok",
        hitl_approved=True,
        allow_paid_pre_publish=True,
        operator_confirmed_paid_plan=True,
    )
    instr = planned_paid["plan"]["post_publish_instructions"]
    assert instr["native_ai_label_check"]["republish_allowed"] is False
    assert instr["comment_automation_activation"]["status"] == "required"
    assert instr["comment_automation_activation"]["keyword"] == "GUIA"


def test_confirm_substates_alerts_conflict_trava1_trava3_and_export(tmp_path: Path) -> None:
    import json
    from automation.core.contracts import MissingEvidenceError

    store, _guard, content, pub = _seed_workspace(tmp_path)
    _create_approved_reels(store, content, piece_id="reels_bio_01")
    _create_approved_threads(content, piece_id="th_01")

    q_ig = pub.schedule_publication(
        "loja_ergo",
        piece_id="reels_bio_01",
        channel="instagram",
        target_account_id="ig_1",
        scheduled_at="2026-12-29T18:00:00-03:00",
    )
    q_sched_only = pub.schedule_publication(
        "loja_ergo",
        piece_id="th_01",
        channel="threads",
        target_account_id="th_1",
        scheduled_at="2026-12-29T20:00:00-03:00",
    )
    assert q_sched_only["status"] == "scheduled"

    pub.generate_publish_plan("loja_ergo", queue_id=q_ig["queue_id"], idempotency_key="idem_sub_1", hitl_approved=True)

    # Trava 1: evidência vazia {} deve continuar falhando com MissingEvidenceError
    with pytest.raises(MissingEvidenceError):
        pub.confirm_publication(
            "loja_ergo",
            queue_id=q_ig["queue_id"],
            status="published",
            evidence={},
            automation_status="not_applicable",
            native_ai_label_status="pending_manual_app",
        )

    # Conflito entre flag e evidence_json -> ValidationError
    with pytest.raises(ValidationError):
        pub.confirm_publication(
            "loja_ergo",
            queue_id=q_ig["queue_id"],
            status="published",
            evidence={"post_id": "ig_1", "native_ai_label_status": "present"},
            native_ai_label_status="pending_manual_app",
        )

    # Fallback seguro em instagram + reels_short sem contrato: native_ai_label_status=pending_manual_app, automation_status=not_applicable
    confirmed = pub.confirm_publication(
        "loja_ergo",
        queue_id=q_ig["queue_id"],
        status="published",
        evidence={"post_id": "ig_100", "post_url": "https://instagram.com/reel/100"},
    )
    assert confirmed["status"] == "published"
    assert confirmed["evidence"]["automation_status"] == "not_applicable"
    assert confirmed["evidence"]["native_ai_label_status"] == "pending_manual_app"
    assert len(confirmed["evidence"]["alerts"]) == 1
    assert confirmed["evidence"]["alerts"][0]["code"] == "POST_PUBLISH_NATIVE_AI_LABEL_PENDING"

    # Trava 3: failed sem sub-estados -> not_applicable e sem alertas
    q_fail = pub.schedule_publication(
        "loja_ergo",
        piece_id="reels_bio_01",
        channel="instagram",
        target_account_id="ig_1",
        scheduled_at="2026-12-30T18:00:00-03:00",
    )
    pub.generate_publish_plan("loja_ergo", queue_id=q_fail["queue_id"], idempotency_key="idem_sub_2", hitl_approved=True)
    failed = pub.confirm_publication(
        "loja_ergo",
        queue_id=q_fail["queue_id"],
        status="failed",
        reason="Erro temporario",
    )
    assert failed["status"] == "failed"
    assert failed["evidence"]["automation_status"] == "not_applicable"
    assert failed["evidence"]["native_ai_label_status"] == "not_applicable"
    assert failed["evidence"]["alerts"] == []

    # Trava 4: exportação lida com item scheduled sem evidence e agrega apenas published pendentes
    exported = pub.export_publishing_calendar("loja_ergo")
    cal = json.loads(Path(exported["json_path"]).read_text(encoding="utf-8"))
    md_text = Path(exported["markdown_path"]).read_text(encoding="utf-8")
    assert len(cal["pending_post_publish_alerts"]) == 1
    assert cal["pending_post_publish_alerts"][0]["queue_id"] == q_ig["queue_id"]
    assert "POST_PUBLISH_NATIVE_AI_LABEL_PENDING" in md_text

