"""Motor determinístico de agendamento editorial e planos de publicação (Feature 6)."""

from __future__ import annotations

from datetime import datetime
import hashlib
import json
from pathlib import Path
from typing import Any, Literal
import uuid
from zoneinfo import ZoneInfo

from automation.core._publishing_store import PublishingStore
from automation.core.content_engine import (
    ContentProductionEngine,
    validate_comment_automation_contract,
)
from automation.core.contracts import (
    ActionClass,
    ConnectorName,
    DuplicateIdempotencyKeyError,
    ExternalActionEnvelope,
    HitlApprovalRequiredError,
    MissingEvidenceError,
    ReadOnlyModeError,
    ValidationError,
    WorkspaceMode,
)
from automation.core.security_guard import SecurityGuard
from automation.core.state_store import StateStore, resolve_confined_path

SAO_PAULO_TZ = ZoneInfo("America/Sao_Paulo")
VALID_CHANNELS = ("instagram", "facebook_cli", "threads", "whatsapp")
CHANNEL_FORMAT_MATRIX: dict[str, frozenset[str]] = {
    "instagram": frozenset({"reels_short", "carousel"}),
    "facebook_cli": frozenset({"reels_short", "carousel", "threads_post"}),
    "threads": frozenset({"threads_post", "carousel"}),
    "whatsapp": frozenset({"reels_short", "carousel", "threads_post"}),
}
CONNECTOR_BY_CHANNEL: dict[str, ConnectorName] = {
    "instagram": ConnectorName.INSTAGRAM,
    "facebook_cli": ConnectorName.FACEBOOK_CLI,
    "threads": ConnectorName.THREADS,
}
BINARY_BY_CHANNEL: dict[str, str] = {
    "instagram": "/opt/hatch/bin/instagram-cli",
    "facebook_cli": "/opt/hatch/bin/facebook-cli",
    "threads": "/opt/hatch/bin/threads-cli",
}
DEFAULT_ANTI_COLLISION_MINUTES = 15
VALID_AUTOMATION_STATUSES = ("active_verified", "pending_manual_action", "not_applicable")
VALID_NATIVE_AI_LABEL_STATUSES = (
    "present",
    "added_via_edit",
    "pending_manual_app",
    "not_applicable",
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


class PublishingEngine:
    """Orquestra agendamento editorial, integridade de mídia e planos HITL."""

    def __init__(
        self,
        store: StateStore,
        guard: SecurityGuard,
        *,
        content_engine: ContentProductionEngine | None = None,
    ) -> None:
        self.store = store
        self.guard = guard
        self.content = content_engine or ContentProductionEngine(store, guard)
        self.pub_store = PublishingStore(store)

    def _parse_sao_paulo_iso(self, scheduled_at: str) -> datetime:
        if not isinstance(scheduled_at, str) or not scheduled_at.strip():
            raise ValidationError(
                "Campo 'scheduled_at' deve ser uma string ISO-8601 com fuso America/Sao_Paulo (-03:00).",
                code="INVALID_TIMEZONE",
            )
        try:
            dt = datetime.fromisoformat(scheduled_at.strip())
        except ValueError as exc:
            raise ValidationError(
                f"Formato ISO-8601 inválido em 'scheduled_at': '{scheduled_at}'.",
                code="INVALID_TIMEZONE",
            ) from exc

        if dt.tzinfo is None or dt.utcoffset() is None:
            raise ValidationError(
                "Campo 'scheduled_at' exige fuso horário explícito America/Sao_Paulo (-03:00).",
                code="INVALID_TIMEZONE",
            )

        expected_offset = dt.astimezone(SAO_PAULO_TZ).utcoffset()
        if dt.utcoffset() != expected_offset:
            raise ValidationError(
                f"Fuso horário de '{scheduled_at}' deve corresponder a America/Sao_Paulo (-03:00).",
                code="INVALID_TIMEZONE",
            )
        return dt

    def _require_approved_piece(self, project_slug: str, piece_id: str) -> dict[str, Any]:
        approved_pieces = self.content.list_consumable_pieces(project_slug)
        for piece in approved_pieces:
            if piece["piece_id"] == piece_id:
                return piece
        raise ValidationError(
            f"Peça '{piece_id}' não está disponível para publicação (exige status 'approved' em list_consumable_pieces).",
            code="PIECE_NOT_APPROVED",
            details={"piece_id": piece_id},
        )

    def _verify_piece_media_on_disk(
        self, project_slug: str, piece: dict[str, Any]
    ) -> tuple[dict[str, str], list[str]]:
        ws_dir = self.store.workspace_dir(project_slug)
        layers = self.store.list_content_media_layers(project_slug, piece["piece_id"])
        approved_layers = [m for m in layers if m["status"] == "approved"]

        if piece["content_format"] == "reels_short":
            finals = [m for m in approved_layers if m["layer"] == "final_video"]
            if not finals:
                self.store.append_audit_log(
                    project_slug,
                    "MEDIA_INTEGRITY_FAILED",
                    {"piece_id": piece["piece_id"], "reason": "final_video aprovado ausente"},
                )
                raise ValidationError(
                    f"Peça reels_short '{piece['piece_id']}' não possui final_video aprovado.",
                    code="MEDIA_INTEGRITY_ERROR",
                )

        media_hashes: dict[str, str] = {}
        media_paths: list[str] = []
        for media in approved_layers:
            rel_path = str(media["relative_path"])
            try:
                resolved = resolve_confined_path(ws_dir, rel_path)
            except Exception as exc:
                self.store.append_audit_log(
                    project_slug,
                    "MEDIA_INTEGRITY_FAILED",
                    {"piece_id": piece["piece_id"], "relative_path": rel_path},
                )
                raise ValidationError(
                    f"Caminho de mídia fora do workspace confinado: '{rel_path}'.",
                    code="MEDIA_INTEGRITY_ERROR",
                ) from exc

            if not resolved.is_file():
                self.store.append_audit_log(
                    project_slug,
                    "MEDIA_INTEGRITY_FAILED",
                    {"piece_id": piece["piece_id"], "relative_path": rel_path, "reason": "missing"},
                )
                raise ValidationError(
                    f"Arquivo de mídia ausente em disco: '{rel_path}'.",
                    code="MEDIA_INTEGRITY_ERROR",
                )

            actual_sha = _sha256_file(resolved)
            if actual_sha != media["sha256"]:
                self.store.append_audit_log(
                    project_slug,
                    "MEDIA_INTEGRITY_FAILED",
                    {
                        "piece_id": piece["piece_id"],
                        "relative_path": rel_path,
                        "expected_sha256": media["sha256"],
                        "actual_sha256": actual_sha,
                    },
                )
                raise ValidationError(
                    f"Divergência de SHA-256 em disco para '{rel_path}'.",
                    code="MEDIA_INTEGRITY_ERROR",
                )

            media_hashes[media["media_id"]] = actual_sha
            media_paths.append(rel_path)

        return media_hashes, media_paths

    def _check_anti_collision(
        self,
        *,
        project_slug: str,
        channel: str,
        target_account_id: str,
        target_dt: datetime,
        anti_collision_minutes: int,
        exclude_queue_id: str | None = None,
    ) -> None:
        if anti_collision_minutes < 0:
            raise ValidationError("anti_collision_minutes deve ser >= 0.")
        active_items = self.pub_store.list_queue_items(
            project_slug,
            statuses=("scheduled", "planned"),
            channel=channel,
            target_account_id=target_account_id,
        )
        min_seconds = anti_collision_minutes * 60
        for item in active_items:
            if exclude_queue_id and item["queue_id"] == exclude_queue_id:
                continue
            existing_dt = datetime.fromisoformat(item["scheduled_at"])
            delta_sec = abs((target_dt - existing_dt).total_seconds())
            if delta_sec < min_seconds:
                raise ValidationError(
                    f"Colisão de horário detectada para ({project_slug}, {channel}, {target_account_id}) "
                    f"com '{item['queue_id']}' dentro da janela de {anti_collision_minutes} minutos.",
                    code="SCHEDULE_COLLISION",
                    details={"colliding_queue_id": item["queue_id"]},
                )

    def _evaluate_weekly_cadence(
        self,
        *,
        project_slug: str,
        channel: str,
        target_dt: datetime,
        strict_cadence: bool,
        exclude_queue_id: str | None = None,
    ) -> dict[str, Any] | None:
        versions = self.store.get_dimension_versions(project_slug, "editorial_and_goals")
        approved = versions.get("latest_approved")
        if not approved:
            return None
        cadence = approved["payload"].get("weekly_cadence", {})
        if not isinstance(cadence, dict) or channel not in cadence:
            return None
        raw_limit = cadence[channel]
        if isinstance(raw_limit, bool) or not isinstance(raw_limit, (int, float)):
            return None
        weekly_limit = int(raw_limit)
        target_week = target_dt.astimezone(SAO_PAULO_TZ).strftime("%G-W%V")

        existing = self.pub_store.list_queue_items(
            project_slug,
            statuses=("scheduled", "planned", "published", "manual_confirmed"),
            channel=channel,
        )
        week_count = 0
        for item in existing:
            if exclude_queue_id and item["queue_id"] == exclude_queue_id:
                continue
            item_week = datetime.fromisoformat(item["scheduled_at"]).astimezone(SAO_PAULO_TZ).strftime("%G-W%V")
            if item_week == target_week:
                week_count += 1

        projected = week_count + 1
        if projected > weekly_limit:
            warning = {
                "channel": channel,
                "iso_week": target_week,
                "weekly_limit": weekly_limit,
                "projected_count": projected,
                "message": (
                    f"Cadência semanal de '{channel}' na semana {target_week} excedida "
                    f"({projected} > {weekly_limit})."
                ),
            }
            if strict_cadence:
                raise ValidationError(warning["message"], code="CADENCE_EXCEEDED", details=warning)
            return warning
        return None

    def schedule_publication(
        self,
        project_slug: str,
        *,
        piece_id: str,
        channel: str,
        target_account_id: str,
        scheduled_at: str,
        anti_collision_minutes: int = DEFAULT_ANTI_COLLISION_MINUTES,
        strict_cadence: bool = False,
    ) -> dict[str, Any]:
        if channel not in VALID_CHANNELS:
            raise ValidationError(f"Canal inválido: '{channel}'. Permitidos: {VALID_CHANNELS}.")
        if not target_account_id or not target_account_id.strip():
            raise ValidationError("target_account_id é obrigatório.")

        piece = self._require_approved_piece(project_slug, piece_id)
        if piece["content_format"] == "reels_short":
            validate_comment_automation_contract(piece.get("payload") or {})
        allowed_formats = CHANNEL_FORMAT_MATRIX[channel]
        if piece["content_format"] not in allowed_formats:
            raise ValidationError(
                f"Formato '{piece['content_format']}' incompatível com canal '{channel}'.",
                code="INCOMPATIBLE_CHANNEL_FORMAT",
            )

        target_dt = self._parse_sao_paulo_iso(scheduled_at)
        media_hashes, _paths = self._verify_piece_media_on_disk(project_slug, piece)
        self._check_anti_collision(
            project_slug=project_slug,
            channel=channel,
            target_account_id=target_account_id.strip(),
            target_dt=target_dt,
            anti_collision_minutes=anti_collision_minutes,
        )
        cadence_warning = self._evaluate_weekly_cadence(
            project_slug=project_slug,
            channel=channel,
            target_dt=target_dt,
            strict_cadence=strict_cadence,
        )

        queue_id = f"pub_{uuid.uuid4().hex[:10]}"
        item = self.pub_store.create_queue_item(
            project_slug=project_slug,
            queue_id=queue_id,
            piece_id=piece_id,
            content_format=piece["content_format"],
            channel=channel,
            target_account_id=target_account_id.strip(),
            scheduled_at=target_dt.isoformat(),
            media_hashes=media_hashes,
            cadence_warning=cadence_warning,
        )
        self.store.append_audit_log(
            project_slug,
            "PUBLISH_SCHEDULED",
            {
                "queue_id": queue_id,
                "piece_id": piece_id,
                "channel": channel,
                "target_account_id": target_account_id.strip(),
                "scheduled_at": target_dt.isoformat(),
            },
        )
        return item

    def _build_native_command_hint(
        self,
        *,
        channel: str,
        account_id: str,
        piece: dict[str, Any],
        media_paths: list[str],
        scheduled_at: str,
    ) -> str:
        binary = BINARY_BY_CHANNEL[channel]
        if channel == "instagram":
            media_arg = f" --media {media_paths[0]}" if media_paths else ""
            return (
                f"{binary} --account-id {account_id} post-feed"
                f"{media_arg} --publish-at {scheduled_at}"
            )
        if channel == "facebook_cli":
            action = "post-reel" if piece["content_format"] == "reels_short" else "post-feed"
            media_arg = f" --media {media_paths[0]}" if media_paths else ""
            return (
                f"{binary} --account-id {account_id} {action}"
                f"{media_arg} --publish-at {scheduled_at}"
            )
        # threads: sem agendamento nativo em muse-runtime.md
        media_arg = f" --media {media_paths[0]}" if media_paths else ""
        return f"{binary} --account-id {account_id} post{media_arg}"

    def _resolve_validated_link(self, project_slug: str, piece: dict[str, Any]) -> str:
        cf_endpoint = self.store.get_published_endpoint(project_slug, "cloudflare_pages")
        if cf_endpoint and (cf_endpoint.get("url") or cf_endpoint.get("endpoint_url")):
            return str(cf_endpoint.get("url") or cf_endpoint.get("endpoint_url"))
        dossier = self.store.get_product_dossier(project_slug, piece["product_id"])
        if dossier and dossier.get("affiliate_url"):
            return str(dossier["affiliate_url"])
        return ""

    def _build_post_publish_instructions(self, piece: dict[str, Any]) -> dict[str, Any]:
        payload = piece.get("payload") if isinstance(piece.get("payload"), dict) else {}
        ca = payload.get("comment_automation")
        if isinstance(ca, dict):
            automation_block: dict[str, Any] = {
                "status": "required",
                "provider": ca.get("provider", "manychat_free"),
                "activation_mode": ca.get("activation_mode", "post_publish_specific_reel"),
                "keyword": ca.get("keyword", ""),
                "target_url": ca.get("target_url", ""),
                "steps": [
                    "Vincular a automação gratuita ao Reel específico recém-publicado.",
                    f"Testar o gatilho comentando a palavra-chave '{ca.get('keyword', '')}' e confirmar envio da DM com identificação de publicidade.",
                    "Reportar o estado final e a evidência via publish-confirm (--automation-status active_verified ou pending_manual_action).",
                ],
            }
        else:
            automation_block = {"status": "not_applicable"}

        return {
            "native_ai_label_check": {
                "action": "verify_and_ensure_native_ai_label",
                "republish_allowed": False,
                "steps": [
                    "Logo após publicar o Reel no Instagram, abrir o post no aplicativo e conferir se o rótulo nativo de IA apareceu.",
                    "Se não aparecer, tentar adicionar o rótulo nativo de IA pela edição do post, se a opção estiver disponível.",
                    "Se a opção não estiver disponível na edição, alertar imediatamente o operador com o caminho no aplicativo (Perfil -> Reel -> Menu '...' -> Editar -> Rótulo de IA), sem republicar o vídeo.",
                ],
            },
            "comment_automation_activation": automation_block,
        }

    def generate_publish_plan(
        self,
        project_slug: str,
        *,
        queue_id: str,
        idempotency_key: str,
        hitl_approved: bool,
        recipient: str | None = None,
        group_name: str | None = None,
        allow_paid_pre_publish: bool = False,
        operator_confirmed_paid_plan: bool = False,
    ) -> dict[str, Any]:
        item = self.pub_store.get_queue_item(project_slug, queue_id)
        if item is None:
            raise ValidationError(f"Item de publicação '{queue_id}' não encontrado.")
        if item["status"] != "scheduled":
            raise ValidationError(
                f"Plano só pode ser gerado para item em status 'scheduled' (atual: '{item['status']}').",
                code="INVALID_QUEUE_TRANSITION",
            )
        if not idempotency_key or not idempotency_key.strip():
            raise ValidationError(
                "idempotency_key é obrigatória.",
                code="MISSING_IDEMPOTENCY_KEY",
                invariant="RN-SEC-05",
            )
        clean_idem = idempotency_key.strip()

        piece = self._require_approved_piece(project_slug, item["piece_id"])
        if piece["content_format"] == "reels_short":
            ca = validate_comment_automation_contract(piece.get("payload") or {})
            if ca is not None and ca.get("activation_mode") == "pre_publish":
                if allow_paid_pre_publish is not True or operator_confirmed_paid_plan is not True:
                    raise ValidationError(
                        "[publish-plan] Modo 'pre_publish' pago exige --allow-paid-pre-publish e --operator-confirmed-paid-plan."
                    )
        media_hashes, media_paths = self._verify_piece_media_on_disk(project_slug, piece)
        evidences = [f"piece:{piece['piece_id']}", *(f"media:{sha}" for sha in media_hashes.values())]

        channel = item["channel"]
        if channel in CONNECTOR_BY_CHANNEL:
            # Verifica histórico de reagendamento antes do SecurityGuard
            if self.pub_store.is_idempotency_key_used(project_slug, clean_idem):
                raise DuplicateIdempotencyKeyError(
                    f"idempotency_key '{clean_idem}' já utilizada no projeto '{project_slug}'.",
                    details={"idempotency_key": clean_idem},
                )
            envelope = ExternalActionEnvelope(
                action_id=f"pubplan_{uuid.uuid4().hex[:8]}",
                project_slug=project_slug,
                action_class=ActionClass.SENSITIVE_WRITE,
                connector=CONNECTOR_BY_CHANNEL[channel],
                target_account_id=item["target_account_id"],
                evidence_ids=tuple(evidences),
                hitl_approved=hitl_approved,
                idempotency_key=clean_idem,
            )
            self.guard.validate_external_action(envelope)
            plan: dict[str, Any] = {
                "connector": channel,
                "connector_binary": BINARY_BY_CHANNEL[channel],
                "account_id": item["target_account_id"],
                "piece_id": piece["piece_id"],
                "content_format": piece["content_format"],
                "scheduled_at": item["scheduled_at"],
                "media_paths": media_paths,
                "media_hashes": media_hashes,
                "hitl_required": True,
                "command_hint": self._build_native_command_hint(
                    channel=channel,
                    account_id=item["target_account_id"],
                    piece=piece,
                    media_paths=media_paths,
                    scheduled_at=item["scheduled_at"],
                ),
            }
            if channel == "instagram" and piece["content_format"] == "reels_short":
                plan["post_publish_instructions"] = self._build_post_publish_instructions(piece)
        else:
            # Canal whatsapp: sensitive_write guiado via navegador do Meta Muse
            binding = self.store.load_binding(project_slug)
            if binding.mode == WorkspaceMode.EXISTING_READONLY:
                raise ReadOnlyModeError(
                    f"Projeto '{project_slug}' está em modo existing_readonly; mutações externas estão bloqueadas."
                )
            if not evidences:
                raise MissingEvidenceError("Plano WhatsApp exige evidence_ids não vazio.")
            if self.pub_store.is_idempotency_key_used(project_slug, clean_idem):
                raise DuplicateIdempotencyKeyError(
                    f"idempotency_key '{clean_idem}' já utilizada no projeto '{project_slug}'.",
                    details={"idempotency_key": clean_idem},
                )
            if not hitl_approved:
                raise HitlApprovalRequiredError(
                    "Plano WhatsApp (sensitive_write) exige aprovação humana (hitl_approved=True)."
                )
            target_dest = (group_name or recipient or "").strip()
            if not target_dest:
                raise ValidationError(
                    "Canal 'whatsapp' exige --recipient ou --group-name para gerar o pacote de navegador."
                )

            validated_link = self._resolve_validated_link(project_slug, piece)
            raw_caption = piece.get("payload", {}).get("caption")
            if isinstance(raw_caption, dict):
                caption = str(raw_caption.get("text") or "")
            else:
                caption = str(raw_caption or piece.get("payload", {}).get("title", ""))
            message_text = f"{caption}\n\n{validated_link}".strip()
            plan = {
                "connector": "whatsapp",
                "execution_mode": "muse_browser_whatsapp_web",
                "hitl_required": True,
                "target_destination": target_dest,
                "message_text": message_text,
                "validated_link": validated_link,
                "media_paths": media_paths,
                "media_hashes": media_hashes,
                "browser_steps": [
                    "Abrir WhatsApp Web no navegador do Meta Muse e confirmar sessão autenticada.",
                    f"Selecionar conversa/grupo '{target_dest}'.",
                    "Anexar mídia confinada (se aplicável) e colar a mensagem formatada com link validado.",
                    "Confirmar envio após revisão humana HITL e registrar comprovante via publish-confirm.",
                ],
                "fallback_status": "manual_confirmed",
                "fallback_instructions": (
                    "Se a sessão do WhatsApp Web não estiver autenticada no navegador, realizar o envio manual "
                    "e confirmar com publish-confirm --status manual_confirmed."
                ),
            }

        planned = self.pub_store.mark_planned(
            project_slug=project_slug,
            queue_id=queue_id,
            idempotency_key=clean_idem,
            plan=plan,
        )
        self.store.append_audit_log(
            project_slug,
            "PUBLISH_PLANNED",
            {"queue_id": queue_id, "channel": channel, "idempotency_key": clean_idem},
        )
        return planned

    def _resolve_substate_value(
        self,
        *,
        field_name: str,
        cli_value: str | None,
        evidence: dict[str, Any] | None,
        allowed: tuple[str, ...],
    ) -> str | None:
        ev_value = evidence.get(field_name) if isinstance(evidence, dict) else None
        if cli_value is not None and cli_value not in allowed:
            raise ValidationError(
                f"[{field_name}] Valor inválido '{cli_value}'. Válidos: {', '.join(allowed)}."
            )
        if ev_value is not None:
            if not isinstance(ev_value, str) or ev_value not in allowed:
                raise ValidationError(
                    f"[evidence.{field_name}] Valor inválido '{ev_value}'. Válidos: {', '.join(allowed)}."
                )
        if cli_value is not None and ev_value is not None and cli_value != ev_value:
            raise ValidationError(
                f"[{field_name}] Conflito entre flag CLI ('{cli_value}') e evidence_json ('{ev_value}')."
            )
        return cli_value if cli_value is not None else ev_value

    def confirm_publication(
        self,
        project_slug: str,
        *,
        queue_id: str,
        status: Literal["published", "manual_confirmed", "failed"],
        evidence: dict[str, Any] | None = None,
        reason: str | None = None,
        automation_status: str | None = None,
        native_ai_label_status: str | None = None,
    ) -> dict[str, Any]:
        item = self.pub_store.get_queue_item(project_slug, queue_id)
        if item is None:
            raise ValidationError(f"Item de publicação '{queue_id}' não encontrado.")
        if item["status"] != "planned":
            raise ValidationError(
                f"Confirmação permitida apenas a partir de 'planned' (atual: '{item['status']}').",
                code="INVALID_QUEUE_TRANSITION",
            )
        # Trava 1: validar evidência obrigatória ANTES de injetar sub-estados e alerts
        if status in ("published", "manual_confirmed"):
            if not isinstance(evidence, dict) or not evidence:
                raise MissingEvidenceError(
                    f"Status '{status}' exige objeto de evidência não vazio (ID/URL/comprovante)."
                )
            failure_reason = None
        elif status == "failed":
            if not reason or not reason.strip():
                raise ValidationError("Status 'failed' exige --reason não vazio.")
            failure_reason = reason.strip()
        else:
            raise ValidationError(f"Status de confirmação inválido: '{status}'.")

        explicit_auto = self._resolve_substate_value(
            field_name="automation_status",
            cli_value=automation_status,
            evidence=evidence,
            allowed=VALID_AUTOMATION_STATUSES,
        )
        explicit_ai = self._resolve_substate_value(
            field_name="native_ai_label_status",
            cli_value=native_ai_label_status,
            evidence=evidence,
            allowed=VALID_NATIVE_AI_LABEL_STATUSES,
        )

        alerts: list[dict[str, str]] = []
        if status != "published":
            # Trava 3: para failed / manual_confirmed, omitidos -> not_applicable e sem alertas
            resolved_auto = explicit_auto or "not_applicable"
            resolved_ai = explicit_ai or "not_applicable"
        else:
            piece = self.store.get_content_piece(project_slug, item["piece_id"])
            has_contract = bool(
                piece
                and isinstance(piece.get("payload"), dict)
                and piece["payload"].get("comment_automation") is not None
            )
            if item["channel"] == "instagram" and item["content_format"] == "reels_short":
                resolved_ai = explicit_ai or "pending_manual_app"
                resolved_auto = explicit_auto or (
                    "pending_manual_action" if has_contract else "not_applicable"
                )
            else:
                resolved_ai = explicit_ai or "not_applicable"
                resolved_auto = explicit_auto or "not_applicable"

            if resolved_auto == "pending_manual_action":
                alerts.append(
                    {
                        "code": "POST_PUBLISH_AUTOMATION_PENDING",
                        "severity": "warning",
                        "message": "Automação gratuita de comentário para DM pendente de ativação no Reel publicado.",
                        "action_required": "Vincular a automação gratuita ao Reel publicado, testar a palavra-chave e atualizar confirmação.",
                    }
                )
            if resolved_ai == "pending_manual_app":
                alerts.append(
                    {
                        "code": "POST_PUBLISH_NATIVE_AI_LABEL_PENDING",
                        "severity": "warning",
                        "message": "Rótulo nativo de IA do Instagram pendente de verificação ou adição manual no aplicativo.",
                        "action_required": "Abrir o Reel no app do Instagram -> Editar -> Adicionar rótulo de IA (sem republicar o vídeo).",
                    }
                )

        enriched_evidence = dict(evidence) if isinstance(evidence, dict) else {}
        enriched_evidence["automation_status"] = resolved_auto
        enriched_evidence["native_ai_label_status"] = resolved_ai
        enriched_evidence["alerts"] = alerts

        confirmed = self.pub_store.confirm_queue_item(
            project_slug=project_slug,
            queue_id=queue_id,
            status=status,
            evidence=enriched_evidence,
            failure_reason=failure_reason,
        )
        self.store.append_audit_log(
            project_slug,
            "PUBLISH_CONFIRMED",
            {
                "queue_id": queue_id,
                "status": status,
                "reason": failure_reason,
                "automation_status": resolved_auto,
                "native_ai_label_status": resolved_ai,
                "alerts": alerts,
            },
        )
        return confirmed

    def cancel_publication(
        self,
        project_slug: str,
        *,
        queue_id: str,
        reason: str,
    ) -> dict[str, Any]:
        item = self.pub_store.get_queue_item(project_slug, queue_id)
        if item is None:
            raise ValidationError(f"Item de publicação '{queue_id}' não encontrado.")
        if item["status"] not in ("scheduled", "planned"):
            raise ValidationError(
                f"Cancelamento permitido apenas para 'scheduled' ou 'planned' (atual: '{item['status']}').",
                code="INVALID_QUEUE_TRANSITION",
            )
        if not reason or not reason.strip():
            raise ValidationError("Cancelamento exige --reason não vazio.")

        canceled = self.pub_store.cancel_queue_item(
            project_slug=project_slug,
            queue_id=queue_id,
            reason=reason.strip(),
        )
        self.store.append_audit_log(
            project_slug,
            "PUBLISH_CANCELED",
            {"queue_id": queue_id, "reason": reason.strip()},
        )
        return canceled

    def reschedule_publication(
        self,
        project_slug: str,
        *,
        queue_id: str,
        scheduled_at: str,
        anti_collision_minutes: int = DEFAULT_ANTI_COLLISION_MINUTES,
        strict_cadence: bool = False,
    ) -> dict[str, Any]:
        item = self.pub_store.get_queue_item(project_slug, queue_id)
        if item is None:
            raise ValidationError(f"Item de publicação '{queue_id}' não encontrado.")
        if item["status"] not in ("failed", "canceled"):
            raise ValidationError(
                f"Reagendamento permitido apenas para 'failed' ou 'canceled' (atual: '{item['status']}').",
                code="INVALID_QUEUE_TRANSITION",
            )

        target_dt = self._parse_sao_paulo_iso(scheduled_at)
        piece = self._require_approved_piece(project_slug, item["piece_id"])
        self._verify_piece_media_on_disk(project_slug, piece)
        self._check_anti_collision(
            project_slug=project_slug,
            channel=item["channel"],
            target_account_id=item["target_account_id"],
            target_dt=target_dt,
            anti_collision_minutes=anti_collision_minutes,
            exclude_queue_id=queue_id,
        )
        cadence_warning = self._evaluate_weekly_cadence(
            project_slug=project_slug,
            channel=item["channel"],
            target_dt=target_dt,
            strict_cadence=strict_cadence,
            exclude_queue_id=queue_id,
        )

        rescheduled = self.pub_store.reschedule_queue_item(
            project_slug=project_slug,
            queue_id=queue_id,
            scheduled_at=target_dt.isoformat(),
            cadence_warning=cadence_warning,
        )
        self.store.append_audit_log(
            project_slug,
            "PUBLISH_RESCHEDULED",
            {"queue_id": queue_id, "scheduled_at": target_dt.isoformat()},
        )
        return rescheduled

    def export_publishing_calendar(self, project_slug: str) -> dict[str, str]:
        self.store.load_binding(project_slug)
        items = self.pub_store.list_queue_items(project_slug)
        ws_dir = self.store.workspace_dir(project_slug)
        export_dir = resolve_confined_path(ws_dir, "exports/publishing")
        export_dir.mkdir(parents=True, exist_ok=True)

        json_path = resolve_confined_path(export_dir, "calendar.json")
        md_path = resolve_confined_path(export_dir, "calendar.md")

        counts_by_status: dict[str, int] = {}
        pending_post_publish_alerts: list[dict[str, Any]] = []
        enriched_items: list[dict[str, Any]] = []
        for item in items:
            st = item["status"]
            counts_by_status[st] = counts_by_status.get(st, 0) + 1
            ev = item.get("evidence") if isinstance(item.get("evidence"), dict) else {}
            auto_st = str(ev.get("automation_status") or "not_applicable")
            ai_st = str(ev.get("native_ai_label_status") or "not_applicable")
            item_alerts = ev.get("alerts") if isinstance(ev.get("alerts"), list) else []
            item_copy = dict(item)
            item_copy["automation_status"] = auto_st
            item_copy["native_ai_label_status"] = ai_st
            item_copy["alerts"] = item_alerts
            enriched_items.append(item_copy)
            if st == "published" and item_alerts:
                pending_post_publish_alerts.append(
                    {
                        "queue_id": item["queue_id"],
                        "piece_id": item["piece_id"],
                        "channel": item["channel"],
                        "automation_status": auto_st,
                        "native_ai_label_status": ai_st,
                        "alerts": item_alerts,
                    }
                )

        payload = {
            "project_slug": project_slug,
            "timezone": "America/Sao_Paulo",
            "total_items": len(items),
            "counts_by_status": counts_by_status,
            "pending_post_publish_alerts": pending_post_publish_alerts,
            "items": enriched_items,
        }
        json_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        md_lines = [
            f"# Calendário Editorial e Fila de Publicação — {project_slug}",
            f"- **Fuso horário**: America/Sao_Paulo (-03:00)",
            f"- **Total de itens**: {len(items)}",
            f"- **Alertas pós-publicação pendentes**: {len(pending_post_publish_alerts)}",
            "",
            "| Queue ID | Horário (`America/Sao_Paulo`) | Canal | Conta | Peça | Status | Automação | Rótulo IA |",
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
        ]
        for item in enriched_items:
            md_lines.append(
                f"| {item['queue_id']} | {item['scheduled_at']} | {item['channel']} | "
                f"{item['target_account_id']} | {item['piece_id']} | {item['status']} | "
                f"{item['automation_status']} | {item['native_ai_label_status']} |"
            )
        if pending_post_publish_alerts:
            md_lines.extend(["", "## Alertas Pós-Publicação Pendentes"])
            for entry in pending_post_publish_alerts:
                for alert in entry["alerts"]:
                    md_lines.append(
                        f"- **{entry['queue_id']}** (`{alert['code']}`): {alert['message']} — {alert['action_required']}"
                    )
        md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8", newline="\n")

        return {
            "json_path": str(json_path),
            "markdown_path": str(md_path),
        }
