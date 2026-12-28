"""Testes TDD para DashboardEngine, linguagem simples, minimização HTML e acessibilidade."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import pytest

from automation.core.contracts import (
    ConnectorName,
    PathTraversalError,
    ProjectBinding,
    ValidationError,
    WorkspaceMode,
)
from automation.core.dashboard_engine import (
    DashboardEngine,
    DashboardExportOptions,
    FreshnessThresholds,
)
from automation.core.state_store import StateStore


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _extract_embedded_json(html: str) -> dict:
    match = re.search(
        r'<script id="dashboard-data" type="application/json">(.*?)</script>',
        html,
        re.DOTALL,
    )
    assert match is not None, "Bloco <script id='dashboard-data'> não encontrado."
    return json.loads(match.group(1))


def _collect_user_facing_strings(obj: object, *, skip_keys: set[str]) -> list[str]:
    strings: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in skip_keys:
                continue
            strings.extend(_collect_user_facing_strings(v, skip_keys=skip_keys))
    elif isinstance(obj, list):
        for item in obj:
            strings.extend(_collect_user_facing_strings(item, skip_keys=skip_keys))
    elif isinstance(obj, str):
        strings.append(obj)
    return strings


def test_export_zero_workspaces_renders_onboarding(tmp_path: Path) -> None:
    engine = DashboardEngine(tmp_path)
    result = engine.export_dashboard(
        DashboardExportOptions(root_dir=tmp_path, integrity_verified_files=33)
    )

    assert result["projects_count"] == 0
    assert result["invalid_workspaces_count"] == 0
    assert result["integrity_verified_files"] == 33

    json_path = Path(result["json_path"])
    html_path = Path(result["html_path"])
    assert json_path.is_file()
    assert html_path.is_file()
    assert json_path.parent == (tmp_path / "workspaces" / "_dashboard").resolve()

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["onboarding"]["active"] is True
    assert payload["onboarding"]["modes"] == ["zero", "existing_readonly"]
    assert payload["projects"] == []
    assert payload["invalid_workspaces"] == []
    assert payload["integrity"]["verified_files"] == 33

    html = html_path.read_text(encoding="utf-8")
    embedded = _extract_embedded_json(html)
    assert embedded["onboarding"]["active"] is True
    assert "Projeto novo" in html
    assert "Conta já existente" in html or "Conta conectada" in html
    assert "Como usar" in html


def test_export_single_zero_workspace_is_strictly_readonly(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    binding = ProjectBinding(
        project_slug="alpha_proj",
        mode=WorkspaceMode.ZERO,
        connector_accounts={ConnectorName.INSTAGRAM: ("ig_acc_1",)},
    )
    store.init_workspace(binding)

    ws_dir = store.workspace_dir("alpha_proj")
    db_before = _sha256_file(ws_dir / "business.db")
    cfg_before = _sha256_file(ws_dir / "config.json")

    engine = DashboardEngine(tmp_path)
    result = engine.export_dashboard(
        DashboardExportOptions(root_dir=tmp_path, integrity_verified_files=33)
    )

    assert result["projects_count"] == 1
    assert _sha256_file(ws_dir / "business.db") == db_before
    assert _sha256_file(ws_dir / "config.json") == cfg_before

    payload = json.loads(Path(result["json_path"]).read_text(encoding="utf-8"))
    assert payload["onboarding"]["active"] is False
    proj = payload["projects"][0]
    assert proj["project_slug"] == "alpha_proj"
    assert proj["mode"] == "zero"
    assert proj["content"]["counts_by_status"] == {"draft": 0, "approved": 0, "rejected": 0}
    assert proj["publishing"]["queue_items"] == []


def test_export_multiple_workspaces_and_isolates_invalid_and_symlinks(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    for slug, mode in (
        ("proj_a", WorkspaceMode.ZERO),
        ("proj_b", WorkspaceMode.EXISTING_READONLY),
    ):
        store.init_workspace(
            ProjectBinding(
                project_slug=slug,
                mode=mode,
                connector_accounts={ConnectorName.INSTAGRAM: (f"ig_{slug}",)},
                cloudflare_pages_project_name=f"pages-{slug.replace('_', '-')}",
            )
        )

    ws_b = store.workspace_dir("proj_b")
    store.save_published_endpoint(
        project_slug="proj_b",
        endpoint_type="cloudflare_pages",
        url="https://example-pages.pages.dev",
        bundle_sha256="abc123",
    )
    store.upsert_channel_state(
        project_slug="proj_b",
        channel="instagram",
        step_key="bio_setup",
        status="planned",
        evidence_ids=(),
        plan={"bio": "ok"},
    )
    store.save_product_dossier(
        project_slug="proj_b",
        product_id="prod_1",
        model_name="Item Generico A",
        specs={"peso": "500g"},
        physical_traits={"cor": "preto"},
        approx_price_range="faixa média",
        honest_limitation="Uso interno apenas",
        practical_tip="Limpar com pano seco",
        affiliate_url="https://example.com/item",
    )
    store.create_content_piece_record(
        project_slug="proj_b",
        piece_id="piece_1",
        product_id="prod_1",
        content_format="reels_short",
        max_retries_per_scene=2,
        payload={
            "title": "Video Demonstrativo A",
            "production_mode": "flow_clips_local_edit",
            "comment_automation": {
                "keyword": "QUERO",
                "target_url": "https://example.com/item",
                "dm_message": "Link de afiliado #publi",
                "provider": "manychat_free",
                "activation_mode": "post_publish_specific_reel",
            },
        },
    )
    store.save_content_scenes(
        project_slug="proj_b",
        piece_id="piece_1",
        scenes=[{"scene_index": 1, "narrative_block": "gancho"}],
    )
    store.increment_scene_retry("proj_b", "piece_1", 1, max_retries=1)

    analytics_dir = ws_b / "exports" / "analytics"
    analytics_dir.mkdir(parents=True, exist_ok=True)
    (analytics_dir / "analytics_30_days_report.json").write_text(
        json.dumps(
            {
                "project_slug": "proj_b",
                "horizon": "30_days",
                "thermometer": {
                    "overall_status": "warning",
                    "goals": {
                        "top": {"measured": 500, "target": 1000, "status": "warning"},
                        "middle": {"measured": 40, "target": 50, "status": "ok"},
                        "bottom": {"measured": 5, "target": 10, "status": "warning"},
                    },
                },
                "kpis": {},
                "recommendations": [],
            }
        ),
        encoding="utf-8",
    )

    (tmp_path / "workspaces" / "bad_json").mkdir()
    (tmp_path / "workspaces" / "bad_json" / "config.json").write_text("{broken", encoding="utf-8")
    (tmp_path / "workspaces" / "bad_json" / "business.db").write_bytes(b"")

    (tmp_path / "workspaces" / "bad_db").mkdir()
    (tmp_path / "workspaces" / "bad_db" / "config.json").write_text(
        json.dumps({"project_slug": "bad_db", "mode": "zero", "connector_accounts": {}}),
        encoding="utf-8",
    )
    (tmp_path / "workspaces" / "bad_db" / "business.db").write_bytes(b"not a sqlite file")

    outside_db = tmp_path / "outside.db"
    outside_db.write_bytes(b"outside")
    sym_ws = tmp_path / "workspaces" / "sym_escape"
    sym_ws.mkdir()
    (sym_ws / "config.json").write_text(
        json.dumps({"project_slug": "sym_escape", "mode": "zero", "connector_accounts": {}}),
        encoding="utf-8",
    )
    (sym_ws / "business.db").symlink_to(outside_db)

    (tmp_path / "workspaces" / ".hidden_dir").mkdir()
    (tmp_path / "workspaces" / "stray_file.txt").write_text("ignore", encoding="utf-8")

    engine = DashboardEngine(tmp_path)
    result = engine.export_dashboard(
        DashboardExportOptions(root_dir=tmp_path, integrity_verified_files=33)
    )

    assert result["projects_count"] == 2
    assert result["invalid_workspaces_count"] == 3

    payload = json.loads(Path(result["json_path"]).read_text(encoding="utf-8"))
    invalid_slugs = {item["project_slug"]: item["reason"] for item in payload["invalid_workspaces"]}
    assert set(invalid_slugs.keys()) == {"bad_json", "bad_db", "sym_escape"}
    for reason in invalid_slugs.values():
        assert "Traceback" not in reason

    proj_b = [p for p in payload["projects"] if p["project_slug"] == "proj_b"][0]
    assert proj_b["channels"]["published_endpoints"][0]["url"] == "https://example-pages.pages.dev"
    assert proj_b["content"]["video_modes"]["flow_clips_local_edit"] == 1
    assert len(proj_b["content"]["finops_blocked_scenes"]) == 1
    assert len(proj_b["content"]["comment_automation_pieces"]) == 1
    assert "30_days" in proj_b["analytics"]["thermometer_reports"]


def test_freshness_calculation_naive_timestamps_and_thresholds(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(project_slug="fresh_proj", mode=WorkspaceMode.ZERO, connector_accounts={})
    )
    ref = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)

    db_path = store.workspace_dir("fresh_proj") / "business.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO social_metric_snapshots (
                project_slug, channel, account_id, period_start, period_end,
                reach, impressions, views, retention_pct, bio_link_clicks, engagement, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "fresh_proj",
                "instagram",
                "ig_1",
                "2026-12-20",
                "2026-12-25",
                100,
                200,
                150,
                40.0,
                10,
                20,
                (ref - timedelta(days=3)).replace(tzinfo=None).isoformat(),
            ),
        )
        conn.execute(
            """
            INSERT INTO marketplace_imports (
                import_id, project_slug, marketplace, source_relpath, file_sha256,
                row_count, totals_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "imp_1",
                "fresh_proj",
                "amazon",
                "imports/rep.csv",
                "sha_1",
                5,
                "{}",
                (ref - timedelta(days=10)).isoformat(),
            ),
        )

    engine = DashboardEngine(tmp_path)
    result = engine.export_dashboard(
        DashboardExportOptions(
            root_dir=tmp_path,
            thresholds=FreshnessThresholds(warning_days=7, stale_days=14),
            reference_time=ref,
            integrity_verified_files=33,
        )
    )
    payload = json.loads(Path(result["json_path"]).read_text(encoding="utf-8"))
    freshness = payload["projects"][0]["analytics"]["freshness"]
    assert freshness["social_collection"]["status"] == "fresh"
    assert freshness["social_collection"]["age_days"] == 3
    assert freshness["marketplace_import"]["status"] == "warning"
    assert freshness["marketplace_import"]["age_days"] == 10
    assert freshness["product_dossiers"]["status"] == "stale"

    with pytest.raises(ValidationError):
        FreshnessThresholds(warning_days=0, stale_days=10)
    with pytest.raises(ValidationError):
        FreshnessThresholds(warning_days=True, stale_days=10)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        FreshnessThresholds(warning_days=7, stale_days=7)


def test_xss_hardening_json_neutralization_and_secret_redaction(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(project_slug="sec_proj", mode=WorkspaceMode.ZERO, connector_accounts={})
    )
    store.append_audit_log(
        "sec_proj",
        "TEST_EVENT",
        {
            "api_key": "secret_value_123",
            "note": "Bearer tok_1234567890abcd and sk-abcdef1234567890abcd",
            "xss": "</script><script>alert(1)</script>\u2028\u2029",
        },
    )
    q_dir = store.workspace_dir("sec_proj") / "quarantine"
    q_dir.mkdir(parents=True, exist_ok=True)
    (q_dir / "q_1.json").write_text(
        json.dumps(
            {
                "record_id": "q_1",
                "source": "web",
                "content_hash": "abc",
                "sanitized_text": "</script><img src=x onerror=alert(1)> ghp_1234567890abcdefghij1234 AKIAIOSFODNN7EXAMPLE",
                "injection_detected": True,
                "trust_level": "untrusted",
                "ingested_at": "2026-12-28T10:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )
    store.save_published_endpoint(
        project_slug="sec_proj",
        endpoint_type="cloudflare_pages",
        url="javascript:alert(1)",
        bundle_sha256="sha_x",
    )

    engine = DashboardEngine(tmp_path)
    result = engine.export_dashboard(
        DashboardExportOptions(root_dir=tmp_path, integrity_verified_files=33)
    )
    raw_json = Path(result["json_path"]).read_text(encoding="utf-8")
    raw_html = Path(result["html_path"]).read_text(encoding="utf-8")

    for secret in (
        "secret_value_123",
        "tok_1234567890abcd",
        "sk-abcdef1234567890abcd",
        "ghp_1234567890abcdefghij1234",
        "AKIAIOSFODNN7EXAMPLE",
    ):
        assert secret not in raw_json
        assert secret not in raw_html
    assert "[REDACTED]" in raw_json

    data = json.loads(raw_json)
    assert data["schema_version"] == "1.0"
    q_item = data["projects"][0]["audit"]["quarantine"][0]
    assert q_item["trust_level"] == "untrusted"
    assert q_item["injection_detected"] is True

    embedded = _extract_embedded_json(raw_html)
    assert embedded["schema_version"] == "1.0"
    assert "<script>alert(1)</script>" not in raw_html
    assert "javascript:alert(1)" not in raw_html
    assert "\u2028" not in raw_html
    assert "\u2029" not in raw_html


def test_html_is_offline_generic_accessible_and_has_honest_copy_fallback(tmp_path: Path) -> None:
    engine = DashboardEngine(tmp_path)
    result = engine.export_dashboard(
        DashboardExportOptions(root_dir=tmp_path, integrity_verified_files=33)
    )
    html = Path(result["html_path"]).read_text(encoding="utf-8")

    for forbidden in (
        "<script src=",
        '<link rel="stylesheet"',
        "@import",
        "fetch(",
        "127.0.0.1",
        "@oratodosachados",
        "O Rato dos Achados",
        "Cesto Electrolux",
        "Kit geladeira",
        "CESTO",
        "VARAL",
    ):
        assert forbidden not in html

    for tab_label in (
        "Hoje",
        "Posts e agenda",
        "Produtos e vídeos",
        "Canais e página de links",
        "Resultados",
        "Histórico e segurança",
        "Como usar",
    ):
        assert tab_label in html

    assert "navigator.clipboard.writeText" in html
    assert 'execCommand("copy")' in html or "execCommand('copy')" in html
    assert "Copiado. Agora cole no chat com o Muse." in html
    assert "Toque para copiar" in html
    assert 'role="tablist"' in html or '"role", "tablist"' in html or 'setAttribute("role", "tablist")' in html
    assert 'aria-selected' in html
    assert 'aria-live="polite"' in html
    assert "min-height: 44px" in html
    assert "white-space: nowrap" in html
    assert "overflow-x: auto" in html
    assert "http://www.w3.org/2000/svg" in html
    assert "renderThermometerSvg" in html


def test_plain_language_dictionary_and_no_jargon_in_visible_ui(tmp_path: Path) -> None:
    from automation.core._dashboard_i18n import PLAIN_LANGUAGE_TERMS
    from automation.core._dashboard_template import _SPA_HTML_TEMPLATE

    required_terms = (
        "existing_active",
        "existing_readonly",
        "zero",
        "workspace",
        "social_collection",
        "marketplace_import",
        "draft",
        "approved",
        "rejected",
        "planned",
        "published",
        "failed",
        "canceled",
        "not_applicable",
        "comment_automation",
        "native_ai_label",
        "FinOps",
        "endpoint",
        "ProjectBinding",
        "connector",
        "quarantine",
        "untrusted",
        "injection_detected",
        "audit_log",
        "consent",
        "HITL",
        "sandbox",
        "image_local_edit",
        "flow_clips_local_edit",
        "dashboard-export",
        "verify-integrity",
        "scheduled",
        "manual_confirmed",
        "active_verified",
        "pending_manual_action",
        "present",
        "added_via_edit",
        "pending_manual_app",
        "fresh",
        "warning",
        "stale",
    )
    for term in required_terms:
        assert term in PLAIN_LANGUAGE_TERMS
        translated = PLAIN_LANGUAGE_TERMS[term]
        assert isinstance(translated, str) and translated.strip()
        assert term.lower() not in translated.lower()

    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(
            project_slug="meu_projeto_teste",
            mode=WorkspaceMode.EXISTING_READONLY,
            connector_accounts={ConnectorName.INSTAGRAM: ("1234567890",)},
        )
    )
    engine = DashboardEngine(tmp_path)
    result = engine.export_dashboard(
        DashboardExportOptions(
            root_dir=tmp_path,
            reference_time=datetime(2026, 12, 28, 18, 0, 0, tzinfo=timezone.utc),
            integrity_verified_files=33,
        )
    )
    html = Path(result["html_path"]).read_text(encoding="utf-8")
    embedded = _extract_embedded_json(html)

    skip_keys = {"key", "tone", "freshness_status", "mode_tone", "severity", "schema_version"}
    visible_strings = _collect_user_facing_strings(embedded, skip_keys=skip_keys)
    joined_vm = "\n".join(visible_strings)

    jargon_tokens = (
        "existing_active",
        "existing_readonly",
        "ProjectBinding",
        "FinOps",
        "HITL",
        "sandbox",
        "CLI",
        "audit_log",
        "quarantine",
        "untrusted",
        "injection_detected",
        "verify-integrity",
        "dashboard-export",
        "not_applicable",
        "comment_automation",
        "native_ai_label",
        "image_local_edit",
        "flow_clips_local_edit",
    )
    for tok in jargon_tokens:
        assert tok not in joined_vm, f"Jargão '{tok}' vazou para o ViewModel visível."

    # Verifica também textos literais de UI no template (excluindo identificadores de código)
    ui_literals = re.findall(r'"([^"\n]{4,})"', _SPA_HTML_TEMPLATE)
    for lit in ui_literals:
        if lit.startswith(("http://", "https://", "application/", "badge ", "manual-", "tab-", "panel-")):
            continue
        for tok in ("HITL", "sandbox", "CLI", "FinOps", "ProjectBinding", "verify-integrity", "dashboard-export"):
            assert tok not in lit, f"Jargão '{tok}' encontrado em literal de UI: {lit}"


def test_html_embedded_json_is_minimized(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(
            project_slug="slug_interno_oculto",
            mode=WorkspaceMode.EXISTING_ACTIVE,
            connector_accounts={ConnectorName.INSTAGRAM: ("9988776655",)},
            cloudflare_pages_project_name="pagina-publica-demo",
        )
    )
    store.save_strategy_dimension(
        project_slug="slug_interno_oculto",
        dimension="brand_identity",
        status="approved",
        payload={
            "name_candidates": ["Marca Amigavel Demo", "Marca B", "Marca C"],
            "palette": {"primary": "#111111", "secondary": "#ffffff", "accent": "#2563eb"},
            "bio_short": "Bio curta de teste",
            "visual_style": "minimalista",
        },
    )
    store.save_published_endpoint(
        project_slug="slug_interno_oculto",
        endpoint_type="cloudflare_pages",
        url="https://pagina-publica-demo.pages.dev",
        bundle_sha256="a" * 64,
    )
    store.save_product_dossier(
        project_slug="slug_interno_oculto",
        product_id="prod_oculto_1",
        model_name="Produto Amigavel Demo",
        specs={"peso": "200g"},
        physical_traits={"cor": "azul"},
        approx_price_range="faixa média",
        honest_limitation="Uso leve",
        practical_tip="Guardar seco",
        affiliate_url="https://loja.exemplo/afiliado-segredo-999",
    )
    store.create_content_piece_record(
        project_slug="slug_interno_oculto",
        piece_id="piece_oculta_1",
        product_id="prod_oculto_1",
        content_format="reels_short",
        max_retries_per_scene=2,
        payload={
            "title": "Post Amigavel Demo",
            "production_mode": "image_local_edit",
            "internal_secret_note": "payload_interno_nao_exibir",
            "comment_automation": {
                "keyword": "QUERO",
                "target_url": "https://loja.exemplo/afiliado-segredo-999",
                "dm_message": "Mensagem privada secreta #publi",
                "provider": "manychat_free",
                "activation_mode": "post_publish_specific_reel",
            },
        },
    )
    store.append_audit_log(
        "slug_interno_oculto",
        "INTERNAL_EVENT",
        {"vm_path": "/home/user/vm/secret/file.txt", "raw_detail": "detalhe_cru_auditoria"},
    )
    q_dir = store.workspace_dir("slug_interno_oculto") / "quarantine"
    q_dir.mkdir(parents=True, exist_ok=True)
    (q_dir / "q_1.json").write_text(
        json.dumps(
            {
                "record_id": "q_1",
                "source": "web",
                "content_hash": "b" * 64,
                "sanitized_text": "texto_bruto_quarentena_nao_exibir",
                "injection_detected": True,
                "trust_level": "untrusted",
                "ingested_at": "2026-12-28T10:00:00+00:00",
            }
        ),
        encoding="utf-8",
    )

    engine = DashboardEngine(tmp_path)
    result = engine.export_dashboard(
        DashboardExportOptions(root_dir=tmp_path, integrity_verified_files=33)
    )
    raw_json = Path(result["json_path"]).read_text(encoding="utf-8")
    raw_html = Path(result["html_path"]).read_text(encoding="utf-8")

    # dashboard.json preserva contrato completo
    disk_data = json.loads(raw_json)
    assert disk_data["projects"][0]["project_slug"] == "slug_interno_oculto"

    # dashboard.html omite todos os dados internos proibidos
    for forbidden_internal in (
        "slug_interno_oculto",
        "9988776655",
        "/home/user/vm/secret/file.txt",
        "a" * 64,
        "b" * 64,
        "https://loja.exemplo/afiliado-segredo-999",
        "Mensagem privada secreta #publi",
        "payload_interno_nao_exibir",
        "detalhe_cru_auditoria",
        "texto_bruto_quarentena_nao_exibir",
        "python3 -m automation.core.cli",
    ):
        assert forbidden_internal not in raw_html

    assert "Marca Amigavel Demo" in raw_html
    assert "Produto Amigavel Demo" in raw_html
    assert "Post Amigavel Demo" in raw_html
    assert "https://pagina-publica-demo.pages.dev" in raw_html


def test_human_dates_and_thermometer_empty_state_vs_svg(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    store.init_workspace(
        ProjectBinding(project_slug="date_proj", mode=WorkspaceMode.ZERO, connector_accounts={})
    )
    ref = datetime(2026, 12, 28, 20, 0, 0, tzinfo=timezone.utc)  # 17:00 em -03:00

    # Sem dados suficientes: termômetro em estado vazio honesto
    engine = DashboardEngine(tmp_path)
    res_empty = engine.export_dashboard(
        DashboardExportOptions(root_dir=tmp_path, reference_time=ref, integrity_verified_files=33)
    )
    emb_empty = _extract_embedded_json(Path(res_empty["html_path"]).read_text(encoding="utf-8"))
    proj_empty = emb_empty["projects"][0]
    assert proj_empty["results"]["thermometer_ready"] is False
    assert "Ainda não foi coletado" in json.dumps(proj_empty["results"], ensure_ascii=False)

    # Com dossiê conferido hoje e coleta social + relatório: thermometer_ready=True
    store.save_product_dossier(
        project_slug="date_proj",
        product_id="p_1",
        model_name="Produto Hoje",
        specs={"a": "1"},
        physical_traits={"b": "2"},
        approx_price_range="médio",
        honest_limitation="nenhuma",
        practical_tip="dica",
        affiliate_url="https://example.com/p1",
    )
    db_path = store.workspace_dir("date_proj") / "business.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO social_metric_snapshots (
                project_slug, channel, account_id, period_start, period_end,
                reach, impressions, views, retention_pct, bio_link_clicks, engagement, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "date_proj", "instagram", "acc", "2026-12-20", "2026-12-28",
                100, 200, 150, 40.0, 10, 20, (ref - timedelta(days=9)).isoformat(),
            ),
        )
    analytics_dir = store.workspace_dir("date_proj") / "exports" / "analytics"
    analytics_dir.mkdir(parents=True, exist_ok=True)
    (analytics_dir / "analytics_30_days_report.json").write_text(
        json.dumps({"horizon": "30_days", "thermometer": {"overall_status": "ok"}}),
        encoding="utf-8",
    )

    res_ready = engine.export_dashboard(
        DashboardExportOptions(root_dir=tmp_path, reference_time=ref, integrity_verified_files=33)
    )
    emb_ready = _extract_embedded_json(Path(res_ready["html_path"]).read_text(encoding="utf-8"))
    proj_ready = emb_ready["projects"][0]
    assert proj_ready["results"]["thermometer_ready"] is True
    assert "Última coleta há 9 dias" in json.dumps(proj_ready["results"], ensure_ascii=False)
    assert "Conferido hoje" in json.dumps(proj_ready["products_and_videos"], ensure_ascii=False)


def test_output_dir_confinement_and_symlink_protection(tmp_path: Path) -> None:
    engine = DashboardEngine(tmp_path)
    for bad_out in (
        ".",
        "workspaces",
        "automation/out",
        "custom-skills/out",
        ".sdd/out",
        ".git/out",
        "tests/out",
        "../outside",
    ):
        with pytest.raises((PathTraversalError, ValidationError)):
            engine.export_dashboard(
                DashboardExportOptions(
                    root_dir=tmp_path,
                    output_dir=Path(bad_out),
                    integrity_verified_files=33,
                )
            )

    out_dir = tmp_path / "workspaces" / "_dashboard"
    out_dir.mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "secret_target.json"
    outside.write_text("keep", encoding="utf-8")
    (out_dir / "dashboard.json").symlink_to(outside)

    with pytest.raises((PathTraversalError, ValidationError)):
        engine.export_dashboard(
            DashboardExportOptions(root_dir=tmp_path, integrity_verified_files=33)
        )
    assert outside.read_text(encoding="utf-8") == "keep"
