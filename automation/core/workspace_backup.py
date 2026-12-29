"""Backup online consistente e restauração segura de workspaces (escopo v1)."""

from __future__ import annotations

import contextlib
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from typing import Any, Callable

from automation.core.config import validate_project_slug
from automation.core.contracts import (
    BackupError,
    PathTraversalError,
    SchemaVersionError,
)
from automation.core.sqlite_migrations import (
    check_sqlite_schema_compatible,
    configure_sqlite_connection,
    read_user_version,
)
from automation.core.structured_log import emit_structured_log, new_correlation_id
from automation.core.versioning import CORE_VERSION, WORKSPACE_SCHEMA_VERSION

PROTECTED_BACKUP_ZONES: tuple[str, ...] = (
    "automation",
    ".git",
    ".sdd",
    "tests",
    "workspaces",
)

ALLOWED_BACKUP_ARTIFACTS: frozenset[str] = frozenset({"business.db", "config.json"})
EXCLUDED_DIRS_V1: tuple[str, ...] = ("quarantine", "exports", "assets")


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _assert_no_parent_segments(path: Path, label: str) -> None:
    if ".." in path.parts:
        raise PathTraversalError(
            f"Segmento '..' não permitido em {label}: '{path}'.",
            details={"label": label},
        )


def _assert_no_symlinks_in_ancestors(path: Path, label: str) -> None:
    current = path
    while True:
        if current.is_symlink():
            raise PathTraversalError(
                f"Symlink não permitido em {label}: '{current}'.",
                details={"label": label},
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
            details={"label": label},
        )
    resolved_base = root_dir.resolve()
    for dirpath, dirnames, filenames in os.walk(root_dir, followlinks=False):
        current_dir = Path(dirpath)
        for dirname in dirnames:
            candidate = current_dir / dirname
            if candidate.is_symlink() or not candidate.resolve().is_relative_to(resolved_base):
                raise PathTraversalError(
                    f"Symlink ou diretório fora dos limites em {label}.",
                    details={"label": label},
                )
        for filename in filenames:
            candidate = current_dir / filename
            if candidate.is_symlink() or not candidate.resolve().is_relative_to(resolved_base):
                raise PathTraversalError(
                    f"Symlink ou arquivo fora dos limites em {label}.",
                    details={"label": label},
                )


def _assert_outside_protected_zones(
    resolved_root: Path,
    candidate_resolved: Path,
    label: str,
) -> None:
    if candidate_resolved == resolved_root:
        raise PathTraversalError(
            f"{label} não pode coincidir com --root-dir.",
            details={"label": label},
        )
    for zone in PROTECTED_BACKUP_ZONES:
        zone_path = (resolved_root / zone).resolve()
        if candidate_resolved == zone_path or candidate_resolved.is_relative_to(zone_path):
            raise PathTraversalError(
                f"{label} bloqueado dentro da zona protegida '{zone}'.",
                details={"label": label, "zone": zone},
            )


def _validate_external_dir(
    resolved_root: Path,
    target_dir: Path,
    label: str,
    *,
    ws_dir: Path | None = None,
) -> Path:
    _assert_no_parent_segments(target_dir, label)
    _assert_no_symlinks_in_ancestors(target_dir, label)
    resolved_target = target_dir.resolve()
    _assert_outside_protected_zones(resolved_root, resolved_target, label)
    if ws_dir is not None:
        resolved_ws = ws_dir.resolve()
        if resolved_target == resolved_ws or resolved_target.is_relative_to(resolved_ws):
            raise PathTraversalError(
                f"{label} não pode ficar dentro do workspace de origem.",
                details={"label": label},
            )
    _assert_tree_has_no_symlinks(resolved_target, label)
    return resolved_target


def _sqlite_integrity_check_ro(db_path: Path) -> str:
    with contextlib.closing(
        sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    ) as conn:
        configure_sqlite_connection(conn, readonly=True)
        row = conn.execute("PRAGMA integrity_check").fetchone()
        return str(row[0]) if row else "unknown"


def _sqlite_online_backup(src_db: Path, dst_db: Path) -> None:
    with contextlib.closing(
        sqlite3.connect(f"{src_db.resolve().as_uri()}?mode=ro", uri=True)
    ) as src_conn:
        configure_sqlite_connection(src_conn, readonly=True)
        with contextlib.closing(sqlite3.connect(dst_db)) as dst_conn:
            configure_sqlite_connection(dst_conn, readonly=False)
            src_conn.backup(dst_conn)


def backup_workspace(
    root_dir: Path,
    project_slug: str,
    backup_dir: Path | None = None,
    *,
    correlation_id: str | None = None,
) -> dict[str, Any]:
    """Gera backup consistente (escopo v1: business.db + config.json + manifesto SHA-256)."""
    cid = correlation_id or new_correlation_id()
    slug = validate_project_slug(project_slug)
    _assert_no_parent_segments(root_dir, "root_dir")
    _assert_no_symlinks_in_ancestors(root_dir, "root_dir")
    resolved_root = root_dir.resolve()

    ws_dir = resolved_root / "workspaces" / slug
    _assert_tree_has_no_symlinks(ws_dir, "workspace_dir")
    src_db = ws_dir / "business.db"
    if not src_db.is_file():
        raise BackupError(
            f"Workspace '{slug}' sem business.db para backup.",
            details={"project_slug": slug},
        )

    effective_backup_root = (
        backup_dir
        if backup_dir is not None
        else resolved_root.parent / ".pp_workspace_backups"
    )
    resolved_backup_root = _validate_external_dir(
        resolved_root, effective_backup_root, "backup_dir", ws_dir=ws_dir
    )
    resolved_backup_root.mkdir(parents=True, exist_ok=True)

    dest_dir = resolved_backup_root / f"{slug}_backup_{_utc_stamp()}"
    emit_structured_log(
        "workspace_backup_started",
        correlation_id=cid,
        details={"project_slug": slug},
    )

    with tempfile.TemporaryDirectory(dir=resolved_backup_root) as tmp_stage:
        stage_dir = Path(tmp_stage) / "stage"
        stage_dir.mkdir(parents=True, exist_ok=True)

        stage_db = stage_dir / "business.db"
        _sqlite_online_backup(src_db, stage_db)

        artifacts: dict[str, dict[str, Any]] = {
            "business.db": {
                "sha256": _sha256_file(stage_db),
                "size_bytes": stage_db.stat().st_size,
            }
        }

        src_config = ws_dir / "config.json"
        if src_config.is_file():
            stage_config = stage_dir / "config.json"
            shutil.copy2(src_config, stage_config)
            artifacts["config.json"] = {
                "sha256": _sha256_file(stage_config),
                "size_bytes": stage_config.stat().st_size,
            }

        user_version = read_user_version(stage_db)
        manifest_payload: dict[str, Any] = {
            "manifest_version": "1.0",
            "project_slug": slug,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "core_version": CORE_VERSION,
            "workspace_schema_version": WORKSPACE_SCHEMA_VERSION,
            "sqlite_user_version": user_version,
            "scope": sorted(artifacts.keys()),
            "excluded_dirs": list(EXCLUDED_DIRS_V1),
            "artifacts": artifacts,
        }
        (stage_dir / "backup_manifest.json").write_text(
            json.dumps(manifest_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(stage_dir, dest_dir)

    emit_structured_log(
        "workspace_backup_completed",
        correlation_id=cid,
        details={"project_slug": slug, "sqlite_user_version": user_version},
    )
    return {
        "status": "ok",
        "project_slug": slug,
        "correlation_id": cid,
        "backup_path": str(dest_dir),
        "sqlite_user_version": user_version,
        "scope": manifest_payload["scope"],
        "excluded_dirs": list(EXCLUDED_DIRS_V1),
        "artifacts": artifacts,
    }


def _validate_backup_bundle(backup_path: Path, expected_slug: str) -> dict[str, Any]:
    _assert_no_parent_segments(backup_path, "backup_path")
    _assert_no_symlinks_in_ancestors(backup_path, "backup_path")
    resolved_bkp = backup_path.resolve()
    if not resolved_bkp.is_dir():
        raise BackupError(f"Diretório de backup não encontrado: {backup_path}")
    _assert_tree_has_no_symlinks(resolved_bkp, "backup_path")

    manifest_file = resolved_bkp / "backup_manifest.json"
    if not manifest_file.is_file():
        raise BackupError("Arquivo backup_manifest.json ausente no backup.")

    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        raise BackupError(f"Manifesto de backup inválido: {exc}") from exc

    if not isinstance(manifest, dict):
        raise BackupError("Manifesto de backup deve ser um objeto JSON.")

    if manifest.get("project_slug") != expected_slug:
        raise BackupError(
            f"project_slug divergente no manifesto: esperado '{expected_slug}', encontrado '{manifest.get('project_slug')}'."
        )

    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, dict) or "business.db" not in artifacts:
        raise BackupError("Manifesto de backup sem artefato obrigatório 'business.db'.")

    for name, meta in artifacts.items():
        if (
            not isinstance(name, str)
            or "/" in name
            or "\\" in name
            or ".." in name
            or name not in ALLOWED_BACKUP_ARTIFACTS
        ):
            raise BackupError(f"Artefato não permitido no manifesto de backup: '{name}'.")
        if not isinstance(meta, dict) or not isinstance(meta.get("sha256"), str):
            raise BackupError(f"Metadados inválidos para artefato '{name}' no manifesto.")
        artifact_file = resolved_bkp / name
        if not artifact_file.is_file():
            raise BackupError(f"Artefato ausente no backup: '{name}'.")
        actual_sha = _sha256_file(artifact_file)
        if actual_sha != meta["sha256"]:
            raise BackupError(
                f"Falha na verificação SHA-256 do artefato '{name}'."
            )

    bkp_db = resolved_bkp / "business.db"
    integrity = _sqlite_integrity_check_ro(bkp_db)
    if integrity.lower() != "ok":
        raise BackupError(f"PRAGMA integrity_check falhou no backup: '{integrity}'.")

    user_version = check_sqlite_schema_compatible(bkp_db)
    return {
        "resolved_backup": resolved_bkp,
        "manifest": manifest,
        "sqlite_user_version": user_version,
        "artifacts": sorted(artifacts.keys()),
    }


def _rollback_workspace_state(
    ws_dir: Path,
    safety_backup_path: Path | None,
    had_config_before: bool,
    had_db_before: bool,
) -> None:
    target_db = ws_dir / "business.db"
    target_cfg = ws_dir / "config.json"
    if safety_backup_path is not None and safety_backup_path.is_dir():
        safety_db = safety_backup_path / "business.db"
        if safety_db.is_file():
            shutil.copy2(safety_db, target_db)
        safety_cfg = safety_backup_path / "config.json"
        if safety_cfg.is_file():
            shutil.copy2(safety_cfg, target_cfg)
        elif not had_config_before and target_cfg.exists():
            target_cfg.unlink()
        return

    if not had_db_before and target_db.exists():
        target_db.unlink()
    if not had_config_before and target_cfg.exists():
        target_cfg.unlink()


def restore_workspace(
    root_dir: Path,
    project_slug: str,
    backup_path: Path,
    *,
    dry_run: bool = False,
    safety_backup_dir: Path | None = None,
    correlation_id: str | None = None,
    on_before_replace: Callable[[Path], None] | None = None,
) -> dict[str, Any]:
    """Restaura workspace validado com --dry-run, pré-backup e rollback automático."""
    cid = correlation_id or new_correlation_id()
    slug = validate_project_slug(project_slug)
    _assert_no_parent_segments(root_dir, "root_dir")
    _assert_no_symlinks_in_ancestors(root_dir, "root_dir")
    resolved_root = root_dir.resolve()

    ws_dir = resolved_root / "workspaces" / slug
    _assert_tree_has_no_symlinks(ws_dir, "workspace_dir")

    effective_safety_root = (
        safety_backup_dir
        if safety_backup_dir is not None
        else resolved_root.parent / ".pp_workspace_safety_backups"
    )
    resolved_safety_root = _validate_external_dir(
        resolved_root, effective_safety_root, "safety_backup_dir", ws_dir=ws_dir
    )

    validated = _validate_backup_bundle(backup_path, slug)
    resolved_bkp: Path = validated["resolved_backup"]
    artifacts: list[str] = validated["artifacts"]

    if dry_run:
        emit_structured_log(
            "workspace_restore_dry_run",
            correlation_id=cid,
            details={"project_slug": slug, "artifacts": artifacts},
        )
        return {
            "status": "ok",
            "project_slug": slug,
            "correlation_id": cid,
            "dry_run": True,
            "restored_from": str(resolved_bkp),
            "sqlite_user_version": validated["sqlite_user_version"],
            "planned_artifacts": artifacts,
            "safety_backup_path": None,
        }

    ws_dir.mkdir(parents=True, exist_ok=True)
    target_db = ws_dir / "business.db"
    target_cfg = ws_dir / "config.json"
    had_db_before = target_db.is_file()
    had_config_before = target_cfg.is_file()

    safety_backup_path: Path | None = None
    if had_db_before:
        safety_info = backup_workspace(
            resolved_root,
            slug,
            backup_dir=resolved_safety_root,
            correlation_id=cid,
        )
        safety_backup_path = Path(safety_info["backup_path"])

    emit_structured_log(
        "workspace_restore_started",
        correlation_id=cid,
        details={"project_slug": slug},
    )

    try:
        with tempfile.TemporaryDirectory(dir=ws_dir) as tmp_stage:
            stage_dir = Path(tmp_stage)
            stage_db = stage_dir / "business.db"
            _sqlite_online_backup(resolved_bkp / "business.db", stage_db)

            stage_cfg: Path | None = None
            if "config.json" in artifacts:
                stage_cfg = stage_dir / "config.json"
                shutil.copy2(resolved_bkp / "config.json", stage_cfg)

            if on_before_replace is not None:
                on_before_replace(ws_dir)

            os.replace(stage_db, target_db)
            if stage_cfg is not None:
                os.replace(stage_cfg, target_cfg)
            elif target_cfg.exists():
                target_cfg.unlink()

            post_check = _sqlite_integrity_check_ro(target_db)
            if post_check.lower() != "ok":
                raise BackupError(
                    f"Verificação pós-restauração falhou: PRAGMA integrity_check='{post_check}'."
                )
    except Exception as exc:
        _rollback_workspace_state(ws_dir, safety_backup_path, had_config_before, had_db_before)
        emit_structured_log(
            "workspace_restore_rolled_back",
            level="ERROR",
            correlation_id=cid,
            details={"project_slug": slug, "error_type": type(exc).__name__},
        )
        if isinstance(exc, (BackupError, SchemaVersionError, PathTraversalError)):
            raise
        raise BackupError(
            f"Falha na restauração do workspace '{slug}' (rollback aplicado): {exc}",
            details={"project_slug": slug},
        ) from exc

    emit_structured_log(
        "workspace_restore_completed",
        correlation_id=cid,
        details={"project_slug": slug},
    )
    return {
        "status": "ok",
        "project_slug": slug,
        "correlation_id": cid,
        "dry_run": False,
        "restored_from": str(resolved_bkp),
        "safety_backup_path": str(safety_backup_path) if safety_backup_path else None,
        "sqlite_user_version": validated["sqlite_user_version"],
        "restored_artifacts": artifacts,
    }
