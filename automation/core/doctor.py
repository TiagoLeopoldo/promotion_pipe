"""Diagnóstico estritamente somente leitura do runtime, integridade e workspaces."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
import platform
import shutil
import sqlite3
from typing import Any

from automation.core.config import load_project_config
from automation.core.contracts import (
    PROJECT_SLUG_PATTERN,
    IntegrityError,
    ValidationError,
)
from automation.core.integrity import verify_integrity
from automation.core.sqlite_migrations import (
    CORE_REQUIRED_TABLES,
    OPTIONAL_FEATURE_TABLES,
    configure_sqlite_connection,
)
from automation.core.structured_log import (
    emit_structured_log,
    new_correlation_id,
    redact_for_observability,
)
from automation.core.versioning import (
    CORE_VERSION,
    SQLITE_SCHEMA_VERSION,
    WORKSPACE_SCHEMA_VERSION,
    check_compatibility,
)


def _inspect_workspace_ro(ws_dir: Path, slug: str) -> dict[str, Any]:
    config_path = ws_dir / "config.json"
    db_path = ws_dir / "business.db"

    config_valid = False
    config_error: str | None = None
    if config_path.is_file():
        try:
            load_project_config(config_path)
            config_valid = True
        except (ValidationError, json.JSONDecodeError, OSError) as exc:
            config_error = f"{type(exc).__name__}: {exc}"
    else:
        config_error = "config.json ausente"

    user_version: int | None = None
    integrity_check = "missing"
    tables_present: list[str] = []
    db_error: str | None = None

    if db_path.is_file():
        try:
            with contextlib.closing(
                sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
            ) as conn:
                configure_sqlite_connection(conn, readonly=True)
                uv_row = conn.execute("PRAGMA user_version").fetchone()
                user_version = int(uv_row[0]) if uv_row else 0
                ic_row = conn.execute("PRAGMA integrity_check").fetchone()
                integrity_check = str(ic_row[0]) if ic_row else "unknown"
                tbl_rows = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                ).fetchall()
                tables_present = [str(r[0]) for r in tbl_rows]
        except sqlite3.DatabaseError as exc:
            integrity_check = "corrupt_or_unreadable"
            db_error = f"{type(exc).__name__}: {exc}"
    else:
        db_error = "business.db ausente"

    tables_set = set(tables_present)
    missing_core = [t for t in CORE_REQUIRED_TABLES if t not in tables_set]
    optional_present = [t for t in OPTIONAL_FEATURE_TABLES if t in tables_set]

    schema_compatible = (
        user_version is not None and user_version <= SQLITE_SCHEMA_VERSION
    )
    needs_migration = user_version is not None and user_version < SQLITE_SCHEMA_VERSION

    healthy = (
        config_valid
        and db_error is None
        and integrity_check.lower() == "ok"
        and schema_compatible
        and not missing_core
    )

    entry: dict[str, Any] = {
        "project_slug": slug,
        "healthy": healthy,
        "config_valid": config_valid,
        "user_version": user_version,
        "compatible": schema_compatible,
        "needs_migration": needs_migration,
        "integrity_check": integrity_check,
        "missing_core_tables": missing_core,
        "optional_tables_present": optional_present,
        "tables_count": len(tables_present),
    }
    if config_error:
        entry["config_error"] = config_error
    if db_error:
        entry["db_error"] = db_error
    return entry


def run_doctor(
    root_dir: Path,
    *,
    correlation_id: str | None = None,
) -> tuple[dict[str, Any], int]:
    """Executa diagnóstico 100% somente leitura e retorna (relatório_redigido, exit_code)."""
    cid = correlation_id or new_correlation_id()
    resolved_root = root_dir.resolve()
    automation_dir = resolved_root / "automation"
    manifest_path = automation_dir / "manifest.sha256"

    integrity_info: dict[str, Any]
    try:
        verify_integrity(automation_dir, manifest_path)
        verified_count = len(
            [line for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        )
        integrity_info = {"ok": True, "verified_files": verified_count}
    except IntegrityError as exc:
        integrity_info = {
            "ok": False,
            "error_code": exc.code,
            "message": exc.message,
            "details": exc.details,
        }

    compat_info: dict[str, Any]
    try:
        compat_result = check_compatibility(resolved_root)
        compat_info = {"ok": True, "skills_checked": len(compat_result["skills_checked"])}
    except ValidationError as exc:
        compat_info = {
            "ok": False,
            "error_code": exc.code,
            "message": exc.message,
            "details": exc.details,
        }

    optional_tools = {
        tool: {"available": shutil.which(tool) is not None, "informative_only": True}
        for tool in ("ffmpeg", "ffprobe")
    }

    workspaces_report: list[dict[str, Any]] = []
    workspaces_dir = resolved_root / "workspaces"
    if workspaces_dir.is_dir():
        for entry in sorted(workspaces_dir.iterdir(), key=lambda p: p.name):
            if not entry.is_dir() or entry.name.startswith(".") or entry.name == "_dashboard":
                continue
            if not PROJECT_SLUG_PATTERN.fullmatch(entry.name):
                continue
            workspaces_report.append(_inspect_workspace_ro(entry, entry.name))

    has_workspace_error = any(not ws["healthy"] for ws in workspaces_report)
    has_migration_warning = any(
        ws["healthy"] and ws["needs_migration"] for ws in workspaces_report
    )
    has_missing_optional_tool = any(
        not info["available"] for info in optional_tools.values()
    )

    if not integrity_info["ok"]:
        exit_code = 2
        status = "error"
        overall_ok = False
    elif not compat_info["ok"] or has_workspace_error:
        exit_code = 1
        status = "error"
        overall_ok = False
    elif has_migration_warning or has_missing_optional_tool:
        exit_code = 0
        status = "warning"
        overall_ok = True
    else:
        exit_code = 0
        status = "ok"
        overall_ok = True

    raw_report: dict[str, Any] = {
        "status": status,
        "overall_ok": overall_ok,
        "readonly": True,
        "correlation_id": cid,
        "python_version": platform.python_version(),
        "core_version": CORE_VERSION,
        "workspace_schema_version": WORKSPACE_SCHEMA_VERSION,
        "sqlite_schema_version": SQLITE_SCHEMA_VERSION,
        "integrity": integrity_info,
        "compatibility": compat_info,
        "optional_tools": optional_tools,
        "workspaces": workspaces_report,
        "redaction": {
            "enabled": True,
            "rules": ["secrets", "affiliate_urls", "sensitive_ids", "internal_paths"],
        },
    }
    redacted_report = redact_for_observability(raw_report)

    emit_structured_log(
        "doctor_completed",
        level="ERROR" if exit_code != 0 else "INFO",
        correlation_id=cid,
        details={"status": status, "exit_code": exit_code, "workspaces_count": len(workspaces_report)},
    )
    return redacted_report, exit_code
