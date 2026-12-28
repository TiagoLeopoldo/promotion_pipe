"""Testes TDD para inspeção binária 9:16 e duração de vídeo MP4/MOV/WEBM em stdlib pura."""

from __future__ import annotations

from pathlib import Path
import struct

import pytest

from automation.core.contracts import ValidationError
from automation.core.media_inspect import inspect_video_duration, validate_vertical_9_16


def _box(box_type: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", 8 + len(payload)) + box_type + payload


def _build_mp4_v0(brand: bytes, timescale: int, duration: int) -> bytes:
    ftyp = _box(b"ftyp", brand + struct.pack(">I", 0) + brand)
    # mvhd version 0: 4 bytes (ver+flags) + 4 creation + 4 mod + 4 timescale + 4 duration + 76 bytes rest
    mvhd_payload = struct.pack(">IIII", 0, 0, 0, timescale) + struct.pack(">I", duration) + (b"\x00" * 80)
    mvhd = _box(b"mvhd", mvhd_payload)
    moov = _box(b"moov", mvhd)
    return ftyp + moov


def _build_mp4_v1(brand: bytes, timescale: int, duration: int) -> bytes:
    ftyp = _box(b"ftyp", brand + struct.pack(">I", 0) + brand)
    # mvhd version 1: 4 bytes (ver+flags=0x01000000) + 8 creation + 8 mod + 4 timescale + 8 duration + 80 bytes
    mvhd_payload = (
        struct.pack(">IQQIQ", 0x01000000, 0, 0, timescale, duration) + (b"\x00" * 80)
    )
    mvhd = _box(b"mvhd", mvhd_payload)
    moov = _box(b"moov", mvhd)
    return ftyp + moov


def _ebml_uint_size(val: int) -> bytes:
    # Codificação VINT de 4 bytes para tamanhos EBML simples nos testes
    return struct.pack(">I", 0x10000000 | val)


def _ebml_elem(elem_id: bytes, payload: bytes) -> bytes:
    return elem_id + _ebml_uint_size(len(payload)) + payload


def _build_webm(timestamp_scale_ns: int, duration_val: float, use_float64: bool = True) -> bytes:
    ebml_header = _ebml_elem(b"\x1a\x45\xdf\xa3", b"\x42\x86\x81\x01")
    ts_bytes = struct.pack(">I", timestamp_scale_ns)
    ts_elem = _ebml_elem(b"\x2a\xd7\xb1", ts_bytes)
    dur_bytes = struct.pack(">d", duration_val) if use_float64 else struct.pack(">f", duration_val)
    dur_elem = _ebml_elem(b"\x44\x89", dur_bytes)
    info_elem = _ebml_elem(b"\x15\x49\xa9\x66", ts_elem + dur_elem)
    segment_elem = _ebml_elem(b"\x18\x53\x80\x67", info_elem)
    return ebml_header + segment_elem


def test_validate_vertical_9_16() -> None:
    validate_vertical_9_16(1080, 1920)
    validate_vertical_9_16(720, 1280)

    with pytest.raises(ValidationError):
        validate_vertical_9_16(1920, 1080)
    with pytest.raises(ValidationError):
        validate_vertical_9_16(1080, 1080)
    with pytest.raises(ValidationError):
        validate_vertical_9_16(180, 320)


def test_inspect_video_duration_mp4_mov_and_webm(tmp_path: Path) -> None:
    mp4_v0 = tmp_path / "clip_v0.mp4"
    mp4_v0.write_bytes(_build_mp4_v0(b"isom", timescale=1000, duration=15500))
    fmt0, dur0 = inspect_video_duration(mp4_v0)
    assert fmt0 == "MP4"
    assert dur0 == pytest.approx(15.5, abs=1e-3)

    mp4_v1 = tmp_path / "clip_v1.mp4"
    mp4_v1.write_bytes(_build_mp4_v1(b"mp42", timescale=600, duration=13500))
    fmt1, dur1 = inspect_video_duration(mp4_v1)
    assert fmt1 == "MP4"
    assert dur1 == pytest.approx(22.5, abs=1e-3)

    mov_file = tmp_path / "clip.mov"
    mov_file.write_bytes(_build_mp4_v0(b"qt  ", timescale=1000, duration=8000))
    fmt_mov, dur_mov = inspect_video_duration(mov_file)
    assert fmt_mov == "MOV"
    assert dur_mov == pytest.approx(8.0, abs=1e-3)

    webm_64 = tmp_path / "clip_64.webm"
    webm_64.write_bytes(_build_webm(1_000_000, 18500.0, use_float64=True))
    fmt_w64, dur_w64 = inspect_video_duration(webm_64)
    assert fmt_w64 == "WEBM"
    assert dur_w64 == pytest.approx(18.5, abs=1e-3)

    webm_32 = tmp_path / "clip_32.webm"
    webm_32.write_bytes(_build_webm(1_000_000, 9250.0, use_float64=False))
    fmt_w32, dur_w32 = inspect_video_duration(webm_32)
    assert fmt_w32 == "WEBM"
    assert dur_w32 == pytest.approx(9.25, abs=1e-3)


def test_inspect_video_duration_rejects_corrupt_or_missing(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        inspect_video_duration(tmp_path / "missing.mp4")

    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"NOT_A_VIDEO")
    with pytest.raises(ValidationError):
        inspect_video_duration(bad)

    zero_ts = tmp_path / "zero_ts.mp4"
    zero_ts.write_bytes(_build_mp4_v0(b"isom", timescale=0, duration=1000))
    with pytest.raises(ValidationError):
        inspect_video_duration(zero_ts)
