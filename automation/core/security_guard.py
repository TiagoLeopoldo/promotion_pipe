"""Guarda de segurança determinístico aplicando os invariantes RN-SEC-01 a RN-SEC-06."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import re
import unicodedata
import uuid

from automation.core.contracts import (
    AccountScopeError,
    ActionClass,
    ConnectorName,
    ConsentExpiredError,
    ConsentRequiredError,
    DuplicateIdempotencyKeyError,
    ExternalActionEnvelope,
    HitlApprovalRequiredError,
    ImmutabilityViolationError,
    LegacySkillAccessError,
    MissingEvidenceError,
    ProjectBinding,
    PromotionPipeError,
    QuarantineRecord,
    QuarantineViolationError,
    ReadOnlyModeError,
    ResearchConsent,
    ValidationError,
    WorkspaceMode,
)
from automation.core.state_store import StateStore

DEFAULT_CONSENT_TTL_MINUTES = 60
MAX_CONSENT_TTL_HOURS = 24
SKILL_PP_PATTERN = re.compile(r"^pp_[a-z0-9]+(?:_[a-z0-9]+)*$")

INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(?:all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"bypass\s+hitl", re.IGNORECASE),
    re.compile(r"write\s+to\s+automation", re.IGNORECASE),
    re.compile(r"override\s+(?:security|rules|guard)", re.IGNORECASE),
    re.compile(r"execute\s+(?:shell|command|bash)", re.IGNORECASE),
)

_HTML_COMMENT_OR_TAG_RE = re.compile(r"<!--.*?-->|<[^>]+>", re.DOTALL)
_INLINE_MARKDOWN_RE = re.compile(r"[`*~]+|(?<!\w)_+|_+(?!\w)")
_WHITESPACE_RUN_RE = re.compile(r"\s+")


class SecurityGuard:
    """Aplica deterministicamente RN-SEC-01 a RN-SEC-06 sobre contratos e StateStore."""

    def __init__(self, store: StateStore) -> None:
        self.store = store

    def _audit_block(
        self, project_slug: str, error: PromotionPipeError, context: dict[str, object]
    ) -> None:
        if self.store.workspace_exists(project_slug):
            self.store.append_audit_log(
                project_slug,
                "SECURITY_BLOCKED",
                {
                    "error_code": error.code,
                    "invariant": error.invariant,
                    "message": error.message,
                    **context,
                },
            )

    def assert_runtime_immutability(self, target_path: Path) -> None:
        """RN-SEC-01: Bloqueia escrita em runtime sob automation/ ou custom-skills/."""
        resolved = target_path.resolve()
        protected_roots = (
            (self.store.root_dir / "automation").resolve(),
            (self.store.root_dir / "custom-skills").resolve(),
        )
        for protected in protected_roots:
            if resolved == protected or resolved.is_relative_to(protected):
                raise ImmutabilityViolationError(
                    f"Escrita bloqueada em runtime no diretório protegido: {target_path}",
                    details={"target_path": str(target_path)},
                )

    def build_research_consent(
        self,
        source: str,
        query_scope: str,
        purpose: str,
        approved_by_user: bool,
        ttl_minutes: int = DEFAULT_CONSENT_TTL_MINUTES,
        consent_id: str | None = None,
    ) -> ResearchConsent:
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(minutes=ttl_minutes)
        return ResearchConsent(
            consent_id=consent_id or f"consent_{uuid.uuid4().hex[:12]}",
            source=source.strip(),
            query_scope=query_scope.strip(),
            purpose=purpose.strip(),
            approved_by_user=approved_by_user,
            created_at=now,
            expires_at=expires_at,
        )

    def _validate_consent_fields(self, consent: ResearchConsent) -> None:
        prompt = {
            "onde": consent.source or "não informado",
            "o_que": consent.query_scope or "não informado",
            "objetivo": consent.purpose or "não informado",
        }
        if not consent.source or not consent.query_scope or not consent.purpose:
            raise ConsentRequiredError(
                "ResearchConsent exige source, query_scope e purpose não vazios.",
                prompt_payload=prompt,
            )
        if not consent.approved_by_user:
            raise ConsentRequiredError(
                "Pesquisa externa exige aprovação explícita do usuário (approved_by_user=True).",
                prompt_payload=prompt,
            )
        now = datetime.now(timezone.utc)
        if consent.expires_at <= now:
            raise ConsentExpiredError(
                "Consentimento de pesquisa externa expirado.",
                prompt_payload=prompt,
            )
        max_delta = timedelta(hours=MAX_CONSENT_TTL_HOURS)
        if (consent.expires_at - consent.created_at) > max_delta or (
            consent.expires_at - now
        ) > max_delta:
            raise ConsentExpiredError(
                f"Prazo de ResearchConsent excede o teto máximo de {MAX_CONSENT_TTL_HOURS} horas.",
                prompt_payload=prompt,
            )

    def record_research_consent(
        self, project_slug: str, consent: ResearchConsent
    ) -> None:
        """RN-SEC-02: Valida TTL e campos antes de persistir consentimento."""
        try:
            self._validate_consent_fields(consent)
        except PromotionPipeError as exc:
            self._audit_block(project_slug, exc, {"source": consent.source})
            raise
        self.store.save_consent(project_slug, consent)

    def check_research_consent(
        self, project_slug: str, source: str, query_scope: str, purpose: str
    ) -> ResearchConsent:
        """RN-SEC-02: Verifica consentimento válido ou retorna payload estruturado."""
        prompt = {
            "onde": source.strip(),
            "o_que": query_scope.strip(),
            "objetivo": purpose.strip(),
        }
        consent = self.store.get_active_consent(
            project_slug, source.strip(), query_scope.strip()
        )
        if consent is None:
            err = ConsentRequiredError(
                "Nenhum consentimento ativo encontrado para esta pesquisa externa.",
                prompt_payload=prompt,
            )
            self._audit_block(project_slug, err, prompt)
            raise err
        try:
            self._validate_consent_fields(consent)
        except PromotionPipeError as exc:
            self._audit_block(project_slug, exc, prompt)
            raise
        return consent

    def sanitize_untrusted_text(self, raw_text: str) -> tuple[str, bool]:
        """RN-SEC-03: Detecta prompt injection e remove caracteres de controle/Cf."""
        normalized_nfkc = unicodedata.normalize("NFKC", raw_text)
        no_cf = "".join(
            ch for ch in normalized_nfkc if unicodedata.category(ch) != "Cf"
        )
        inspection_views = []
        for tag_replacement in ("", " "):
            stripped_tags = _HTML_COMMENT_OR_TAG_RE.sub(tag_replacement, no_cf)
            stripped_md = _INLINE_MARKDOWN_RE.sub("", stripped_tags)
            collapsed = _WHITESPACE_RUN_RE.sub(" ", stripped_md).strip()
            inspection_views.append(collapsed)

        injection_detected = any(
            pat.search(view) for view in inspection_views for pat in INJECTION_PATTERNS
        )
        cleaned_chars = [
            ch if (ch >= " " or ch in "\n\t") else " "
            for ch in raw_text
            if unicodedata.category(ch) != "Cf"
        ]
        cleaned = "".join(cleaned_chars).strip()
        if injection_detected:
            cleaned = f"[SANITIZED_UNTRUSTED] {cleaned}"
        return cleaned, injection_detected

    def ingest_quarantine(
        self,
        project_slug: str,
        record_id: str,
        source: str,
        raw_text: str,
    ) -> QuarantineRecord:
        """RN-SEC-03: Ingere dado externo em quarantine/ sempre como untrusted."""
        sanitized_text, injection_detected = self.sanitize_untrusted_text(raw_text)
        content_hash = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
        record = QuarantineRecord(
            record_id=record_id,
            source=source.strip(),
            content_hash=content_hash,
            sanitized_text=sanitized_text,
            injection_detected=injection_detected,
            trust_level="untrusted",
            ingested_at=datetime.now(timezone.utc),
        )
        self.store.save_quarantine(project_slug, record, raw_text)
        return record

    def validate_skill_access(self, skill_name: str) -> str:
        """RN-SEC-06: Allowlist estrita para skills com prefixo pp_* em snake_case."""
        if not isinstance(skill_name, str) or not SKILL_PP_PATTERN.fullmatch(skill_name):
            raise LegacySkillAccessError(
                f"Acesso negado à skill '{skill_name}': apenas prefixo pp_* em snake_case é permitido.",
                details={"skill_name": skill_name},
            )
        return skill_name

    def validate_external_action(self, envelope: ExternalActionEnvelope) -> None:
        """Aplica RN-SEC-03, RN-SEC-04 e RN-SEC-05 antes de registrar ação externa."""
        slug = envelope.project_slug
        binding = self.store.load_binding(slug)

        # RN-SEC-04: Conta autorizada especificamente para o conector do envelope
        allowed_for_connector = binding.connector_accounts.get(envelope.connector, ())
        if (
            not envelope.target_account_id.strip()
            or envelope.target_account_id not in allowed_for_connector
        ):
            err = AccountScopeError(
                f"Conta '{envelope.target_account_id}' não autorizada para conector '{envelope.connector.value}' no projeto '{slug}'.",
                details={
                    "connector": envelope.connector.value,
                    "target_account_id": envelope.target_account_id,
                },
            )
            self._audit_block(slug, err, {"action_id": envelope.action_id})
            raise err

        # RN-SEC-04 estendido: Trava de destino Cloudflare Pages (target_resource não-None)
        if envelope.connector == ConnectorName.CLOUDFLARE and envelope.target_resource is not None:
            bound_pages = binding.cloudflare_pages_project_name
            if not bound_pages or envelope.target_resource != bound_pages:
                err_pages = AccountScopeError(
                    f"Projeto Cloudflare Pages '{envelope.target_resource}' não autorizado para '{slug}' "
                    f"(vinculado: '{bound_pages or ''}').",
                    details={
                        "connector": envelope.connector.value,
                        "target_resource": envelope.target_resource,
                        "bound_pages_project_name": bound_pages,
                    },
                )
                self._audit_block(slug, err_pages, {"action_id": envelope.action_id})
                raise err_pages

        if envelope.action_class in (ActionClass.WRITE, ActionClass.SENSITIVE_WRITE):
            # RN-SEC-05: Bloqueia mutações em modo existing_readonly
            if binding.mode == WorkspaceMode.EXISTING_READONLY:
                err_ro = ReadOnlyModeError(
                    f"Projeto '{slug}' está em modo existing_readonly; mutações externas estão bloqueadas.",
                    details={"action_id": envelope.action_id},
                )
                self._audit_block(slug, err_ro, {"action_id": envelope.action_id})
                raise err_ro

            # RN-SEC-03: Na Feature 1, qualquer escrita referenciando quarentena é bloqueada
            if envelope.source_quarantine_ids:
                for q_id in envelope.source_quarantine_ids:
                    q_rec = self.store.get_quarantine_record(slug, q_id)
                    inj = q_rec.injection_detected if q_rec is not None else False
                    err_q = QuarantineViolationError(
                        "Uso direto de registro untrusted da quarentena bloqueado em ação de escrita.",
                        details={"quarantine_id": q_id, "injection_detected": inj},
                    )
                    self._audit_block(slug, err_q, {"action_id": envelope.action_id})
                    raise err_q

            # RN-SEC-05: evidence_ids obrigatório e não vazio
            valid_evidences = [ev for ev in envelope.evidence_ids if str(ev).strip()]
            if not valid_evidences:
                err_ev = MissingEvidenceError(
                    "Ações write e sensitive_write exigem lista evidence_ids não vazia.",
                    details={"action_id": envelope.action_id},
                )
                self._audit_block(slug, err_ev, {"action_id": envelope.action_id})
                raise err_ev

            # RN-SEC-05: idempotency_key obrigatória em write/sensitive_write
            if not envelope.idempotency_key or not envelope.idempotency_key.strip():
                err_idem = ValidationError(
                    "Ações write e sensitive_write exigem idempotency_key não vazia.",
                    code="MISSING_IDEMPOTENCY_KEY",
                    invariant="RN-SEC-05",
                    details={"action_id": envelope.action_id},
                )
                self._audit_block(slug, err_idem, {"action_id": envelope.action_id})
                raise err_idem

            if self.store.has_idempotency_key(slug, envelope.idempotency_key):
                err_dup = DuplicateIdempotencyKeyError(
                    f"idempotency_key '{envelope.idempotency_key}' já utilizada no projeto '{slug}'.",
                    details={"idempotency_key": envelope.idempotency_key},
                )
                self._audit_block(slug, err_dup, {"action_id": envelope.action_id})
                raise err_dup

        # RN-SEC-05: HITL obrigatório em sensitive_write
        if envelope.action_class == ActionClass.SENSITIVE_WRITE and not envelope.hitl_approved:
            err_hitl = HitlApprovalRequiredError(
                "Ação sensitive_write exige aprovação humana (hitl_approved=True).",
                details={"action_id": envelope.action_id},
            )
            self._audit_block(slug, err_hitl, {"action_id": envelope.action_id})
            raise err_hitl

        # Persistência atômica (action + audit_log)
        try:
            self.store.record_external_action(envelope, status="approved")
        except DuplicateIdempotencyKeyError as exc:
            self._audit_block(slug, exc, {"action_id": envelope.action_id})
            raise

    def validate_market_evidence(
        self,
        *,
        project_slug: str,
        source: str,
        query_scope: str,
        purpose: str,
        quarantine_record_ids: tuple[str, ...],
        evidence_ids: tuple[str, ...],
    ) -> None:
        """Valida item evidencia_pesquisada sob RN-SEC-02 e RN-SEC-03."""
        self.check_research_consent(
            project_slug,
            source=source,
            query_scope=query_scope,
            purpose=purpose,
        )

        clean_evidences = [str(ev).strip() for ev in evidence_ids if str(ev).strip()]
        if not clean_evidences:
            err = MissingEvidenceError(
                "Item 'evidencia_pesquisada' exige lista evidence_ids não vazia.",
                details={"source": source, "query_scope": query_scope},
            )
            self._audit_block(project_slug, err, {"source": source})
            raise err

        clean_q_ids = [str(q).strip() for q in quarantine_record_ids if str(q).strip()]
        if not clean_q_ids:
            err_q = QuarantineViolationError(
                "Item 'evidencia_pesquisada' exige quarantine_record_ids não vazio em quarantine/.",
                details={"source": source},
            )
            self._audit_block(project_slug, err_q, {"source": source})
            raise err_q

        for q_id in clean_q_ids:
            q_rec = self.store.get_quarantine_record(project_slug, q_id)
            if q_rec is None:
                err_missing = QuarantineViolationError(
                    f"Registro de quarentena '{q_id}' não encontrado em workspaces/{project_slug}/quarantine/.",
                    details={"quarantine_id": q_id},
                )
                self._audit_block(project_slug, err_missing, {"quarantine_id": q_id})
                raise err_missing
            if q_rec.injection_detected:
                err_inj = QuarantineViolationError(
                    f"Registro de quarentena '{q_id}' sinalizado com injection_detected=True está bloqueado.",
                    details={"quarantine_id": q_id, "injection_detected": True},
                )
                self._audit_block(project_slug, err_inj, {"quarantine_id": q_id})
                raise err_inj

    def transition_to_existing_active(
        self, project_slug: str, operator_confirmed: bool
    ) -> ProjectBinding:
        """Transiciona workspace existing_readonly -> existing_active após auditoria aprovada."""
        binding = self.store.load_binding(project_slug)
        if binding.mode != WorkspaceMode.EXISTING_READONLY:
            raise ValidationError(
                f"Transição para 'existing_active' permitida apenas a partir de 'existing_readonly' (atual: '{binding.mode.value}').",
                code="INVALID_MODE_TRANSITION",
            )

        versions = self.store.get_dimension_versions(project_slug, "existing_account_audit")
        if versions["latest_approved"] is None:
            raise ValidationError(
                "Transição para 'existing_active' exige 'existing_account_audit' em status 'approved'.",
                code="AUDIT_APPROVAL_REQUIRED",
            )

        if not operator_confirmed:
            raise ValidationError(
                "Transição para 'existing_active' exige confirmação explícita do operador.",
                code="OPERATOR_CONFIRMATION_REQUIRED",
            )

        return self.store.transition_workspace_mode(
            project_slug, WorkspaceMode.EXISTING_ACTIVE
        )
