"""Testes TDD de CLI da Feature 5 (content-production-pipeline)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import struct
import zlib

import pytest

from automation.core.cli import _build_parser, main
from automation.core.contracts import ConnectorName, ProjectBinding, WorkspaceMode
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from automation.core.strategy_engine import StrategyEngine

REPO_ROOT = Path(__file__).resolve().parent.parent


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


def _seed_workspace(tmp_path: Path, slug: str = "loja_ergo") -> None:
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
            "niche": "Ergonomia",
            "subniche": "Cadeiras",
            "micro_positioning": "Reviews técnicos",
            "unique_value_proposition": "Análises reais",
            "price_disclosure_rules": "Faixa aproximada",
            "funnel_architecture": "Reels -> Bio -> Pages",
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
            "primary_persona": {"name": "Dev", "context": "Home office"},
            "secondary_persona": {"name": "Designer", "context": "Home office"},
            "pains": ["Dor lombar"],
            "desires": ["Postura"],
            "objections": ["Preço"],
            "convincing_proofs": ["Uso real"],
            "language_dictionary": {"termos_usar": ["apoio"], "cliches_banir": ["milagroso"]},
        },
    )
    strategy.approve_dimension(slug, "audience_profile")
    strategy.save_draft(
        slug,
        "voice_and_compliance",
        {
            "archetype": "Direto",
            "formality_level": 3,
            "narration_ppm": 140,
            "do_rules": ["Honestidade"],
            "dont_rules": ["Exageros"],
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
                {"name": "ErgoLab", "rationale": "A"},
                {"name": "Postura", "rationale": "B"},
                {"name": "Mesa", "rationale": "C"},
            ],
            "selected_name": "ErgoLab",
            "instagram_bio": "Ergonomia real.",
            "threads_bio": "Ergonomia real.",
            "facebook_description": "Ergonomia real.",
            "whatsapp_guided_texts": ["Oi"],
            "typography_guidelines": "Inter",
            "visual_direction": "Limpo",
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


def test_cli_content_help_has_literal_examples() -> None:
    parser = _build_parser()
    subparsers_action = next(
        a for a in parser._actions if hasattr(a, "choices") and isinstance(a.choices, dict)
    )
    for cmd in (
        "content-product-save",
        "content-piece-create",
        "content-media-register",
        "content-media-review",
        "content-scene-unblock",
        "content-piece-transition",
        "content-piece-export",
    ):
        assert cmd in subparsers_action.choices
        help_text = subparsers_action.choices[cmd].format_help()
        assert "Exemplo:" in help_text


def test_cli_content_end_to_end_and_integrity_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(REPO_ROOT / "automation", tmp_path / "automation")
    _seed_workspace(tmp_path)
    assert main(["--root-dir", str(tmp_path), "build-manifest"]) == 0
    capsys.readouterr()

    # 1. content-product-save
    product_json = json.dumps(
        {
            "product_id": "cadeira_x1",
            "model_name": "Cadeira Ergo X1",
            "specs": {"apoio_lombar": "ajustavel"},
            "physical_traits": {"cor": "preta", "formato": "mesh"},
            "approx_price_range": "R$ 850 a R$ 1.150",
            "honest_limitation": "Braço fixo em profundidade.",
            "practical_tip": "Ajuste altura dos pés.",
            "affiliate_url": "https://loja.exemplo.com/p/x1",
        }
    )
    assert (
        main(
            [
                "--root-dir",
                str(tmp_path),
                "content-product-save",
                "--project-slug",
                "loja_ergo",
                "--payload-json",
                product_json,
            ]
        )
        == 0
    )
    capsys.readouterr()

    # 2. content-piece-create (carousel para fluxo rápido + reels_short em seguida)
    carousel_json = json.dumps(
        {
            "piece_id": "car_01",
            "title": "Carrossel Ergo X1",
            "conar_ai_disclosure": "Publicidade | Apoio de IA.",
            "cta_text": "Veja os links na bio.",
            "overlays": [
                {
                    "beat": 1,
                    "text": "Apoio lombar real",
                    "fg_color": "#111827",
                    "bg_color": "#FFFFFF",
                    "safe_zone_9_16": True,
                }
            ],
            "caption": {
                "text": "Análise real.\nVeja na bio.\n#publicidade",
                "seo_keywords": ["ergonomia"],
                "has_low_friction_cta": True,
            },
        }
    )
    assert (
        main(
            [
                "--root-dir",
                str(tmp_path),
                "content-piece-create",
                "--project-slug",
                "loja_ergo",
                "--product-id",
                "cadeira_x1",
                "--format",
                "carousel",
                "--payload-json",
                carousel_json,
            ]
        )
        == 0
    )
    capsys.readouterr()

    # 3. content-piece-transition + content-piece-export
    assert (
        main(
            [
                "--root-dir",
                str(tmp_path),
                "content-piece-transition",
                "--project-slug",
                "loja_ergo",
                "--piece-id",
                "car_01",
                "--decision",
                "approved",
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        main(
            [
                "--root-dir",
                str(tmp_path),
                "content-piece-export",
                "--project-slug",
                "loja_ergo",
                "--piece-id",
                "car_01",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ok"
    assert Path(out["json_path"]).is_file()

    # 4. Gate verify-integrity bloqueia após adulteração
    (tmp_path / "automation" / "core" / "content_engine.py").write_text("# tampered\n", encoding="utf-8")
    rc_tampered = main(
        [
            "--root-dir",
            str(tmp_path),
            "content-piece-export",
            "--project-slug",
            "loja_ergo",
            "--piece-id",
            "car_01",
        ]
    )
    assert rc_tampered != 0


def test_cli_reels_short_video_spec_and_export(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shutil.copytree(REPO_ROOT / "automation", tmp_path / "automation")
    _seed_workspace(tmp_path)
    assert main(["--root-dir", str(tmp_path), "build-manifest"]) == 0
    capsys.readouterr()

    product_json = json.dumps(
        {
            "product_id": "cadeira_x1",
            "model_name": "Cadeira Ergo X1",
            "specs": {"apoio_lombar": "ajustavel"},
            "physical_traits": {"cor": "preta", "formato": "mesh"},
            "approx_price_range": "R$ 850 a R$ 1.150",
            "honest_limitation": "Braço fixo em profundidade.",
            "practical_tip": "Ajuste altura dos pés.",
            "affiliate_url": "https://loja.exemplo.com/p/x1",
        }
    )
    assert (
        main(
            [
                "--root-dir",
                str(tmp_path),
                "content-product-save",
                "--project-slug",
                "loja_ergo",
                "--payload-json",
                product_json,
            ]
        )
        == 0
    )
    capsys.readouterr()

    reels_json = json.dumps(
        {
            "piece_id": "reels_cli_01",
            "title": "Review Cadeira Ergo X1",
            "target_duration_sec": 25,
            "audio_direction": "Lo-fi em 50% com voz pt-BR.",
            "conar_ai_disclosure": "#publi | Conteúdo com apoio de IA.",
            "cta_text": "Veja os links na bio.",
            "video_spec": {"audio": {"lofi_volume_ratio": 0.45}},
            "comment_automation": {
                "keyword": "cadeira",
                "target_url": "https://loja.exemplo.com/p/x1",
                "dm_message": "#publi Aqui esta o link de afiliado da Cadeira Ergo X1: https://loja.exemplo.com/p/x1",
            },
            "narrative_blocks": {
                "hook_0_3s": "Você sente dor lombar depois de horas sentado?",
                "product_value": "A Cadeira Ergo X1 entrega apoio lombar real no uso diário.",
                "physical_demo": "Veja o encosto em tela mesh preta em vários ângulos.",
                "specs_benefit": "Com ajuste simples e suporte firme para o expediente.",
                "honesty_emotion": "Ponto honesto: o braço não desliza para frente.",
                "verdict_cta": "Nota nove; comente cadeira para receber o link.",
            },
            "overlays": [
                {
                    "beat": 1,
                    "text": "#publi Apoio lombar real",
                    "fg_color": "#111827",
                    "bg_color": "#FFFFFF",
                    "safe_zone_9_16": True,
                }
            ],
            "caption": {
                "text": "Review real da Ergo X1.\nComente cadeira.\n#publi",
                "seo_keywords": ["ergonomia"],
                "has_low_friction_cta": True,
            },
            "scenes": [
                {
                    "scene_index": 1,
                    "narrative_block": "hook_0_3s",
                    "physical_anchor": "mesh",
                    "referenced_specs": ["apoio_lombar"],
                    "keyframe_prompt": "Foto nítida do encosto mesh preto da cadeira.",
                    "video_prompt": "Zoom moderado na tela mesh preta sem texto.",
                }
            ],
        }
    )
    assert (
        main(
            [
                "--root-dir",
                str(tmp_path),
                "content-piece-create",
                "--project-slug",
                "loja_ergo",
                "--product-id",
                "cadeira_x1",
                "--format",
                "reels_short",
                "--payload-json",
                reels_json,
            ]
        )
        == 0
    )
    capsys.readouterr()

    assert (
        main(
            [
                "--root-dir",
                str(tmp_path),
                "content-piece-export",
                "--project-slug",
                "loja_ergo",
                "--piece-id",
                "reels_cli_01",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ok"
    bundle = json.loads(Path(out["json_path"]).read_text(encoding="utf-8"))
    md_text = Path(out["markdown_path"]).read_text(encoding="utf-8")
    assert bundle["video_production"]["production_mode"] == "image_local_edit"
    assert bundle["video_production"]["video_spec"]["audio"]["lofi_volume_ratio"] == 0.45
    assert "image_local_edit" in md_text
    assert "0.45" in md_text
