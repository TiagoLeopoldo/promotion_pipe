"""Fachada pública de exportação do painel SPA (dashboard.json + dashboard.html minimizado)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from automation.core._dashboard_collector import (
    DashboardCollector,
    FreshnessThresholds,
    normalize_utc,
    redact_secrets,
)
from automation.core._dashboard_i18n import (
    format_collection_age,
    format_dossier_age,
    format_human_datetime,
    resolve_project_display_name,
    translate_channel,
    translate_term,
)
from automation.core._dashboard_template import _SPA_HTML_TEMPLATE
from automation.core.contracts import PathTraversalError

_redact_secrets = redact_secrets


def _neutralize_embedded_json(payload: dict[str, Any]) -> str:
    """Serializa JSON neutralizando caracteres perigosos para <script type='application/json'>."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _is_safe_http_url(url: Any) -> bool:
    return isinstance(url, str) and (url.startswith("https://") or url.startswith("http://"))


@dataclass(frozen=True)
class DashboardExportOptions:
    root_dir: Path
    output_dir: Path | None = None
    thresholds: FreshnessThresholds = FreshnessThresholds()
    reference_time: datetime | None = None
    integrity_verified_files: int = 0


def _build_project_viewmodel(
    idx: int,
    raw_proj: dict[str, Any],
    ref_time: datetime,
) -> dict[str, Any]:
    display_name = resolve_project_display_name(
        str(raw_proj["project_slug"]),
        raw_proj.get("brand_identity"),
    )
    mode_raw = str(raw_proj.get("mode") or "zero")
    mode_label = translate_term(mode_raw, "Projeto")
    mode_tone = "ok" if mode_raw == "existing_active" else ("warn" if mode_raw == "existing_readonly" else "neutral")

    dossiers_raw = raw_proj["content"]["product_dossiers"]
    dossier_name_by_id = {
        str(d["product_id"]): (str(d.get("model_name") or "").strip() or "Produto cadastrado")
        for d in dossiers_raw
    }

    pieces_raw = raw_proj["content"].get("pieces", [])
    piece_title_by_id: dict[str, str] = {}
    comment_automation_items: list[dict[str, Any]] = []
    for pc in pieces_raw:
        payload = pc.get("payload") or {}
        title = str(payload.get("title") or "").strip()
        if not title:
            title = dossier_name_by_id.get(str(pc.get("product_id")), "Conteúdo em preparo")
        piece_title_by_id[str(pc["piece_id"])] = title

        ca = payload.get("comment_automation")
        if isinstance(ca, dict) and ca:
            kw = str(ca.get("keyword") or "").strip()
            comment_automation_items.append(
                {
                    "piece_title": title,
                    "has_comment_automation": True,
                    "keyword": kw[:40] if kw else "palavra-chave configurada",
                }
            )

    queue_raw = raw_proj["publishing"]["queue_items"]
    posts_items: list[dict[str, Any]] = []
    next_pub: dict[str, Any] | None = None
    upcoming_summary: list[str] = []

    for qi in queue_raw:
        p_title = piece_title_by_id.get(str(qi.get("piece_id")), "Conteúdo agendado")
        ch_label = translate_channel(str(qi.get("channel") or ""))
        when_human = format_human_datetime(qi.get("scheduled_at"), ref_time)
        st_raw = str(qi.get("status") or "scheduled")
        st_label = translate_term(st_raw, "em andamento")
        tone = "stale" if st_raw == "failed" else ("warn" if st_raw == "planned" else ("ok" if st_raw == "published" else "neutral"))

        auto_st = str(qi.get("automation_status") or "not_applicable")
        ai_st = str(qi.get("native_ai_label_status") or "not_applicable")
        alerts = qi.get("alerts") or []
        pp_parts: list[str] = []
        if auto_st != "not_applicable":
            pp_parts.append(f"{translate_term('comment_automation')}: {translate_term(auto_st, auto_st)}")
        if ai_st != "not_applicable":
            pp_parts.append(f"{translate_term('native_ai_label')}: {translate_term(ai_st, ai_st)}")
        if alerts:
            pp_parts.append(f"{len(alerts)} aviso(s) pendente(s)")

        post_entry = {
            "piece_title": p_title,
            "channel_label": ch_label,
            "when_human": when_human,
            "status_label": st_label,
            "tone": tone,
            "post_publish_summary": " | ".join(pp_parts) if pp_parts else "Sem pendências extras",
        }
        posts_items.append(post_entry)

        if st_raw in ("scheduled", "planned"):
            if next_pub is None:
                next_pub = post_entry
            elif len(upcoming_summary) < 3:
                upcoming_summary.append(f"{p_title} — {ch_label} ({when_human})")

    freshness = raw_proj["analytics"]["freshness"]
    attention_items: list[dict[str, str]] = []
    for key, title, why, cons, action_lbl, prompt in (
        (
            "social_collection",
            "Leitura das redes sociais",
            "Ajuda a saber quais formatos e horários dão mais resultado.",
            "Sem leitura recente, o painel não mostra se o alcance está subindo ou caindo.",
            "Copiar pedido para atualizar leitura das redes",
            f"Atualize os dados recentes das redes sociais do projeto {display_name}.",
        ),
        (
            "marketplace_import",
            "Relatório de vendas",
            "Mostra quais conteúdos estão realmente gerando pedidos e comissão.",
            "Sem o relatório recente, você não consegue comparar cliques com vendas reais.",
            "Copiar pedido para importar relatório de vendas",
            f"Quero importar o relatório de vendas mais recente do projeto {display_name}.",
        ),
        (
            "product_dossiers",
            "Ficha dos produtos",
            "Garante que medidas, detalhes e limitações dos vídeos estejam corretos.",
            "Fichas antigas podem deixar informações do produto desatualizadas.",
            "Copiar pedido para revisar fichas de produtos",
            f"Revise as fichas de produtos do projeto {display_name} para confirmar se tudo continua atual.",
        ),
    ):
        f_info = freshness[key]
        if f_info["timestamp"] is not None and f_info["status"] in ("warning", "stale"):
            age_txt = format_dossier_age(f_info["age_days"]) if key == "product_dossiers" else format_collection_age(f_info["age_days"])
            attention_items.append(
                {
                    "title": title,
                    "what_happened": age_txt,
                    "why_it_matters": why,
                    "consequence": cons,
                    "severity": "critical" if f_info["status"] == "stale" else "warning",
                    "action_label": action_lbl,
                    "action_prompt": prompt,
                }
            )

    pending_alerts = raw_proj["publishing"]["pending_alerts"]
    if pending_alerts:
        attention_items.append(
            {
                "title": "Aviso após publicação",
                "what_happened": f"Há {len(pending_alerts)} publicação(ões) aguardando conferência no aplicativo.",
                "why_it_matters": "Confirma que a resposta automática e o aviso de conteúdo feito com IA estão ativos.",
                "consequence": "O público pode não receber o link automático nos comentários.",
                "severity": "critical",
                "action_label": "Copiar pedido para revisar avisos pós-publicação",
                "action_prompt": f"Me mostre o passo a passo para concluir os avisos pendentes após publicação no projeto {display_name}.",
            }
        )

    blocked_count = len(raw_proj["content"]["finops_blocked_scenes"])
    if blocked_count > 0:
        attention_items.append(
            {
                "title": "Cenas pausadas pelo limite de tentativas",
                "what_happened": f"{blocked_count} cena(s) atingiram o limite de tentativas de geração.",
                "why_it_matters": "Evita gastar recursos extras em repetições sem revisão.",
                "consequence": "O vídeo fica aguardando sua liberação para continuar.",
                "severity": "warning",
                "action_label": "Copiar pedido para revisar cenas pausadas",
                "action_prompt": f"Revise comigo as cenas pausadas do projeto {display_name} para decidir como seguir.",
            }
        )

    dossiers_vm = [
        {
            "name": str(d.get("model_name") or "").strip() or "Produto cadastrado",
            "age_label": format_dossier_age(d["freshness"]["age_days"]),
            "freshness_status": d["freshness"]["status"],
        }
        for d in dossiers_raw
    ]

    counts = raw_proj["content"]["counts_by_status"]
    v_modes = raw_proj["content"]["video_modes"]
    products_summary = (
        f"Você tem {counts.get('approved', 0)} conteúdo(s) aprovado(s), "
        f"{counts.get('draft', 0)} em rascunho e {counts.get('rejected', 0)} rejeitado(s)."
    )
    video_modes_summary = (
        f"Vídeos com {translate_term('image_local_edit')}: {v_modes.get('image_local_edit', 0)} | "
        f"com {translate_term('flow_clips_local_edit')}: {v_modes.get('flow_clips_local_edit', 0)}."
    )

    conn_accounts = raw_proj["channels"]["binding"].get("connector_accounts", {})
    connected_channels = []
    for conn_name, acc_list in conn_accounts.items():
        n_acc = len(acc_list)
        acc_label = f"{n_acc} conta conectada" if n_acc == 1 else (f"{n_acc} contas conectadas" if n_acc > 1 else "nenhuma conta conectada")
        connected_channels.append(
            {
                "channel_label": translate_channel(conn_name),
                "accounts_count_label": acc_label,
            }
        )

    published_pages = []
    for ep in raw_proj["channels"]["published_endpoints"]:
        ep_url = str(ep.get("url") or "")
        if _is_safe_http_url(ep_url):
            published_pages.append(
                {
                    "label": translate_channel(str(ep.get("endpoint_type") or "cloudflare_pages")),
                    "url": ep_url,
                }
            )

    freshness_items = [
        {
            "label": "Leitura das redes sociais",
            "status": freshness["social_collection"]["status"] if freshness["social_collection"]["timestamp"] else "neutral",
            "badge_text": "Atualizado hoje" if freshness["social_collection"]["age_days"] == 0 else (freshness["social_collection"]["label"] if freshness["social_collection"]["timestamp"] else "Sem leitura"),
            "when_human": format_collection_age(freshness["social_collection"]["age_days"]),
        },
        {
            "label": "Relatório de vendas",
            "status": freshness["marketplace_import"]["status"] if freshness["marketplace_import"]["timestamp"] else "neutral",
            "badge_text": "Atualizado hoje" if freshness["marketplace_import"]["age_days"] == 0 else (freshness["marketplace_import"]["label"] if freshness["marketplace_import"]["timestamp"] else "Sem relatório"),
            "when_human": format_collection_age(freshness["marketplace_import"]["age_days"]),
        },
        {
            "label": "Ficha dos produtos",
            "status": freshness["product_dossiers"]["status"] if freshness["product_dossiers"]["timestamp"] else "neutral",
            "badge_text": "Conferido hoje" if freshness["product_dossiers"]["age_days"] == 0 else (freshness["product_dossiers"]["label"] if freshness["product_dossiers"]["timestamp"] else "Sem fichas"),
            "when_human": format_dossier_age(freshness["product_dossiers"]["age_days"]),
        },
    ]

    reports = raw_proj["analytics"]["thermometer_reports"]
    has_activity = (
        raw_proj["analytics"].get("social_snapshots_count", 0) > 0
        or raw_proj["analytics"].get("marketplace_imports_count", 0) > 0
        or any(qi.get("status") == "published" for qi in queue_raw)
    )
    thermometer_ready = bool(reports) and has_activity
    thermometer_horizons: list[dict[str, Any]] = []
    if thermometer_ready:
        for h_key, h_lbl in (("30_days", "30 dias"), ("60_days", "60 dias"), ("90_days", "90 dias")):
            rep = reports.get(h_key)
            if not isinstance(rep, dict):
                continue
            therm = rep.get("thermometer") or {}
            ov = str(therm.get("overall_status") or "ok")
            tone = "ok" if ov == "ok" else ("warn" if ov == "warning" else "critical")
            pct = 100 if ov == "ok" else (65 if ov == "warning" else 30)
            st_text = "Dentro da meta" if ov == "ok" else ("Ponto de atenção" if ov == "warning" else "Abaixo do esperado")
            thermometer_horizons.append(
                {
                    "horizon_label": h_lbl,
                    "status_label": st_text,
                    "tone": tone,
                    "progress_pct": pct,
                    "summary_text": st_text,
                }
            )
        if not thermometer_horizons:
            thermometer_ready = False

    history_items: list[dict[str, Any]] = []
    for a in raw_proj["audit"]["audit_log"][:40]:
        history_items.append(
            {
                "category": "action",
                "kind_label": "Ação registrada",
                "trust_label": "Sistema",
                "is_untrusted": False,
                "when_human": format_human_datetime(a.get("created_at"), ref_time),
                "summary_text": "Registro de atividade interna do projeto.",
            }
        )
    for co in raw_proj["audit"]["consents"][:20]:
        history_items.append(
            {
                "category": "consent",
                "kind_label": translate_term("consent").capitalize(),
                "trust_label": "Autorizada" if co.get("approved_by_user") else "Aguardando",
                "is_untrusted": False,
                "when_human": format_human_datetime(co.get("created_at"), ref_time),
                "summary_text": f"Pesquisa autorizada em {co.get('source', 'fonte externa')}.",
            }
        )
    for q in raw_proj["audit"]["quarantine"][:20]:
        inj = bool(q.get("injection_detected"))
        history_items.append(
            {
                "category": "safety",
                "kind_label": "Revisão de segurança",
                "trust_label": translate_term("untrusted"),
                "is_untrusted": True,
                "when_human": format_human_datetime(q.get("ingested_at"), ref_time),
                "summary_text": translate_term("injection_detected") if inj else "Conteúdo externo isolado para revisão segura.",
            }
        )

    plain_summary = [
        f"Peças de conteúdo: {len(pieces_raw)} no total ({counts.get('approved', 0)} aprovadas).",
        f"Publicações na fila: {len(queue_raw)}.",
    ]
    if not queue_raw:
        plain_summary.append("Nenhuma publicação agendada ainda.")

    return {
        "key": f"proj_{idx}",
        "display_name": display_name,
        "mode_label": mode_label,
        "mode_tone": mode_tone,
        "header_summary": f"Projeto {display_name} em modo: {mode_label}.",
        "today": {
            "next_publication": next_pub,
            "upcoming_summary": upcoming_summary,
            "attention_items": attention_items,
            "plain_summary": plain_summary,
        },
        "posts": {
            "summary_text": f"Total de {len(posts_items)} registro(s) na agenda." if posts_items else "Você ainda não tem publicações agendadas.",
            "items": posts_items,
        },
        "products_and_videos": {
            "summary_text": products_summary,
            "video_modes_summary": video_modes_summary,
            "finops_blocked_count": blocked_count,
            "dossiers": dossiers_vm,
            "comment_automation_items": comment_automation_items,
        },
        "channels_and_links": {
            "summary_text": f"Você tem {len(connected_channels)} rede(s) configurada(s) neste projeto." if connected_channels else "Nenhuma rede vinculada ainda.",
            "connected_channels": connected_channels,
            "published_pages": published_pages,
        },
        "results": {
            "freshness_items": freshness_items,
            "thermometer_ready": thermometer_ready,
            "thermometer_empty_reason": "Ainda não há publicações ou coletas suficientes para desenhar o gráfico de metas. Isso é normal quando você está começando.",
            "thermometer_horizons": thermometer_horizons,
            "next_step_prompt": f"Atualize os resultados e gere o resumo de metas do projeto {display_name}.",
        },
        "history_and_safety": {
            "items": history_items,
        },
    }


def build_html_viewmodel(
    projects: list[dict[str, Any]],
    invalid_workspaces: list[dict[str, str]],
    ref_time: datetime,
    verified_files: int,
) -> dict[str, Any]:
    """Constrói ViewModel minimizado em português simples para embutir no HTML."""
    vm_projects = [
        _build_project_viewmodel(idx, proj, ref_time)
        for idx, proj in enumerate(projects)
    ]
    inv_count = len(invalid_workspaces)
    return {
        "schema_version": "1.0",
        "generated_at_human": format_human_datetime(ref_time.isoformat(), ref_time),
        "integrity_summary": {
            "status_ok": True,
            "summary_text": f"Sistema conferido ({verified_files} arquivos)",
        },
        "onboarding": {
            "active": len(vm_projects) == 0,
            "modes": [
                {
                    "title": "Projeto novo",
                    "description": "Comece do zero definindo público, marca, página de links e primeiros conteúdos passo a passo.",
                    "button_label": "Copiar pedido para iniciar projeto novo",
                    "prompt": "Quero iniciar um projeto novo para divulgar produtos do zero. Me guie passo a passo pela estratégia e marca.",
                },
                {
                    "title": "Conta já existente (só leitura)",
                    "description": "Conecte suas redes já ativas com segurança em modo somente leitura antes de liberar qualquer publicação.",
                    "button_label": "Copiar pedido para conectar conta existente",
                    "prompt": "Quero conectar uma conta já existente em modo seguro somente leitura para fazer a leitura inicial antes de publicar.",
                },
            ],
        },
        "projects": vm_projects,
        "invalid_workspaces_summary": {
            "count": inv_count,
            "message": f"{inv_count} pasta(s) de projeto incompleta(s) ignorada(s)." if inv_count else "",
        },
    }


class DashboardEngine:
    """Fachada pública para exportação read-only de dashboard.json e dashboard.html."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = root_dir.resolve()
        self.collector = DashboardCollector(self.root_dir)

    def export_dashboard(self, options: DashboardExportOptions) -> dict[str, Any]:
        """Executa varredura somente leitura e exporta dashboard.json + dashboard.html."""
        out_dir = self.collector.resolve_output_dir(options.output_dir)
        ref_time = normalize_utc(options.reference_time or datetime.now(timezone.utc))

        projects, invalid_workspaces = self.collector.collect_all(
            ref_time, options.thresholds
        )

        payload: dict[str, Any] = {
            "schema_version": "1.0",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "reference_time": ref_time.isoformat(),
            "integrity": {
                "status": "ok",
                "verified_files": options.integrity_verified_files,
            },
            "freshness_thresholds": {
                "warning_days": options.thresholds.warning_days,
                "stale_days": options.thresholds.stale_days,
            },
            "onboarding": {
                "active": len(projects) == 0,
                "modes": ["zero", "existing_readonly"],
            },
            "projects": projects,
            "invalid_workspaces": invalid_workspaces,
        }

        out_dir.mkdir(parents=True, exist_ok=True)
        json_path = out_dir / "dashboard.json"
        html_path = out_dir / "dashboard.html"

        for target in (json_path, html_path):
            if target.is_symlink():
                raise PathTraversalError(
                    f"Destino de exportação não pode ser symlink: {target.name}"
                )

        json_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        viewmodel = build_html_viewmodel(
            projects,
            invalid_workspaces,
            ref_time,
            options.integrity_verified_files,
        )
        neutralized = _neutralize_embedded_json(viewmodel)
        html_content = _SPA_HTML_TEMPLATE.replace("__DASHBOARD_JSON__", neutralized, 1)
        html_path.write_text(html_content, encoding="utf-8", newline="\n")

        return {
            "projects_count": len(projects),
            "invalid_workspaces_count": len(invalid_workspaces),
            "integrity_verified_files": options.integrity_verified_files,
            "json_path": str(json_path),
            "html_path": str(html_path),
        }
