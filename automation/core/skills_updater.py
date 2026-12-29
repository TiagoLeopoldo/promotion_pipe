"""Instalador e atualizador seguro das 6 skills pp_* com backup e rollback automático."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
from typing import Any, Callable

from automation.core.contracts import IntegrityError, PathTraversalError, ValidationError
from automation.core.integrity import verify_integrity
from automation.core.versioning import (
    AUTHORIZED_PP_SKILLS,
    CORE_VERSION,
    check_compatibility,
)

PROTECTED_ZONE_NAMES: tuple[str, ...] = (
    "automation",
    ".git",
    ".sdd",
    "tests",
    "workspaces",
)

_IGNORED_NAMES = frozenset({"__pycache__"})


def _assert_no_parent_segments(path: Path, label: str) -> None:
    if ".." in path.parts:
        raise PathTraversalError(
            f"Segmento '..' não permitido em {label}: '{path}'.",
            details={"label": label, "path": str(path)},
        )


def _assert_no_symlinks_in_ancestors(path: Path, label: str) -> None:
    current = path
    while True:
        if current.is_symlink():
            raise PathTraversalError(
                f"Symlink não permitido em {label}: '{current}'.",
                details={"label": label, "path": str(current)},
            )
        parent = current.parent
        if parent == current:
            break
        current = parent


def _assert_tree_has_no_symlinks(root_dir: Path, label: str) -> None:
    if not root_dir.exists():
        return
    if root_dir.is_symlink():
        raise PathTraversalError(
            f"Symlink não permitido em {label}: '{root_dir}'.",
            details={"label": label, "path": str(root_dir)},
        )
    resolved_base = root_dir.resolve()
    for dirpath, dirnames, filenames in os.walk(root_dir, followlinks=False):
        current_dir = Path(dirpath)
        for dirname in list(dirnames):
            candidate = current_dir / dirname
            if candidate.is_symlink():
                raise PathTraversalError(
                    f"Symlink não permitido em {label}: '{candidate}'.",
                    details={"label": label, "path": str(candidate)},
                )
            if not candidate.resolve().is_relative_to(resolved_base):
                raise PathTraversalError(
                    f"Diretório fora dos limites em {label}: '{candidate}'.",
                    details={"label": label, "path": str(candidate)},
                )
        for filename in filenames:
            candidate = current_dir / filename
            if candidate.is_symlink():
                raise PathTraversalError(
                    f"Symlink não permitido em {label}: '{candidate}'.",
                    details={"label": label, "path": str(candidate)},
                )
            if not candidate.resolve().is_relative_to(resolved_base):
                raise PathTraversalError(
                    f"Arquivo fora dos limites em {label}: '{candidate}'.",
                    details={"label": label, "path": str(candidate)},
                )


def _assert_outside_protected_zones(
    resolved_root: Path,
    candidate_resolved: Path,
    label: str,
) -> None:
    if candidate_resolved == resolved_root:
        raise PathTraversalError(
            f"{label} não pode coincidir com --root-dir: '{candidate_resolved}'.",
            details={"label": label, "path": str(candidate_resolved)},
        )
    for zone in PROTECTED_ZONE_NAMES:
        zone_path = (resolved_root / zone).resolve()
        if candidate_resolved == zone_path or candidate_resolved.is_relative_to(zone_path):
            raise PathTraversalError(
                f"{label} bloqueado dentro da zona protegida '{zone}': '{candidate_resolved}'.",
                details={"label": label, "zone": zone, "path": str(candidate_resolved)},
            )


def _validate_target_and_backup_paths(
    resolved_root: Path,
    target_skills_dir: Path,
    backup_dir: Path | None,
) -> tuple[Path, Path]:
    _assert_no_parent_segments(target_skills_dir, "target_skills_dir")
    _assert_no_symlinks_in_ancestors(target_skills_dir, "target_skills_dir")
    resolved_target = target_skills_dir.resolve()
    _assert_outside_protected_zones(resolved_root, resolved_target, "target_skills_dir")

    effective_backup = (
        backup_dir
        if backup_dir is not None
        else resolved_target.parent / ".pp_skills_backups"
    )
    _assert_no_parent_segments(effective_backup, "backup_dir")
    _assert_no_symlinks_in_ancestors(effective_backup, "backup_dir")
    resolved_backup = effective_backup.resolve()
    _assert_outside_protected_zones(resolved_root, resolved_backup, "backup_dir")

    if (
        resolved_backup == resolved_target
        or resolved_backup.is_relative_to(resolved_target)
        or resolved_target.is_relative_to(resolved_backup)
    ):
        raise PathTraversalError(
            "target_skills_dir e backup_dir não podem coincidir nem se conter mutuamente.",
            details={
                "target_skills_dir": str(resolved_target),
                "backup_dir": str(resolved_backup),
            },
        )
    return resolved_target, resolved_backup


def _normalized_sha256(file_path: Path) -> str:
    raw = file_path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()


def _collect_skill_hashes(skill_dir: Path, label: str) -> dict[str, str]:
    _assert_tree_has_no_symlinks(skill_dir, label)
    resolved_skill = skill_dir.resolve()
    entries: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(resolved_skill, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in _IGNORED_NAMES)
        current = Path(dirpath)
        for filename in sorted(filenames):
            if filename.endswith(".pyc"):
                continue
            file_path = current / filename
            rel = file_path.relative_to(resolved_skill).as_posix()
            entries[rel] = _normalized_sha256(file_path)
    return entries


def _copy_skill_tree(src_skill: Path, dst_skill: Path) -> None:
    if dst_skill.exists():
        shutil.rmtree(dst_skill)
    shutil.copytree(
        src_skill,
        dst_skill,
        symlinks=False,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )


def _create_backup(
    resolved_target: Path,
    resolved_backup_dir: Path,
) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup_path = resolved_backup_dir / f"pp_skills_backup_{stamp}"
    backup_path.mkdir(parents=True, exist_ok=False)

    skills_meta: dict[str, dict[str, bool]] = {}
    for skill_name in AUTHORIZED_PP_SKILLS:
        existing_skill = resolved_target / skill_name
        if existing_skill.exists():
            _assert_tree_has_no_symlinks(existing_skill, f"target/{skill_name}")
            _copy_skill_tree(existing_skill, backup_path / skill_name)
            skills_meta[skill_name] = {"existed": True}
        else:
            skills_meta[skill_name] = {"existed": False}

    manifest = {
        "core_version": CORE_VERSION,
        "created_at_utc": stamp,
        "target_skills_dir": str(resolved_target),
        "skills": skills_meta,
    }
    (backup_path / "backup_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return backup_path


def _validate_and_load_backup_manifest(backup_path: Path) -> dict[str, dict[str, bool]]:
    _assert_no_parent_segments(backup_path, "backup_path")
    _assert_no_symlinks_in_ancestors(backup_path, "backup_path")
    _assert_tree_has_no_symlinks(backup_path, "backup_path")

    manifest_file = backup_path / "backup_manifest.json"
    if not manifest_file.is_file():
        raise ValidationError(
            f"backup_manifest.json ausente em: {backup_path}",
            code="INVALID_BACKUP_MANIFEST",
        )
    try:
        data = json.loads(manifest_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValidationError(
            f"backup_manifest.json inválido: {exc}",
            code="INVALID_BACKUP_MANIFEST",
        ) from exc

    skills_map = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(skills_map, dict):
        raise ValidationError(
            "Campo 'skills' ausente ou inválido em backup_manifest.json.",
            code="INVALID_BACKUP_MANIFEST",
        )

    authorized_set = set(AUTHORIZED_PP_SKILLS)
    validated: dict[str, dict[str, bool]] = {}
    for key, val in skills_map.items():
        if (
            not isinstance(key, str)
            or "/" in key
            or "\\" in key
            or ".." in key
            or key not in authorized_set
        ):
            raise PathTraversalError(
                f"Chave de skill não autorizada em backup_manifest.json: '{key}'.",
                details={"skill_key": key},
            )
        if not isinstance(val, dict) or not isinstance(val.get("existed"), bool):
            raise ValidationError(
                f"Metadado inválido para skill '{key}' em backup_manifest.json.",
                code="INVALID_BACKUP_MANIFEST",
            )
        validated[key] = {"existed": val["existed"]}
    return validated


def _restore_from_backup(
    backup_path: Path,
    resolved_target: Path,
) -> tuple[list[str], list[str]]:
    skills_meta = _validate_and_load_backup_manifest(backup_path)
    restored: list[str] = []
    removed: list[str] = []
    for skill_name in AUTHORIZED_PP_SKILLS:
        meta = skills_meta.get(skill_name)
        if meta is None:
            continue
        dst_skill = resolved_target / skill_name
        if meta["existed"]:
            src_backup_skill = backup_path / skill_name
            if not src_backup_skill.is_dir():
                raise ValidationError(
                    f"Pasta de backup ausente para skill '{skill_name}' em {backup_path}.",
                    code="INVALID_BACKUP_MANIFEST",
                )
            _copy_skill_tree(src_backup_skill, dst_skill)
            restored.append(skill_name)
        else:
            if dst_skill.exists():
                shutil.rmtree(dst_skill)
                removed.append(skill_name)
    return restored, removed


def sync_skills(
    root_dir: Path,
    target_skills_dir: Path,
    backup_dir: Path | None = None,
    dry_run: bool = False,
    on_before_replace: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Sincroniza com segurança exclusivamente as 6 skills pp_* para target_skills_dir."""
    resolved_root = root_dir.resolve()
    automation_dir = resolved_root / "automation"
    manifest_path = automation_dir / "manifest.sha256"

    # 1. Pré-validação RN-SEC-01 e compatibilidade
    verify_integrity(automation_dir, manifest_path)
    check_compatibility(resolved_root)

    # 2. Validação de fronteiras, zonas protegidas e symlinks
    resolved_target, resolved_backup_dir = _validate_target_and_backup_paths(
        resolved_root, target_skills_dir, backup_dir
    )
    src_skills_dir = automation_dir / "skills"

    created: list[str] = []
    updated: list[str] = []
    unchanged: list[str] = []

    for skill_name in AUTHORIZED_PP_SKILLS:
        src_skill = src_skills_dir / skill_name
        src_hashes = _collect_skill_hashes(src_skill, f"source/{skill_name}")
        dst_skill = resolved_target / skill_name
        if not dst_skill.exists():
            created.append(skill_name)
        else:
            dst_hashes = _collect_skill_hashes(dst_skill, f"target/{skill_name}")
            if src_hashes == dst_hashes:
                unchanged.append(skill_name)
            else:
                updated.append(skill_name)

    if dry_run or (not created and not updated):
        return {
            "status": "ok",
            "dry_run": dry_run,
            "core_version": CORE_VERSION,
            "target_skills_dir": str(resolved_target),
            "backup_path": None,
            "created": created,
            "updated": updated,
            "unchanged": unchanged,
            "integrity_verified": True,
        }

    # 3. Backup timestamped antes de alterar o destino
    resolved_target.mkdir(parents=True, exist_ok=True)
    backup_path = _create_backup(resolved_target, resolved_backup_dir)

    # 4. Cópia transacional com rollback automático em qualquer falha
    to_apply = created + updated
    try:
        for skill_name in to_apply:
            if on_before_replace is not None:
                on_before_replace(skill_name)
            _copy_skill_tree(src_skills_dir / skill_name, resolved_target / skill_name)
        verify_integrity(automation_dir, manifest_path)
    except IntegrityError as exc:
        _restore_from_backup(backup_path, resolved_target)
        raise IntegrityError(
            f"Falha de integridade após sincronização; rollback automático executado: {exc.message}",
            details={
                **exc.details,
                "rollback_executed": True,
                "backup_path": str(backup_path),
            },
        ) from exc
    except Exception as exc:
        _restore_from_backup(backup_path, resolved_target)
        raise ValidationError(
            f"Falha durante sincronização de skills; rollback automático executado: {exc}",
            code="SKILLS_SYNC_FAILED",
            details={
                "rollback_executed": True,
                "backup_path": str(backup_path),
            },
        ) from exc

    return {
        "status": "ok",
        "dry_run": False,
        "core_version": CORE_VERSION,
        "target_skills_dir": str(resolved_target),
        "backup_path": str(backup_path),
        "created": created,
        "updated": updated,
        "unchanged": unchanged,
        "integrity_verified": True,
    }


def rollback_skills(
    root_dir: Path,
    target_skills_dir: Path,
    backup_path: Path,
) -> dict[str, Any]:
    """Restaura as 6 skills pp_* do destino a partir de um backup válido."""
    resolved_root = root_dir.resolve()
    automation_dir = resolved_root / "automation"
    manifest_path = automation_dir / "manifest.sha256"

    verify_integrity(automation_dir, manifest_path)
    resolved_target, _ = _validate_target_and_backup_paths(
        resolved_root, target_skills_dir, backup_path.parent
    )
    resolved_backup = backup_path.resolve()
    _assert_outside_protected_zones(resolved_root, resolved_backup, "backup_path")

    resolved_target.mkdir(parents=True, exist_ok=True)
    restored, removed = _restore_from_backup(resolved_backup, resolved_target)
    verify_integrity(automation_dir, manifest_path)

    return {
        "status": "ok",
        "target_skills_dir": str(resolved_target),
        "backup_path": str(resolved_backup),
        "restored": restored,
        "removed": removed,
        "integrity_verified": True,
    }
