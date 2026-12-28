"""Interface CLI determinística do núcleo promotion_pipe com saída JSON."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Sequence

from automation.core.config import parse_workspace_mode, validate_project_slug
from automation.core.contracts import (
    ActionClass,
    ConnectorName,
    ExternalActionEnvelope,
    ProjectBinding,
    PromotionPipeError,
    ValidationError,
)
from automation.core.integrity import build_manifest, verify_integrity
from automation.core.media_inspect import VALID_ASSET_TYPES, VisualAssetManager
from automation.core.security_guard import DEFAULT_CONSENT_TTL_MINUTES, SecurityGuard
from automation.core.state_store import StateStore, resolve_confined_path
from automation.core.strategy_engine import VALID_DIMENSIONS, StrategyEngine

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
    p_vreg.add_argument("--relative-path", required=True)

    p_vrev = sub.add_parser("visual-asset-review", help="Aprova ou rejeita artefato visual gerado.")
    p_vrev.add_argument("--project-slug", required=True)
    p_vrev.add_argument("--asset-type", required=True, choices=list(VALID_ASSET_TYPES))
    p_vrev.add_argument("--decision", required=True, choices=["approved", "rejected"])
    p_vrev.add_argument("--reason", default="")

    p_trans = sub.add_parser("transition-active", help="Transiciona existing_readonly -> existing_active.")
    p_trans.add_argument("--project-slug", required=True)
    p_trans.add_argument("--operator-confirmed", action="store_true")

    return parser


def _load_json_payload(
    store: StateStore, project_slug: str, payload_json: str | None, payload_file: str | None
) -> dict[str, Any]:
    if payload_json is not None:
        raw_text = payload_json
    else:
        ws_dir = store.workspace_dir(project_slug)
        confined = resolve_confined_path(ws_dir, payload_file or "")
        if not confined.is_file():
            raise ValidationError(f"Arquivo de payload não encontrado no workspace: {payload_file}")
        raw_text = confined.read_text(encoding="utf-8")
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"JSON inválido no payload: {exc}") from exc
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

    if args.command == "verify-integrity":
        entries_count = len(
            [line for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()]
        )
        return {
            "status": "ok",
            "verified_files": entries_count,
            "manifest_path": str(manifest_path),
        }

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

    raise ValidationError(f"Subcomando desconhecido: {args.command}")


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada da CLI retornando código de saída determinístico."""
    parser = _build_parser()
    try:
        args = parser.parse_args(list(argv) if argv is not None else None)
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
