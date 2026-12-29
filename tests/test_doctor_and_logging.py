"""Testes TDD para log estruturado, redação estendida e diagnóstico doctor."""

from __future__ import annotations

import io
import json
from pathlib import Path

from automation.core.structured_log import (
    emit_structured_log,
    new_correlation_id,
    redact_for_observability,
)


def test_new_correlation_id_returns_non_empty_hex() -> None:
    cid1 = new_correlation_id()
    cid2 = new_correlation_id()
    assert isinstance(cid1, str) and len(cid1) >= 8
    assert cid1 != cid2


def test_redact_for_observability_masks_tokens_affiliate_links_ids_and_paths() -> None:
    tok_sk = "sk-" + "1234567890abcdef1234"
    tok_gh = "ghp_" + "A1B2C3D4E5F6G7H8I9J0K1"
    bearer = "Bearer " + "tok_secret_value_999"

    payload = {
        "project_slug": "loja_tech",
        "correlation_id": "corr_001",
        "api_key": "chave_secreta",
        "target_account_id": "17841400001234567",
        "account_id": "998877665544",
        "affiliate_url": "https://exemplo.com/produto?tag=meu_afiliado-20&ref=abc",
        "affiliate_link": "https://loja.exemplo.com/item?aff_id=98765",
        "message": (
            f"Falha com {tok_sk}, {tok_gh}, {bearer} em "
            "/home/operador/segredo/interno/arquivo.txt e "
            "https://parceiro.exemplo.com/oferta?tag=meu_afiliado-20"
        ),
    }

    redacted = redact_for_observability(payload)

    assert redacted["project_slug"] == "loja_tech"
    assert redacted["correlation_id"] == "corr_001"
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["target_account_id"] == "[REDACTED_ID]"
    assert redacted["account_id"] == "[REDACTED_ID]"
    assert redacted["affiliate_url"] == "[REDACTED_AFFILIATE_URL]"
    assert redacted["affiliate_link"] == "[REDACTED_AFFILIATE_URL]"

    msg = redacted["message"]
    assert tok_sk not in msg
    assert tok_gh not in msg
    assert "tok_secret_value_999" not in msg
    assert "/home/operador/segredo/interno/arquivo.txt" not in msg
    assert "meu_afiliado-20" not in msg


def test_emit_structured_log_writes_json_to_stream_without_stdout_pollution(
    capsys: object,
) -> None:
    buf = io.StringIO()
    cid = emit_structured_log(
        "backup_started",
        correlation_id="corr_xyz",
        details={"project_slug": "loja_tech", "token": "segredo_123"},
        stream=buf,
    )
    assert cid == "corr_xyz"

    line = buf.getvalue().strip()
    record = json.loads(line)
    assert record["event"] == "backup_started"
    assert record["correlation_id"] == "corr_xyz"
    assert record["level"] == "INFO"
    assert "timestamp_utc" in record
    assert record["details"]["project_slug"] == "loja_tech"
    assert record["details"]["token"] == "[REDACTED]"

    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert captured.out == ""


import contextlib
import hashlib
import shutil
import sqlite3

from automation.core.config import save_project_config
from automation.core.contracts import ConnectorName, ProjectBinding, WorkspaceMode
from automation.core.doctor import run_doctor
from automation.core.integrity import build_manifest
from automation.core.sqlite_migrations import read_user_version
from automation.core.state_store import StateStore
from automation.core.versioning import AUTHORIZED_PP_SKILLS


def _setup_minimal_root(root_dir: Path) -> None:
    auto_dir = root_dir / "automation"
    core_dir = auto_dir / "core"
    core_dir.mkdir(parents=True, exist_ok=True)
    (core_dir / "__init__.py").write_text("", encoding="utf-8")
    for skill in AUTHORIZED_PP_SKILLS:
        sdir = auto_dir / "skills" / skill
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "SKILL.md").write_text(f"# {skill}\n", encoding="utf-8")
        include = "true" if skill == "pp_orchestrator" else "false"
        (sdir / "skill.yaml").write_text(
            f"name: {skill}\ntitle: {skill}\ndescription: desc\ncategory: cat\ninclude_in_prompt: {include}\n",
            encoding="utf-8",
        )
    build_manifest(auto_dir, auto_dir / "manifest.sha256")


def test_doctor_is_strictly_readonly_and_handles_missing_optional_tools(
    tmp_path: Path, monkeypatch: object
) -> None:
    root = tmp_path / "repo"
    _setup_minimal_root(root)

    # Sem workspaces ainda + ffmpeg/ffprobe ausentes -> exit_code 0
    monkeypatch.setattr(shutil, "which", lambda _name: None)  # type: ignore[attr-defined]
    report_empty, code_empty = run_doctor(root, correlation_id="doc_0")
    assert code_empty == 0
    assert report_empty["overall_ok"] is True
    assert report_empty["optional_tools"]["ffmpeg"]["available"] is False
    assert report_empty["optional_tools"]["ffprobe"]["available"] is False
    assert not (root / "workspaces").exists()

    # Cria workspace legado user_version = 0 e verifica que doctor NÃO migra nem altera hash
    ws_dir = root / "workspaces" / "loja_legada"
    ws_dir.mkdir(parents=True)
    save_project_config(
        ws_dir / "config.json",
        ProjectBinding(
            project_slug="loja_legada",
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.INSTAGRAM: ("17841400001234567",)},
        ),
    )
    db_path = ws_dir / "business.db"
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        with conn:
            conn.executescript(
                """
                CREATE TABLE project_metadata (project_slug TEXT PRIMARY KEY, mode TEXT, created_at TEXT, updated_at TEXT);
                CREATE TABLE research_consents (consent_id TEXT PRIMARY KEY, project_slug TEXT, source TEXT, query_scope TEXT, purpose TEXT, approved_by_user INTEGER, created_at TEXT, expires_at TEXT);
                CREATE TABLE external_actions (action_id TEXT PRIMARY KEY, project_slug TEXT, idempotency_key TEXT UNIQUE, action_class TEXT, connector TEXT, target_account_id TEXT, evidence_ids_json TEXT, hitl_approved INTEGER, status TEXT, created_at TEXT);
                CREATE TABLE audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, project_slug TEXT, event_type TEXT, details_json TEXT, created_at TEXT);
                PRAGMA user_version = 0;
                """
            )
    before_hash = hashlib.sha256(db_path.read_bytes()).hexdigest()

    report_legacy, code_legacy = run_doctor(root, correlation_id="doc_1")
    assert code_legacy == 0
    assert report_legacy["status"] == "warning"
    assert report_legacy["overall_ok"] is True
    ws_entry = report_legacy["workspaces"][0]
    assert ws_entry["user_version"] == 0
    assert ws_entry["needs_migration"] is True
    assert ws_entry["integrity_check"] == "ok"
    assert read_user_version(db_path) == 0
    assert hashlib.sha256(db_path.read_bytes()).hexdigest() == before_hash


def test_doctor_exit_codes_for_integrity_future_version_and_corrupt_db(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repo"
    _setup_minimal_root(root)

    # 1) Falha de verify-integrity -> exit_code 2
    (root / "automation" / "core" / "__init__.py").write_text("# tampered\n", encoding="utf-8")
    rep_int, code_int = run_doctor(root)
    assert code_int == 2
    assert rep_int["status"] == "error"
    assert rep_int["integrity"]["ok"] is False

    # Restaura manifesto válido
    build_manifest(root / "automation", root / "automation" / "manifest.sha256")

    # 2) user_version = 99 -> exit_code 1
    store = StateStore(root)
    ws_dir = store.init_workspace(
        ProjectBinding(
            project_slug="loja_fut",
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.INSTAGRAM: ("ig_1",)},
        )
    )
    with contextlib.closing(sqlite3.connect(ws_dir / "business.db")) as conn:
        with conn:
            conn.execute("PRAGMA user_version = 99")

    rep_fut, code_fut = run_doctor(root)
    assert code_fut == 1
    assert rep_fut["overall_ok"] is False
    assert rep_fut["workspaces"][0]["compatible"] is False

    # 3) Banco corrompido -> exit_code 1
    (ws_dir / "business.db").write_bytes(b"nao e um sqlite valido")
    rep_corrupt, code_corrupt = run_doctor(root)
    assert code_corrupt == 1
    assert rep_corrupt["overall_ok"] is False
    assert rep_corrupt["workspaces"][0]["integrity_check"] != "ok"


def test_cli_subcommands_migrate_backup_restore_and_doctor(
    tmp_path: Path, capsys: object
) -> None:
    from automation.core import cli

    root = tmp_path / "repo"
    _setup_minimal_root(root)
    store = StateStore(root)
    ws_dir = store.init_workspace(
        ProjectBinding(
            project_slug="loja_cli",
            mode=WorkspaceMode.ZERO,
            connector_accounts={ConnectorName.INSTAGRAM: ("ig_1",)},
        )
    )
    # Rebaixa para user_version = 0 para exercitar migrate-workspace via CLI
    with contextlib.closing(sqlite3.connect(ws_dir / "business.db")) as conn:
        with conn:
            conn.execute("PRAGMA user_version = 0")

    code_mig = cli.main(
        ["--root-dir", str(root), "migrate-workspace", "--project-slug", "loja_cli", "--correlation-id", "cli_m"]
    )
    assert code_mig == 0
    mig_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert mig_out["status"] == "ok"
    assert mig_out["migrated"] is True
    assert mig_out["correlation_id"] == "cli_m"

    bkp_dir = tmp_path / "cli_backups"
    code_bkp = cli.main(
        ["--root-dir", str(root), "backup-workspace", "--project-slug", "loja_cli", "--backup-dir", str(bkp_dir)]
    )
    assert code_bkp == 0
    bkp_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    bkp_path = bkp_out["backup_path"]

    code_rst = cli.main(
        [
            "--root-dir",
            str(root),
            "restore-workspace",
            "--project-slug",
            "loja_cli",
            "--backup-path",
            bkp_path,
            "--dry-run",
        ]
    )
    assert code_rst == 0
    rst_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert rst_out["dry_run"] is True

    code_doc = cli.main(["--root-dir", str(root), "doctor", "--correlation-id", "cli_d"])
    assert code_doc in (0,)
    doc_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert doc_out["correlation_id"] == "cli_d"
    assert doc_out["overall_ok"] is True

    # Integridade violada -> exit_code 2 com JSON completo em stdout
    (root / "automation" / "core" / "__init__.py").write_text("# changed\n", encoding="utf-8")
    code_doc_fail = cli.main(["--root-dir", str(root), "doctor"])
    assert code_doc_fail == 2
    doc_fail_out = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert doc_fail_out["integrity"]["ok"] is False
