"""Testes TDD da Fase 2 (portão approved + SHA-256, hardening URL/XSS e bundle estático)."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import pytest

from automation.core.contracts import ConnectorName, ProjectBinding, ValidationError, WorkspaceMode
from automation.core.infra_channels_engine import InfraChannelsEngine, validate_https_url
from automation.core.media_inspect import VisualAssetManager
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from automation.core.strategy_engine import StrategyEngine


def _make_png(width: int, height: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr + b"\x00\x00\x00\x00"


def _make_webp_vp8x(width: int, height: int) -> bytes:
    w_m1 = (width - 1).to_bytes(3, "little")
    h_m1 = (height - 1).to_bytes(3, "little")
    payload = b"\x00\x00\x00\x00" + w_m1 + h_m1
    riff_size = struct.pack("<I", 4 + 8 + len(payload))
    return b"RIFF" + riff_size + b"WEBP" + b"VP8X" + struct.pack("<I", len(payload)) + payload


def _seed_approved_strategy(
    store: StateStore,
    guard: SecurityGuard,
    slug: str = "loja_ergo",
    *,
    brand_name: str = "ErgoFoco",
    approve_brand: bool = True,
    approve_voice: bool = True,
    approve_business: bool = True,
) -> StrategyEngine:
    engine = StrategyEngine(store, guard)

    engine.save_draft(
        slug,
        "business_core",
        {
            "niche": "Ergonomia",
            "subniche": "Home Office",
            "micro_positioning": "Cadeiras e suportes para devs",
            "unique_value_proposition": "Curadoria técnica com foco em postura",
            "affiliate_programs": ["Amazon Associados"],
            "estimated_avg_commission_pct": 8.0,
            "attribution_window_days": 1,
            "price_disclosure_rules": "Preços sujeitos a alteração na loja parceira",
            "ticket_min": 200.0,
            "ticket_max": 2500.0,
            "min_acceptable_commission": 15.0,
            "funnel_architecture": "bio_link_to_whatsapp",
        },
    )
    if approve_business:
        engine.approve_dimension(slug, "business_core")

    engine.save_draft(
        slug,
        "voice_and_compliance",
        {
            "archetype": "Consultor direto",
            "formality_level": 3,
            "narration_ppm": 145,
            "do_rules": ["Citar medidas reais"],
            "dont_rules": ["Prometer cura médica"],
            "compliance": {
                "conar_disclosure": True,
                "no_unverified_claims": True,
                "ai_media_labeling": True,
                "product_factual_fidelity": True,
            },
        },
    )
    if approve_voice:
        engine.approve_dimension(slug, "voice_and_compliance")

    engine.save_draft(
        slug,
        "brand_identity",
        {
            "name_candidates": [
                {"name": brand_name, "rationale": "Claro"},
                {"name": "PosturaLab", "rationale": "Técnico"},
                {"name": "MesaFirme", "rationale": "Direto"},
            ],
            "selected_name": brand_name,
            "instagram_bio": "Curadoria de ergonomia para home office. Links abaixo.",
            "threads_bio": "Setup ergonômico sem exageros.",
            "facebook_description": "Guias práticos de ergonomia e produtividade.",
            "whatsapp_guided_texts": [
                "Olá! Bem-vindo ao canal ErgoFoco.",
                "Confira nossa seleção atualizada de ergonomia.",
            ],
            "typography_guidelines": "Inter / system-ui",
            "visual_direction": "Minimalista alto contraste",
            "palette": {
                "primary": "#0F172A",
                "secondary": "#1E293B",
                "bg_light": "#FFFFFF",
                "bg_dark": "#0F172A",
                "text_primary": "#0F172A",
                "text_on_dark": "#F8FAFC",
                "cta_bg": "#2563EB",
                "cta_text": "#FFFFFF",
            },
        },
    )
    if approve_brand:
        engine.approve_dimension(slug, "brand_identity")

    return engine


def _register_and_approve_asset(
    store: StateStore,
    slug: str,
    asset_type: str,
    rel_name: str,
    content: bytes,
    *,
    approve: bool = True,
) -> Path:
    inspector = VisualAssetManager(store)
    inspector.create_briefing(slug, asset_type, {"prompt": f"Brief {asset_type}"})
    assets_dir = store.workspace_dir(slug) / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    file_path = assets_dir / rel_name
    file_path.write_bytes(content)
    inspector.register_generated(slug, asset_type, rel_name)
    if approve:
        inspector.review_asset(slug, asset_type, "approved")
    return file_path


def test_precondition_gate_blocks_drafts_and_tampered_assets(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    store.init_workspace(
        ProjectBinding(
            project_slug="loja_ergo",
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.CLOUDFLARE: ("cf_1",)},
        )
    )
    _seed_approved_strategy(store, guard, approve_brand=False)
    banner_path = _register_and_approve_asset(
        store, "loja_ergo", "link_page_banner", "banner.png", _make_png(1200, 600)
    )

    infra = InfraChannelsEngine(store, guard)
    links = [{"label": "Cadeira X", "url": "https://loja.exemplo.com/cadeira"}]

    # brand_identity ainda em draft -> bloqueia
    with pytest.raises(ValidationError) as exc_dim:
        infra.build_cloudflare_bundle("loja_ergo", links=links)
    assert exc_dim.value.code == "PRECONDITION_NOT_MET"

    # Aprova brand_identity, mas adultera banner em disco -> bloqueia por SHA-256 divergente
    StrategyEngine(store, guard).approve_dimension("loja_ergo", "brand_identity")
    banner_path.write_bytes(_make_png(1200, 600) + b"tampered")
    with pytest.raises(ValidationError) as exc_hash:
        infra.build_cloudflare_bundle("loja_ergo", links=links)
    assert exc_hash.value.code == "ASSET_INTEGRITY_MISMATCH"


def test_url_hardening_and_xss_escape_in_bundle(tmp_path: Path) -> None:
    for bad_url in (
        "",
        "http://insecure.example.com",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "https://user:pass@evil.example.com",
        "https://example.com/path with spaces",
        "https://example.com/line\nbreak",
    ):
        with pytest.raises(ValidationError):
            validate_https_url(bad_url)

    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    store.init_workspace(
        ProjectBinding(
            project_slug="loja_ergo",
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.CLOUDFLARE: ("cf_1",)},
        )
    )
    _seed_approved_strategy(store, guard, brand_name='Ergo<script>alert("x")</script>')
    _register_and_approve_asset(
        store, "loja_ergo", "link_page_banner", "banner.png", _make_png(1200, 600)
    )
    infra = InfraChannelsEngine(store, guard)

    # Chave social inválida deve falhar
    with pytest.raises(ValidationError):
        infra.build_cloudflare_bundle(
            "loja_ergo",
            links=[{"label": "Oferta", "url": "https://parceiro.example.com/item"}],
            social_links={"tiktok": "https://tiktok.com/@ergo"},
        )

    res = infra.build_cloudflare_bundle(
        "loja_ergo",
        links=[{"label": 'Oferta "Especial" <img src=x onerror=alert(1)>', "url": "https://parceiro.example.com/item"}],
        social_links={"instagram": "https://instagram.com/ergofoco"},
    )
    html_text = Path(res["index_html_path"]).read_text(encoding="utf-8")
    assert "<script>" not in html_text
    assert "<img src=x" not in html_text
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in html_text


def test_clean_rebuild_optional_logo_and_manifest(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    store.init_workspace(
        ProjectBinding(
            project_slug="loja_ergo",
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.CLOUDFLARE: ("cf_1",)},
        )
    )
    _seed_approved_strategy(store, guard)
    _register_and_approve_asset(
        store, "loja_ergo", "link_page_banner", "banner.PNG", _make_png(1200, 600)
    )
    _register_and_approve_asset(
        store, "loja_ergo", "logo", "logo.PNG", _make_png(512, 512)
    )

    infra = InfraChannelsEngine(store, guard)
    res1 = infra.build_cloudflare_bundle(
        "loja_ergo",
        links=[{"label": "Cadeira Pro", "url": "https://parceiro.example.com/cadeira"}],
        social_links={"whatsapp": "https://wa.me/5511999999999"},
    )
    bundle_dir = Path(res1["bundle_dir"])
    assert (bundle_dir / "assets" / "banner.png").is_file()
    assert (bundle_dir / "assets" / "logo.png").is_file()
    html_1 = (bundle_dir / "index.html").read_text(encoding="utf-8")
    assert 'src="assets/logo.png"' in html_1
    assert 'src="assets/banner.png"' in html_1
    assert html_1.index("assets/logo.png") < html_1.index("assets/banner.png")
    assert "CONAR" in html_1
    assert "#0F172A" in html_1
    assert "data:image" not in html_1

    manifest_1 = json.loads((bundle_dir / "bundle_manifest.json").read_text(encoding="utf-8"))
    assert [f["path"] for f in manifest_1["files"]] == [
        "assets/banner.png",
        "assets/logo.png",
        "index.html",
    ]
    assert len(manifest_1["bundle_sha256"]) == 64

    # Troca banner para .webp e rejeita logo -> rebuild deve limpar banner.png e logo.png
    _register_and_approve_asset(
        store, "loja_ergo", "link_page_banner", "banner.webp", _make_webp_vp8x(1200, 600)
    )
    _register_and_approve_asset(
        store, "loja_ergo", "logo", "logo.PNG", _make_png(512, 512), approve=False
    )
    VisualAssetManager(store).review_asset("loja_ergo", "logo", "rejected", reason="Trocar")

    infra.build_cloudflare_bundle(
        "loja_ergo",
        links=[{"label": "Cadeira Pro", "url": "https://parceiro.example.com/cadeira"}],
    )
    assert not (bundle_dir / "assets" / "banner.png").exists()
    assert not (bundle_dir / "assets" / "logo.png").exists()
    assert (bundle_dir / "assets" / "banner.webp").is_file()
    html_2 = (bundle_dir / "index.html").read_text(encoding="utf-8")
    assert "assets/logo." not in html_2
    assert 'src="assets/banner.webp"' in html_2
