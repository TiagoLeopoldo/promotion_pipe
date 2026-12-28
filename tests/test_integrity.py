"""Testes TDD para integridade criptográfica do Plano 1 (RN-SEC-01)."""

from __future__ import annotations

from pathlib import Path
import pytest

from automation.core.contracts import IntegrityError
from automation.core.integrity import build_manifest, verify_integrity


def _setup_sample_automation(tmp_path: Path) -> tuple[Path, Path]:
    auto_dir = tmp_path / "automation"
    (auto_dir / "core").mkdir(parents=True)
    (auto_dir / "__pycache__").mkdir(parents=True)
    (auto_dir / "core" / "mod_a.py").write_text("print('a')\n", encoding="utf-8", newline="\n")
    (auto_dir / "core" / "mod_b.py").write_text("print('b')\n", encoding="utf-8", newline="\n")
    (auto_dir / "__pycache__" / "mod_a.cpython-312.pyc").write_bytes(b"bytecode")
    manifest_path = auto_dir / "manifest.sha256"
    return auto_dir, manifest_path


def test_build_manifest_format_order_and_crlf_normalization(tmp_path: Path) -> None:
    auto_dir, manifest_path = _setup_sample_automation(tmp_path)
    entries = build_manifest(auto_dir, manifest_path)

    assert list(entries.keys()) == ["core/mod_a.py", "core/mod_b.py"]
    lines = manifest_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    for line in lines:
        digest, rel_path = line.split("  ", maxsplit=1)
        assert len(digest) == 64
        assert "\\" not in rel_path

    # Normalização CRLF -> LF produz exatamente o mesmo manifesto
    (auto_dir / "core" / "mod_a.py").write_bytes(b"print('a')\r\n")
    assert verify_integrity(auto_dir, manifest_path) is True


def test_verify_integrity_detects_modified_missing_extra_and_corrupt(tmp_path: Path) -> None:
    auto_dir, manifest_path = _setup_sample_automation(tmp_path)
    build_manifest(auto_dir, manifest_path)
    assert verify_integrity(auto_dir, manifest_path) is True

    # Modificação de 1 byte
    (auto_dir / "core" / "mod_a.py").write_text("print('x')\n", encoding="utf-8", newline="\n")
    with pytest.raises(IntegrityError):
        verify_integrity(auto_dir, manifest_path)

    # Restaura e testa arquivo extra não registrado
    (auto_dir / "core" / "mod_a.py").write_text("print('a')\n", encoding="utf-8", newline="\n")
    (auto_dir / "core" / "extra.py").write_text("x = 1\n", encoding="utf-8", newline="\n")
    with pytest.raises(IntegrityError):
        verify_integrity(auto_dir, manifest_path)
    (auto_dir / "core" / "extra.py").unlink()

    # Arquivo ausente
    (auto_dir / "core" / "mod_b.py").unlink()
    with pytest.raises(IntegrityError):
        verify_integrity(auto_dir, manifest_path)

    # Manifesto corrompido
    manifest_path.write_text("linha_invalida\n", encoding="utf-8", newline="\n")
    with pytest.raises(IntegrityError):
        verify_integrity(auto_dir, manifest_path)

    # Manifesto ausente
    manifest_path.unlink()
    with pytest.raises(IntegrityError):
        verify_integrity(auto_dir, manifest_path)
