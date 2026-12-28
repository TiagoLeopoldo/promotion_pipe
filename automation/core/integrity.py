"""Geração e verificação determinística de integridade do Plano 1 (RN-SEC-01)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from automation.core.contracts import IntegrityError


def _should_ignore(path: Path, manifest_path: Path) -> bool:
    if path.resolve() == manifest_path.resolve():
        return True
    if "__pycache__" in path.parts:
        return True
    if path.suffix == ".pyc":
        return True
    return False


def _compute_normalized_sha256(file_path: Path) -> str:
    raw = file_path.read_bytes()
    normalized = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(normalized).hexdigest()


def _collect_entries(automation_dir: Path, manifest_path: Path) -> dict[str, str]:
    if not automation_dir.is_dir():
        raise IntegrityError(f"Diretório automation/ ausente: {automation_dir}")
    resolved_auto = automation_dir.resolve()
    files = sorted(
        (
            p
            for p in resolved_auto.rglob("*")
            if p.is_file() and not _should_ignore(p, manifest_path)
        ),
        key=lambda p: p.relative_to(resolved_auto).as_posix(),
    )
    return {
        f.relative_to(resolved_auto).as_posix(): _compute_normalized_sha256(f)
        for f in files
    }


def build_manifest(automation_dir: Path, manifest_path: Path) -> dict[str, str]:
    """Gera automation/manifest.sha256 no formato '<sha256_hex>  <posix_relative_path>\\n'."""
    entries = _collect_entries(automation_dir, manifest_path)
    lines = [f"{digest}  {rel_path}\n" for rel_path, digest in entries.items()]
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text("".join(lines), encoding="utf-8", newline="\n")
    return entries


def verify_integrity(automation_dir: Path, manifest_path: Path) -> bool:
    """Verifica todos os arquivos de automation/ contra automation/manifest.sha256."""
    if not manifest_path.is_file():
        raise IntegrityError(f"Manifesto de integridade ausente: {manifest_path}")

    expected: dict[str, str] = {}
    raw_lines = manifest_path.read_text(encoding="utf-8").splitlines()
    for line_no, line in enumerate(raw_lines, start=1):
        if not line.strip():
            continue
        parts = line.split("  ", maxsplit=1)
        if len(parts) != 2 or len(parts[0]) != 64 or not parts[1]:
            raise IntegrityError(
                f"Linha malformada no manifesto ({manifest_path}:{line_no})."
            )
        digest, rel_path = parts
        expected[rel_path] = digest

    actual = _collect_entries(automation_dir, manifest_path)
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    modified = sorted(
        path for path in (set(expected) & set(actual)) if expected[path] != actual[path]
    )

    if missing or extra or modified:
        raise IntegrityError(
            "Violação de integridade detectada em automation/.",
            details={
                "missing": missing,
                "extra": extra,
                "modified": modified,
            },
        )
    return True
