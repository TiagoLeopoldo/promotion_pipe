"""Testes unitários offline do AnalyticsEngine (persistência, ingestão, importação e KPIs)."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path
import sqlite3

import pytest

from automation.core.analytics_engine import AnalyticsEngine
from automation.core.contracts import (
    AccountScopeError,
    ConnectorName,
    PathTraversalError,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore
from automation.core.strategy_engine import StrategyEngine


def _make_env(
    tmp_path: Path,
    *,
    mode: WorkspaceMode = WorkspaceMode.ZERO,
    slug: str = "loja_ergo",
) -> tuple[StateStore, SecurityGuard, StrategyEngine, AnalyticsEngine]:
    store = StateStore(tmp_path)
    guard = SecurityGuard(store)
    strategy = StrategyEngine(store, guard)
    analytics = AnalyticsEngine(store, guard)
    binding = ProjectBinding(
        project_slug=slug,
        mode=mode,
        connector_accounts={
            ConnectorName.INSTAGRAM: ("ig_1",),
            ConnectorName.FACEBOOK_CLI: ("fb_1",),
            ConnectorName.THREADS: ("th_1",),
        },
    )
    store.init_workspace(binding)
    return store, guard, strategy, analytics


def test_analytics_schema_migration_and_social_ingestion_modes(tmp_path: Path) -> None:
    for mode in (WorkspaceMode.ZERO, WorkspaceMode.EXISTING_READONLY, WorkspaceMode.EXISTING_ACTIVE):
        ws_root = tmp_path / mode.value
        if mode == WorkspaceMode.EXISTING_ACTIVE:
            store, guard, strategy, analytics = _make_env(ws_root, mode=WorkspaceMode.EXISTING_READONLY)
            strategy.save_draft(
                "loja_ergo",
                "existing_account_audit",
                {
                    "current_positioning": "Reviews técnicos",
                    "bio_gaps": ["Falta link oficial"],
                    "transition_plan": ["Atualizar bio após Cloudflare"],
                },
            )
            strategy.approve_dimension("loja_ergo", "existing_account_audit")
            guard.transition_to_existing_active("loja_ergo", operator_confirmed=True)
        else:
            store, _, _, analytics = _make_env(ws_root, mode=mode)

        res = analytics.ingest_social_snapshot(
            project_slug="loja_ergo",
            channel="instagram",
            account_id="ig_1",
            period_start="2026-12-01",
            period_end="2026-12-07",
            metrics={
                "reach": 1200,
                "impressions": 2500,
                "views": 1800,
                "retention_pct": 42.5,
                "bio_link_clicks": 75,
                "engagement": 190,
            },
        )
        assert res["channel"] == "instagram"
        assert res["account_id"] == "ig_1"
        assert res["reach"] == 1200

        db_path = ws_root / "workspaces" / "loja_ergo" / "business.db"
        with contextlib.closing(sqlite3.connect(db_path)) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            assert {
                "social_metric_snapshots",
                "marketplace_imports",
                "marketplace_metrics",
            }.issubset(tables)
            rows = conn.execute("SELECT * FROM social_metric_snapshots").fetchall()
            assert len(rows) == 1

        audit = store.read_audit_log("loja_ergo")
        assert any(ev["event_type"] == "SOCIAL_SNAPSHOT_INGESTED" for ev in audit)


def test_social_ingestion_account_scope_and_validation_order(tmp_path: Path) -> None:
    store, _, _, analytics = _make_env(tmp_path, mode=WorkspaceMode.EXISTING_READONLY)

    # Conta não autorizada dispara AccountScopeError (RN-SEC-04)
    with pytest.raises(AccountScopeError):
        analytics.ingest_social_snapshot(
            project_slug="loja_ergo",
            channel="instagram",
            account_id="ig_wrong",
            period_start="2026-12-01",
            period_end="2026-12-07",
            metrics={
                "reach": 100,
                "impressions": 200,
                "views": 150,
                "retention_pct": 30.0,
                "bio_link_clicks": 10,
                "engagement": 20,
            },
        )

    # Datas inválidas (compacto 20261201, timestamp ou invertidas) e números inválidos (NaN/Inf/negativo/>100)
    # devem falhar ANTES de chamar SecurityGuard (sem poluir external_actions)
    bad_cases = [
        ("bad_channel", "ig_1", "2026-12-01", "2026-12-07", {"reach": 1, "impressions": 1, "views": 1, "retention_pct": 10, "bio_link_clicks": 1, "engagement": 1}),
        ("threads", "th_1", "20261201", "2026-12-07", {"reach": 1, "impressions": 1, "views": 1, "retention_pct": 10, "bio_link_clicks": 1, "engagement": 1}),
        ("threads", "th_1", "2026-12-01T00:00:00", "2026-12-07", {"reach": 1, "impressions": 1, "views": 1, "retention_pct": 10, "bio_link_clicks": 1, "engagement": 1}),
        ("threads", "th_1", "2026-12-10", "2026-12-07", {"reach": 1, "impressions": 1, "views": 1, "retention_pct": 10, "bio_link_clicks": 1, "engagement": 1}),
        ("threads", "th_1", "2026-12-01", "2026-12-07", {"reach": -1, "impressions": 1, "views": 1, "retention_pct": 10, "bio_link_clicks": 1, "engagement": 1}),
        ("threads", "th_1", "2026-12-01", "2026-12-07", {"reach": float("nan"), "impressions": 1, "views": 1, "retention_pct": 10, "bio_link_clicks": 1, "engagement": 1}),
        ("threads", "th_1", "2026-12-01", "2026-12-07", {"reach": float("inf"), "impressions": 1, "views": 1, "retention_pct": 10, "bio_link_clicks": 1, "engagement": 1}),
        ("threads", "th_1", "2026-12-01", "2026-12-07", {"reach": 1, "impressions": 1, "views": 1, "retention_pct": 105.0, "bio_link_clicks": 1, "engagement": 1}),
    ]
    for ch, acc, p_start, p_end, metrics in bad_cases:
        with pytest.raises(ValidationError):
            analytics.ingest_social_snapshot(
                project_slug="loja_ergo",
                channel=ch,
                account_id=acc,
                period_start=p_start,
                period_end=p_end,
                metrics=metrics,
            )

    db_path = tmp_path / "workspaces" / "loja_ergo" / "business.db"
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        # Apenas o AccountScopeError gerou SECURITY_BLOCKED; entradas inválidas não poluíram external_actions
        ext_count = conn.execute("SELECT COUNT(*) FROM external_actions").fetchone()[0]
        assert ext_count == 0
        snap_count = conn.execute("SELECT COUNT(*) FROM social_metric_snapshots").fetchone()[0]
        assert snap_count == 0


def test_marketplace_import_csv_json_and_sha256_dedup(tmp_path: Path) -> None:
    store, _, _, analytics = _make_env(tmp_path)
    ws_dir = store.workspace_dir("loja_ergo")
    imports_dir = ws_dir / "imports"
    imports_dir.mkdir(parents=True, exist_ok=True)

    # CSV com vírgula decimal brasileira
    csv_file = imports_dir / "amazon_dec.csv"
    csv_file.write_text(
        "date,program,clicks,orders,gross_revenue,net_commission\n"
        "2026-12-01,Amazon BR,120,4,\"1200,50\",\"96,04\"\n"
        "2026-12-02,Amazon BR,80,2,\"500,00\",\"40,00\"\n",
        encoding="utf-8",
    )
    res_csv = analytics.import_marketplace_report(
        project_slug="loja_ergo",
        marketplace="amazon",
        file_path="imports/amazon_dec.csv",
    )
    assert res_csv["row_count"] == 2
    assert res_csv["totals"]["clicks"] == 200
    assert res_csv["totals"]["orders"] == 6
    assert res_csv["totals"]["gross_revenue"] == pytest.approx(1700.50)
    assert res_csv["totals"]["net_commission"] == pytest.approx(136.04)

    # Reimportação com mesmo SHA-256 deve falhar com DUPLICATE_IMPORT
    with pytest.raises(ValidationError) as exc_dup:
        analytics.import_marketplace_report(
            project_slug="loja_ergo",
            marketplace="amazon",
            file_path="imports/amazon_dec.csv",
        )
    assert exc_dup.value.code == "DUPLICATE_IMPORT"

    # JSON válido
    json_file = imports_dir / "ml_dec.json"
    json_file.write_text(
        json.dumps(
            [
                {
                    "date": "2026-12-03",
                    "program": "Mercado Livre",
                    "clicks": 50,
                    "orders": 1,
                    "gross_revenue": 300.0,
                    "net_commission": 24.0,
                }
            ]
        ),
        encoding="utf-8",
    )
    res_json = analytics.import_marketplace_report(
        project_slug="loja_ergo",
        marketplace="mercadolivre",
        file_path="imports/ml_dec.json",
    )
    assert res_json["row_count"] == 1
    assert res_json["totals"]["orders"] == 1

    audit = store.read_audit_log("loja_ergo")
    imported_events = [ev for ev in audit if ev["event_type"] == "MARKETPLACE_REPORT_IMPORTED"]
    assert len(imported_events) == 2


def test_marketplace_import_rejects_traversal_empty_and_malformed(tmp_path: Path) -> None:
    store, _, _, analytics = _make_env(tmp_path)
    ws_dir = store.workspace_dir("loja_ergo")
    imports_dir = ws_dir / "imports"
    imports_dir.mkdir(parents=True, exist_ok=True)

    # Path traversal
    outside = tmp_path / "outside.csv"
    outside.write_text("clicks,orders,gross_revenue,net_commission\n1,1,10,1\n", encoding="utf-8")
    with pytest.raises(PathTraversalError):
        analytics.import_marketplace_report("loja_ergo", "amazon", "../../outside.csv")

    # Extensão não suportada e inexistente
    txt_file = imports_dir / "bad.txt"
    txt_file.write_text("hello", encoding="utf-8")
    with pytest.raises(ValidationError):
        analytics.import_marketplace_report("loja_ergo", "amazon", "imports/bad.txt")
    with pytest.raises(ValidationError):
        analytics.import_marketplace_report("loja_ergo", "amazon", "imports/missing.csv")

    # CSV sem linhas de dados e JSON vazio
    empty_csv = imports_dir / "empty.csv"
    empty_csv.write_text("clicks,orders,gross_revenue,net_commission\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        analytics.import_marketplace_report("loja_ergo", "amazon", "imports/empty.csv")

    empty_json = imports_dir / "empty.json"
    empty_json.write_text("[]", encoding="utf-8")
    with pytest.raises(ValidationError):
        analytics.import_marketplace_report("loja_ergo", "amazon", "imports/empty.json")

    # Colunas ausentes, data compacta, negativos, NaN e separador ambíguo
    bad_cases = [
        ("missing_col.csv", "clicks,orders,gross_revenue\n10,1,100.0\n"),
        ("bad_date.csv", "date,clicks,orders,gross_revenue,net_commission\n20261201,10,1,100.0,10.0\n"),
        ("negative.csv", "clicks,orders,gross_revenue,net_commission\n-1,1,100.0,10.0\n"),
        ("nan.csv", "clicks,orders,gross_revenue,net_commission\n10,1,NaN,10.0\n"),
        ("ambig.csv", "clicks,orders,gross_revenue,net_commission\n10,1,\"1.234,56\",10.0\n"),
    ]
    for fname, content in bad_cases:
        p = imports_dir / fname
        p.write_text(content, encoding="utf-8")
        with pytest.raises(ValidationError):
            analytics.import_marketplace_report("loja_ergo", "amazon", f"imports/{fname}")


def _valid_editorial_payload() -> dict[str, object]:
    return {
        "pillars": [
            {"name": "Ergonomia Pratica", "weight_pct": 50},
            {"name": "Comparativos Reais", "weight_pct": 50},
        ],
        "weekly_cadence": {"instagram": 5, "threads": 5},
        "goals": {
            "30_days": {"top": 5000, "middle": 300, "bottom": 15},
            "60_days": {"top": 15000, "middle": 900, "bottom": 45},
            "90_days": {"top": 35000, "middle": 2200, "bottom": 120},
        },
        "alert_thresholds": {
            "min_ctr_pct": 2.0,
            "min_retention_3s_pct": 35.0,
            "min_conversion_rate_pct": 2.0,
        },
    }


def _valid_business_core_payload() -> dict[str, object]:
    return {
        "niche": "Ergonomia",
        "subniche": "Cadeiras",
        "micro_positioning": "Reviews técnicos",
        "unique_value_proposition": "Testes reais",
        "affiliate_programs": ["Amazon BR", "Mercado Livre"],
        "estimated_avg_commission_pct": 8.0,
        "attribution_window_days": 24,
        "price_disclosure_rules": "Informar link de afiliado",
        "ticket_min": 250.0,
        "ticket_max": 2500.0,
        "min_acceptable_commission": 20.0,
        "funnel_architecture": "reels -> bio -> cloudflare -> marketplace",
    }


def test_report_precondition_gate_and_optional_business_core(tmp_path: Path) -> None:
    store, _, strategy, analytics = _make_env(tmp_path)

    # Sem editorial_and_goals approved (mesmo com draft) -> PRECONDITION_FAILED
    strategy.save_draft("loja_ergo", "editorial_and_goals", _valid_editorial_payload())
    with pytest.raises(ValidationError) as exc_pre:
        analytics.generate_report("loja_ergo", "30_days")
    assert exc_pre.value.code == "PRECONDITION_FAILED"

    # Aprova editorial_and_goals v1 e cria draft v2 com metas absurdas (deve ser ignorado)
    strategy.approve_dimension("loja_ergo", "editorial_and_goals")
    draft_v2 = _valid_editorial_payload()
    draft_v2["goals"] = {
        "30_days": {"top": 9999999, "middle": 999999, "bottom": 99999},
        "60_days": {"top": 9999999, "middle": 999999, "bottom": 99999},
        "90_days": {"top": 9999999, "middle": 999999, "bottom": 99999},
    }
    strategy.save_draft("loja_ergo", "editorial_and_goals", draft_v2)

    # Sem dados e sem business_core approved -> divisão por zero retorna 0.0 e business_core_available=False
    report = analytics.generate_report("loja_ergo", "30_days")
    assert report["business_core_available"] is False
    assert report["kpis"]["middle"]["ctr_pct"] == 0.0
    assert report["kpis"]["bottom"]["conversion_rate_pct"] == 0.0
    assert report["kpis"]["bottom"]["epc"] == 0.0
    assert report["kpis"]["bottom"]["avg_ticket"] == 0.0
    assert report["thermometer"]["goals"]["top"]["target"] == 5000
    assert report["thermometer"]["overall_status"] == "critical"
    assert Path(report["json_path"]).is_file()
    assert Path(report["md_path"]).is_file()


def test_report_thermometer_filtering_recommendations_and_no_strategy_mutation(tmp_path: Path) -> None:
    store, _, strategy, analytics = _make_env(tmp_path)
    strategy.save_draft("loja_ergo", "editorial_and_goals", _valid_editorial_payload())
    strategy.approve_dimension("loja_ergo", "editorial_and_goals")
    strategy.save_draft("loja_ergo", "business_core", _valid_business_core_payload())
    strategy.approve_dimension("loja_ergo", "business_core")

    before_ed = store.get_dimension_versions("loja_ergo", "editorial_and_goals")

    # Snapshots sociais: 1 dentro do filtro, 1 fora do filtro
    analytics.ingest_social_snapshot(
        project_slug="loja_ergo",
        channel="instagram",
        account_id="ig_1",
        period_start="2026-12-01",
        period_end="2026-12-07",
        metrics={
            "reach": 4000,
            "impressions": 10000,
            "views": 6000,
            "retention_pct": 30.0,  # abaixo de 35.0 (>= 70% de 35 -> warning)
            "bio_link_clicks": 200,
            "engagement": 500,
        },
    )
    analytics.ingest_social_snapshot(
        project_slug="loja_ergo",
        channel="threads",
        account_id="th_1",
        period_start="2026-11-01",
        period_end="2026-11-07",
        metrics={
            "reach": 2000,
            "impressions": 4000,
            "views": 3000,
            "retention_pct": 40.0,
            "bio_link_clicks": 100,
            "engagement": 250,
        },
    )

    ws_dir = store.workspace_dir("loja_ergo")
    imports_dir = ws_dir / "imports"
    imports_dir.mkdir(parents=True, exist_ok=True)
    (imports_dir / "mkt.json").write_text(
        json.dumps(
            [
                {
                    "date": "2026-12-05",
                    "program": "Amazon BR",
                    "clicks": 100,
                    "orders": 12,
                    "gross_revenue": 2400.0,
                    "net_commission": 180.0,
                },
                {
                    # Sem metric_date: deve ser omitida quando filtro de período estiver ativo
                    "program": "Shopee",
                    "clicks": 50,
                    "orders": 3,
                    "gross_revenue": 300.0,
                    "net_commission": 30.0,
                },
            ]
        ),
        encoding="utf-8",
    )
    analytics.import_marketplace_report("loja_ergo", "amazon", "imports/mkt.json")

    # Relatório filtrado para dezembro: reach=4000 (80% de 5000 -> warning),
    # total_clicks=300 (100% de 300 -> on_track), orders=12 (80% de 15 -> warning),
    # avg_commission_per_order = 180/12 = 15.0 (< min_acceptable_commission 20.0 -> warning),
    # avg_ticket = 2400/12 = 200.0 (< ticket_min 250.0 -> warning)
    rep = analytics.generate_report(
        "loja_ergo",
        "30_days",
        period_start="2026-12-01",
        period_end="2026-12-31",
    )
    assert rep["business_core_available"] is True
    assert rep["kpis"]["top"]["total_reach"] == 4000
    assert rep["kpis"]["middle"]["total_clicks"] == 300
    assert rep["kpis"]["bottom"]["total_orders"] == 12
    assert rep["kpis"]["bottom"]["avg_ticket"] == pytest.approx(200.0)
    assert rep["thermometer"]["goals"]["top"]["status"] == "warning"
    assert rep["thermometer"]["goals"]["middle"]["status"] == "on_track"
    assert rep["thermometer"]["goals"]["bottom"]["status"] == "warning"
    assert rep["thermometer"]["overall_status"] == "warning"
    assert len(rep["recommendations"]) >= 1
    assert all(
        {"category", "severity", "trigger_indicator", "measured_value", "expected_threshold", "suggested_action"}.issubset(rec.keys())
        for rec in rep["recommendations"]
    )

    # Garante que strategy_dimensions não foi mutada
    after_ed = store.get_dimension_versions("loja_ergo", "editorial_and_goals")
    assert before_ed == after_ed

    # Sem filtro de data agrega tudo (inclusive novembro e linha sem metric_date)
    rep_all = analytics.generate_report("loja_ergo", "30_days")
    assert rep_all["kpis"]["top"]["total_reach"] == 6000
    assert rep_all["kpis"]["bottom"]["total_orders"] == 15
