"""Testes TDD para o subcomando CLI dashboard-export."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import pytest

from automation.core.cli import main


def _prepare_root(tmp_path: Path) -> Path:
    auto_dir = tmp_path / "automation" / "core"
    auto_dir.mkdir(parents=True)
    (auto_dir / "sample.py").write_text("VALUE = 1\n", encoding="utf-8", newline="\n")
    return tmp_path


def _run_cli(args: list[str]) -> tuple[int, dict[str, object]]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(args)
    return code, json.loads(buf.getvalue())


def test_dashboard_export_help_contains_literal_examples(capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["dashboard-export", "--help"])
    assert code == 0
    out = capsys.readouterr().out
    assert "dashboard-export" in out
    assert "--output-dir" in out
    assert "--freshness-warning-days" in out
    assert "--freshness-stale-days" in out
    assert "--reference-time" in out
    assert "python3 -m automation.core.cli" in out


def test_dashboard_export_blocked_without_valid_manifest(tmp_path: Path) -> None:
    root = _prepare_root(tmp_path)
    code, payload = _run_cli(["--root-dir", str(root), "dashboard-export"])
    assert code == 2
    assert payload["error_code"] == "INTEGRITY_ERROR"

    code_b, _ = _run_cli(["--root-dir", str(root), "build-manifest"])
    assert code_b == 0

    (root / "automation" / "core" / "sample.py").write_text(
        "VALUE = 2\n", encoding="utf-8", newline="\n"
    )
    code_tamper, payload_tamper = _run_cli(["--root-dir", str(root), "dashboard-export"])
    assert code_tamper == 2
    assert payload_tamper["error_code"] == "INTEGRITY_ERROR"


def test_dashboard_export_rejects_forbidden_output_dirs_and_invalid_flags(
    tmp_path: Path,
) -> None:
    root = _prepare_root(tmp_path)
    assert _run_cli(["--root-dir", str(root), "build-manifest"])[0] == 0

    for bad_out in (
        "../fora",
        ".",
        "workspaces",
        "automation/x",
        "custom-skills/x",
        ".sdd/x",
        ".git/x",
        "tests/x",
    ):
        code, payload = _run_cli(
            ["--root-dir", str(root), "dashboard-export", "--output-dir", bad_out]
        )
        assert code in (1, 3), f"Esperado bloqueio para {bad_out}, recebido {code}: {payload}"

    code_w, _ = _run_cli(
        ["--root-dir", str(root), "dashboard-export", "--freshness-warning-days", "0"]
    )
    assert code_w == 1

    code_s, _ = _run_cli(
        [
            "--root-dir",
            str(root),
            "dashboard-export",
            "--freshness-warning-days",
            "7",
            "--freshness-stale-days",
            "7",
        ]
    )
    assert code_s == 1

    code_t, _ = _run_cli(
        ["--root-dir", str(root), "dashboard-export", "--reference-time", "not-a-date"]
    )
    assert code_t == 1


def test_dashboard_export_e2e_creates_artifacts_and_reports_integrity_count(
    tmp_path: Path,
) -> None:
    root = _prepare_root(tmp_path)
    code_b, build_payload = _run_cli(["--root-dir", str(root), "build-manifest"])
    assert code_b == 0
    expected_files = build_payload["files_count"]

    code_init, _ = _run_cli(
        [
            "--root-dir",
            str(root),
            "init-workspace",
            "--project-slug",
            "loja_demo",
            "--mode",
            "zero",
            "--connector-accounts",
            "{}",
        ]
    )
    assert code_init == 0

    code_exp, exp_payload = _run_cli(
        [
            "--root-dir",
            str(root),
            "dashboard-export",
            "--reference-time",
            "2026-12-28T15:00:00+00:00",
        ]
    )
    assert code_exp == 0
    assert exp_payload["status"] == "ok"
    assert exp_payload["projects_count"] == 1
    assert exp_payload["invalid_workspaces_count"] == 0
    assert exp_payload["integrity_verified_files"] == expected_files

    out_dir = (root / "workspaces" / "_dashboard").resolve()
    assert Path(str(exp_payload["json_path"])) == out_dir / "dashboard.json"
    assert Path(str(exp_payload["html_path"])) == out_dir / "dashboard.html"
    assert (out_dir / "dashboard.json").is_file()
    assert (out_dir / "dashboard.html").is_file()
