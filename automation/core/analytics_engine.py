"""Motor determinístico de analytics, ingestão de métricas e termômetro 30/60/90."""

from __future__ import annotations

import csv
from datetime import date
import hashlib
import io
import json
import math
from pathlib import Path
import re
import statistics
from typing import Any
import uuid

from automation.core.contracts import (
    ActionClass,
    ConnectorName,
    ExternalActionEnvelope,
    ValidationError,
)
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore, resolve_confined_path

SOCIAL_CHANNELS = ("instagram", "facebook_cli", "threads")
VALID_HORIZONS = ("30_days", "60_days", "90_days")
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED_MARKETPLACE_COLUMNS = ("clicks", "orders", "gross_revenue", "net_commission")


def _parse_strict_iso_date(raw: str, field_name: str) -> date:
    """Valida formato estrito YYYY-MM-DD antes de datetime.date.fromisoformat."""
    if not isinstance(raw, str) or not ISO_DATE_PATTERN.fullmatch(raw):
        raise ValidationError(
            f"Data inválida em '{field_name}': '{raw}'. Esperado formato estrito YYYY-MM-DD."
        )
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError(
            f"Data inválida em '{field_name}': '{raw}'. Esperado formato estrito YYYY-MM-DD."
        ) from exc


def _parse_non_negative_number(raw: Any, field_name: str) -> float:
    """Normaliza número finito não negativo (aceita ponto decimal ou vírgula simples)."""
    if isinstance(raw, bool) or raw is None:
        raise ValidationError(f"Valor inválido em '{field_name}': '{raw}'.")
    if isinstance(raw, (int, float)):
        val = float(raw)
    elif isinstance(raw, str):
        cleaned = raw.strip()
        if not cleaned:
            raise ValidationError(f"Valor numérico vazio em '{field_name}'.")
        if "," in cleaned and "." not in cleaned:
            cleaned = cleaned.replace(",", ".")
        elif "," in cleaned and "." in cleaned:
            raise ValidationError(
                f"Formato numérico ambíguo em '{field_name}': '{raw}'."
            )
        try:
            val = float(cleaned)
        except ValueError as exc:
            raise ValidationError(
                f"Valor numérico malformado em '{field_name}': '{raw}'."
            ) from exc
    else:
        raise ValidationError(f"Tipo inválido em '{field_name}': {type(raw).__name__}.")

    if not math.isfinite(val) or val < 0.0:
        raise ValidationError(
            f"Valor em '{field_name}' deve ser finito e não negativo (recebido: {raw})."
        )
    return val


def _parse_non_negative_int(raw: Any, field_name: str) -> int:
    val = _parse_non_negative_number(raw, field_name)
    if not val.is_integer():
        raise ValidationError(
            f"Valor em '{field_name}' deve ser inteiro não negativo (recebido: {raw})."
        )
    return int(val)


class AnalyticsEngine:
    """Orquestra ingestão social, importação de marketplaces e termômetro consultivo."""

    def __init__(self, store: StateStore, guard: SecurityGuard) -> None:
        self.store = store
        self.guard = guard

    def ingest_social_snapshot(
        self,
        *,
        project_slug: str,
        channel: str,
        account_id: str,
        period_start: str,
        period_end: str,
        metrics: dict[str, Any],
    ) -> dict[str, Any]:
        """Valida canal, datas e métricas antes de acionar SecurityGuard (ActionClass.READ)."""
        if channel not in SOCIAL_CHANNELS:
            raise ValidationError(
                f"Canal social inválido '{channel}'. Permitidos: {', '.join(SOCIAL_CHANNELS)}."
            )
        if not isinstance(metrics, dict):
            raise ValidationError("Payload de métricas sociais deve ser um objeto JSON.")

        d_start = _parse_strict_iso_date(period_start, "period_start")
        d_end = _parse_strict_iso_date(period_end, "period_end")
        if d_start > d_end:
            raise ValidationError(
                f"Janela de datas inválida: period_start ({period_start}) > period_end ({period_end})."
            )

        reach = _parse_non_negative_int(metrics.get("reach"), "reach")
        impressions = _parse_non_negative_int(metrics.get("impressions"), "impressions")
        views = _parse_non_negative_int(metrics.get("views"), "views")
        bio_link_clicks = _parse_non_negative_int(
            metrics.get("bio_link_clicks"), "bio_link_clicks"
        )
        engagement = _parse_non_negative_int(metrics.get("engagement"), "engagement")
        retention_pct = _parse_non_negative_number(
            metrics.get("retention_pct"), "retention_pct"
        )
        if retention_pct > 100.0:
            raise ValidationError(
                f"retention_pct deve estar no intervalo [0, 100] (recebido: {retention_pct})."
            )

        envelope = ExternalActionEnvelope(
            action_id=f"analytics_read_{uuid.uuid4().hex[:12]}",
            project_slug=project_slug,
            action_class=ActionClass.READ,
            connector=ConnectorName(channel),
            target_account_id=account_id,
            evidence_ids=(),
            hitl_approved=False,
        )
        self.guard.validate_external_action(envelope)

        return self.store.save_social_snapshot(
            project_slug=project_slug,
            channel=channel,
            account_id=account_id,
            period_start=period_start,
            period_end=period_end,
            reach=reach,
            impressions=impressions,
            views=views,
            retention_pct=retention_pct,
            bio_link_clicks=bio_link_clicks,
            engagement=engagement,
        )

    def _normalize_marketplace_rows(
        self, raw_rows: list[dict[str, Any]]
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        if not raw_rows:
            raise ValidationError("Relatório de marketplace não contém linhas de dados.")

        normalized: list[dict[str, Any]] = []
        total_clicks = 0
        total_orders = 0
        total_gross = 0.0
        total_comm = 0.0

        for idx, row in enumerate(raw_rows):
            if not isinstance(row, dict):
                raise ValidationError(f"Linha {idx} do relatório deve ser um objeto.")
            missing = [col for col in REQUIRED_MARKETPLACE_COLUMNS if col not in row]
            if missing:
                raise ValidationError(
                    f"Colunas obrigatórias ausentes na linha {idx}: {', '.join(missing)}."
                )

            raw_date = row.get("date")
            metric_date: str | None = None
            if raw_date is not None and str(raw_date).strip() != "":
                date_str = str(raw_date).strip()
                _parse_strict_iso_date(date_str, f"row[{idx}].date")
                metric_date = date_str

            raw_prog = row.get("program")
            program = str(raw_prog).strip() if raw_prog is not None and str(raw_prog).strip() else None

            clicks = _parse_non_negative_int(row["clicks"], f"row[{idx}].clicks")
            orders = _parse_non_negative_int(row["orders"], f"row[{idx}].orders")
            gross_revenue = _parse_non_negative_number(
                row["gross_revenue"], f"row[{idx}].gross_revenue"
            )
            net_commission = _parse_non_negative_number(
                row["net_commission"], f"row[{idx}].net_commission"
            )

            total_clicks += clicks
            total_orders += orders
            total_gross += gross_revenue
            total_comm += net_commission

            normalized.append(
                {
                    "metric_date": metric_date,
                    "program": program,
                    "clicks": clicks,
                    "orders": orders,
                    "gross_revenue": gross_revenue,
                    "net_commission": net_commission,
                }
            )

        totals = {
            "clicks": total_clicks,
            "orders": total_orders,
            "gross_revenue": round(total_gross, 4),
            "net_commission": round(total_comm, 4),
        }
        return normalized, totals

    def import_marketplace_report(
        self,
        project_slug: str,
        marketplace: str,
        file_path: str,
    ) -> dict[str, Any]:
        """Importa relatório CSV/JSON confinado ao workspace com deduplicação por SHA-256."""
        if not isinstance(marketplace, str) or not marketplace.strip():
            raise ValidationError("Parâmetro 'marketplace' não pode ser vazio.")
        clean_marketplace = marketplace.strip()

        ws_dir = self.store.workspace_dir(project_slug)
        resolved = resolve_confined_path(ws_dir, file_path)
        if not resolved.is_file():
            raise ValidationError(f"Arquivo de marketplace inexistente: '{file_path}'.")

        suffix = resolved.suffix.lower()
        if suffix not in (".csv", ".json"):
            raise ValidationError(
                f"Formato não suportado '{suffix}': permitidos apenas .csv e .json."
            )

        raw_bytes = resolved.read_bytes()
        file_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        if self.store.has_marketplace_import_sha256(project_slug, file_sha256):
            raise ValidationError(
                f"Arquivo já importado anteriormente (file_sha256={file_sha256}).",
                code="DUPLICATE_IMPORT",
                details={"file_sha256": file_sha256},
            )

        try:
            text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ValidationError(f"Arquivo '{file_path}' deve estar em UTF-8 válido.") from exc

        if suffix == ".csv":
            reader = csv.DictReader(io.StringIO(text))
            if reader.fieldnames is None:
                raise ValidationError("Arquivo CSV sem cabeçalho.")
            missing_cols = [c for c in REQUIRED_MARKETPLACE_COLUMNS if c not in reader.fieldnames]
            if missing_cols:
                raise ValidationError(
                    f"Colunas obrigatórias ausentes no CSV: {', '.join(missing_cols)}."
                )
            raw_rows: list[dict[str, Any]] = list(reader)
        else:
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError as exc:
                raise ValidationError(f"JSON inválido em '{file_path}': {exc}") from exc
            if not isinstance(parsed, list):
                raise ValidationError("Arquivo JSON de marketplace deve ser uma lista de registros.")
            raw_rows = parsed

        rows, totals = self._normalize_marketplace_rows(raw_rows)
        relpath = resolved.relative_to(ws_dir.resolve()).as_posix()
        return self.store.save_marketplace_import(
            import_id=f"mkt_{uuid.uuid4().hex[:12]}",
            project_slug=project_slug,
            marketplace=clean_marketplace,
            source_relpath=relpath,
            file_sha256=file_sha256,
            rows=rows,
            totals=totals,
        )

    @staticmethod
    def _classify_min_ratio(measured: float, target: float) -> str:
        """Classifica indicador onde valores maiores são melhores, protegido contra target <= 0."""
        if target <= 0.0:
            return "on_track" if measured >= 0.0 else "critical"
        ratio = measured / target
        if ratio >= 1.0:
            return "on_track"
        if ratio >= 0.70:
            return "warning"
        return "critical"

    @staticmethod
    def _compute_kpis(
        social_rows: list[dict[str, Any]],
        marketplace_rows: list[dict[str, Any]],
    ) -> dict[str, Any]:
        total_reach = sum(int(r["reach"]) for r in social_rows)
        total_impressions = sum(int(r["impressions"]) for r in social_rows)
        total_views = sum(int(r["views"]) for r in social_rows)
        total_engagement = sum(int(r["engagement"]) for r in social_rows)
        social_clicks = sum(int(r["bio_link_clicks"]) for r in social_rows)
        retentions = [float(r["retention_pct"]) for r in social_rows]
        avg_retention_pct = round(statistics.fmean(retentions), 2) if retentions else 0.0

        marketplace_clicks = sum(int(r["clicks"]) for r in marketplace_rows)
        total_orders = sum(int(r["orders"]) for r in marketplace_rows)
        total_gross_revenue = round(sum(float(r["gross_revenue"]) for r in marketplace_rows), 2)
        total_net_commission = round(sum(float(r["net_commission"]) for r in marketplace_rows), 2)

        total_clicks = social_clicks + marketplace_clicks
        ctr_pct = round((social_clicks / total_impressions) * 100.0, 2) if total_impressions > 0 else 0.0
        conversion_rate_pct = (
            round((total_orders / total_clicks) * 100.0, 2) if total_clicks > 0 else 0.0
        )
        epc = round(total_net_commission / total_clicks, 4) if total_clicks > 0 else 0.0
        avg_ticket = round(total_gross_revenue / total_orders, 2) if total_orders > 0 else 0.0
        avg_commission_per_order = (
            round(total_net_commission / total_orders, 2) if total_orders > 0 else 0.0
        )

        return {
            "top": {
                "total_reach": total_reach,
                "total_impressions": total_impressions,
                "total_views": total_views,
                "total_engagement": total_engagement,
            },
            "middle": {
                "social_clicks": social_clicks,
                "marketplace_clicks": marketplace_clicks,
                "total_clicks": total_clicks,
                "ctr_pct": ctr_pct,
                "avg_retention_pct": avg_retention_pct,
            },
            "bottom": {
                "total_orders": total_orders,
                "total_gross_revenue": total_gross_revenue,
                "total_net_commission": total_net_commission,
                "conversion_rate_pct": conversion_rate_pct,
                "epc": epc,
                "avg_ticket": avg_ticket,
                "avg_commission_per_order": avg_commission_per_order,
            },
        }

    def _evaluate_thermometer(
        self,
        *,
        kpis: dict[str, Any],
        horizon: str,
        editorial_payload: dict[str, Any],
        business_core_payload: dict[str, Any] | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        horizon_goals = editorial_payload.get("goals", {}).get(horizon, {})
        top_measured = (
            kpis["top"]["total_reach"]
            if kpis["top"]["total_reach"] > 0 or kpis["top"]["total_views"] == 0
            else kpis["top"]["total_views"]
        )
        top_target = float(horizon_goals.get("top", 0))
        mid_measured = float(kpis["middle"]["total_clicks"])
        mid_target = float(horizon_goals.get("middle", 0))
        bot_measured = float(kpis["bottom"]["total_orders"])
        bot_target = float(horizon_goals.get("bottom", 0))

        goals_eval = {
            "top": {
                "measured": top_measured,
                "target": top_target,
                "status": self._classify_min_ratio(float(top_measured), top_target),
            },
            "middle": {
                "measured": int(mid_measured),
                "target": mid_target,
                "status": self._classify_min_ratio(mid_measured, mid_target),
            },
            "bottom": {
                "measured": int(bot_measured),
                "target": bot_target,
                "status": self._classify_min_ratio(bot_measured, bot_target),
            },
        }

        thresholds_cfg = editorial_payload.get("alert_thresholds", {})
        threshold_map = {
            "min_ctr_pct": ("ctr_pct", float(kpis["middle"]["ctr_pct"])),
            "min_retention_3s_pct": ("avg_retention_pct", float(kpis["middle"]["avg_retention_pct"])),
            "min_retention_pct": ("avg_retention_pct", float(kpis["middle"]["avg_retention_pct"])),
            "min_conversion_rate_pct": (
                "conversion_rate_pct",
                float(kpis["bottom"]["conversion_rate_pct"]),
            ),
        }
        thresholds_eval: dict[str, Any] = {}
        for key, (metric_name, measured_val) in threshold_map.items():
            if key in thresholds_cfg:
                thresh_val = float(thresholds_cfg[key])
                thresholds_eval[key] = {
                    "metric": metric_name,
                    "measured": measured_val,
                    "threshold": thresh_val,
                    "status": self._classify_min_ratio(measured_val, thresh_val),
                }

        financial_eval: dict[str, Any] | None = None
        if business_core_payload is not None:
            min_comm = float(business_core_payload.get("min_acceptable_commission", 0.0))
            ticket_min = float(business_core_payload.get("ticket_min", 0.0))
            ticket_max = float(business_core_payload.get("ticket_max", 0.0))
            orders = int(kpis["bottom"]["total_orders"])
            avg_comm = float(kpis["bottom"]["avg_commission_per_order"])
            avg_ticket = float(kpis["bottom"]["avg_ticket"])

            comm_status = (
                "on_track"
                if orders == 0
                else self._classify_min_ratio(avg_comm, min_comm)
            )
            if orders == 0:
                ticket_status = "on_track"
            elif ticket_min <= avg_ticket <= ticket_max:
                ticket_status = "on_track"
            elif avg_ticket < ticket_min:
                ticket_status = self._classify_min_ratio(avg_ticket, ticket_min)
            else:
                ticket_status = "warning"

            financial_eval = {
                "affiliate_programs": business_core_payload.get("affiliate_programs", []),
                "avg_commission_per_order": {
                    "measured": avg_comm,
                    "min_acceptable": min_comm,
                    "status": comm_status,
                },
                "avg_ticket": {
                    "measured": avg_ticket,
                    "ticket_min": ticket_min,
                    "ticket_max": ticket_max,
                    "status": ticket_status,
                },
            }

        all_statuses = [v["status"] for v in goals_eval.values()] + [
            v["status"] for v in thresholds_eval.values()
        ]
        if financial_eval is not None:
            all_statuses.extend(
                [
                    financial_eval["avg_commission_per_order"]["status"],
                    financial_eval["avg_ticket"]["status"],
                ]
            )

        if "critical" in all_statuses:
            overall = "critical"
        elif "warning" in all_statuses:
            overall = "warning"
        else:
            overall = "on_track"

        recommendations = self._build_recommendations(
            goals_eval=goals_eval,
            thresholds_eval=thresholds_eval,
            financial_eval=financial_eval,
        )

        thermometer: dict[str, Any] = {
            "horizon": horizon,
            "overall_status": overall,
            "goals": goals_eval,
            "thresholds": thresholds_eval,
        }
        if financial_eval is not None:
            thermometer["financial"] = financial_eval

        return thermometer, recommendations

    @staticmethod
    def _build_recommendations(
        *,
        goals_eval: dict[str, Any],
        thresholds_eval: dict[str, Any],
        financial_eval: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        recs: list[dict[str, Any]] = []
        goal_actions = {
            "top": (
                "funnel_top",
                "Revisar ganchos de abertura, frequência de publicação e formatos de alcance nos canais ativos.",
            ),
            "middle": (
                "funnel_middle",
                "Reforçar CTAs para link na bio/página Cloudflare e testar variações de copy de chamada.",
            ),
            "bottom": (
                "funnel_bottom",
                "Revisar aderência entre oferta promovida, página de links e programas de afiliação.",
            ),
        }
        for stage, (category, action) in goal_actions.items():
            info = goals_eval[stage]
            if info["status"] in ("warning", "critical"):
                recs.append(
                    {
                        "category": category,
                        "severity": info["status"],
                        "trigger_indicator": f"goals.{stage}",
                        "measured_value": info["measured"],
                        "expected_threshold": info["target"],
                        "suggested_action": action,
                    }
                )

        for key, info in thresholds_eval.items():
            if info["status"] in ("warning", "critical"):
                recs.append(
                    {
                        "category": "quality_threshold",
                        "severity": info["status"],
                        "trigger_indicator": key,
                        "measured_value": info["measured"],
                        "expected_threshold": info["threshold"],
                        "suggested_action": (
                            f"Indicador '{info['metric']}' abaixo do limiar '{key}'; "
                            "avaliar revisão manual de criativos e posicionamento."
                        ),
                    }
                )

        if financial_eval is not None:
            comm_info = financial_eval["avg_commission_per_order"]
            if comm_info["status"] in ("warning", "critical"):
                recs.append(
                    {
                        "category": "financial_commission",
                        "severity": comm_info["status"],
                        "trigger_indicator": "min_acceptable_commission",
                        "measured_value": comm_info["measured"],
                        "expected_threshold": comm_info["min_acceptable"],
                        "suggested_action": "Priorizar produtos ou programas com comissão líquida acima do mínimo aprovado.",
                    }
                )
            tkt_info = financial_eval["avg_ticket"]
            if tkt_info["status"] in ("warning", "critical"):
                recs.append(
                    {
                        "category": "financial_ticket",
                        "severity": tkt_info["status"],
                        "trigger_indicator": "ticket_range",
                        "measured_value": tkt_info["measured"],
                        "expected_threshold": [tkt_info["ticket_min"], tkt_info["ticket_max"]],
                        "suggested_action": "Ajustar seleção de ofertas para alinhar o ticket médio à faixa aprovada em business_core.",
                    }
                )
        return recs

    @staticmethod
    def _render_markdown(report: dict[str, Any]) -> str:
        kpis = report["kpis"]
        therm = report["thermometer"]
        lines = [
            f"# Relatório Analítico (`{report['project_slug']}`) — Horizonte `{report['horizon']}`",
            "",
            f"- **Status Geral do Termômetro**: `{therm['overall_status']}`",
            f"- **`business_core_available`**: `{report['business_core_available']}`",
            f"- **Filtro de Período**: `{report['period_filter']['period_start'] or 'início'}` → `{report['period_filter']['period_end'] or 'fim'}`",
            "",
            "## KPIs Consolidados",
            f"- **Topo**: alcance `{kpis['top']['total_reach']}`, impressões `{kpis['top']['total_impressions']}`, views `{kpis['top']['total_views']}`, engajamento `{kpis['top']['total_engagement']}`",
            f"- **Meio**: cliques totais `{kpis['middle']['total_clicks']}` (social `{kpis['middle']['social_clicks']}`, marketplace `{kpis['middle']['marketplace_clicks']}`), CTR `{kpis['middle']['ctr_pct']}%`, retenção média `{kpis['middle']['avg_retention_pct']}%`",
            f"- **Fundo**: pedidos `{kpis['bottom']['total_orders']}`, conversão `{kpis['bottom']['conversion_rate_pct']}%`, receita bruta `{kpis['bottom']['total_gross_revenue']}`, comissão líquida `{kpis['bottom']['total_net_commission']}`, EPC `{kpis['bottom']['epc']}`, ticket médio `{kpis['bottom']['avg_ticket']}`",
            "",
            "## Recomendações Consultivas (Revisão Humana)",
        ]
        if not report["recommendations"]:
            lines.append("- Nenhuma recomendação de ajuste crítico ou alerta no período.")
        else:
            for rec in report["recommendations"]:
                lines.append(
                    f"- **[{rec['severity'].upper()}] `{rec['trigger_indicator']}`** "
                    f"(medido: `{rec['measured_value']}`, esperado: `{rec['expected_threshold']}`): "
                    f"{rec['suggested_action']}"
                )
        return "\n".join(lines) + "\n"

    def generate_report(
        self,
        project_slug: str,
        horizon: str,
        period_start: str | None = None,
        period_end: str | None = None,
    ) -> dict[str, Any]:
        """Consolida KPIs, avalia termômetro 30/60/90 e exporta JSON + Markdown."""
        if horizon not in VALID_HORIZONS:
            raise ValidationError(
                f"Horizonte inválido '{horizon}'. Permitidos: {', '.join(VALID_HORIZONS)}."
            )
        d_start = _parse_strict_iso_date(period_start, "period_start") if period_start is not None else None
        d_end = _parse_strict_iso_date(period_end, "period_end") if period_end is not None else None
        if d_start is not None and d_end is not None and d_start > d_end:
            raise ValidationError(
                f"Janela de datas inválida: period_start ({period_start}) > period_end ({period_end})."
            )

        ed_versions = self.store.get_dimension_versions(project_slug, "editorial_and_goals")
        ed_approved = ed_versions["latest_approved"]
        if ed_approved is None:
            raise ValidationError(
                "Dimensão 'editorial_and_goals' exige versão 'approved' antes de gerar relatórios.",
                code="PRECONDITION_FAILED",
            )

        biz_versions = self.store.get_dimension_versions(project_slug, "business_core")
        biz_approved = biz_versions["latest_approved"]
        business_core_available = biz_approved is not None

        social_rows = self.store.list_social_snapshots(project_slug, period_start, period_end)
        marketplace_rows = self.store.list_marketplace_metrics(project_slug, period_start, period_end)

        kpis = self._compute_kpis(social_rows, marketplace_rows)
        thermometer, recommendations = self._evaluate_thermometer(
            kpis=kpis,
            horizon=horizon,
            editorial_payload=ed_approved["payload"],
            business_core_payload=biz_approved["payload"] if biz_approved is not None else None,
        )

        report_payload: dict[str, Any] = {
            "project_slug": project_slug,
            "horizon": horizon,
            "editorial_version": ed_approved["version"],
            "business_core_available": business_core_available,
            "period_filter": {"period_start": period_start, "period_end": period_end},
            "sources_count": {
                "social_snapshots": len(social_rows),
                "marketplace_rows": len(marketplace_rows),
            },
            "kpis": kpis,
            "thermometer": thermometer,
            "recommendations": recommendations,
        }

        ws_dir = self.store.workspace_dir(project_slug)
        json_path = resolve_confined_path(
            ws_dir, f"exports/analytics/analytics_{horizon}_report.json"
        )
        md_path = resolve_confined_path(
            ws_dir, f"exports/analytics/analytics_{horizon}_report.md"
        )
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(
            json.dumps(report_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        md_path.write_text(
            self._render_markdown(report_payload),
            encoding="utf-8",
            newline="\n",
        )

        self.store.append_audit_log(
            project_slug,
            "ANALYTICS_REPORT_GENERATED",
            {
                "horizon": horizon,
                "overall_status": thermometer["overall_status"],
                "business_core_available": business_core_available,
                "json_path": json_path.relative_to(ws_dir.resolve()).as_posix(),
                "md_path": md_path.relative_to(ws_dir.resolve()).as_posix(),
            },
        )

        return {
            **report_payload,
            "json_path": str(json_path),
            "md_path": str(md_path),
        }
