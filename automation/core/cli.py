"""Interface CLI determinística do núcleo promotion_pipe com saída JSON."""

from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from typing import Any, Sequence

from automation.core.analytics_engine import AnalyticsEngine
from automation.core.config import parse_workspace_mode, validate_project_slug
from automation.core.content_engine import (
    VALID_CONTENT_FORMATS,
    VALID_MEDIA_LAYERS,
    ContentProductionEngine,
)
from automation.core.contracts import (
    ActionClass,
    ConnectorName,
    ExternalActionEnvelope,
    ProjectBinding,
    PromotionPipeError,
    ValidationError,
)
from automation.core.dashboard_engine import (
    DashboardEngine,
    DashboardExportOptions,
    FreshnessThresholds,
)
from automation.core.doctor import run_doctor
from automation.core.infra_channels_engine import InfraChannelsEngine
from automation.core.integrity import build_manifest, verify_integrity
from automation.core.media_inspect import VALID_ASSET_TYPES, VisualAssetManager
from automation.core.publishing_engine import (
    DEFAULT_ANTI_COLLISION_MINUTES,
    VALID_CHANNELS,
    PublishingEngine,
)
from automation.core.security_guard import DEFAULT_CONSENT_TTL_MINUTES, SecurityGuard
from automation.core.skills_updater import rollback_skills, sync_skills
from automation.core.sqlite_migrations import migrate_database
from automation.core.state_store import StateStore, resolve_confined_path
from automation.core.strategy_engine import VALID_DIMENSIONS, StrategyEngine
from automation.core.versioning import check_compatibility, get_version_info
from automation.core.workspace_backup import backup_workspace, restore_workspace

DEFAULT_ROOT_DIR = Path(__file__).resolve().parent.parent.parent


def _parse_connector_accounts(raw_json: str) -> dict[ConnectorName, tuple[str, ...]]:
    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"JSON inválido em --connector-accounts: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValidationError("--connector-accounts deve ser um objeto JSON por conector.")
    result: dict[ConnectorName, tuple[str, ...]] = {}
    for key, values in parsed.items():
        try:
            conn = ConnectorName(key)
        except ValueError as exc:
            raise ValidationError(f"Conector inválido '{key}'.") from exc
        if not isinstance(values, list):
            raise ValidationError(f"Contas do conector '{key}' devem ser uma lista.")
        result[conn] = tuple(str(v) for v in values)
    return result


def _parse_csv(raw: str) -> tuple[str, ...]:
    if not raw.strip():
        return ()
    return tuple(part.strip() for part in raw.split(",") if part.strip())


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m automation.core.cli",
        description="CLI determinística do núcleo de segurança e estado do promotion_pipe.",
    )
    parser.add_argument(
        "--root-dir",
        type=Path,
        default=DEFAULT_ROOT_DIR,
        help="Diretório raiz do repositório (default: raiz do projeto).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("build-manifest", help="Gera automation/manifest.sha256.")
    sub.add_parser("verify-integrity", help="Verifica automation/manifest.sha256.")

    p_init = sub.add_parser("init-workspace", help="Inicializa workspace isolado de projeto.")
    p_init.add_argument("--project-slug", required=True)
    p_init.add_argument("--mode", required=True, choices=["zero", "existing_readonly"])
    p_init.add_argument(
        "--connector-accounts",
        default="{}",
        help='Mapeamento JSON de contas por conector. Exemplo: \'{"instagram": ["ig_1"], "threads": ["th_1"]}\'',
    )
    p_init.add_argument("--idempotent-reuse", action="store_true")

    p_rec = sub.add_parser("record-consent", help="Registra consentimento de pesquisa externa.")
    p_rec.add_argument("--project-slug", required=True)
    p_rec.add_argument("--source", required=True)
    p_rec.add_argument("--query-scope", required=True)
    p_rec.add_argument("--purpose", required=True)
    p_rec.add_argument("--approved", action="store_true")
    p_rec.add_argument("--ttl-minutes", type=int, default=DEFAULT_CONSENT_TTL_MINUTES)

    p_chk = sub.add_parser("check-consent", help="Verifica consentimento ativo de pesquisa externa.")
    p_chk.add_argument("--project-slug", required=True)
    p_chk.add_argument("--source", required=True)
    p_chk.add_argument("--query-scope", required=True)
    p_chk.add_argument("--purpose", required=True)

    p_quar = sub.add_parser("quarantine-ingest", help="Ingere conteúdo externo em quarentena untrusted.")
    p_quar.add_argument("--project-slug", required=True)
    p_quar.add_argument("--record-id", required=True)
    p_quar.add_argument("--source", required=True)
    p_quar.add_argument("--raw-text", required=True)

    p_act = sub.add_parser("validate-action", help="Valida ação externa sob RN-SEC-03/04/05.")
    p_act.add_argument("--action-id", required=True)
    p_act.add_argument("--project-slug", required=True)
    p_act.add_argument("--action-class", required=True, choices=["read", "write", "sensitive_write"])
    p_act.add_argument(
        "--connector",
        required=True,
        choices=["cloudflare", "instagram", "facebook_cli", "threads"],
    )
    p_act.add_argument("--target-account-id", required=True)
    p_act.add_argument("--idempotency-key", default=None)
    p_act.add_argument("--evidence-ids", default="")
    p_act.add_argument("--hitl-approved", action="store_true")
    p_act.add_argument("--source-quarantine-ids", default="")

    p_skill = sub.add_parser("validate-skill-access", help="Valida acesso exclusivo a skill pp_*.")
    p_skill.add_argument("--skill-name", required=True)

    p_sdraft = sub.add_parser("strategy-save-draft", help="Salva rascunho de dimensão estratégica.")
    p_sdraft.add_argument("--project-slug", required=True)
    p_sdraft.add_argument("--dimension", required=True, choices=list(VALID_DIMENSIONS))
    g_sdraft = p_sdraft.add_mutually_exclusive_group(required=True)
    g_sdraft.add_argument(
        "--payload-json",
        help='Payload JSON da dimensão. Exemplo: \'{"niche": "Ergonomia", "subniche": "Cadeiras"}\'',
    )
    g_sdraft.add_argument(
        "--payload-file",
        help="Caminho relativo ao workspace contendo o payload JSON.",
    )

    p_sapp = sub.add_parser("strategy-approve", help="Valida e aprova uma dimensão estratégica.")
    p_sapp.add_argument("--project-slug", required=True)
    p_sapp.add_argument("--dimension", required=True, choices=list(VALID_DIMENSIONS))

    p_sexp = sub.add_parser("strategy-export", help="Exporta dossiê estratégico (JSON e Markdown).")
    p_sexp.add_argument("--project-slug", required=True)

    p_vbrief = sub.add_parser("visual-asset-brief", help="Cria/atualiza briefing de artefato visual.")
    p_vbrief.add_argument("--project-slug", required=True)
    p_vbrief.add_argument("--asset-type", required=True, choices=list(VALID_ASSET_TYPES))
    g_vbrief = p_vbrief.add_mutually_exclusive_group(required=True)
    g_vbrief.add_argument(
        "--payload-json",
        help='Briefing JSON do ativo. Exemplo: \'{"prompt": "Logo minimalista azul", "style": "flat"}\'',
    )
    g_vbrief.add_argument(
        "--payload-file",
        help="Caminho relativo ao workspace contendo o briefing JSON.",
    )

    p_vreg = sub.add_parser("visual-asset-register", help="Registra imagem gerada em assets/ com validação binária.")
    p_vreg.add_argument("--project-slug", required=True)
    p_vreg.add_argument("--asset-type", required=True, choices=list(VALID_ASSET_TYPES))
    p_vreg.add_argument(
        "--relative-path",
        required=True,
        help="Caminho relativo à pasta assets/ do workspace (ex.: avatar_test.png, e não assets/avatar_test.png).",
    )

    p_vrev = sub.add_parser("visual-asset-review", help="Aprova ou rejeita artefato visual gerado.")
    p_vrev.add_argument("--project-slug", required=True)
    p_vrev.add_argument("--asset-type", required=True, choices=list(VALID_ASSET_TYPES))
    p_vrev.add_argument("--decision", required=True, choices=["approved", "rejected"])
    p_vrev.add_argument("--reason", default="")

    p_trans = sub.add_parser("transition-active", help="Transiciona existing_readonly -> existing_active.")
    p_trans.add_argument("--project-slug", required=True)
    p_trans.add_argument("--operator-confirmed", action="store_true")

    p_bind = sub.add_parser("infra-bind-pages", help="Vincula ou atualiza cloudflare_pages_project_name (RN-SEC-04).")
    p_bind.add_argument("--project-slug", required=True)
    p_bind.add_argument(
        "--pages-project-name",
        required=True,
        help="Nome do projeto Cloudflare Pages (minúsculas, números e hífen). Exemplo: ergo-links",
    )

    p_bundle = sub.add_parser("pages-build-bundle", help="Gera bundle estático HTML5/CSS para Cloudflare Pages.")
    p_bundle.add_argument("--project-slug", required=True)
    g_links = p_bundle.add_mutually_exclusive_group(required=True)
    g_links.add_argument(
        "--links-json",
        help='Lista JSON de links de afiliado. Exemplo: \'[{"label": "Oferta", "url": "https://parceiro.example.com/item"}]\'',
    )
    g_links.add_argument(
        "--links-file",
        help="Caminho relativo ao workspace contendo a lista JSON de links (ex.: exports/links.json).",
    )
    g_social = p_bundle.add_mutually_exclusive_group(required=False)
    g_social.add_argument(
        "--social-links-json",
        help='Objeto JSON opcional de perfis sociais. Exemplo: \'{"instagram": "https://instagram.com/ergofoco"}\'',
    )
    g_social.add_argument(
        "--social-links-file",
        help="Caminho relativo ao workspace contendo o JSON de perfis sociais (ex.: exports/social.json).",
    )

    p_pdep = sub.add_parser("pages-plan-deploy", help="Gera plano de deploy Cloudflare Pages (sensitive_write).")
    p_pdep.add_argument("--project-slug", required=True)
    p_pdep.add_argument("--account-id", required=True)
    p_pdep.add_argument("--idempotency-key", required=True)
    p_pdep.add_argument("--hitl-approved", action="store_true")
    p_pdep.add_argument(
        "--pages-project-name",
        default=None,
        help="Nome alvo opcional do projeto Pages (padrão: valor vinculado em config.json). Exemplo: ergo-links",
    )

    p_regurl = sub.add_parser("pages-register-url", help="Registra URL https:// publicada do Cloudflare Pages.")
    p_regurl.add_argument("--project-slug", required=True)
    p_regurl.add_argument(
        "--published-url",
        required=True,
        help="URL HTTPS publicada na Cloudflare Pages. Exemplo: https://ergo-links.pages.dev",
    )

    p_cplan = sub.add_parser("channels-plan", help="Gera plano ou checklist/kit guiado para canal de distribuição.")
    p_cplan.add_argument("--project-slug", required=True)
    p_cplan.add_argument(
        "--channel",
        required=True,
        choices=["instagram", "facebook", "threads", "whatsapp"],
    )
    p_cplan.add_argument("--account-id", default=None)
    p_cplan.add_argument(
        "--step-key",
        default=None,
        help="Etapa do canal. Ex.: update-bio, update-link, set-profile-picture, setup_checklist, setup_kit",
    )
    p_cplan.add_argument("--idempotency-key", default=None)
    p_cplan.add_argument("--hitl-approved", action="store_true")

    p_cconf = sub.add_parser("channels-confirm", help="Confirma aplicação ou execução manual de etapa de canal.")
    p_cconf.add_argument("--project-slug", required=True)
    p_cconf.add_argument(
        "--channel",
        required=True,
        choices=["cloudflare_pages", "instagram", "facebook", "threads", "whatsapp"],
    )
    p_cconf.add_argument("--step-key", required=True)
    p_cconf.add_argument("--status", required=True, choices=["applied", "manual_confirmed"])
    p_cconf.add_argument(
        "--evidence-ids",
        required=True,
        help="Lista CSV de IDs de evidência. Exemplo: ev_deploy_1,ev_url_1",
    )

    p_aing = sub.add_parser(
        "analytics-ingest-social",
        help="Ingere snapshot de métricas sociais (instagram, facebook_cli, threads) via ActionClass.READ.",
    )
    p_aing.add_argument("--project-slug", required=True)
    p_aing.add_argument(
        "--channel",
        required=True,
        choices=["instagram", "facebook_cli", "threads"],
    )
    p_aing.add_argument("--account-id", required=True)
    p_aing.add_argument(
        "--period-start",
        required=True,
        help="Data inicial estrita YYYY-MM-DD. Exemplo: 2026-12-01",
    )
    p_aing.add_argument(
        "--period-end",
        required=True,
        help="Data final estrita YYYY-MM-DD. Exemplo: 2026-12-07",
    )
    g_metrics = p_aing.add_mutually_exclusive_group(required=True)
    g_metrics.add_argument(
        "--metrics-json",
        help='Objeto JSON de métricas sociais. Exemplo: \'{"reach": 1200, "impressions": 2500, "views": 1800, "retention_pct": 42.5, "bio_link_clicks": 75, "engagement": 190}\'',
    )
    g_metrics.add_argument(
        "--metrics-file",
        help="Caminho relativo ao workspace contendo o JSON de métricas. Exemplo: exports/social_metrics.json",
    )

    p_aimp = sub.add_parser(
        "analytics-import-marketplace",
        help="Importa relatório CSV ou JSON de marketplace confinado ao workspace (com SHA-256 anti-duplicação).",
    )
    p_aimp.add_argument("--project-slug", required=True)
    p_aimp.add_argument("--marketplace", required=True)
    p_aimp.add_argument(
        "--file-path",
        required=True,
        help="Caminho relativo ao workspace do arquivo CSV ou JSON. Exemplo: imports/amazon_dec.csv",
    )

    p_arep = sub.add_parser(
        "analytics-report",
        help="Consolida KPIs, avalia termômetro 30/60/90 dias e exporta relatório consultivo JSON e Markdown.",
    )
    p_arep.add_argument("--project-slug", required=True)
    p_arep.add_argument(
        "--horizon",
        required=True,
        choices=["30_days", "60_days", "90_days"],
    )
    p_arep.add_argument(
        "--period-start",
        default=None,
        help="Filtro opcional de data inicial YYYY-MM-DD. Exemplo: 2026-12-01",
    )
    p_arep.add_argument(
        "--period-end",
        default=None,
        help="Filtro opcional de data final YYYY-MM-DD. Exemplo: 2026-12-31",
    )

    p_cpsave = sub.add_parser(
        "content-product-save",
        help="Registra ou atualiza dossiê factual de produto antes de qualquer roteiro.",
    )
    p_cpsave.add_argument("--project-slug", required=True)
    g_cpsave = p_cpsave.add_mutually_exclusive_group(required=True)
    g_cpsave.add_argument(
        "--payload-json",
        default=None,
        help='JSON do dossiê de produto. Exemplo: \'{"product_id": "x1", "model_name": "Ergo X1", "affiliate_url": "https://loja.com/x1"}\'',
    )
    g_cpsave.add_argument(
        "--payload-file",
        default=None,
        help="Caminho relativo no workspace para JSON do produto. Exemplo: inputs/product_x1.json",
    )

    p_cpcreate = sub.add_parser(
        "content-piece-create",
        help="Cria peça de conteúdo (reels_short, carousel, threads_post) em draft com validação determinística.",
    )
    p_cpcreate.add_argument("--project-slug", required=True)
    p_cpcreate.add_argument("--product-id", required=True)
    p_cpcreate.add_argument("--format", required=True, choices=list(VALID_CONTENT_FORMATS))
    g_cpcreate = p_cpcreate.add_mutually_exclusive_group(required=True)
    g_cpcreate.add_argument(
        "--payload-json",
        default=None,
        help='JSON da peça de conteúdo. Exemplo: \'{"title": "Review X1", "cta_text": "Link na bio", "conar_ai_disclosure": "Publicidade | IA"}\'',
    )
    g_cpcreate.add_argument(
        "--payload-file",
        default=None,
        help="Caminho relativo no workspace para JSON da peça. Exemplo: inputs/reels_01.json",
    )

    p_cmreg = sub.add_parser(
        "content-media-register",
        help="Registra mídia confinada nas Camadas 1, 2 ou 3 com inspeção binária e SHA-256.",
    )
    p_cmreg.add_argument("--project-slug", required=True)
    p_cmreg.add_argument("--piece-id", required=True)
    p_cmreg.add_argument("--layer", required=True, choices=list(VALID_MEDIA_LAYERS))
    p_cmreg.add_argument("--scene-index", type=int, default=None)
    p_cmreg.add_argument(
        "--relative-path",
        required=True,
        help="Caminho relativo confinado no workspace. Exemplo: media/scene_1.png",
    )
    g_cmreg = p_cmreg.add_mutually_exclusive_group(required=True)
    g_cmreg.add_argument(
        "--checklist-json",
        default=None,
        help='JSON de checklist da camada. Exemplo: \'{"product_fidelity": true}\'',
    )
    g_cmreg.add_argument(
        "--checklist-file",
        default=None,
        help="Caminho relativo no workspace para JSON de checklist. Exemplo: inputs/checklist_l1.json",
    )

    p_cmrev = sub.add_parser(
        "content-media-review",
        help="Aprova ou rejeita camada de mídia (incrementando FinOps na rejeição).",
    )
    p_cmrev.add_argument("--project-slug", required=True)
    p_cmrev.add_argument("--piece-id", required=True)
    p_cmrev.add_argument("--media-id", required=True)
    p_cmrev.add_argument("--decision", required=True, choices=["approved", "rejected"])
    p_cmrev.add_argument(
        "--reason",
        default=None,
        help="Motivo obrigatório em caso de rejeição. Exemplo: 'Cor do produto divergente do dossiê'",
    )

    p_cunb = sub.add_parser(
        "content-scene-unblock",
        help="Desbloqueia cena pausada ao atingir max_retries_per_scene com confirmação humana.",
    )
    p_cunb.add_argument("--project-slug", required=True)
    p_cunb.add_argument("--piece-id", required=True)
    p_cunb.add_argument("--scene-index", type=int, required=True)
    p_cunb.add_argument("--operator-confirmed", action="store_true")
    p_cunb.add_argument(
        "--reason",
        required=True,
        help="Motivo auditável do desbloqueio humano. Exemplo: 'Prompt físico ajustado após revisão'",
    )

    p_cptr = sub.add_parser(
        "content-piece-transition",
        help="Transiciona estado da peça (draft -> approved | rejected, rejected -> draft).",
    )
    p_cptr.add_argument("--project-slug", required=True)
    p_cptr.add_argument("--piece-id", required=True)
    p_cptr.add_argument("--decision", required=True, choices=["approved", "rejected", "draft"])
    p_cptr.add_argument(
        "--reason",
        default=None,
        help="Motivo obrigatório ao rejeitar peça. Exemplo: 'Ajustar gancho dos primeiros 3 segundos'",
    )

    p_cpexp = sub.add_parser(
        "content-piece-export",
        help="Exporta pacote de produção determinístico (JSON + Markdown) em exports/content/.",
    )
    p_cpexp.add_argument("--project-slug", required=True)
    p_cpexp.add_argument(
        "--piece-id",
        required=True,
        help="ID da peça a exportar. Exemplo: reels_01",
    )

    p_psched = sub.add_parser(
        "publish-schedule",
        help="Agenda peça aprovada (America/Sao_Paulo -03:00) com verificação SHA-256 e anticolisão.",
    )
    p_psched.add_argument("--project-slug", required=True, help="Slug do projeto. Exemplo: loja_ergo")
    p_psched.add_argument("--piece-id", required=True, help="ID da peça aprovada. Exemplo: reels_01")
    p_psched.add_argument("--channel", required=True, choices=list(VALID_CHANNELS))
    p_psched.add_argument("--account-id", required=True, help="ID da conta alvo. Exemplo: ig_1")
    p_psched.add_argument(
        "--scheduled-at",
        required=True,
        help="Data/hora ISO-8601 em America/Sao_Paulo (-03:00). Exemplo: 2026-12-29T18:00:00-03:00",
    )
    p_psched.add_argument(
        "--anti-collision-minutes",
        type=int,
        default=DEFAULT_ANTI_COLLISION_MINUTES,
        help="Janela mínima anticolisão em minutos (padrão: 15). Exemplo: 15",
    )
    p_psched.add_argument("--strict-cadence", action="store_true")

    p_pplan = sub.add_parser(
        "publish-plan",
        help="Gera plano sensitive_write HITL (CLI nativa ou WhatsApp Web no navegador).",
    )
    p_pplan.add_argument("--project-slug", required=True, help="Slug do projeto. Exemplo: loja_ergo")
    p_pplan.add_argument("--queue-id", required=True, help="ID do item agendado. Exemplo: pub_a1b2c3d4e5")
    p_pplan.add_argument(
        "--idempotency-key",
        required=True,
        help="Chave de idempotência inédita. Exemplo: idem_pub_20261229_01",
    )
    p_pplan.add_argument("--hitl-approved", action="store_true")
    p_pplan.add_argument(
        "--recipient",
        default=None,
        help="Destinatário para canal whatsapp. Exemplo: +5511999999999",
    )
    p_pplan.add_argument(
        "--group-name",
        default=None,
        help="Nome do grupo para canal whatsapp. Exemplo: 'Ofertas Ergo VIP'",
    )
    p_pplan.add_argument(
        "--allow-paid-pre-publish",
        action="store_true",
        help="Trava 1/2 para modo pre_publish pago (exige provedor pago e confirmacao do operador). Exemplo: --allow-paid-pre-publish",
    )
    p_pplan.add_argument(
        "--operator-confirmed-paid-plan",
        action="store_true",
        help="Trava 2/2 confirmando que o operador aprovou o plano pago em pre_publish. Exemplo: --operator-confirmed-paid-plan",
    )

    p_pconf = sub.add_parser(
        "publish-confirm",
        help="Confirma resultado pós-execução (published, manual_confirmed, failed) com evidências.",
    )
    p_pconf.add_argument("--project-slug", required=True, help="Slug do projeto. Exemplo: loja_ergo")
    p_pconf.add_argument("--queue-id", required=True, help="ID do item planejado. Exemplo: pub_a1b2c3d4e5")
    p_pconf.add_argument(
        "--status",
        required=True,
        choices=["published", "manual_confirmed", "failed"],
    )
    g_pconf = p_pconf.add_mutually_exclusive_group(required=False)
    g_pconf.add_argument(
        "--evidence-json",
        default=None,
        help='JSON com evidência de publicação. Exemplo: \'{"post_id": "ig_999", "post_url": "https://instagram.com/p/999"}\'',
    )
    g_pconf.add_argument(
        "--evidence-file",
        default=None,
        help="Caminho relativo no workspace para JSON de evidência. Exemplo: inputs/publish_evidence.json",
    )
    p_pconf.add_argument(
        "--reason",
        default=None,
        help="Motivo obrigatório quando --status failed. Exemplo: 'Timeout no conector'",
    )
    p_pconf.add_argument(
        "--automation-status",
        default=None,
        choices=["active_verified", "pending_manual_action", "not_applicable"],
        help="Sub-estado da automacao de comentario para DM. Exemplo: --automation-status active_verified",
    )
    p_pconf.add_argument(
        "--native-ai-label-status",
        default=None,
        choices=["present", "added_via_edit", "pending_manual_app", "not_applicable"],
        help="Sub-estado do rotulo nativo de IA no app. Exemplo: --native-ai-label-status added_via_edit",
    )

    p_presched = sub.add_parser(
        "publish-reschedule",
        help="Reagenda item failed ou canceled para scheduled (exige nova idempotency_key no próximo plano).",
    )
    p_presched.add_argument("--project-slug", required=True, help="Slug do projeto. Exemplo: loja_ergo")
    p_presched.add_argument("--queue-id", required=True, help="ID do item. Exemplo: pub_a1b2c3d4e5")
    p_presched.add_argument(
        "--scheduled-at",
        required=True,
        help="Novo horário ISO-8601 em America/Sao_Paulo (-03:00). Exemplo: 2026-12-30T18:00:00-03:00",
    )
    p_presched.add_argument(
        "--anti-collision-minutes",
        type=int,
        default=DEFAULT_ANTI_COLLISION_MINUTES,
        help="Janela mínima anticolisão em minutos (padrão: 15). Exemplo: 15",
    )
    p_presched.add_argument("--strict-cadence", action="store_true")

    p_pcanc = sub.add_parser(
        "publish-cancel",
        help="Cancela item scheduled ou planned com motivo auditável.",
    )
    p_pcanc.add_argument("--project-slug", required=True, help="Slug do projeto. Exemplo: loja_ergo")
    p_pcanc.add_argument("--queue-id", required=True, help="ID do item. Exemplo: pub_a1b2c3d4e5")
    p_pcanc.add_argument(
        "--reason",
        required=True,
        help="Motivo obrigatório do cancelamento. Exemplo: 'Mudança de pauta semanal'",
    )

    p_pexp = sub.add_parser(
        "publish-export",
        help="Exporta calendário editorial e fila de publicação em exports/publishing/.",
    )
    p_pexp.add_argument("--project-slug", required=True, help="Slug do projeto. Exemplo: loja_ergo")

    p_dash = sub.add_parser(
        "dashboard-export",
        help="Exporta painel SPA offline (dashboard.json e dashboard.html) em modo somente leitura.",
        description=(
            "Exporta dashboard.json e dashboard.html para 0, 1 ou múltiplos projetos sem alterar dados. "
            "Exemplo: python3 -m automation.core.cli --root-dir . dashboard-export "
            "--freshness-warning-days 7 --freshness-stale-days 14"
        ),
    )
    p_dash.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Diretório de saída relativo sob --root-dir (default: workspaces/_dashboard).",
    )
    p_dash.add_argument(
        "--freshness-warning-days",
        type=int,
        default=7,
        help="Limite em dias para badge Atenção (inteiro > 0). Exemplo: 7",
    )
    p_dash.add_argument(
        "--freshness-stale-days",
        type=int,
        default=14,
        help="Limite em dias para badge Desatualizado (inteiro > warning). Exemplo: 14",
    )
    p_dash.add_argument(
        "--reference-time",
        default=None,
        help="Timestamp ISO-8601 opcional para cálculo determinístico. Exemplo: 2026-12-28T15:00:00+00:00",
    )

    sub.add_parser(
        "version",
        help="Exibe versão oficial do núcleo, faixa de skills pp_* e schema de workspace.",
        description=(
            "Retorna metadados determinísticos de versão em JSON. "
            "Exemplo: python3 -m automation.core.cli --root-dir . version"
        ),
    )

    p_compat = sub.add_parser(
        "check-compatibility",
        help="Verifica compatibilidade entre núcleo, as 6 skills pp_* e workspace.",
        description=(
            "Valida compatibilidade SemVer entre o núcleo e as 6 skills pp_*. "
            "Exemplo: python3 -m automation.core.cli --root-dir . check-compatibility --project-slug loja_demo"
        ),
    )
    p_compat.add_argument(
        "--project-slug",
        default=None,
        help="Slug opcional de workspace para validar compatibilidade de schema.",
    )

    p_sync = sub.add_parser(
        "sync-skills",
        help="Instala ou atualiza com segurança apenas as 6 skills pp_* para o destino.",
        description=(
            "Sincroniza exclusivamente as 6 skills pp_* com verify-integrity, backup e rollback automático. "
            "Exemplo: python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe "
            "sync-skills --target-skills-dir ~/workspace/custom-skills --dry-run"
        ),
    )
    p_sync.add_argument(
        "--target-skills-dir",
        type=Path,
        required=True,
        help="Diretório de destino das skills (ex.: ~/workspace/custom-skills).",
    )
    p_sync.add_argument(
        "--backup-dir",
        type=Path,
        default=None,
        help="Diretório base para backups timestamped (default: <target.parent>/.pp_skills_backups).",
    )
    p_sync.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula a sincronização sem escrever no destino nem criar backup.",
    )

    p_rb = sub.add_parser(
        "rollback-skills",
        help="Restaura as 6 skills pp_* no destino a partir de um backup timestamped.",
        description=(
            "Reverte exclusivamente as 6 skills pp_* usando um backup gerado pelo sync-skills. "
            "Exemplo: python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe "
            "rollback-skills --target-skills-dir ~/workspace/custom-skills "
            "--backup-path ~/workspace/.pp_skills_backups/pp_skills_backup_20261228T200000000000Z"
        ),
    )
    p_rb.add_argument(
        "--target-skills-dir",
        type=Path,
        required=True,
        help="Diretório de destino das skills (ex.: ~/workspace/custom-skills).",
    )
    p_rb.add_argument(
        "--backup-path",
        type=Path,
        required=True,
        help="Caminho completo do backup timestamped a restaurar.",
    )

    p_mig = sub.add_parser(
        "migrate-workspace",
        help="Promove business.db do workspace para a versão atual do schema SQLite.",
        description=(
            "Executa migração transacional e idempotente via PRAGMA user_version. "
            "Exemplo: python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe "
            "migrate-workspace --project-slug meu_projeto"
        ),
    )
    p_mig.add_argument("--project-slug", required=True, help="Slug do projeto.")
    p_mig.add_argument("--correlation-id", default=None, help="ID opcional de correlação.")

    p_bkp = sub.add_parser(
        "backup-workspace",
        help="Gera backup online consistente de business.db e config.json do workspace.",
        description=(
            "Cria backup via sqlite3.Connection.backup com manifesto SHA-256 fora de zonas protegidas. "
            "Exemplo: python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe "
            "backup-workspace --project-slug meu_projeto"
        ),
    )
    p_bkp.add_argument("--project-slug", required=True, help="Slug do projeto.")
    p_bkp.add_argument(
        "--backup-dir",
        type=Path,
        default=None,
        help="Diretório base para backups (default: <root_dir.parent>/.pp_workspace_backups).",
    )
    p_bkp.add_argument("--correlation-id", default=None, help="ID opcional de correlação.")

    p_rst = sub.add_parser(
        "restore-workspace",
        help="Restaura workspace validado por manifesto SHA-256 com pré-backup e rollback.",
        description=(
            "Valida hashes e PRAGMA integrity_check antes de restaurar business.db e config.json. "
            "Exemplo: python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe "
            "restore-workspace --project-slug meu_projeto --backup-path ~/workspace/.pp_workspace_backups/meu_projeto_backup_..."
        ),
    )
    p_rst.add_argument("--project-slug", required=True, help="Slug do projeto.")
    p_rst.add_argument(
        "--backup-path",
        type=Path,
        required=True,
        help="Caminho completo do diretório de backup a restaurar.",
    )
    p_rst.add_argument(
        "--dry-run",
        action="store_true",
        help="Valida o backup e exibe o plano JSON sem modificar o workspace.",
    )
    p_rst.add_argument(
        "--safety-backup-dir",
        type=Path,
        default=None,
        help="Diretório para pré-backup automático (default: <root_dir.parent>/.pp_workspace_safety_backups).",
    )
    p_rst.add_argument("--correlation-id", default=None, help="ID opcional de correlação.")

    p_doc = sub.add_parser(
        "doctor",
        help="Executa diagnóstico estritamente somente leitura em JSON estruturado.",
        description=(
            "Verifica integridade, compatibilidade, workspaces e ferramentas opcionais sem modificar dados. "
            "Exemplo: python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe doctor"
        ),
    )
    p_doc.add_argument("--correlation-id", default=None, help="ID opcional de correlação.")

    return parser


def _load_json_raw(
    store: StateStore, project_slug: str, payload_json: str | None, payload_file: str | None
) -> Any:
    if payload_json is not None:
        raw_text = payload_json
    else:
        ws_dir = store.workspace_dir(project_slug)
        confined = resolve_confined_path(ws_dir, payload_file or "")
        if not confined.is_file():
            raise ValidationError(f"Arquivo de payload não encontrado no workspace: {payload_file}")
        raw_text = confined.read_text(encoding="utf-8")
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"JSON inválido no payload: {exc}") from exc


def _load_json_payload(
    store: StateStore, project_slug: str, payload_json: str | None, payload_file: str | None
) -> dict[str, Any]:
    data = _load_json_raw(store, project_slug, payload_json, payload_file)
    if not isinstance(data, dict):
        raise ValidationError("Payload JSON deve ser um objeto.")
    return data


def _dispatch(args: argparse.Namespace) -> dict[str, Any]:
    root_dir: Path = args.root_dir.resolve()
    automation_dir = root_dir / "automation"
    manifest_path = automation_dir / "manifest.sha256"

    if args.command == "build-manifest":
        entries = build_manifest(automation_dir, manifest_path)
        return {
            "status": "ok",
            "files_count": len(entries),
            "manifest_path": str(manifest_path),
        }

    # Regra explícita: TODOS os subcomandos exceto build-manifest executam verify-integrity antes
    verify_integrity(automation_dir, manifest_path)
    verified_files = len(
        [line for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    )

    if args.command == "verify-integrity":
        return {
            "status": "ok",
            "verified_files": verified_files,
            "manifest_path": str(manifest_path),
        }

    if args.command == "version":
        return {"status": "ok", **get_version_info(root_dir)}

    if args.command == "check-compatibility":
        return {
            "status": "ok",
            **check_compatibility(root_dir, project_slug=args.project_slug),
        }

    if args.command == "sync-skills":
        return sync_skills(
            root_dir=root_dir,
            target_skills_dir=args.target_skills_dir,
            backup_dir=args.backup_dir,
            dry_run=bool(args.dry_run),
        )

    if args.command == "rollback-skills":
        return rollback_skills(
            root_dir=root_dir,
            target_skills_dir=args.target_skills_dir,
            backup_path=args.backup_path,
        )

    if args.command == "migrate-workspace":
        slug = validate_project_slug(args.project_slug)
        store = StateStore(root_dir)
        db_path = store._db_path(slug)
        mig_result = migrate_database(db_path, correlation_id=args.correlation_id)
        return {"project_slug": slug, **mig_result}

    if args.command == "backup-workspace":
        return backup_workspace(
            root_dir=root_dir,
            project_slug=args.project_slug,
            backup_dir=args.backup_dir,
            correlation_id=args.correlation_id,
        )

    if args.command == "restore-workspace":
        return restore_workspace(
            root_dir=root_dir,
            project_slug=args.project_slug,
            backup_path=args.backup_path,
            dry_run=bool(args.dry_run),
            safety_backup_dir=args.safety_backup_dir,
            correlation_id=args.correlation_id,
        )

    if args.command == "dashboard-export":
        thresholds = FreshnessThresholds(
            warning_days=args.freshness_warning_days,
            stale_days=args.freshness_stale_days,
        )
        ref_dt: datetime | None = None
        if args.reference_time is not None:
            raw_ref = str(args.reference_time).strip()
            if raw_ref.endswith("Z"):
                raw_ref = raw_ref[:-1] + "+00:00"
            try:
                ref_dt = datetime.fromisoformat(raw_ref)
            except ValueError as exc:
                raise ValidationError(
                    f"--reference-time inválido: '{args.reference_time}'. Esperado ISO-8601."
                ) from exc
        dash_engine = DashboardEngine(root_dir)
        exported = dash_engine.export_dashboard(
            DashboardExportOptions(
                root_dir=root_dir,
                output_dir=args.output_dir,
                thresholds=thresholds,
                reference_time=ref_dt,
                integrity_verified_files=verified_files,
            )
        )
        return {"status": "ok", **exported}

    store = StateStore(root_dir)
    guard = SecurityGuard(store)

    if args.command == "init-workspace":
        slug = validate_project_slug(args.project_slug)
        mode = parse_workspace_mode(args.mode)
        accounts = _parse_connector_accounts(args.connector_accounts)
        binding = ProjectBinding(project_slug=slug, mode=mode, connector_accounts=accounts)
        ws_path = store.init_workspace(binding, idempotent_reuse=args.idempotent_reuse)
        return {
            "status": "ok",
            "project_slug": slug,
            "mode": mode.value,
            "workspace_path": str(ws_path),
        }

    if args.command == "record-consent":
        slug = validate_project_slug(args.project_slug)
        consent = guard.build_research_consent(
            source=args.source,
            query_scope=args.query_scope,
            purpose=args.purpose,
            approved_by_user=bool(args.approved),
            ttl_minutes=args.ttl_minutes,
        )
        guard.record_research_consent(slug, consent)
        return {
            "status": "ok",
            "consent_id": consent.consent_id,
            "expires_at": consent.expires_at.isoformat(),
        }

    if args.command == "check-consent":
        slug = validate_project_slug(args.project_slug)
        consent = guard.check_research_consent(
            slug,
            source=args.source,
            query_scope=args.query_scope,
            purpose=args.purpose,
        )
        return {
            "status": "ok",
            "authorized": True,
            "consent_id": consent.consent_id,
            "expires_at": consent.expires_at.isoformat(),
        }

    if args.command == "quarantine-ingest":
        slug = validate_project_slug(args.project_slug)
        rec = guard.ingest_quarantine(
            slug,
            record_id=args.record_id,
            source=args.source,
            raw_text=args.raw_text,
        )
        return {
            "status": "ok",
            "record_id": rec.record_id,
            "trust_level": rec.trust_level,
            "injection_detected": rec.injection_detected,
        }

    if args.command == "validate-action":
        slug = validate_project_slug(args.project_slug)
        envelope = ExternalActionEnvelope(
            action_id=args.action_id,
            project_slug=slug,
            action_class=ActionClass(args.action_class),
            connector=ConnectorName(args.connector),
            target_account_id=args.target_account_id,
            evidence_ids=_parse_csv(args.evidence_ids),
            hitl_approved=bool(args.hitl_approved),
            idempotency_key=args.idempotency_key,
            source_quarantine_ids=_parse_csv(args.source_quarantine_ids),
        )
        guard.validate_external_action(envelope)
        return {
            "status": "ok",
            "action_id": envelope.action_id,
            "audit_logged": True,
        }

    if args.command == "validate-skill-access":
        allowed_skill = guard.validate_skill_access(args.skill_name)
        return {
            "status": "ok",
            "skill_name": allowed_skill,
            "allowed": True,
        }

    engine = StrategyEngine(store, guard)
    assets_mgr = VisualAssetManager(store)

    if args.command == "strategy-save-draft":
        slug = validate_project_slug(args.project_slug)
        payload = _load_json_payload(store, slug, args.payload_json, args.payload_file)
        saved = engine.save_draft(slug, args.dimension, payload)
        return {"status": "ok", "record": saved}

    if args.command == "strategy-approve":
        slug = validate_project_slug(args.project_slug)
        approved = engine.approve_dimension(slug, args.dimension)
        return {"status": "ok", "record": approved}

    if args.command == "strategy-export":
        slug = validate_project_slug(args.project_slug)
        exported = engine.export_dossier(slug)
        return {"status": "ok", **exported}

    if args.command == "visual-asset-brief":
        slug = validate_project_slug(args.project_slug)
        briefing = _load_json_payload(store, slug, args.payload_json, args.payload_file)
        asset = assets_mgr.create_briefing(slug, args.asset_type, briefing)
        return {"status": "ok", "asset": asset}

    if args.command == "visual-asset-register":
        slug = validate_project_slug(args.project_slug)
        asset = assets_mgr.register_generated(slug, args.asset_type, args.relative_path)
        return {"status": "ok", "asset": asset}

    if args.command == "visual-asset-review":
        slug = validate_project_slug(args.project_slug)
        asset = assets_mgr.review_asset(slug, args.asset_type, args.decision, args.reason)
        return {"status": "ok", "asset": asset}

    if args.command == "transition-active":
        slug = validate_project_slug(args.project_slug)
        binding = guard.transition_to_existing_active(slug, bool(args.operator_confirmed))
        return {
            "status": "ok",
            "project_slug": binding.project_slug,
            "mode": binding.mode.value,
        }

    infra = InfraChannelsEngine(store, guard)

    if args.command == "infra-bind-pages":
        slug = validate_project_slug(args.project_slug)
        binding = store.bind_cloudflare_pages(slug, args.pages_project_name)
        return {
            "status": "ok",
            "project_slug": binding.project_slug,
            "cloudflare_pages_project_name": binding.cloudflare_pages_project_name,
        }

    if args.command == "pages-build-bundle":
        slug = validate_project_slug(args.project_slug)
        links = _load_json_raw(store, slug, args.links_json, args.links_file)
        social_links = None
        if args.social_links_json is not None or args.social_links_file is not None:
            social_links = _load_json_payload(
                store, slug, args.social_links_json, args.social_links_file
            )
        return infra.build_cloudflare_bundle(slug, links=links, social_links=social_links)

    if args.command == "pages-plan-deploy":
        slug = validate_project_slug(args.project_slug)
        return infra.plan_cloudflare_deploy(
            slug,
            account_id=args.account_id,
            idempotency_key=args.idempotency_key,
            hitl_approved=bool(args.hitl_approved),
            pages_project_name=args.pages_project_name,
        )

    if args.command == "pages-register-url":
        slug = validate_project_slug(args.project_slug)
        registered = infra.register_published_url(slug, args.published_url)
        return {"status": "ok", **registered}

    if args.command == "channels-plan":
        slug = validate_project_slug(args.project_slug)
        return infra.plan_channel_setup(
            slug,
            args.channel,
            account_id=args.account_id,
            step_key=args.step_key,
            idempotency_key=args.idempotency_key,
            hitl_approved=bool(args.hitl_approved),
        )

    if args.command == "channels-confirm":
        slug = validate_project_slug(args.project_slug)
        confirmed = infra.confirm_channel_step(
            slug,
            args.channel,
            args.step_key,
            args.status,
            _parse_csv(args.evidence_ids),
        )
        return {"status": confirmed["status"], "record": confirmed}

    analytics = AnalyticsEngine(store, guard)

    if args.command == "analytics-ingest-social":
        slug = validate_project_slug(args.project_slug)
        metrics = _load_json_payload(store, slug, args.metrics_json, args.metrics_file)
        snapshot = analytics.ingest_social_snapshot(
            project_slug=slug,
            channel=args.channel,
            account_id=args.account_id,
            period_start=args.period_start,
            period_end=args.period_end,
            metrics=metrics,
        )
        return {"status": "ok", "snapshot": snapshot}

    if args.command == "analytics-import-marketplace":
        slug = validate_project_slug(args.project_slug)
        imported = analytics.import_marketplace_report(
            project_slug=slug,
            marketplace=args.marketplace,
            file_path=args.file_path,
        )
        return {"status": "ok", "import": imported}

    if args.command == "analytics-report":
        slug = validate_project_slug(args.project_slug)
        report = analytics.generate_report(
            project_slug=slug,
            horizon=args.horizon,
            period_start=args.period_start,
            period_end=args.period_end,
        )
        return {"status": "ok", **report}

    content = ContentProductionEngine(store, guard)

    if args.command == "content-product-save":
        slug = validate_project_slug(args.project_slug)
        payload = _load_json_payload(store, slug, args.payload_json, args.payload_file)
        product = content.save_product_dossier(slug, payload)
        return {"status": "ok", "product": product}

    if args.command == "content-piece-create":
        slug = validate_project_slug(args.project_slug)
        payload = _load_json_payload(store, slug, args.payload_json, args.payload_file)
        piece = content.create_content_piece(slug, args.product_id, args.format, payload)
        return {"status": "ok", "piece": piece}

    if args.command == "content-media-register":
        slug = validate_project_slug(args.project_slug)
        checklist = _load_json_payload(store, slug, args.checklist_json, args.checklist_file)
        media = content.register_media_layer(
            project_slug=slug,
            piece_id=args.piece_id,
            layer=args.layer,
            scene_index=args.scene_index,
            relative_path=args.relative_path,
            checklist=checklist,
        )
        return {"status": "ok", "media": media}

    if args.command == "content-media-review":
        slug = validate_project_slug(args.project_slug)
        media = content.review_media_layer(
            project_slug=slug,
            piece_id=args.piece_id,
            media_id=args.media_id,
            decision=args.decision,
            reason=args.reason,
        )
        return {"status": "ok", "media": media}

    if args.command == "content-scene-unblock":
        slug = validate_project_slug(args.project_slug)
        scene = content.unblock_scene(
            project_slug=slug,
            piece_id=args.piece_id,
            scene_index=args.scene_index,
            operator_confirmed=args.operator_confirmed,
            reason=args.reason,
        )
        return {"status": "ok", "scene": scene}

    if args.command == "content-piece-transition":
        slug = validate_project_slug(args.project_slug)
        piece = content.transition_piece(
            project_slug=slug,
            piece_id=args.piece_id,
            decision=args.decision,
            reason=args.reason,
        )
        return {"status": "ok", "piece": piece}

    if args.command == "content-piece-export":
        slug = validate_project_slug(args.project_slug)
        exported = content.export_piece(slug, args.piece_id)
        return {"status": "ok", **exported}

    publishing = PublishingEngine(store, guard, content_engine=content)

    if args.command == "publish-schedule":
        slug = validate_project_slug(args.project_slug)
        item = publishing.schedule_publication(
            slug,
            piece_id=args.piece_id,
            channel=args.channel,
            target_account_id=args.account_id,
            scheduled_at=args.scheduled_at,
            anti_collision_minutes=args.anti_collision_minutes,
            strict_cadence=bool(args.strict_cadence),
        )
        return {"status": "ok", "item": item}

    if args.command == "publish-plan":
        slug = validate_project_slug(args.project_slug)
        item = publishing.generate_publish_plan(
            slug,
            queue_id=args.queue_id,
            idempotency_key=args.idempotency_key,
            hitl_approved=bool(args.hitl_approved),
            recipient=args.recipient,
            group_name=args.group_name,
            allow_paid_pre_publish=bool(args.allow_paid_pre_publish),
            operator_confirmed_paid_plan=bool(args.operator_confirmed_paid_plan),
        )
        return {"status": "ok", "item": item}

    if args.command == "publish-confirm":
        slug = validate_project_slug(args.project_slug)
        evidence = None
        if args.evidence_json is not None or args.evidence_file is not None:
            evidence = _load_json_payload(store, slug, args.evidence_json, args.evidence_file)
        item = publishing.confirm_publication(
            slug,
            queue_id=args.queue_id,
            status=args.status,
            evidence=evidence,
            reason=args.reason,
            automation_status=args.automation_status,
            native_ai_label_status=args.native_ai_label_status,
        )
        alerts = (item.get("evidence") or {}).get("alerts") or []
        result: dict[str, Any] = {"status": "ok", "item": item}
        if alerts:
            result["alerts"] = alerts
        return result

    if args.command == "publish-reschedule":
        slug = validate_project_slug(args.project_slug)
        item = publishing.reschedule_publication(
            slug,
            queue_id=args.queue_id,
            scheduled_at=args.scheduled_at,
            anti_collision_minutes=args.anti_collision_minutes,
            strict_cadence=bool(args.strict_cadence),
        )
        return {"status": "ok", "item": item}

    if args.command == "publish-cancel":
        slug = validate_project_slug(args.project_slug)
        item = publishing.cancel_publication(
            slug,
            queue_id=args.queue_id,
            reason=args.reason,
        )
        return {"status": "ok", "item": item}

    if args.command == "publish-export":
        slug = validate_project_slug(args.project_slug)
        exported = publishing.export_publishing_calendar(slug)
        return {"status": "ok", **exported}

    raise ValidationError(f"Subcomando desconhecido: {args.command}")


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada da CLI retornando código de saída determinístico."""
    parser = _build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
        if args.command == "doctor":
            report, exit_code = run_doctor(
                args.root_dir.resolve(),
                correlation_id=args.correlation_id,
            )
            print(json.dumps(report, ensure_ascii=False))
            return exit_code
        result = _dispatch(args)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except PromotionPipeError as exc:
        print(json.dumps(exc.to_dict(), ensure_ascii=False))
        return exc.exit_code
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1


if __name__ == "__main__":
    sys.exit(main())
