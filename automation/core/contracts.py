"""Contratos tipados e hierarquia de erros determinísticos do promotion_pipe."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import re
from typing import Any, Literal

PROJECT_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
CLOUDFLARE_PAGES_NAME_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


class PromotionPipeError(Exception):
    """Exceção base estruturada para erros determinísticos do núcleo."""

    exit_code: int = 1

    def __init__(
        self,
        code: str,
        invariant: str | None,
        message: str,
        details: dict[str, Any] | None = None,
        exit_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.invariant = invariant
        self.message = message
        self.details = details or {}
        if exit_code is not None:
            self.exit_code = exit_code

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "status": "error",
            "error_code": self.code,
            "invariant": self.invariant,
            "message": self.message,
        }
        if self.details:
            payload["details"] = self.details
        return payload


class ValidationError(PromotionPipeError):
    """Erro de validação de contrato, entrada ou configuração."""

    exit_code = 1

    def __init__(
        self,
        message: str,
        code: str = "VALIDATION_ERROR",
        invariant: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code=code, invariant=invariant, message=message, details=details)


class WorkspaceConflictError(ValidationError):
    """Conflito ao tentar reinicializar workspace existente com config divergente."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code="WORKSPACE_CONFLICT", message=message, details=details)


class SchemaVersionError(ValidationError):
    """Versão do schema SQLite incompatível ou mais nova que a suportada pelo núcleo."""

    exit_code = 1

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code="SCHEMA_VERSION_UNSUPPORTED", message=message, details=details)


class MigrationError(PromotionPipeError):
    """Falha transacional durante migração de schema SQLite."""

    exit_code = 1

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="MIGRATION_FAILED",
            invariant=None,
            message=message,
            details=details,
        )


class BackupError(PromotionPipeError):
    """Falha de geração, validação ou restauração de backup de workspace."""

    exit_code = 1

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="BACKUP_FAILED",
            invariant=None,
            message=message,
            details=details,
        )


class PathTraversalError(PromotionPipeError):
    """Tentativa de escape de diretório confinado."""

    exit_code = 3

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="PATH_TRAVERSAL",
            invariant="RN-SEC-03",
            message=message,
            details=details,
        )


class IntegrityError(PromotionPipeError):
    """Falha de integridade criptográfica do Plano 1 (RN-SEC-01)."""

    exit_code = 2

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="INTEGRITY_ERROR",
            invariant="RN-SEC-01",
            message=message,
            details=details,
        )


class SecurityError(PromotionPipeError):
    """Erro base para violações de segurança RN-SEC-01 a RN-SEC-06."""

    exit_code = 3


class ImmutabilityViolationError(SecurityError):
    """Tentativa de escrita em runtime no Plano 1 (RN-SEC-01)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="IMMUTABILITY_VIOLATION",
            invariant="RN-SEC-01",
            message=message,
            details=details,
        )


class ConsentRequiredError(SecurityError):
    """Pesquisa externa bloqueada por falta de consentimento aprovado (RN-SEC-02)."""

    def __init__(self, message: str, prompt_payload: dict[str, str]) -> None:
        super().__init__(
            code="CONSENT_REQUIRED",
            invariant="RN-SEC-02",
            message=message,
            details={"prompt_payload": prompt_payload},
        )


class ConsentExpiredError(SecurityError):
    """Pesquisa externa bloqueada por consentimento expirado ou inválido (RN-SEC-02)."""

    def __init__(self, message: str, prompt_payload: dict[str, str]) -> None:
        super().__init__(
            code="CONSENT_EXPIRED",
            invariant="RN-SEC-02",
            message=message,
            details={"prompt_payload": prompt_payload},
        )


class UntrustedInputError(SecurityError):
    """Entrada não confiável inválida ou malformada (RN-SEC-03)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="UNTRUSTED_INPUT",
            invariant="RN-SEC-03",
            message=message,
            details=details,
        )


class QuarantineViolationError(SecurityError):
    """Tentativa de uso direto de registro da quarentena em ação/automação (RN-SEC-03)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="QUARANTINE_VIOLATION",
            invariant="RN-SEC-03",
            message=message,
            details=details,
        )


class AccountScopeError(SecurityError):
    """Conector inválido ou conta fora do ProjectBinding autorizado (RN-SEC-04)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="ACCOUNT_SCOPE_ERROR",
            invariant="RN-SEC-04",
            message=message,
            details=details,
        )


class DuplicateIdempotencyKeyError(SecurityError):
    """Chave de idempotência já registrada para este projeto (RN-SEC-05)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="DUPLICATE_IDEMPOTENCY_KEY",
            invariant="RN-SEC-05",
            message=message,
            details=details,
        )


class MissingEvidenceError(SecurityError):
    """Ação de escrita sem evidence_ids obrigatórios (RN-SEC-05)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="MISSING_EVIDENCE",
            invariant="RN-SEC-05",
            message=message,
            details=details,
        )


class HitlApprovalRequiredError(SecurityError):
    """Ação sensitive_write sem aprovação HITL explícita (RN-SEC-05)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="HITL_APPROVAL_REQUIRED",
            invariant="RN-SEC-05",
            message=message,
            details=details,
        )


class ReadOnlyModeError(SecurityError):
    """Mutação externa bloqueada em workspace no modo existing_readonly (RN-SEC-05)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="READONLY_MODE_BLOCKED",
            invariant="RN-SEC-05",
            message=message,
            details=details,
        )


class LegacySkillAccessError(SecurityError):
    """Tentativa de acesso ou invocação de skill fora do namespace pp_* (RN-SEC-06)."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code="LEGACY_SKILL_ACCESS_DENIED",
            invariant="RN-SEC-06",
            message=message,
            details=details,
        )


class ActionClass(str, Enum):
    READ = "read"
    WRITE = "write"
    SENSITIVE_WRITE = "sensitive_write"


class ConnectorName(str, Enum):
    CLOUDFLARE = "cloudflare"
    INSTAGRAM = "instagram"
    FACEBOOK_CLI = "facebook_cli"
    THREADS = "threads"


class WorkspaceMode(str, Enum):
    ZERO = "zero"
    EXISTING_READONLY = "existing_readonly"
    EXISTING_ACTIVE = "existing_active"


def _ensure_utc(dt: datetime, field_name: str) -> datetime:
    if dt.tzinfo is None:
        raise ValidationError(f"Campo '{field_name}' deve possuir timezone UTC explícito.")
    return dt.astimezone(timezone.utc)


@dataclass(frozen=True)
class ProjectBinding:
    project_slug: str
    mode: WorkspaceMode
    connector_accounts: dict[ConnectorName, tuple[str, ...]]
    cloudflare_pages_project_name: str | None = None

    def __post_init__(self) -> None:
        if not PROJECT_SLUG_PATTERN.fullmatch(self.project_slug):
            raise ValidationError(f"project_slug inválido: '{self.project_slug}'.")
        if not isinstance(self.mode, WorkspaceMode):
            raise ValidationError(f"mode inválido: '{self.mode}'.")
        if self.cloudflare_pages_project_name is not None:
            if (
                not isinstance(self.cloudflare_pages_project_name, str)
                or not CLOUDFLARE_PAGES_NAME_PATTERN.fullmatch(self.cloudflare_pages_project_name)
            ):
                raise ValidationError(
                    f"cloudflare_pages_project_name inválido: '{self.cloudflare_pages_project_name}'. "
                    "Esperado 1-63 caracteres (a-z, 0-9, hífen), sem começar/terminar com hífen."
                )
        normalized: dict[ConnectorName, tuple[str, ...]] = {}
        for connector, accounts in self.connector_accounts.items():
            conn_enum = (
                connector
                if isinstance(connector, ConnectorName)
                else ConnectorName(connector)
            )
            cleaned = tuple(str(acc).strip() for acc in accounts if str(acc).strip())
            normalized[conn_enum] = cleaned
        object.__setattr__(self, "connector_accounts", normalized)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "project_slug": self.project_slug,
            "mode": self.mode.value,
            "connector_accounts": {
                conn.value: list(accounts)
                for conn, accounts in sorted(
                    self.connector_accounts.items(), key=lambda item: item[0].value
                )
            },
        }
        if self.cloudflare_pages_project_name is not None:
            payload["cloudflare_pages_project_name"] = self.cloudflare_pages_project_name
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectBinding:
        if not isinstance(data, dict):
            raise ValidationError("Configuração do projeto deve ser um objeto JSON.")
        try:
            mode = WorkspaceMode(data["mode"])
        except (KeyError, ValueError) as exc:
            raise ValidationError(f"Modo de workspace inválido: {data.get('mode')}.") from exc

        raw_accounts = data.get("connector_accounts", {})
        if not isinstance(raw_accounts, dict):
            raise ValidationError("connector_accounts deve ser um mapeamento por conector.")

        parsed_accounts: dict[ConnectorName, tuple[str, ...]] = {}
        for conn_key, acc_list in raw_accounts.items():
            try:
                conn_enum = ConnectorName(conn_key)
            except ValueError as exc:
                raise ValidationError(
                    f"Conector não permitido em connector_accounts: '{conn_key}'."
                ) from exc
            if not isinstance(acc_list, (list, tuple)):
                raise ValidationError(f"Contas de '{conn_key}' devem ser uma lista.")
            parsed_accounts[conn_enum] = tuple(str(a) for a in acc_list)

        raw_pages_name = data.get("cloudflare_pages_project_name")
        pages_name = str(raw_pages_name) if raw_pages_name is not None else None

        return cls(
            project_slug=str(data.get("project_slug", "")),
            mode=mode,
            connector_accounts=parsed_accounts,
            cloudflare_pages_project_name=pages_name,
        )


@dataclass(frozen=True)
class ResearchConsent:
    consent_id: str
    source: str
    query_scope: str
    purpose: str
    approved_by_user: bool
    created_at: datetime
    expires_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "created_at", _ensure_utc(self.created_at, "created_at"))
        object.__setattr__(self, "expires_at", _ensure_utc(self.expires_at, "expires_at"))


@dataclass(frozen=True)
class QuarantineRecord:
    record_id: str
    source: str
    content_hash: str
    sanitized_text: str
    injection_detected: bool
    trust_level: Literal["untrusted"]
    ingested_at: datetime

    def __post_init__(self) -> None:
        if self.trust_level != "untrusted":
            raise ValidationError(
                f"QuarantineRecord exige trust_level='untrusted', recebido '{self.trust_level}'."
            )
        object.__setattr__(self, "ingested_at", _ensure_utc(self.ingested_at, "ingested_at"))


@dataclass(frozen=True)
class ExternalActionEnvelope:
    action_id: str
    project_slug: str
    action_class: ActionClass
    connector: ConnectorName
    target_account_id: str
    evidence_ids: tuple[str, ...]
    hitl_approved: bool
    idempotency_key: str | None = None
    source_quarantine_ids: tuple[str, ...] = ()
    target_resource: str | None = None

    def __post_init__(self) -> None:
        if not PROJECT_SLUG_PATTERN.fullmatch(self.project_slug):
            raise ValidationError(f"project_slug inválido no envelope: '{self.project_slug}'.")
        if not isinstance(self.action_class, ActionClass):
            raise ValidationError(f"action_class inválido: '{self.action_class}'.")
        if not isinstance(self.connector, ConnectorName):
            raise ValidationError(f"connector inválido: '{self.connector}'.")
        if not self.action_id.strip():
            raise ValidationError("action_id não pode ser vazio.")
