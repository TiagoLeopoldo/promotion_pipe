"""Testes TDD para backup online e restauração segura de workspace."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
import sqlite3
import pytest

from automation.core.contracts import (
    BackupError,
    ConnectorName,
    PathTraversalError,
    ProjectBinding,
    SchemaVersionError,
    ValidationError,
    WorkspaceMode,
)
from automation.core.state_store import StateStore
from automation.core.workspace_backup import backup_workspace, restore_workspace


def _make_binding(slug: str = "loja_tech") -> ProjectBinding:
    return ProjectBinding(
        project_slug=slug,
        mode=WorkspaceMode.ZERO,
        connector_accounts={ConnectorName.INSTAGRAM: ("ig_100",)},
    )


def test_backup_workspace_online_with_active_connection_and_manifest(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    store = StateStore(root)
    ws_dir = store.init_workspace(_make_binding("loja_tech"))
    store.append_audit_log("loja_tech", "BEFORE_BACKUP", {"step": 1})

    backup_root = tmp_path / "backups"
    # Simula conexão ativa durante o backup online
    with contextlib.closing(sqlite3.connect(ws_dir / "business.db")) as active_conn:
        active_conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()
        report = backup_workspace(
            root,
            "loja_tech",
            backup_dir=backup_root,
            correlation_id="corr_bkp_1",
        )

    assert report["status"] == "ok"
    assert report["project_slug"] == "loja_tech"
    assert report["correlation_id"] == "corr_bkp_1"
    backup_path = Path(report["backup_path"])
    assert backup_path.is_dir()
    assert (backup_path / "business.db").is_file()
    assert (backup_path / "config.json").is_file()
    manifest_file = backup_path / "backup_manifest.json"
    assert manifest_file.is_file()

    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest["project_slug"] == "loja_tech"
    assert set(manifest["artifacts"].keys()) == {"business.db", "config.json"}
    assert "quarantine" in manifest["excluded_dirs"]


def test_backup_and_restore_block_forbidden_zones_traversal_and_symlinks(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    store = StateStore(root)
    ws_dir = store.init_workspace(_make_binding("loja_tech"))

    # Slugs inválidos
    for bad_slug in ("_dashboard", "../escape", "loja/sub", "loja\\sub"):
        with pytest.raises((ValidationError, PathTraversalError)):
            backup_workspace(root, bad_slug, backup_dir=tmp_path / "bkp")

    # Destinos proibidos (--root-dir e zonas protegidas)
    for zone in (".", "automation", ".git", ".sdd", "tests", "workspaces", "workspaces/loja_tech"):
        target = (root / zone) if zone != "." else root
        with pytest.raises(PathTraversalError):
            backup_workspace(root, "loja_tech", backup_dir=target)

    # Segmento '..' explícito
    with pytest.raises(PathTraversalError):
        backup_workspace(root, "loja_tech", backup_dir=tmp_path / "bkp" / ".." / "outro")

    # Symlink bloqueado no destino
    real_dir = tmp_path / "real_bkp"
    real_dir.mkdir()
    sym_dir = tmp_path / "sym_bkp"
    sym_dir.symlink_to(real_dir, target_is_directory=True)
    with pytest.raises(PathTraversalError):
        backup_workspace(root, "loja_tech", backup_dir=sym_dir)

    # Safety backup dir proibido no restore
    valid_bkp = backup_workspace(root, "loja_tech", backup_dir=tmp_path / "safe_bkp")
    with pytest.raises(PathTraversalError):
        restore_workspace(
            root,
            "loja_tech",
            Path(valid_bkp["backup_path"]),
            safety_backup_dir=root / "workspaces",
        )
    assert (ws_dir / "business.db").is_file()


def test_restore_validates_slug_allowlist_hashes_and_future_version(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    store = StateStore(root)
    store.init_workspace(_make_binding("loja_a"))
    bkp = backup_workspace(root, "loja_a", backup_dir=tmp_path / "bkp")
    bkp_path = Path(bkp["backup_path"])

    # Slug divergente
    with pytest.raises(BackupError, match="project_slug"):
        restore_workspace(root, "loja_b", bkp_path, safety_backup_dir=tmp_path / "safety")

    # Manifesto com artefato fora da allowlist
    manifest_file = bkp_path / "backup_manifest.json"
    orig_manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    bad_manifest = dict(orig_manifest)
    bad_manifest["artifacts"] = dict(orig_manifest["artifacts"])
    bad_manifest["artifacts"]["../evil.txt"] = {"sha256": "0" * 64, "size_bytes": 1}
    manifest_file.write_text(json.dumps(bad_manifest), encoding="utf-8")
    with pytest.raises(BackupError):
        restore_workspace(root, "loja_a", bkp_path, safety_backup_dir=tmp_path / "safety")

    # Restaura manifesto válido, mas adultera config.json (hash mismatch)
    manifest_file.write_text(json.dumps(orig_manifest), encoding="utf-8")
    (bkp_path / "config.json").write_text('{"tampered": true}', encoding="utf-8")
    with pytest.raises(BackupError, match="SHA-256"):
        restore_workspace(root, "loja_a", bkp_path, safety_backup_dir=tmp_path / "safety")


def test_restore_rejects_future_schema_version_in_backup(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    store = StateStore(root)
    ws_dir = store.init_workspace(_make_binding("loja_fut"))
    with contextlib.closing(sqlite3.connect(ws_dir / "business.db")) as conn:
        with conn:
            conn.execute("PRAGMA user_version = 99")

    bkp = backup_workspace(root, "loja_fut", backup_dir=tmp_path / "bkp")
    with pytest.raises(SchemaVersionError):
        restore_workspace(
            root,
            "loja_fut",
            Path(bkp["backup_path"]),
            safety_backup_dir=tmp_path / "safety",
        )


def test_restore_dry_run_and_automatic_rollback_on_failure(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    store = StateStore(root)
    ws_dir = store.init_workspace(_make_binding("loja_rb"))
    store.append_audit_log("loja_rb", "STATE_V1", {"n": 1})

    bkp = backup_workspace(root, "loja_rb", backup_dir=tmp_path / "bkp")
    bkp_path = Path(bkp["backup_path"])

    # Evolui estado ativo após o backup
    store.append_audit_log("loja_rb", "STATE_V2", {"n": 2})

    # Dry-run não altera estado ativo
    dry = restore_workspace(
        root,
        "loja_rb",
        bkp_path,
        dry_run=True,
        safety_backup_dir=tmp_path / "safety",
        correlation_id="corr_dry",
    )
    assert dry["dry_run"] is True
    assert len(store.read_audit_log("loja_rb")) == 3  # INIT + V1 + V2

    # Falha simulada durante substituição aciona rollback automático
    def _fail_replace(_target: Path) -> None:
        raise RuntimeError("falha simulada na substituicao")

    with pytest.raises(BackupError):
        restore_workspace(
            root,
            "loja_rb",
            bkp_path,
            safety_backup_dir=tmp_path / "safety",
            on_before_replace=_fail_replace,
        )

    # Estado ativo preservado integralmente após rollback
    events = [row["event_type"] for row in store.read_audit_log("loja_rb")]
    assert "STATE_V2" in events

    # Restauração efetiva bem-sucedida volta para STATE_V1
    ok = restore_workspace(
        root,
        "loja_rb",
        bkp_path,
        safety_backup_dir=tmp_path / "safety",
        correlation_id="corr_ok",
    )
    assert ok["status"] == "ok"
    assert ok["dry_run"] is False
    assert Path(ok["safety_backup_path"]).is_dir()
    events_after = [row["event_type"] for row in store.read_audit_log("loja_rb")]
    assert "STATE_V1" in events_after
    assert "STATE_V2" not in events_after


def test_restore_rollback_removes_config_if_absent_before_restore(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    store = StateStore(root)
    ws_dir = store.init_workspace(_make_binding("loja_nocfg"))
    bkp = backup_workspace(root, "loja_nocfg", backup_dir=tmp_path / "bkp")

    # Remove config.json do destino para simular estado prévio sem config.json
    (ws_dir / "config.json").unlink()

    def _fail_after_swap(_target: Path) -> None:
        raise RuntimeError("falha apos staging")

    with pytest.raises(BackupError):
        restore_workspace(
            root,
            "loja_nocfg",
            Path(bkp["backup_path"]),
            safety_backup_dir=tmp_path / "safety",
            on_before_replace=_fail_after_swap,
        )

    assert not (ws_dir / "config.json").exists()
    assert (ws_dir / "business.db").is_file()
