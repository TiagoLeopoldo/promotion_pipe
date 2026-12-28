"""Dicionário único de linguagem simples, datas humanas (-03:00) e nomes amigáveis."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

BRT_TZ = timezone(timedelta(hours=-3))

_WEEKDAYS_PT = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)

PLAIN_LANGUAGE_TERMS: dict[str, str] = {
    "zero": "Projeto novo (em preparo)",
    "existing_readonly": "Conta conectada (só leitura)",
    "existing_active": "Conta conectada (pronta para publicar)",
    "workspace": "projeto",
    "social_collection": "leitura das redes sociais",
    "marketplace_import": "relatório de vendas",
    "draft": "em rascunho",
    "approved": "aprovado",
    "rejected": "rejeitado",
    "scheduled": "agendado",
    "planned": "aguardando sua confirmação",
    "published": "publicado",
    "failed": "falhou",
    "canceled": "cancelado",
    "cancelled": "cancelado",
    "manual_confirmed": "confirmado manualmente",
    "not_applicable": "não se aplica",
    "comment_automation": "resposta automática nos comentários",
    "native_ai_label": "aviso de conteúdo feito com IA",
    "active_verified": "ativa e conferida",
    "pending_manual_action": "precisa da sua confirmação no aplicativo",
    "present": "ativo",
    "added_via_edit": "ativado na edição",
    "pending_manual_app": "precisa ativar no aplicativo",
    "fresh": "Atualizado",
    "warning": "Atenção",
    "stale": "Desatualizado",
    "FinOps": "limite de tentativas de geração",
    "endpoint": "página publicada",
    "ProjectBinding": "contas conectadas do projeto",
    "connector": "rede conectada",
    "quarantine": "conteúdo externo em revisão",
    "untrusted": "origem externa não verificada",
    "injection_detected": "texto suspeito bloqueado por segurança",
    "audit_log": "histórico de ações",
    "consent": "autorização de pesquisa",
    "HITL": "sua confirmação",
    "sandbox": "ambiente protegido do painel",
    "image_local_edit": "montagem com fotos do produto",
    "flow_clips_local_edit": "montagem com clipes em movimento",
    "dashboard-export": "atualizar o painel",
    "verify-integrity": "conferência de segurança do sistema",
}

CHANNEL_LABELS: dict[str, str] = {
    "instagram": "Instagram",
    "facebook_cli": "Facebook",
    "facebook": "Facebook",
    "threads": "Threads",
    "whatsapp": "WhatsApp",
    "cloudflare": "Página de links",
    "cloudflare_pages": "Página de links",
}


def translate_term(term: str, default: str | None = None) -> str:
    """Traduz um identificador técnico para português simples usando o dicionário único."""
    if term in PLAIN_LANGUAGE_TERMS:
        return PLAIN_LANGUAGE_TERMS[term]
    return default if default is not None else term


def translate_channel(channel: str) -> str:
    """Retorna o nome amigável do canal."""
    return CHANNEL_LABELS.get(channel, "Canal conectado")


def _parse_utc(raw_ts: str | None) -> datetime | None:
    if not raw_ts or not isinstance(raw_ts, str):
        return None
    cleaned = raw_ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _format_hour_pt(dt_brt: datetime) -> str:
    if dt_brt.minute == 0:
        return f"{dt_brt.hour}h"
    return f"{dt_brt.hour}h{dt_brt.minute:02d}"


def format_human_datetime(raw_ts: str | None, reference_time: datetime) -> str:
    """Formata timestamp em português humano local (-03:00) relativo a reference_time."""
    dt_utc = _parse_utc(raw_ts)
    if dt_utc is None:
        return "Data não informada"
    ref_utc = reference_time.replace(tzinfo=timezone.utc) if reference_time.tzinfo is None else reference_time.astimezone(timezone.utc)
    dt_brt = dt_utc.astimezone(BRT_TZ)
    ref_brt = ref_utc.astimezone(BRT_TZ)
    delta_days = (dt_brt.date() - ref_brt.date()).days
    hour_str = _format_hour_pt(dt_brt)

    if delta_days == 0:
        return f"Hoje às {hour_str}"
    if delta_days == 1:
        weekday = _WEEKDAYS_PT[dt_brt.weekday()]
        return f"Amanhã, {weekday}, às {hour_str}"
    if delta_days == -1:
        return f"Ontem às {hour_str}"
    return f"{dt_brt.day:02d}/{dt_brt.month:02d} às {hour_str}"


def format_collection_age(age_days: int | None) -> str:
    """Formata idade de coleta social ou relatório de vendas."""
    if age_days is None:
        return "Ainda não foi coletado"
    if age_days == 0:
        return "Atualizado hoje"
    if age_days == 1:
        return "Atualizado ontem"
    return f"Última coleta há {age_days} dias"


def format_dossier_age(age_days: int | None) -> str:
    """Formata idade de conferência de ficha/dossiê de produto."""
    if age_days is None:
        return "Ainda não foi conferido"
    if age_days == 0:
        return "Conferido hoje"
    if age_days == 1:
        return "Conferido ontem"
    return f"Conferido há {age_days} dias"


def resolve_project_display_name(
    project_slug: str, brand_payload: dict[str, Any] | None
) -> str:
    """Resolve nome amigável do projeto via brand_identity ou fallback legível."""
    if isinstance(brand_payload, dict):
        candidates = brand_payload.get("name_candidates")
        if isinstance(candidates, list):
            for item in candidates:
                if isinstance(item, str) and item.strip():
                    return item.strip()
    pretty = project_slug.replace("_", " ").strip().title()
    return pretty or "Projeto"
