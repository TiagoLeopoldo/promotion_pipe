"""Testes TDD da Fase 4 (CLI Feature 3, --help autodescritivo, skills e roteamento)."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import pytest

from automation.core.cli import _build_parser, main
from automation.core.contracts import ConnectorName, ProjectBinding, WorkspaceMode
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from tests.test_infra_bundle_engine import _make_png, _register_and_approve_asset, _seed_approved_strategy


def _run_cli(args: list[str]) -> tuple[int, dict[str, object]]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = main(args)
    return code, json.loads(buf.getvalue())


def test_cli_help_self_descriptive_for_feature2_fix_and_feature3() -> None:
    parser = _build_parser()
    subparsers_action = next(
        a for a in parser._actions if getattr(a, "choices", None)
    )

    vreg_help = subparsers_action.choices["visual-asset-register"].format_help()
    assert "assets/" in vreg_help
    assert "avatar_test.png" in vreg_help

    bundle_help = subparsers_action.choices["pages-build-bundle"].format_help()
    assert '{"label":' in bundle_help
    assert '{"instagram":' in bundle_help

    for cmd in (
        "infra-bind-pages",
        "pages-plan-deploy",
        "pages-register-url",
        "channels-plan",
        "channels-confirm",
    ):
        assert cmd in subparsers_action.choices
        assert subparsers_action.choices[cmd].format_help()


def test_cli_feature3_end_to_end_and_bypass_blocks(tmp_path: Path) -> None:
    auto_dir = tmp_path / "automation" / "core"
    auto_dir.mkdir(parents=True)
    (auto_dir / "mod.py").write_text("X = 1\n", encoding="utf-8", newline="\n")

    # Sem manifesto -> bloqueio RN-SEC-01 (exit code 2)
    code_int, payload_int = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "infra-bind-pages",
            "--project-slug",
            "loja_ergo",
            "--pages-project-name",
            "ergo-links",
        ]
    )
    assert code_int == 2
    assert payload_int["error_code"] == "INTEGRITY_ERROR"

    assert _run_cli(["--root-dir", str(tmp_path), "build-manifest"])[0] == 0

    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    store.init_workspace(
        ProjectBinding(
            project_slug="loja_ergo",
            mode=WorkspaceMode.ZERO,
            connector_accounts={
                ConnectorName.CLOUDFLARE: ("cf_1",),
                ConnectorName.INSTAGRAM: ("ig_1",),
                ConnectorName.FACEBOOK_CLI: ("fb_1",),
                ConnectorName.THREADS: ("th_1",),
            },
        )
    )
    _seed_approved_strategy(store, guard)
    _register_and_approve_asset(
        store, "loja_ergo", "link_page_banner", "banner.png", _make_png(1200, 600)
    )
    _register_and_approve_asset(
        store, "loja_ergo", "profile_picture", "avatar.png", _make_png(512, 512)
    )
    _register_and_approve_asset(
        store, "loja_ergo", "facebook_cover", "fb_cover.png", _make_png(820, 312)
    )

    # 1. infra-bind-pages
    code, res = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "infra-bind-pages",
            "--project-slug",
            "loja_ergo",
            "--pages-project-name",
            "ergo-links",
        ]
    )
    assert code == 0
    assert res["cloudflare_pages_project_name"] == "ergo-links"

    # 2. pages-build-bundle
    code, res = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "pages-build-bundle",
            "--project-slug",
            "loja_ergo",
            "--links-json",
            '[{"label": "Cadeira Ergo", "url": "https://parceiro.example.com/cadeira"}]',
            "--social-links-json",
            '{"instagram": "https://instagram.com/ergofoco"}',
        ]
    )
    assert code == 0
    assert Path(str(res["index_html_path"])).is_file()

    # Tentativa de burla: --pages-project-name divergente -> exit code 3 (AccountScopeError)
    code_bad, payload_bad = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "pages-plan-deploy",
            "--project-slug",
            "loja_ergo",
            "--account-id",
            "cf_1",
            "--idempotency-key",
            "idem_cli_cf_1",
            "--pages-project-name",
            "site-intruso",
            "--hitl-approved",
        ]
    )
    assert code_bad == 3
    assert payload_bad["error_code"] == "ACCOUNT_SCOPE_ERROR"

    # 3. pages-plan-deploy válido
    code, res = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "pages-plan-deploy",
            "--project-slug",
            "loja_ergo",
            "--account-id",
            "cf_1",
            "--idempotency-key",
            "idem_cli_cf_1",
            "--hitl-approved",
        ]
    )
    assert code == 0

    # Tentativa de burla: URL inválida em pages-register-url
    code_url, _ = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "pages-register-url",
            "--project-slug",
            "loja_ergo",
            "--published-url",
            "http://inseguro.pages.dev",
        ]
    )
    assert code_url == 1

    # 4. pages-register-url válido
    code, res = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "pages-register-url",
            "--project-slug",
            "loja_ergo",
            "--published-url",
            "https://ergo-links.pages.dev",
        ]
    )
    assert code == 0

    # 5. channels-plan (instagram, facebook, threads, whatsapp)
    code, _ = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "channels-plan",
            "--project-slug",
            "loja_ergo",
            "--channel",
            "instagram",
            "--account-id",
            "ig_1",
            "--step-key",
            "update-link",
            "--idempotency-key",
            "idem_cli_ig_link",
            "--hitl-approved",
        ]
    )
    assert code == 0

    code, _ = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "channels-plan",
            "--project-slug",
            "loja_ergo",
            "--channel",
            "whatsapp",
        ]
    )
    assert code == 0

    # Tentativa de burla: salto pending -> applied em facebook/setup_checklist
    code_jump, _ = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "channels-confirm",
            "--project-slug",
            "loja_ergo",
            "--channel",
            "facebook",
            "--step-key",
            "setup_checklist",
            "--status",
            "manual_confirmed",
            "--evidence-ids",
            "ev_fb_1",
        ]
    )
    assert code_jump == 1

    # 6. channels-confirm válido em instagram/update-link
    code, res = _run_cli(
        [
            "--root-dir",
            str(tmp_path),
            "channels-confirm",
            "--project-slug",
            "loja_ergo",
            "--channel",
            "instagram",
            "--step-key",
            "update-link",
            "--status",
            "applied",
            "--evidence-ids",
            "ev_ig_done",
        ]
    )
    assert code == 0
    assert res["status"] == "applied"


def test_pp_infra_channels_skill_and_orchestrator_routing() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    skill_md = repo_root / "automation" / "skills" / "pp_infra_channels" / "SKILL.md"
    assert skill_md.is_file()
    skill_text = skill_md.read_text(encoding="utf-8")
    assert "python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe" in skill_text
    assert "HITL" in skill_text

    orch_md = repo_root / "automation" / "skills" / "pp_orchestrator" / "SKILL.md"
    assert "pp_infra_channels" in orch_md.read_text(encoding="utf-8")
