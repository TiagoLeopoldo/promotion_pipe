"""Testes ponta a ponta da CLI para Feature 6 (Task 4.1)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil

from automation.core import cli
from automation.core.content_engine import ContentProductionEngine
from automation.core.contracts import ConnectorName, ProjectBinding, WorkspaceMode
from automation.core.integrity import build_manifest
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from tests.test_publishing_engine import _create_approved_reels, _create_approved_threads, _seed_workspace


def _run_cli(argv: list[str], capsys) -> tuple[int, dict]:
    code = cli.main(argv)
    out = capsys.readouterr().out.strip()
    return code, json.loads(out)


def test_cli_publishing_e2e_and_integrity_gate(tmp_path: Path, capsys) -> None:
    # Copia automation/ para tmp_path para testar verify-integrity isoladamente
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "automation",
        tmp_path / "automation",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    build_manifest(tmp_path / "automation", tmp_path / "automation" / "manifest.sha256")

    store, _guard, content, _pub = _seed_workspace(tmp_path)
    _create_approved_reels(store, content, piece_id="reels_01")
    _create_approved_threads(content, piece_id="th_01")

    # 1. publish-schedule
    code, sched = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-schedule",
            "--project-slug",
            "loja_ergo",
            "--piece-id",
            "reels_01",
            "--channel",
            "instagram",
            "--account-id",
            "ig_1",
            "--scheduled-at",
            "2026-12-29T18:00:00-03:00",
        ],
        capsys,
    )
    assert code == 0, sched
    queue_id = sched["item"]["queue_id"]

    # 2. publish-plan
    code, planned = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-plan",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--idempotency-key",
            "cli_idem_1",
            "--hitl-approved",
        ],
        capsys,
    )
    assert code == 0, sched
    assert planned["item"]["status"] == "planned"
    assert "/opt/hatch/bin/instagram-cli --account-id ig_1" in planned["item"]["plan"]["command_hint"]

    # 3. publish-confirm (failed) -> publish-reschedule -> bloqueia cli_idem_1 -> novo publish-plan
    code, failed = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-confirm",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--status",
            "failed",
            "--reason",
            "Falha temporária",
        ],
        capsys,
    )
    assert code == 0, sched
    assert failed["item"]["status"] == "failed"

    code, resched = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-reschedule",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--scheduled-at",
            "2026-12-30T18:00:00-03:00",
        ],
        capsys,
    )
    assert code == 0, sched
    assert resched["item"]["status"] == "scheduled"

    code_dup, dup_out = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-plan",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--idempotency-key",
            "cli_idem_1",
            "--hitl-approved",
        ],
        capsys,
    )
    assert code_dup != 0
    assert dup_out["error_code"] == "DUPLICATE_IDEMPOTENCY_KEY"

    code, replanned = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-plan",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--idempotency-key",
            "cli_idem_2",
            "--hitl-approved",
        ],
        capsys,
    )
    assert code == 0, sched

    code, confirmed = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-confirm",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            queue_id,
            "--status",
            "published",
            "--evidence-json",
            '{"post_id": "ig_555"}',
        ],
        capsys,
    )
    assert code == 0, sched
    assert confirmed["item"]["status"] == "published"

    # 4. publish-cancel em outro item
    code, sched2 = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-schedule",
            "--project-slug",
            "loja_ergo",
            "--piece-id",
            "th_01",
            "--channel",
            "threads",
            "--account-id",
            "th_1",
            "--scheduled-at",
            "2026-12-30T19:00:00-03:00",
        ],
        capsys,
    )
    assert code == 0, sched
    code, canceled = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-cancel",
            "--project-slug",
            "loja_ergo",
            "--queue-id",
            sched2["item"]["queue_id"],
            "--reason",
            "Cancelado via CLI",
        ],
        capsys,
    )
    assert code == 0, sched
    assert canceled["item"]["status"] == "canceled"

    # 5. publish-export
    code, exported = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "publish-export",
            "--project-slug",
            "loja_ergo",
        ],
        capsys,
    )
    assert code == 0, sched
    assert Path(exported["json_path"]).is_file()
    assert Path(exported["markdown_path"]).is_file()

    # 6. Gate verify-integrity deve bloquear se automation/ for adulterado
    (tmp_path / "automation" / "core" / "config.py").write_text("# tampered\n", encoding="utf-8")
    code_int, err_int = _run_cli(
        ["--root-dir", str(tmp_path), "publish-export", "--project-slug", "loja_ergo"],
        capsys,
    )
    assert code_int == 2
    assert err_int["error_code"] == "INTEGRITY_ERROR"


def test_cli_publishing_help_has_literal_examples() -> None:
    parser = cli._build_parser()
    subparsers_action = next(
        a for a in parser._actions if getattr(a, "dest", None) == "command"
    )
    for cmd, expected_token in (
        ("publish-schedule", "2026-12-29T18:00:00-03:00"),
        ("publish-plan", "Exemplo:"),
        ("publish-confirm", '{"post_id":'),
        ("publish-confirm", "inputs/"),
        ("publish-reschedule", "2026-12-30T18:00:00-03:00"),
        ("publish-cancel", "Exemplo:"),
        ("publish-export", "loja_ergo"),
    ):
        help_text = subparsers_action.choices[cmd].format_help()
        assert expected_token in help_text
