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


def validate_vertical_9_16(width: int, height: int) -> None:
    """Valida proporção vertical 9:16 (ex.: 1080x1920, 720x1280) com tolerância controlada."""
    if width < 360 or height < 640:
        raise ValidationError(
            f"Resolução vertical insuficiente para 9:16: {width}x{height} (mínimo 360x640)."
        )
    ratio = width / height
    expected = 9.0 / 16.0
    if not (expected * 0.96 <= ratio <= expected * 1.04):
        raise ValidationError(
            f"Proporção inválida para 9:16: {width}x{height} (ratio={ratio:.4f}, esperado ~{expected:.4f})."
        )


def _iter_bmff_boxes(data: bytes, start: int, end: int) -> list[tuple[bytes, int, int]]:
    boxes: list[tuple[bytes, int, int]] = []
    pos = start
    while pos + 8 <= end:
        size = struct.unpack(">I", data[pos : pos + 4])[0]
        box_type = data[pos + 4 : pos + 8]
        header_len = 8
        if size == 1:
            if pos + 16 > end:
                break
            size = struct.unpack(">Q", data[pos + 8 : pos + 16])[0]
            header_len = 16
        elif size == 0:
            size = end - pos
        if size < header_len or pos + size > end:
            raise ValidationError(f"Box ISO BMFF '{box_type!r}' malformado.")
        boxes.append((box_type, pos + header_len, pos + size))
        pos += size
    return boxes


def _inspect_mp4_mov(data: bytes) -> tuple[str, float]:
    boxes = _iter_bmff_boxes(data, 0, len(data))
    if not boxes or boxes[0][0] != b"ftyp":
        raise ValidationError("Cabeçalho MP4/MOV inválido: box 'ftyp' ausente.")
    ftyp_start, ftyp_end = boxes[0][1], boxes[0][2]
    major_brand = data[ftyp_start : ftyp_start + 4] if ftyp_end - ftyp_start >= 4 else b""
    fmt = "MOV" if major_brand == b"qt  " else "MP4"

    moov_range = next(((s, e) for t, s, e in boxes if t == b"moov"), None)
    if moov_range is None:
        raise ValidationError("Box 'moov' ausente no arquivo MP4/MOV.")
    moov_boxes = _iter_bmff_boxes(data, moov_range[0], moov_range[1])
    mvhd_range = next(((s, e) for t, s, e in moov_boxes if t == b"mvhd"), None)
    if mvhd_range is None:
        raise ValidationError("Box 'mvhd' ausente dentro de 'moov'.")

    mvhd_data = data[mvhd_range[0] : mvhd_range[1]]
    if len(mvhd_data) < 20:
        raise ValidationError("Box 'mvhd' truncado.")
    version = mvhd_data[0]
    if version == 0:
        timescale, duration = struct.unpack(">II", mvhd_data[12:20])
    elif version == 1:
        if len(mvhd_data) < 32:
            raise ValidationError("Box 'mvhd' v1 truncado.")
        timescale, duration = struct.unpack(">IQ", mvhd_data[20:32])
    else:
        raise ValidationError(f"Versão 'mvhd' não suportada: {version}.")

    if timescale <= 0:
        raise ValidationError("Timescale inválido (<= 0) em 'mvhd'.")
    return fmt, float(duration) / float(timescale)


def _read_ebml_id(data: bytes, pos: int) -> tuple[bytes, int]:
    if pos >= len(data):
        raise ValidationError("EBML ID truncado.")
    first = data[pos]
    for width, mask in ((1, 0x80), (2, 0x40), (3, 0x20), (4, 0x10)):
        if first & mask:
            if pos + width > len(data):
                raise ValidationError("EBML ID incompleto.")
            return data[pos : pos + width], pos + width
    raise ValidationError("EBML ID inválido.")


def _read_ebml_size(data: bytes, pos: int) -> tuple[int, int]:
    if pos >= len(data):
        raise ValidationError("EBML size truncado.")
    first = data[pos]
    for width in range(1, 9):
        mask = 1 << (8 - width)
        if first & mask:
            if pos + width > len(data):
                raise ValidationError("EBML size incompleto.")
            val = first & (mask - 1)
            for idx in range(1, width):
                val = (val << 8) | data[pos + idx]
            return val, pos + width
    raise ValidationError("EBML size inválido.")


def _inspect_webm(data: bytes) -> float:
    if len(data) < 12 or data[:4] != b"\x1a\x45\xdf\xa3":
        raise ValidationError("Cabeçalho WEBM/EBML inválido.")
    pos = 0
    segment_range: tuple[int, int] | None = None
    while pos < len(data):
        elem_id, next_pos = _read_ebml_id(data, pos)
        elem_size, data_start = _read_ebml_size(data, next_pos)
        data_end = min(len(data), data_start + elem_size)
        if elem_id == b"\x18\x53\x80\x67":
            segment_range = (data_start, data_end)
            break
        pos = data_end

    if segment_range is None:
        raise ValidationError("Segmento WEBM (0x18538067) não encontrado.")

    pos, seg_end = segment_range
    info_range: tuple[int, int] | None = None
    while pos < seg_end:
        elem_id, next_pos = _read_ebml_id(data, pos)
        elem_size, data_start = _read_ebml_size(data, next_pos)
        data_end = min(seg_end, data_start + elem_size)
        if elem_id == b"\x15\x49\xa9\x66":
            info_range = (data_start, data_end)
            break
        pos = data_end

    if info_range is None:
        raise ValidationError("Bloco Info WEBM (0x1549A966) não encontrado.")

    timestamp_scale = 1_000_000
    duration_ticks: float | None = None
    pos, info_end = info_range
    while pos < info_end:
        elem_id, next_pos = _read_ebml_id(data, pos)
        elem_size, data_start = _read_ebml_size(data, next_pos)
        data_end = min(info_end, data_start + elem_size)
        payload = data[data_start:data_end]
        if elem_id == b"\x2a\xd7\xb1" and 1 <= len(payload) <= 8:
            timestamp_scale = int.from_bytes(payload, "big")
        elif elem_id == b"\x44\x89":
            if len(payload) == 8:
                duration_ticks = struct.unpack(">d", payload)[0]
            elif len(payload) == 4:
                duration_ticks = struct.unpack(">f", payload)[0]
            else:
                raise ValidationError("Campo Duration WEBM com tamanho inválido.")
        pos = data_end

    if duration_ticks is None or duration_ticks <= 0 or timestamp_scale <= 0:
        raise ValidationError("Duração WEBM ausente ou inválida.")
    return (float(duration_ticks) * float(timestamp_scale)) / 1_000_000_000.0


def inspect_video_duration(file_path: Path) -> tuple[str, float]:
    """Lê formato ('MP4'|'MOV'|'WEBM') e duração em segundos em stdlib pura."""
    if not file_path.is_file():
        raise ValidationError(f"Arquivo de vídeo inexistente: {file_path}")
    data = file_path.read_bytes()
    if len(data) >= 8 and data[4:8] == b"ftyp":
        fmt, duration_sec = _inspect_mp4_mov(data)
    elif len(data) >= 4 and data[:4] == b"\x1a\x45\xdf\xa3":
        fmt = "WEBM"
        duration_sec = _inspect_webm(data)
    else:
        raise ValidationError(f"Formato de vídeo não suportado em '{file_path.name}'.")
    if duration_sec <= 0:
        raise ValidationError(f"Duração de vídeo inválida ({duration_sec}) em '{file_path.name}'.")
    return fmt, round(duration_sec, 4)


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
