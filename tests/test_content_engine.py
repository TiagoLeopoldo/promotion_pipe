"""Testes TDD completos para ContentProductionEngine (Tasks 2.1 a 4.2)."""

from __future__ import annotations

from pathlib import Path
import struct
import zlib

import pytest

from automation.core.content_engine import ContentProductionEngine
from automation.core.contracts import (
    ConnectorName,
    PathTraversalError,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)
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


def _seed_feature2_and_3(
    tmp_path: Path,
    slug: str = "loja_ergo",
    *,
    approve_brand: bool = True,
    with_cf_url: bool = True,
) -> tuple[StateStore, ContentProductionEngine]:
    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    strategy = StrategyEngine(store, guard)

    store.init_workspace(
        ProjectBinding(
            project_slug=slug,
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.INSTAGRAM: ("ig_1",)},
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
            "affiliate_programs": ["Amazon", "Mercado Livre"],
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
            "convincing_proofs": ["Testes reais de ajuste"],
            "language_dictionary": {
                "termos_usar": ["apoio lombar", "ajuste real"],
                "cliches_banir": ["milagroso", "imperdível", "compre já"],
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
    if approve_brand:
        strategy.approve_dimension(slug, "brand_identity")

    if with_cf_url:
        store.save_published_endpoint(
            project_slug=slug,
            endpoint_type="cloudflare_pages",
            url="https://ergolab.pages.dev",
            bundle_sha256="b" * 64,
        )

    return store, ContentProductionEngine(store, guard)


def _valid_product_payload() -> dict:
    return {
        "product_id": "cadeira_x1",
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
        "affiliate_url": "https://loja.exemplo.com/p/cadeira-x1",
    }


def _valid_reels_payload() -> dict:
    # 6 blocos narrativos, ~60 palavras para 25s -> ~144 PPM (dentro de 120-165)
    return {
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
            },
            {
                "beat": 2,
                "text": "Suporte até 130 kg",
                "fg_color": "#FFFFFF",
                "bg_color": "#1D4ED8",
                "safe_zone_9_16": True,
            },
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
                "referenced_specs": ["apoio_lombar", "revestimento"],
                "keyframe_prompt": "Plano fechado do encosto mesh preto da Cadeira Ergo X1 em escritório iluminado.",
                "video_prompt": "Movimento lento de câmera mostrando a textura da tela mesh preta sem texto na tela.",
                "target_duration_sec": 7.5,
            },
            {
                "scene_index": 2,
                "narrative_block": "physical_demo",
                "physical_anchor": "alavanca_lateral_direita",
                "referenced_specs": ["peso_suportado_kg"],
                "keyframe_prompt": "Mão acionando a alavanca lateral direita da Cadeira Ergo X1 preta.",
                "video_prompt": "Inclinação suave do encosto com pessoa sentada demonstrando uso real.",
                "target_duration_sec": 7.5,
            },
        ],
    }


def test_preconditions_and_message_match(tmp_path: Path) -> None:
    _, engine_unapproved = _seed_feature2_and_3(tmp_path / "case1", approve_brand=False)
    with pytest.raises(ValidationError, match="brand_identity"):
        engine_unapproved.save_product_dossier("loja_ergo", _valid_product_payload())

    _, engine = _seed_feature2_and_3(tmp_path / "case2", approve_brand=True, with_cf_url=True)
    engine.save_product_dossier("loja_ergo", _valid_product_payload())

    bad_funnel = _valid_reels_payload()
    bad_funnel["funnel_url"] = "https://outro-dominio-qualquer.com"
    with pytest.raises(ValidationError, match="message match"):
        engine.create_content_piece("loja_ergo", "cadeira_x1", "reels_short", bad_funnel)


def test_product_dossier_validation_and_script_gate(tmp_path: Path) -> None:
    _, engine = _seed_feature2_and_3(tmp_path)

    # Sem dossiê bloqueia roteiro
    with pytest.raises(ValidationError, match="Dossiê"):
        engine.create_content_piece("loja_ergo", "cadeira_x1", "reels_short", _valid_reels_payload())

    # URLs inválidas
    for bad_url in (
        "http://loja.exemplo.com/p",
        "https://user@loja.exemplo.com/p",
        "https://loja.exemplo.com/p com espaco",
        "https://loja.exemplo.com/p\n",
    ):
        p = _valid_product_payload()
        p["affiliate_url"] = bad_url
        with pytest.raises(ValidationError):
            engine.save_product_dossier("loja_ergo", p)

    # Preço fixo proibido
    p_fixed = _valid_product_payload()
    p_fixed["approx_price_range"] = "Preço fixo garantido de R$ 899,00"
    with pytest.raises(ValidationError):
        engine.save_product_dossier("loja_ergo", p_fixed)


def test_script_overlays_caption_ppm_and_anti_hallucination(tmp_path: Path) -> None:
    _, engine = _seed_feature2_and_3(tmp_path)
    engine.save_product_dossier("loja_ergo", _valid_product_payload())

    # 1. target_duration_sec <= 0
    bad_dur = _valid_reels_payload()
    bad_dur["target_duration_sec"] = 0
    with pytest.raises(ValidationError, match="target_duration_sec"):
        engine.create_content_piece("loja_ergo", "cadeira_x1", "reels_short", bad_dur)

    # 2. Clichê banido
    bad_cliche = _valid_reels_payload()
    bad_cliche["narrative_blocks"]["hook_0_3s"] = "Esse produto milagroso resolve tudo!"
    with pytest.raises(ValidationError, match="clichê"):
        engine.create_content_piece("loja_ergo", "cadeira_x1", "reels_short", bad_cliche)

    # 3. Overlay > 7 palavras
    bad_overlay = _valid_reels_payload()
    bad_overlay["overlays"][0]["text"] = "Um texto muito longo com mais de sete palavras aqui"
    with pytest.raises(ValidationError, match="7 palavras"):
        engine.create_content_piece("loja_ergo", "cadeira_x1", "reels_short", bad_overlay)

    # 4. Spec alucinada fora do dossiê
    bad_spec = _valid_reels_payload()
    bad_spec["scenes"][0]["referenced_specs"] = ["motor_eletrico_inexistente"]
    with pytest.raises(ValidationError, match="referenced_specs"):
        engine.create_content_piece("loja_ergo", "cadeira_x1", "reels_short", bad_spec)

    # 5. Formatos carousel e threads_post válidos
    carousel = engine.create_content_piece(
        "loja_ergo",
        "cadeira_x1",
        "carousel",
        {
            "title": "Carrossel Ergo X1",
            "conar_ai_disclosure": "Publicidade | Apoio de IA.",
            "cta_text": "Veja no link da bio em ergolab.pages.dev.",
            "funnel_url": "https://ergolab.pages.dev",
            "slides": [{"slide": 1, "headline": "Apoio lombar real", "body": "Sem exageros."}],
            "overlays": [
                {"beat": 1, "text": "Apoio lombar real", "fg_color": "#111827", "bg_color": "#FFFFFF", "safe_zone_9_16": True}
            ],
            "caption": {
                "text": "Comparativo real da Ergo X1.\nVeja no link da bio.\n#publicidade",
                "seo_keywords": ["ergonomia"],
                "has_low_friction_cta": True,
            },
        },
    )
    assert carousel["status"] == "draft"


def test_finops_retries_unblock_3_layers_sha256_and_export(tmp_path: Path) -> None:
    store, engine = _seed_feature2_and_3(tmp_path)
    engine.save_product_dossier("loja_ergo", _valid_product_payload())
    piece = engine.create_content_piece("loja_ergo", "cadeira_x1", "reels_short", _valid_reels_payload())
    assert piece["status"] == "draft"

    ws = store.workspace_dir("loja_ergo")
    media_dir = ws / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    (media_dir / "s1.png").write_bytes(_make_png_bytes(1080, 1920))
    (media_dir / "s2.png").write_bytes(_make_png_bytes(1080, 1920))
    (media_dir / "s1.mp4").write_bytes(_make_mp4_bytes(7.5))
    (media_dir / "s2.mp4").write_bytes(_make_mp4_bytes(7.5))
    (media_dir / "final.mp4").write_bytes(_make_mp4_bytes(15.0))

    # Path traversal bloqueado
    with pytest.raises(PathTraversalError):
        engine.register_media_layer(
            "loja_ergo", "reels_01" if False else piece["piece_id"], "scene_image", 1, "../fora.png", {"product_fidelity": True}
        )

    pid = piece["piece_id"]

    # Camada 2 antes da Camada 1 aprovada deve falhar
    with pytest.raises(ValidationError):
        engine.register_media_layer("loja_ergo", pid, "scene_clip", 1, "media/s1.mp4", {"artifact_free": True})

    # FinOps: 2 rejeições bloqueiam cena 1; unblock libera
    m1 = engine.register_media_layer("loja_ergo", pid, "scene_image", 1, "media/s1.png", {"product_fidelity": True})
    engine.review_media_layer("loja_ergo", pid, m1["media_id"], "rejected", "Cor incorreta")
    m1b = engine.register_media_layer("loja_ergo", pid, "scene_image", 1, "media/s1.png", {"product_fidelity": True})
    engine.review_media_layer("loja_ergo", pid, m1b["media_id"], "rejected", "Ainda fora")

    with pytest.raises(ValidationError, match="bloqueada"):
        engine.register_media_layer("loja_ergo", pid, "scene_image", 1, "media/s1.png", {"product_fidelity": True})

    unblocked = engine.unblock_scene("loja_ergo", pid, 1, operator_confirmed=True, reason="Prompt corrigido")
    assert unblocked["is_blocked"] is False
    assert unblocked["retry_count"] == 0

    # Aprovar Camada 1 das cenas 1 e 2
    img1 = engine.register_media_layer("loja_ergo", pid, "scene_image", 1, "media/s1.png", {"product_fidelity": True})
    engine.review_media_layer("loja_ergo", pid, img1["media_id"], "approved")
    img2 = engine.register_media_layer("loja_ergo", pid, "scene_image", 2, "media/s2.png", {"product_fidelity": True})
    engine.review_media_layer("loja_ergo", pid, img2["media_id"], "approved")

    # Adulteração em disco do s1.png bloqueia Camada 2
    orig_s1 = (media_dir / "s1.png").read_bytes()
    (media_dir / "s1.png").write_bytes(_make_png_bytes(1080, 1920) + b"\x00")
    with pytest.raises(ValidationError, match="SHA-256"):
        engine.register_media_layer("loja_ergo", pid, "scene_clip", 1, "media/s1.mp4", {"artifact_free": True})
    (media_dir / "s1.png").write_bytes(orig_s1)

    # Aprovar Camada 2 das cenas 1 e 2
    c1 = engine.register_media_layer("loja_ergo", pid, "scene_clip", 1, "media/s1.mp4", {"artifact_free": True})
    engine.review_media_layer("loja_ergo", pid, c1["media_id"], "approved")
    c2 = engine.register_media_layer("loja_ergo", pid, "scene_clip", 2, "media/s2.mp4", {"artifact_free": True})
    engine.review_media_layer("loja_ergo", pid, c2["media_id"], "approved")

    # Não pode aprovar reels_short antes da Camada 3
    with pytest.raises(ValidationError, match="final_video"):
        engine.transition_piece("loja_ergo", pid, "approved")

    # Camada 3
    fv = engine.register_media_layer(
        "loja_ergo",
        pid,
        "final_video",
        None,
        "media/final.mp4",
        {"safe_zones_ok": True, "conar_ai_disclosure": True},
    )
    engine.review_media_layer("loja_ergo", pid, fv["media_id"], "approved")

    # Feature 6 não consome antes de approved
    assert engine.list_consumable_pieces("loja_ergo") == []

    # Transição para approved
    approved_piece = engine.transition_piece("loja_ergo", pid, "approved")
    assert approved_piece["status"] == "approved"
    assert len(engine.list_consumable_pieces("loja_ergo")) == 1

    # Export determinístico em exports/content/
    exported = engine.export_piece("loja_ergo", pid)
    assert Path(exported["json_path"]).is_file()
    assert Path(exported["markdown_path"]).is_file()
    assert "exports/content/" in exported["json_path"].replace("\\", "/")
