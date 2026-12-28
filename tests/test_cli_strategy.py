"""Testes TDD para novos subcomandos da CLI e --help autodescritivo da Feature 2."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import struct
import pytest

from automation.core.cli import _build_parser, main


def _make_png(width: int, height: int) -> bytes:
    ihdr_data = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + ihdr_data + b"\x00\x00\x00\x00"


def _run_cli(args: list[str]) -> tuple[int, dict[str, object]]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(args)
    return code, json.loads(buf.getvalue())


def test_cli_help_contains_literal_json_examples() -> None:
    parser = _build_parser()
    subparsers_action = next(
        a for a in parser._actions if getattr(a, "choices", None)
    )
    init_help = subparsers_action.choices["init-workspace"].format_help()
    assert '{"instagram": ["ig_1"], "threads": ["th_1"]}' in init_help

    draft_help = subparsers_action.choices["strategy-save-draft"].format_help()
    assert '{"niche":' in draft_help

    brief_help = subparsers_action.choices["visual-asset-brief"].format_help()
    assert '{"prompt":' in brief_help


def test_cli_feature2_end_to_end_and_integrity_gate(tmp_path: Path) -> None:
    auto_dir = tmp_path / "automation" / "core"
    auto_dir.mkdir(parents=True)
    (auto_dir / "mod.py").write_text("X = 1\n", encoding="utf-8", newline="\n")

    # Sem manifesto, novos subcomandos bloqueiam com exit code 2
    code, payload = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "strategy-export",
            "--project-slug",
            "loja_ergo",
        ]
    )
    assert code == 2
    assert payload["error_code"] == "INTEGRITY_ERROR"

    code_b, _ = _run_cli(["--root-dir", str(tmp_path), "build-manifest"])
    assert code_b == 0

    # Inicializa em existing_readonly
    code, _ = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "init-workspace",
            "--project-slug",
            "loja_ergo",
            "--mode",
            "existing_readonly",
            "--connector-accounts",
            '{"instagram": ["ig_1"]}',
        ]
    )
    assert code == 0

    # Salva existing_account_audit via --payload-file confinado
    ws_dir = tmp_path / "workspaces" / "loja_ergo"
    payload_file = ws_dir / "audit_input.json"
    payload_file.write_text(
        json.dumps(
            {
                "current_positioning": "Perfil pessoal antigo",
                "bio_gaps": ["Falta link oficial"],
                "transition_plan": ["Atualizar bio após Cloudflare"],
            }
        ),
        encoding="utf-8",
    )
    code, res = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "strategy-save-draft",
            "--project-slug",
            "loja_ergo",
            "--dimension",
            "existing_account_audit",
            "--payload-file",
            "audit_input.json",
        ]
    )
    assert code == 0
    assert res["status"] == "ok"

    # Path traversal em --payload-file bloqueado
    code_trav, res_trav = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "strategy-save-draft",
            "--project-slug",
            "loja_ergo",
            "--dimension",
            "existing_account_audit",
            "--payload-file",
            "../../automation/core/mod.py",
        ]
    )
    assert code_trav == 3
    assert res_trav["error_code"] == "PATH_TRAVERSAL"

    # Aprova auditoria e transiciona para existing_active
    code, _ = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "strategy-approve",
            "--project-slug",
            "loja_ergo",
            "--dimension",
            "existing_account_audit",
        ]
    )
    assert code == 0

    code, res_tr = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "transition-active",
            "--project-slug",
            "loja_ergo",
            "--operator-confirmed",
        ]
    )
    assert code == 0
    assert res_tr["mode"] == "existing_active"

    # Exporta dossiê
    code, res_exp = _run_cli(
        ["--root-dir", str(tmp_path), "strategy-export", "--project-slug", "loja_ergo"]
    )
    assert code == 0
    assert Path(str(res_exp["json_path"])).is_file()
    assert Path(str(res_exp["md_path"])).is_file()

    # Fluxo visual_assets pela CLI
    code, _ = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "visual-asset-brief",
            "--project-slug",
            "loja_ergo",
            "--asset-type",
            "logo",
            "--payload-json",
            '{"prompt": "Logo geométrica azul"}',
        ]
    )
    assert code == 0

    assets_dir = ws_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    (assets_dir / "logo.png").write_bytes(_make_png(512, 512))

    code, res_reg = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "visual-asset-register",
            "--project-slug",
            "loja_ergo",
            "--asset-type",
            "logo",
            "--relative-path",
            "logo.png",
        ]
    )
    assert code == 0
    assert res_reg["asset"]["status"] == "generated"

    code, res_rev = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "visual-asset-review",
            "--project-slug",
            "loja_ergo",
            "--asset-type",
            "logo",
            "--decision",
            "approved",
        ]
    )
    assert code == 0
    assert res_rev["asset"]["status"] == "approved"
