"""Inspeção binária PNG/JPEG/WEBP em stdlib pura e máquina de estados visual_assets."""

from __future__ import annotations

import hashlib
from pathlib import Path
import struct
from typing import Any

from automation.core.contracts import ValidationError
from automation.core.state_store import StateStore, resolve_confined_path

VALID_ASSET_TYPES = (
    "logo",
    "profile_picture",
    "facebook_cover",
    "link_page_banner",
)


def _inspect_png(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValidationError("Cabeçalho PNG inválido.")
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def _inspect_jpeg(data: bytes) -> tuple[int, int]:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ValidationError("Cabeçalho JPEG inválido.")
    pos = 2
    n = len(data)
    while pos < n:
        while pos < n and data[pos] != 0xFF:
            pos += 1
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = data[pos]
        pos += 1

        # Marcadores sem comprimento (TEM=0x01, RST0..7=0xD0..0xD7, SOI=0xD8, EOI=0xD9)
        if marker == 0x01 or (0xD0 <= marker <= 0xD9):
            if marker == 0xD9:
                break
            continue

        # Parar em SOS (início dos dados comprimidos)
        if marker == 0xDA:
            break

        if pos + 2 > n:
            break
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > n:
            raise ValidationError("Segmento JPEG malformado.")

        if marker in (0xC0, 0xC1, 0xC2):
            if seg_len < 7:
                raise ValidationError("Segmento SOF JPEG truncado.")
            height, width = struct.unpack(">HH", data[pos + 3 : pos + 7])
            return int(width), int(height)

        pos += seg_len

    raise ValidationError("Marcador SOF0/SOF1/SOF2 não encontrado no arquivo JPEG.")


def _inspect_webp(data: bytes) -> tuple[int, int]:
    if len(data) < 25 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValidationError("Cabeçalho WEBP inválido.")
    chunk = data[12:16]
    if chunk == b"VP8 ":
        if len(data) < 30 or data[23:26] != b"\x9d\x01\x2a":
            raise ValidationError("Assinatura interna VP8 inválida no arquivo WEBP.")
        w_raw, h_raw = struct.unpack("<HH", data[26:30])
        return int(w_raw & 0x3FFF), int(h_raw & 0x3FFF)
    if chunk == b"VP8L":
        if data[20] != 0x2F:
            raise ValidationError("Byte de assinatura VP8L (0x2F) inválido no arquivo WEBP.")
        bits = struct.unpack("<I", data[21:25])[0]
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        return int(width), int(height)
    if chunk == b"VP8X":
        if len(data) < 30:
            raise ValidationError("Chunk VP8X truncado no arquivo WEBP.")
        width = int.from_bytes(data[24:27], "little") + 1
        height = int.from_bytes(data[27:30], "little") + 1
        return width, height
    raise ValidationError(f"Chunk WEBP não suportado: {chunk!r}.")


def inspect_image_dimensions(file_path: Path) -> tuple[str, int, int]:
    """Lê formato e dimensões (width, height) de PNG, JPEG ou WEBP em stdlib pura."""
    if not file_path.is_file():
        raise ValidationError(f"Arquivo de imagem inexistente: {file_path}")
    data = file_path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = _inspect_png(data)
        fmt = "PNG"
    elif data[:2] == b"\xff\xd8":
        w, h = _inspect_jpeg(data)
        fmt = "JPEG"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        w, h = _inspect_webp(data)
        fmt = "WEBP"
    else:
        raise ValidationError(
            f"Formato de imagem não suportado ou cabeçalho inválido em '{file_path.name}'."
        )
    if w <= 0 or h <= 0:
        raise ValidationError(f"Dimensões inválidas ({w}x{h}) em '{file_path.name}'.")
    return fmt, w, h


def validate_asset_geometry(asset_type: str, width: int, height: int) -> None:
    """Valida dimensões mínimas e faixa de proporção width/height por tipo de ativo."""
    ratio = width / height
    if asset_type == "logo":
        max_side, min_side = max(width, height), min(width, height)
        if max_side < 512 or min_side < 256 or not (0.5 <= ratio <= 3.0):
            raise ValidationError(
                f"Dimensões/proporção inválidas para 'logo': {width}x{height} (ratio={ratio:.2f}).",
                details={
                    "asset_type": asset_type,
                    "width": width,
                    "height": height,
                    "ratio": round(ratio, 4),
                    "expected": {"max_side_min": 512, "min_side_min": 256, "ratio_range": [0.5, 3.0]},
                },
            )
    elif asset_type == "profile_picture":
        if width < 320 or height < 320 or not (0.95 <= ratio <= 1.05):
            raise ValidationError(
                f"Dimensões/proporção inválidas para 'profile_picture': {width}x{height} (ratio={ratio:.2f}).",
                details={
                    "asset_type": asset_type,
                    "width": width,
                    "height": height,
                    "ratio": round(ratio, 4),
                    "expected": {"min_width": 320, "min_height": 320, "ratio_range": [0.95, 1.05]},
                },
            )
    elif asset_type == "facebook_cover":
        if width < 820 or height < 312 or not (1.5 <= ratio <= 3.0):
            raise ValidationError(
                f"Dimensões/proporção inválidas para 'facebook_cover': {width}x{height} (ratio={ratio:.2f}).",
                details={
                    "asset_type": asset_type,
                    "width": width,
                    "height": height,
                    "ratio": round(ratio, 4),
                    "expected": {"min_width": 820, "min_height": 312, "ratio_range": [1.5, 3.0]},
                },
            )
    elif asset_type == "link_page_banner":
        if width < 1000 or height < 300 or not (1.5 <= ratio <= 4.0):
            raise ValidationError(
                f"Dimensões/proporção inválidas para 'link_page_banner': {width}x{height} (ratio={ratio:.2f}).",
                details={
                    "asset_type": asset_type,
                    "width": width,
                    "height": height,
                    "ratio": round(ratio, 4),
                    "expected": {"min_width": 1000, "min_height": 300, "ratio_range": [1.5, 4.0]},
                },
            )
    else:
        raise ValidationError(f"Tipo de artefato visual desconhecido: '{asset_type}'.")


class VisualAssetManager:
    """Controla a máquina de estados dos artefatos visuais da marca."""

    def __init__(self, store: StateStore) -> None:
        self.store = store

    def _validate_asset_type(self, asset_type: str) -> None:
        if asset_type not in VALID_ASSET_TYPES:
            raise ValidationError(
                f"asset_type inválido '{asset_type}'. Válidos: {', '.join(VALID_ASSET_TYPES)}."
            )

    def create_briefing(
        self, project_slug: str, asset_type: str, briefing: dict[str, Any]
    ) -> dict[str, Any]:
        self._validate_asset_type(asset_type)
        if not isinstance(briefing, dict) or not briefing:
            raise ValidationError("Briefing de artefato visual deve ser um objeto JSON não vazio.")

        existing = self.store.get_visual_asset(project_slug, asset_type)
        if existing is not None and existing["status"] == "approved":
            # Registra ativo anterior no audit_log e limpa campos residuais antes de voltar a briefing_ready
            self.store.append_audit_log(
                project_slug,
                "VISUAL_ASSET_SUPERSEDED",
                {
                    "asset_type": asset_type,
                    "previous_relative_path": existing["relative_path"],
                    "previous_sha256": existing["sha256"],
                },
            )

        return self.store.upsert_visual_asset(
            project_slug=project_slug,
            asset_type=asset_type,
            status="briefing_ready",
            briefing=briefing,
            relative_path=None,
            sha256=None,
            width=None,
            height=None,
            rejection_reason=None,
            audit_event="VISUAL_ASSET_BRIEFING_READY",
            audit_details={"asset_type": asset_type},
        )

    def register_generated(
        self, project_slug: str, asset_type: str, relative_path: str
    ) -> dict[str, Any]:
        self._validate_asset_type(asset_type)
        current = self.store.get_visual_asset(project_slug, asset_type)
        if current is None:
            raise ValidationError(
                f"Nenhum briefing encontrado para '{asset_type}'; execute visual-asset-brief antes."
            )
        if current["status"] not in ("briefing_ready", "rejected"):
            raise ValidationError(
                f"Registro permitido apenas em 'briefing_ready' ou 'rejected' (atual: '{current['status']}')."
            )

        ws_dir = self.store.workspace_dir(project_slug)
        assets_dir = resolve_confined_path(ws_dir, "assets")
        assets_dir.mkdir(parents=True, exist_ok=True)
        target_file = resolve_confined_path(assets_dir, relative_path)

        fmt, width, height = inspect_image_dimensions(target_file)
        validate_asset_geometry(asset_type, width, height)
        digest = hashlib.sha256(target_file.read_bytes()).hexdigest()
        rel_posix = target_file.relative_to(assets_dir.resolve()).as_posix()

        return self.store.upsert_visual_asset(
            project_slug=project_slug,
            asset_type=asset_type,
            status="generated",
            briefing=current["briefing"],
            relative_path=rel_posix,
            sha256=digest,
            width=width,
            height=height,
            rejection_reason=None,
            audit_event="VISUAL_ASSET_GENERATED",
            audit_details={
                "asset_type": asset_type,
                "format": fmt,
                "width": width,
                "height": height,
                "sha256": digest,
                "relative_path": rel_posix,
            },
        )

    def review_asset(
        self,
        project_slug: str,
        asset_type: str,
        decision: str,
        reason: str = "",
    ) -> dict[str, Any]:
        self._validate_asset_type(asset_type)
        if decision not in ("approved", "rejected"):
            raise ValidationError(f"Decisão inválida '{decision}'; use 'approved' ou 'rejected'.")

        current = self.store.get_visual_asset(project_slug, asset_type)
        if current is None:
            raise ValidationError(f"Artefato '{asset_type}' não encontrado.")
        if current["status"] != "generated":
            raise ValidationError(
                f"Revisão permitida apenas no estado 'generated' (atual: '{current['status']}')."
            )

        clean_reason = reason.strip() if reason else ""
        if decision == "rejected" and not clean_reason:
            raise ValidationError("Motivo obrigatório (--reason) ao rejeitar artefato visual.")

        return self.store.upsert_visual_asset(
            project_slug=project_slug,
            asset_type=asset_type,
            status=decision,
            briefing=current["briefing"],
            relative_path=current["relative_path"],
            sha256=current["sha256"],
            width=current["width"],
            height=current["height"],
            rejection_reason=clean_reason if decision == "rejected" else None,
            audit_event=f"VISUAL_ASSET_{decision.upper()}",
            audit_details={
                "asset_type": asset_type,
                "decision": decision,
                "reason": clean_reason or None,
                "sha256": current["sha256"],
            },
        )
