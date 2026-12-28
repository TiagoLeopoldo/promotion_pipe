"""Testes TDD para persistência de conteúdo em SQLite (_content_store / StateStore)."""

from __future__ import annotations

from pathlib import Path

import pytest

from automation.core.contracts import ConnectorName, ProjectBinding, WorkspaceMode
from automation.core.state_store import StateStore


def _init_ws(tmp_path: Path, slug: str = "loja_ergo") -> StateStore:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(
            project_slug=slug,
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.INSTAGRAM: ("ig_1",)},
        )
    )
    return store


def test_product_dossier_and_content_piece_crud(tmp_path: Path) -> None:
    store = _init_ws(tmp_path)
    slug = "loja_ergo"

    saved_prod = store.save_product_dossier(
        project_slug=slug,
        product_id="cadeira_x1",
        model_name="Cadeira Ergo X1",
        specs={"apoio_lombar": "ajustavel", "peso_max_kg": 130},
        physical_traits={"cor": "preta", "formato": "encosto_mesh", "portas_botoes": "alavanca_direita"},
        approx_price_range="R$ 800 a R$ 1.100",
        honest_limitation="Apoio de braço não ajusta em profundidade.",
        practical_tip="Ajuste a altura para manter os joelhos em 90 graus.",
        affiliate_url="https://loja.exemplo.com/p/cadeira-x1",
    )
    assert saved_prod["product_id"] == "cadeira_x1"
    loaded_prod = store.get_product_dossier(slug, "cadeira_x1")
    assert loaded_prod is not None
    assert loaded_prod["model_name"] == "Cadeira Ergo X1"

    piece = store.create_content_piece_record(
        project_slug=slug,
        piece_id="reels_01",
        product_id="cadeira_x1",
        content_format="reels_short",
        max_retries_per_scene=2,
        payload={"title": "Review Cadeira X1"},
    )
    assert piece["status"] == "draft"
    assert piece["max_retries_per_scene"] == 2

    store.save_content_scenes(
        project_slug=slug,
        piece_id="reels_01",
        scenes=[
            {"scene_index": 1, "narrative_block": "hook_0_3s", "prompt": "Close encosto mesh"},
            {"scene_index": 2, "narrative_block": "product_value", "prompt": "Plano aberto"},
        ],
    )
    scenes = store.list_content_scenes(slug, "reels_01")
    assert len(scenes) == 2
    assert scenes[0]["retry_count"] == 0
    assert scenes[0]["is_blocked"] is False

    inc1 = store.increment_scene_retry(slug, "reels_01", 1, max_retries=2)
    assert inc1["retry_count"] == 1
    assert inc1["is_blocked"] is False

    inc2 = store.increment_scene_retry(slug, "reels_01", 1, max_retries=2)
    assert inc2["retry_count"] == 2
    assert inc2["is_blocked"] is True

    unblocked = store.unblock_scene_record(slug, "reels_01", 1, reason="Ajuste manual de prompt")
    assert unblocked["retry_count"] == 0
    assert unblocked["is_blocked"] is False
    assert unblocked["unblock_reason"] == "Ajuste manual de prompt"


def test_content_media_layers_and_status_transitions(tmp_path: Path) -> None:
    store = _init_ws(tmp_path)
    slug = "loja_ergo"

    store.save_product_dossier(
        project_slug=slug,
        product_id="p1",
        model_name="Modelo P1",
        specs={"peso": "1kg"},
        physical_traits={"cor": "preta"},
        approx_price_range="R$ 100 a R$ 150",
        honest_limitation="Cabo curto.",
        practical_tip="Use perto da tomada.",
        affiliate_url="https://loja.exemplo.com/p1",
    )
    store.create_content_piece_record(
        project_slug=slug,
        piece_id="piece_1",
        product_id="p1",
        content_format="reels_short",
        max_retries_per_scene=2,
        payload={"title": "Piece 1"},
    )
    media = store.save_content_media_layer(
        project_slug=slug,
        piece_id="piece_1",
        media_id="m_img_1",
        layer="scene_image",
        scene_index=1,
        relative_path="media/scene1.png",
        sha256="a" * 64,
        media_format="PNG",
        width=1080,
        height=1920,
        duration_sec=None,
        checklist={"product_fidelity": True},
    )
    assert media["status"] == "registered"

    updated = store.update_content_media_layer_status(
        project_slug=slug,
        piece_id="piece_1",
        media_id="m_img_1",
        status="approved",
        rejection_reason=None,
    )
    assert updated["status"] == "approved"

    trans = store.update_content_piece_status(
        project_slug=slug,
        piece_id="piece_1",
        status="rejected",
        rejection_reason="Ajustar CTA",
    )
    assert trans["status"] == "rejected"
    assert trans["rejection_reason"] == "Ajustar CTA"

    events = [e["event_type"] for e in store.read_audit_log(slug)]
    assert "PRODUCT_DOSSIER_SAVED" in events
    assert "CONTENT_PIECE_CREATED" in events
