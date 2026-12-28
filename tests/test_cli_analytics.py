"""Testes de CLI e skills da Feature 4 (analytics-and-observability)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil

import pytest

from automation.core.cli import _build_parser, main
from automation.core.contracts import ConnectorName, ProjectBinding, WorkspaceMode
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from automation.core.strategy_engine import StrategyEngine

REPO_ROOT = Path(__file__).resolve().parent.parent


def _copy_automation_tree(tmp_path: Path) -> None:
    shutil.copytree(REPO_ROOT / "automation", tmp_path / "automation")


def _seed_editorial_approved(tmp_path: Path, slug: str = "loja_ergo") -> None:
    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    strategy = StrategyEngine(store, guard)
    store.init_workspace(
        ProjectBinding(
            project_slug=slug,
            mode=WorkspaceMode.ZERO,
            connector_accounts={
                ConnectorName.INSTAGRAM: ("ig_1",),
                ConnectorName.FACEBOOK_CLI: ("fb_1",),
                ConnectorName.THREADS: ("th_1",),
            },
        )
    )
    strategy.save_draft(
        slug,
        "editorial_and_goals",
        {
            "pillars": [{"name": "Pilar A", "weight_pct": 100}],
            "weekly_cadence": {"instagram": 5},
            "goals": {
                "30_days": {"top": 1000, "middle": 100, "bottom": 10},
                "60_days": {"top": 3000, "middle": 300, "bottom": 30},
                "90_days": {"top": 6000, "middle": 600, "bottom": 60},
            },
            "alert_thresholds": {"min_ctr_pct": 1.5, "min_retention_3s_pct": 35.0},
        },
    )
    strategy.approve_dimension(slug, "editorial_and_goals")


def test_cli_analytics_end_to_end_and_integrity_gate(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _copy_automation_tree(tmp_path)
    _seed_editorial_approved(tmp_path)

    assert main(["--root-dir", str(tmp_path), "build-manifest"]) == 0
    capsys.readouterr()

    # 1. analytics-ingest-social
    rc_soc = main(
        [
            "--root-dir",
            str(tmp_path),
            "analytics-ingest-social",
            "--project-slug",
            "loja_ergo",
            "--channel",
            "instagram",
            "--account-id",
            "ig_1",
            "--period-start",
            "2026-12-01",
            "--period-end",
            "2026-12-07",
            "--metrics-json",
            json.dumps(
                {
                    "reach": 1200,
                    "impressions": 2000,
                    "views": 1500,
                    "retention_pct": 40.0,
                    "bio_link_clicks": 80,
                    "engagement": 150,
                }
            ),
        ]
    )
    assert rc_soc == 0
    soc_out = json.loads(capsys.readouterr().out)
    assert soc_out["status"] == "ok"
    assert soc_out["snapshot"]["reach"] == 1200

    # 2. analytics-import-marketplace
    imp_dir = tmp_path / "workspaces" / "loja_ergo" / "imports"
    imp_dir.mkdir(parents=True, exist_ok=True)
    (imp_dir / "amz.csv").write_text(
        "date,program,clicks,orders,gross_revenue,net_commission\n"
        "2026-12-03,Amazon BR,30,10,2000.0,160.0\n",
        encoding="utf-8",
    )
    rc_imp = main(
        [
            "--root-dir",
            str(tmp_path),
            "analytics-import-marketplace",
            "--project-slug",
            "loja_ergo",
            "--marketplace",
            "amazon",
            "--file-path",
            "imports/amz.csv",
        ]
    )
    assert rc_imp == 0
    imp_out = json.loads(capsys.readouterr().out)
    assert imp_out["status"] == "ok"
    assert imp_out["import"]["row_count"] == 1

    # 3. analytics-report
    rc_rep = main(
        [
            "--root-dir",
            str(tmp_path),
            "analytics-report",
            "--project-slug",
            "loja_ergo",
            "--horizon",
            "30_days",
            "--period-start",
            "2026-12-01",
            "--period-end",
            "2026-12-31",
        ]
    )
    assert rc_rep == 0
    rep_out = json.loads(capsys.readouterr().out)
    assert rep_out["status"] == "ok"
    assert rep_out["business_core_available"] is False
    assert rep_out["thermometer"]["overall_status"] == "on_track"

    # Gate verify-integrity (RN-SEC-01) bloqueia execução se automation/ for adulterado
    (tmp_path / "automation" / "core" / "config.py").write_text("# tampered\n", encoding="utf-8")
    rc_tampered = main(
        [
            "--root-dir",
            str(tmp_path),
            "analytics-report",
            "--project-slug",
            "loja_ergo",
            "--horizon",
            "30_days",
        ]
    )
    assert rc_tampered == 2
    tampered_out = json.loads(capsys.readouterr().out)
    assert tampered_out["error_code"] == "INTEGRITY_ERROR"


def test_cli_analytics_help_has_literal_examples() -> None:
    parser = _build_parser()
    subparsers_action = next(
        a for a in parser._actions if hasattr(a, "choices") and isinstance(a.choices, dict)
    )
    for cmd in ("analytics-ingest-social", "analytics-import-marketplace", "analytics-report"):
        assert cmd in subparsers_action.choices
        help_text = subparsers_action.choices[cmd].format_help()
        assert "Exemplo:" in help_text


def test_analytics_skills_and_infra_fallback_doc() -> None:
    pp_analytics_md = (REPO_ROOT / "automation" / "skills" / "pp_analytics" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe" in pp_analytics_md

    orch_md = (REPO_ROOT / "automation" / "skills" / "pp_orchestrator" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "pp_analytics" in orch_md

    infra_md = (REPO_ROOT / "automation" / "skills" / "pp_infra_channels" / "SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "Direct Upload" in infra_md
    assert "pages-register-url" in infra_md
    assert "channels-confirm" in infra_md
