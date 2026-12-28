"""Testes TDD para media_inspect: parser PNG/JPEG/WEBP e máquina de estados visual_assets."""

from __future__ import annotations

from pathlib import Path
import struct
import pytest

from automation.core.contracts import (
    ConnectorName,
    PathTraversalError,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)
from automation.core.media_inspect import VisualAssetManager, inspect_image_dimensions
from automation.core.state_store import StateStore


def _make_png(width: int, height: int) -> bytes:
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00"


def _make_jpeg(width: int, height: int, sof_marker: int = 0xC0) -> bytes:
    # Inclui marcador sem comprimento (0xD0) e padding 0xFF repetido antes do SOF
    sof_payload = struct.pack(">BHHB", 8, height, width, 3) + b"\x01\x11\x00\x02\x11\x00\x03\x11\x00"
    sof_seg = bytes([0xFF, 0xFF, sof_marker]) + struct.pack(">H", len(sof_payload) + 2) + sof_payload
    return b"\xff\xd8\xff\xd0" + sof_seg + b"\xff\xda\x00\x02\xff\xd9"


def _make_webp_vp8(width: int, height: int) -> bytes:
    # Chunk VP8 com assinatura interna \x9d\x01\x2a em bytes 23..26
    frame_tag = b"\x00\x00\x00"
    keyframe_hdr = frame_tag + b"\x9d\x01\x2a" + struct.pack("<HH", width & 0x3FFF, height & 0x3FFF)
    riff_body = b"WEBP" + b"VP8 " + struct.pack("<I", len(keyframe_hdr)) + keyframe_hdr
    return b"RIFF" + struct.pack("<I", len(riff_body)) + riff_body


def _make_webp_vp8l(width: int, height: int) -> bytes:
    bits = ((width - 1) & 0x3FFF) | (((height - 1) & 0x3FFF) << 14)
    payload = b"\x2f" + struct.pack("<I", bits)
    riff_body = b"WEBP" + b"VP8L" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(riff_body)) + riff_body


def _make_webp_vp8x(width: int, height: int) -> bytes:
    w_m1 = (width - 1).to_bytes(3, "little")
    h_m1 = (height - 1).to_bytes(3, "little")
    payload = b"\x00\x00\x00\x00" + w_m1 + h_m1
    riff_body = b"WEBP" + b"VP8X" + struct.pack("<I", len(payload)) + payload
    return b"RIFF" + struct.pack("<I", len(riff_body)) + riff_body


def test_binary_image_parsers_png_jpeg_and_webp(tmp_path: Path) -> None:
    png_p = tmp_path / "a.png"
    png_p.write_bytes(_make_png(512, 512))
    assert inspect_image_dimensions(png_p) == ("PNG", 512, 512)

    jpg_c0 = tmp_path / "b.jpg"
    jpg_c0.write_bytes(_make_jpeg(820, 312, 0xC0))
    assert inspect_image_dimensions(jpg_c0) == ("JPEG", 820, 312)

    jpg_c2 = tmp_path / "c.jpg"
    jpg_c2.write_bytes(_make_jpeg(1000, 300, 0xC2))
    assert inspect_image_dimensions(jpg_c2) == ("JPEG", 1000, 300)

    webp_lossy = tmp_path / "d.webp"
    webp_lossy.write_bytes(_make_webp_vp8(640, 640))
    assert inspect_image_dimensions(webp_lossy) == ("WEBP", 640, 640)

    webp_lossless = tmp_path / "e.webp"
    webp_lossless.write_bytes(_make_webp_vp8l(400, 400))
    assert inspect_image_dimensions(webp_lossless) == ("WEBP", 400, 400)

    webp_ext = tmp_path / "f.webp"
    webp_ext.write_bytes(_make_webp_vp8x(1200, 400))
    assert inspect_image_dimensions(webp_ext) == ("WEBP", 1200, 400)

    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    with pytest.raises(ValidationError):
        inspect_image_dimensions(bad)


def test_visual_asset_lifecycle_dimensions_rejection_and_approved_re_brief(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    ws = store.init_workspace(
        ProjectBinding(
            project_slug="loja_ergo",
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.INSTAGRAM: ("ig_1",)},
        )
    )
    mgr = VisualAssetManager(store)
    assets_dir = ws / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    # Briefing inicial
    brief = mgr.create_briefing("loja_ergo", "profile_picture", {"prompt": "Logo minimalista"})
    assert brief["status"] == "briefing_ready"

    # Salto direto briefing_ready -> approved bloqueado
    with pytest.raises(ValidationError):
        mgr.review_asset("loja_ergo", "profile_picture", decision="approved")

    # Path traversal bloqueado
    with pytest.raises(PathTraversalError):
        mgr.register_generated("loja_ergo", "profile_picture", "../config.json")

    # Dimensão/proporção inválida retorna details com width, height, ratio e limites
    (assets_dir / "bad_avatar.png").write_bytes(_make_png(500, 300))
    with pytest.raises(ValidationError) as exc_info:
        mgr.register_generated("loja_ergo", "profile_picture", "bad_avatar.png")
    assert exc_info.value.details["width"] == 500
    assert exc_info.value.details["height"] == 300
    assert "ratio" in exc_info.value.details

    # Imagem válida 1:1 >= 320x320 -> generated
    (assets_dir / "avatar_v1.png").write_bytes(_make_png(512, 512))
    gen1 = mgr.register_generated("loja_ergo", "profile_picture", "avatar_v1.png")
    assert gen1["status"] == "generated"
    assert len(gen1["sha256"]) == 64

    # Rejeição exige motivo
    with pytest.raises(ValidationError):
        mgr.review_asset("loja_ergo", "profile_picture", decision="rejected", reason="")

    rej = mgr.review_asset("loja_ergo", "profile_picture", decision="rejected", reason="Fundo escuro")
    assert rej["status"] == "rejected"

    # rejected -> approved bloqueado
    with pytest.raises(ValidationError):
        mgr.review_asset("loja_ergo", "profile_picture", decision="approved")

    # Reiteração rejected -> generated -> approved
    (assets_dir / "avatar_v2.webp").write_bytes(_make_webp_vp8l(640, 640))
    gen2 = mgr.register_generated("loja_ergo", "profile_picture", "avatar_v2.webp")
    assert gen2["status"] == "generated"

    app = mgr.review_asset("loja_ergo", "profile_picture", decision="approved")
    assert app["status"] == "approved"

    # Não sobrescreve ativo approved diretamente via register
    with pytest.raises(ValidationError):
        mgr.register_generated("loja_ergo", "profile_picture", "avatar_v1.png")

    # Novo briefing sobre approved registra anterior no audit_log e limpa campos de arquivo
    re_brief = mgr.create_briefing("loja_ergo", "profile_picture", {"prompt": "Nova versão"})
    assert re_brief["status"] == "briefing_ready"
    assert re_brief["relative_path"] is None
    assert re_brief["sha256"] is None
    events = store.read_audit_log("loja_ergo")
    assert any(
        e["event_type"] == "VISUAL_ASSET_SUPERSEDED" and e["details"].get("previous_sha256")
        for e in events
    )
