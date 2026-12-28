# Documento de Design — `core-security-foundation`

## Overview

**Propósito**: Esta especificação entrega a fundação determinística de segurança, persistência, contratos e interface CLI do `promotion_pipe`, implementando integralmente os 6 invariantes de blindagem (`RN-SEC-01` a `RN-SEC-06`) e os artefatos base do agente Meta Muse (`pp_orchestrator` e `MUSE_AGENTS.md`).

**Usuários**: O operador humano (afiliado), o agente Meta Muse em runtime na VM Linux e os módulos das futuras especificações (Features 2 a 6) consumirão este núcleo como camada obrigatória de validação e estado.

**Impacto**: Estabelece a Arquitetura em Dois Planos no repositório (Plano 1 `automation/` imutável em runtime; Plano 2 `workspaces/<project_slug>/` isolado por projeto), garantindo que nenhuma ação ou pesquisa ocorra fora das fronteiras aprovadas.

### Goals
- Garantir núcleo 100% em Python 3.12 Standard Library (`automation/core/`) com validação estática via `ast`.
- Aplicar determinística e obrigatoriamente os invariantes `RN-SEC-01` a `RN-SEC-06` antes de qualquer operação.
- Isolar estado por projeto em `workspaces/<project_slug>/` com SQLite auditável (*append-only*) e quarentena confinada.
- Expor CLI estruturada em JSON com códigos de saída padronizados e artefatos base do Meta Muse em conformidade.

### Non-Goals
- Execução real de conectores `/opt/hatch/bin/*` ou chamadas reais de rede/APIs externas.
- Fluxos de negócio das Features 2 a 6 (estratégia, marca, Cloudflare, analytics, Google Flow ou publicação).

---

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1, 1.2, 1.3 | Higiene Git, LF e deps de dev | RepoConfig, QualityGates | `.gitignore`, `.gitattributes`, `requirements-dev.txt` | — |
| 1.4, 1.5 | AST zero-deps e zero placeholders | QualityGates | `validate_core_stdlib`, `scan_automation_placeholders` | — |
| 2.1, 2.2, 2.6 | Validação de `project_slug` e modos | `config` | `validate_project_slug`, `ProjectConfig` | InitWorkspaceFlow |
| 2.3, 2.4, 2.5 | Contratos tipados e allowlists | `contracts` | `ProjectBinding`, `ResearchConsent`, `QuarantineRecord`, `ExternalActionEnvelope` | ValidateActionFlow |
| 3.1, 3.2, 3.3, 3.4, 3.5 | Workspace, SQLite, triggers e path confinement | `state_store` | `StateStore`, `resolve_confined_path` | InitWorkspaceFlow |
| 4.1, 4.2, 4.3, 4.4 | Manifesto SHA-256 e bloqueio de escrita Plano 1 | `integrity`, `security_guard`, `cli` | `build_manifest`, `verify_integrity`, `assert_runtime_immutability` | CliIntegrityGate |
| 5.1, 5.2, 5.3 | Portão `ResearchConsent` TTL 60m/24h | `security_guard`, `state_store` | `check_research_consent`, `ConsentPromptPayload` | ConsentGateFlow |
| 6.1, 6.2, 6.3 | Quarentena `untrusted` e anti-injection | `state_store`, `security_guard` | `ingest_quarantine`, `sanitize_untrusted_text`, `guard_against_untrusted_promotion` | QuarantineFlow |
| 7.1, 7.2, 7.3, 7.4, 7.5, 7.6 | Binding por conector, idempotência, evidência, HITL, readonly | `security_guard`, `state_store` | `validate_external_action` | ValidateActionFlow |
| 8.1, 8.2 | Allowlist `pp_*` e bloqueio de legadas | `security_guard` | `validate_skill_access` | — |
| 9.1, 9.2, 9.3 | Subcomandos CLI, exit codes e JSON | `cli` | `main`, `CliResponse` | CliIntegrityGate |
| 10.1, 10.2, 10.3, 10.4 | `pp_orchestrator`, `MUSE_AGENTS.md` e conformidade YAML | MuseArtifacts, QualityGates | `validate_skills_conformity` | — |

---

## Architecture

### Architecture Pattern & Boundary Map

O sistema adota uma **Arquitetura em Camadas com Dois Planos**. O Plano 1 (`automation/`) concentra o código determinístico, skills `pp_*`, manual `MUSE_AGENTS.md` e manifesto de integridade. O Plano 2 (`workspaces/<project_slug>/`) armazena dados mutáveis isolados por projeto. A CLI atua como único ponto de entrada operacional do Meta Muse, impondo verificação de integridade antes de acionar os guardas de segurança e a persistência.

```mermaid
graph TB
    User[Operador Humano] --> Muse[Agente Meta Muse]
    Muse --> SkillOrch[Skill pp_orchestrator]
    SkillOrch --> CLI[CLI Deterministica]
    CLI --> Integrity[Integrity RN-SEC-01]
    CLI --> Guard[SecurityGuard RN-SEC-02 a 06]
    Guard --> Contracts[Contracts e Config]
    Guard --> Store[StateStore SQLite e Quarantine]
    Store --> Workspace[Plano 2 workspaces project_slug]
    Integrity --> Manifest[Plano 1 manifest sha256]
```

**Integração Arquitetural**:
- **Padrão selecionado**: Camadas determinísticas com fronteira CLI (*Gatekeeper*), garantindo que regras de segurança residam em Python puro e nunca em prompts.
- **Fronteiras de domínio**: `contracts` e `config` não acessam disco; `integrity` lê apenas `automation/`; `state_store` opera confinado a `workspaces/<project_slug>/`; `security_guard` orquestra políticas sobre contratos e estado.
- **Conformidade com Steering**: Preserva 100% da Standard Library em `automation/core/`, isolamento de `AGENTS.md` raiz vs `automation/muse/MUSE_AGENTS.md` e prefixo exclusivo `pp_*`.

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| Runtime Core | Python 3.12 Standard Library | Contratos, guardas, integridade, SQLite e CLI | Zero deps externas (`ast` enforced) |
| Data / Storage | SQLite 3 (`sqlite3`) + JSON | `business.db`, `config.json` e `quarantine/` | Triggers append-only no `audit_log` |
| Dev & Quality | `pytest`, `pyyaml` | TDD, testes de segurança e validação de `skill.yaml` | Declarado em `requirements-dev.txt` |
| Repo Hygiene | `.gitignore`, `.gitattributes` | Ignorar `workspaces/` e `.venv/`; forçar `lf` | Estabilidade Windows ↔ Linux |

---

## System Flows

### Fluxo de Portão de Integridade e Validação de Ação (`cli` + `RN-SEC-01..05`)

```mermaid
sequenceDiagram
    participant Muse as Meta Muse CLI
    participant Int as Integrity
    participant Guard as SecurityGuard
    participant DB as StateStore

    Muse->>Int: verify_integrity
    alt Manifesto invalido ou alterado
        Int-->>Muse: IntegrityError exit non-zero JSON
    else Manifesto integro
        Int-->>Muse: OK
        Muse->>Guard: validate_external_action
        Guard->>DB: load_config e check_idempotency
        Guard->>Guard: check_connector_binding e evidence e HITL
        alt Violacao RN-SEC-03 ou 04 ou 05
            Guard-->>Muse: SecurityError JSON estruturado
        else Aprovado
            Guard->>DB: record_action e audit_log
            Guard-->>Muse: OK exit 0 JSON
        end
    end
```

*Decisão de fluxo*: `build-manifest` é o único subcomando que não executa `verify_integrity` previamente, pois sua função é gerar/atualizar `automation/manifest.sha256` em desenvolvimento.

### Fluxo de Portão de Pesquisa Externa (`RN-SEC-02`)

```mermaid
flowchart TD
    Start[Requisicao check_consent] --> VerifyInt[verify_integrity]
    VerifyInt --> LoadConsent[Buscar consentimento em business_db]
    LoadConsent --> CheckValid{Aprovado e escopo igual e UTC valido?}
    CheckValid -- Sim --> Allow[Retornar exit 0 autorizado]
    CheckValid -- Nao --> Block[Retornar erro com payload onde o_que objetivo]
```

---

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|-----------|--------------|--------|--------------|------------------|-----------|
| `contracts` | Domain | Estruturas tipadas e allowlists | 2.3, 2.4, 2.5 | stdlib (`dataclasses`, `enum`) | Service |
| `config` | Domain | Validação de slug, modo e `config.json` | 2.1, 2.2, 2.6 | `contracts` (P0) | Service, State |
| `state_store` | Persistence | Workspace, SQLite, triggers e quarentena | 3.1–3.5, 5.3, 6.1 | `config`, `contracts` (P0) | Service, State |
| `integrity` | Security | Build e verificação de `manifest.sha256` | 4.1, 4.2, 4.3 | stdlib (`hashlib`, `pathlib`) | Service |
| `security_guard` | Security | Aplicação dos invariantes RN-SEC-01 a 06 | 4.4, 5.1, 5.2, 6.2, 6.3, 7.1–7.6, 8.1, 8.2 | `contracts`, `state_store` (P0) | Service |
| `cli` | Interface | Subcomandos JSON e exit codes | 4.2, 9.1, 9.2, 9.3 | `integrity`, `security_guard`, `state_store` (P0) | API / CLI |
| `MuseArtifacts` | Agent | `pp_orchestrator` e `MUSE_AGENTS.md` | 10.1, 10.3, 10.4 | `cli` (P1) | — |
| `QualityGates` | Testing | Validadores AST, placeholders e YAML | 1.4, 1.5, 10.2 | `pytest`, `pyyaml` (Dev) | Service |

### Domain Layer

#### `contracts` e `config`

| Field | Detail |
|-------|--------|
| Intent | Definir modelos imutáveis/validados de domínio e regras de configuração de projeto |
| Requirements | 2.1, 2.2, 2.3, 2.4, 2.5, 2.6 |

**Responsibilities & Constraints**
- Validar `project_slug` com `^[a-z0-9]+(?:_[a-z0-9]+)*$`.
- Restringir `ActionClass` a `{"read", "write", "sensitive_write"}` e `ConnectorName` a `{"cloudflare", "instagram", "facebook_cli", "threads"}`.
- Restringir `WorkspaceMode` a `{"zero", "existing_readonly"}`.
- Modelar `ProjectBinding` como mapeamento explícito `connector -> tuple[str, ...]`.

**Contracts**: Service [x] / State [x]

```python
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

@dataclass(frozen=True)
class ProjectBinding:
    project_slug: str
    mode: WorkspaceMode
    connector_accounts: dict[ConnectorName, tuple[str, ...]]

@dataclass(frozen=True)
class ResearchConsent:
    consent_id: str
    source: str
    query_scope: str
    purpose: str
    approved_by_user: bool
    created_at: datetime
    expires_at: datetime

@dataclass(frozen=True)
class QuarantineRecord:
    record_id: str
    source: str
    content_hash: str
    sanitized_text: str
    injection_detected: bool
    trust_level: Literal["untrusted"]
    ingested_at: datetime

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
```

### Persistence Layer

#### `state_store`

| Field | Detail |
|-------|--------|
| Intent | Gerenciar workspace isolado, `config.json`, `business.db` e `quarantine/` com confinamento de caminho |
| Requirements | 3.1, 3.2, 3.3, 3.4, 3.5, 5.3, 6.1 |

**Responsibilities & Constraints**
- Confinar toda escrita/leitura de arquivo ao diretório raiz do workspace via `Path.resolve().is_relative_to(target_dir)`.
- Impedir sobrescrita destrutiva em `init_workspace` quando o projeto já existe com configuração divergente (a menos que flag idempotente explícita e configuração idêntica).
- Garantir `audit_log` *append-only* via API e via triggers SQLite `BEFORE UPDATE` e `BEFORE DELETE`.
- Executar `record_external_action` e o respectivo `append_audit_log` em uma **única transação SQLite atômica**, capturando `sqlite3.IntegrityError` em `idempotency_key` e convertendo-o em `DuplicateIdempotencyKeyError` (eliminando *race condition* TOCTOU).
- Registrar também no `audit_log` os eventos de bloqueio de segurança (`RN-SEC-02` a `RN-SEC-06`) ocorridos em um workspace existente, sem consumir `idempotency_key`.

**Contracts**: Service [x] / State [x]

```python
class StateStore:
    def init_workspace(self, binding: ProjectBinding, idempotent_reuse: bool = False) -> Path: ...
    def load_binding(self, project_slug: str) -> ProjectBinding: ...
    def save_consent(self, project_slug: str, consent: ResearchConsent) -> None: ...
    def get_active_consent(self, project_slug: str, source: str, query_scope: str) -> ResearchConsent | None: ...
    def save_quarantine(self, project_slug: str, record: QuarantineRecord, raw_payload: str) -> Path: ...
    def has_idempotency_key(self, project_slug: str, idempotency_key: str) -> bool: ...
    def record_external_action(self, envelope: ExternalActionEnvelope, status: str) -> None: ...
    def append_audit_log(self, project_slug: str, event_type: str, details: dict[str, object]) -> None: ...
```

### Security & Integrity Layer

#### `integrity`

| Field | Detail |
|-------|--------|
| Intent | Gerar e verificar `automation/manifest.sha256` garantindo imutabilidade do Plano 1 (`RN-SEC-01`) |
| Requirements | 4.1, 4.2, 4.3 |

**Responsibilities & Constraints**
- Varrer `automation/` em ordem lexicográfica de caminhos POSIX relativos, ignorando `__pycache__`, `*.pyc` e `manifest.sha256`.
- Ler bytes, normalizar `\r\n` para `\n` e calcular SHA-256.
- Gravar cada linha de `automation/manifest.sha256` exatamente no formato `<sha256_hex>  <posix_relative_path>\n` (dois espaços, compatível com `sha256sum -c` no Linux).
- Lançar `IntegrityError` em qualquer arquivo modificado, ausente ou arquivo extra não registrado no manifesto.

**Contracts**: Service [x]

```python
def build_manifest(automation_dir: Path, manifest_path: Path) -> dict[str, str]: ...
def verify_integrity(automation_dir: Path, manifest_path: Path) -> bool: ...
```

#### `security_guard`

| Field | Detail |
|-------|--------|
| Intent | Aplicar deterministicamente os invariantes `RN-SEC-01` a `RN-SEC-06` |
| Requirements | 4.4, 5.1, 5.2, 6.2, 6.3, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 8.1, 8.2 |

**Responsibilities & Constraints**
- `RN-SEC-01`: Bloquear qualquer tentativa de escrita em `automation/` ou `custom-skills/` em runtime (`ImmutabilityViolationError`).
- `RN-SEC-02`: Validar `ResearchConsent` (UTC, `approved_by_user=True`, TTL padrão 60 min, teto máximo 24h); quando inválido/ausente, retornar `ConsentRequiredError` com payload `{ "onde": ..., "o_que": ..., "objetivo": ... }`.
- `RN-SEC-03`: Detectar padrões de *prompt injection*, sanitizar texto para quarentena (`trust_level="untrusted"`) e bloquear deterministicamente com `QuarantineViolationError` qualquer ação `write` ou `sensitive_write` na Feature 1 que possua `source_quarantine_ids` não vazio ou referencie registro com `injection_detected=True`, além de bloquear alterações de automação.
- `RN-SEC-04`: Validar `envelope.connector` na allowlist e `envelope.target_account_id` no mapeamento específico daquele conector em `ProjectBinding` (`AccountScopeError`).
- `RN-SEC-05`: Bloquear `write`/`sensitive_write` em modo `existing_readonly` (`ReadOnlyModeError`), exigir `evidence_ids` não vazio (`MissingEvidenceError`), exigir `idempotency_key` não vazia e inédita exclusivamente para `write` e `sensitive_write` (mantendo `None` permitido em `read` para evitar colisão `UNIQUE`), e exigir `hitl_approved=True` para `sensitive_write` (`HitlApprovalRequiredError`). Bloqueios em workspace existente devem ser auditados em `audit_log` sem consumir `idempotency_key`.
- `RN-SEC-06`: Validar nomes de skills contra `^pp_[a-z0-9]+(?:_[a-z0-9]+)*$`, rejeitando qualquer outro nome ou *path traversal* (`LegacySkillAccessError`).

### Interface Layer

#### `cli`

| Field | Detail |
|-------|--------|
| Intent | Expor os 8 subcomandos determinísticos com gate de integridade e saída JSON |
| Requirements | 4.2, 9.1, 9.2, 9.3 |

**Contracts**: API / CLI [x]

- **Opção global**: `--root-dir <path>` (default: raiz do projeto), permitindo isolamento total dos testes de CLI em `tmp_path` e portabilidade na VM do Meta Muse (`~/workspace/promotion_pipe`).

| Subcomando | Exige `verify-integrity` prévio | Exit Code Sucesso | Exit Code Erro | Saída JSON |
|------------|----------------------------------|-------------------|----------------|------------|
| `build-manifest` | Não (única exceção) | `0` | `!= 0` | `status`, `files_count`, `manifest_path` |
| `verify-integrity` | Sim | `0` | `!= 0` | `status`, `verified_files` |
| `init-workspace` | Sim | `0` | `!= 0` | `status`, `project_slug`, `mode`, `workspace_path` |
| `record-consent` | Sim | `0` | `!= 0` | `status`, `consent_id`, `expires_at` |
| `check-consent` | Sim | `0` | `!= 0` | `status`, `authorized` ou `prompt_payload` |
| `quarantine-ingest` | Sim | `0` | `!= 0` | `status`, `record_id`, `trust_level`, `injection_detected` |
| `validate-action` | Sim | `0` | `!= 0` | `status`, `action_id`, `audit_logged` |
| `validate-skill-access` | Sim | `0` | `!= 0` | `status`, `skill_name`, `allowed` |

---

## Data Models

### Physical Data Model (SQLite — `business.db`)

- **`project_metadata`**: `project_slug TEXT PRIMARY KEY`, `mode TEXT NOT NULL`, `created_at TEXT NOT NULL`, `updated_at TEXT NOT NULL`.
- **`research_consents`**: `consent_id TEXT PRIMARY KEY`, `project_slug TEXT NOT NULL`, `source TEXT NOT NULL`, `query_scope TEXT NOT NULL`, `purpose TEXT NOT NULL`, `approved_by_user INTEGER NOT NULL`, `created_at TEXT NOT NULL`, `expires_at TEXT NOT NULL`.
- **`external_actions`**: `action_id TEXT PRIMARY KEY`, `project_slug TEXT NOT NULL`, `idempotency_key TEXT UNIQUE`, `action_class TEXT NOT NULL`, `connector TEXT NOT NULL`, `target_account_id TEXT NOT NULL`, `evidence_ids_json TEXT NOT NULL`, `hitl_approved INTEGER NOT NULL`, `status TEXT NOT NULL`, `created_at TEXT NOT NULL`.
- **`audit_log`**: `id INTEGER PRIMARY KEY AUTOINCREMENT`, `project_slug TEXT NOT NULL`, `event_type TEXT NOT NULL`, `details_json TEXT NOT NULL`, `created_at TEXT NOT NULL`.
  - **Triggers SQLite**:
    - `trg_audit_log_no_update`: `BEFORE UPDATE ON audit_log` -> `RAISE(ABORT, 'audit_log is append-only')`
    - `trg_audit_log_no_delete`: `BEFORE DELETE ON audit_log` -> `RAISE(ABORT, 'audit_log is append-only')`

### `config.json` (por projeto)

Armazena `project_slug`, `mode` (`zero` | `existing_readonly`) e `connector_accounts` mapeando cada conector autorizado à sua lista de `account_id`.

---

## Error Handling

### Error Categories and Responses
Todas as exceções do núcleo herdam de `PromotionPipeError(code, invariant, message, details)`. Na CLI, qualquer exceção é convertida em JSON estruturado em `stdout` e código de saída não zero (`2` para erro de integridade `RN-SEC-01`, `3` para erro de segurança `RN-SEC-02..06`, `1` para validação/uso):

```json
{
  "status": "error",
  "error_code": "CONSENT_REQUIRED",
  "invariant": "RN-SEC-02",
  "message": "Consentimento externo ausente ou expirado.",
  "details": {
    "prompt_payload": {
      "onde": "instagram",
      "o_que": "perfil concorrente",
      "objetivo": "benchmark"
    }
  }
}
```

---

## Testing Strategy

- **Testes Unitários (TDD)**: Validação de `project_slug`, `ProjectBinding` por conector, TTL de `ResearchConsent` (60m padrão, teto 24h, expirado), `ExternalActionEnvelope` e `StateStore`.
- **Testes de Segurança e Tentativa de Burla (`RN-SEC-01` a `RN-SEC-06`)**:
  - Modificação de 1 byte em `automation/` e normalização `\r\n` vs `\n` (`RN-SEC-01`).
  - Consentimento expirado, sem aprovação ou >24h retornando payload `onde`/`o_que`/`objetivo` (`RN-SEC-02`).
  - Texto com *prompt injection* em quarentena e tentativa de *path traversal* (`../`) em `quarantine-ingest` (`RN-SEC-03`).
  - Tentativa de usar `account_id` do Instagram no Threads ou de outro projeto (`RN-SEC-04`).
  - Reuso de `idempotency_key`, `evidence_ids=[]`, `hitl_approved=False` em `sensitive_write`, escrita em `existing_readonly` e tentativa de `UPDATE`/`DELETE` direto no `audit_log` via SQLite (`RN-SEC-05` / `3.4`).
  - Tentativa de acessar skill sem `pp_` ou com `../legacy_skill` (`RN-SEC-06`).
- **Testes Estáticos e de Conformidade**:
  - Análise `ast` de todos os `.py` em `automation/core/` garantindo zero imports de terceiros.
  - Varredura de placeholders (`TODO`, `TBD`, `FIXME`, `{{...}}`, `<preencher>`) restrita a `automation/`.
  - Validação de `skill.yaml` (esquema, `snake_case` e `include_in_prompt: true` exclusivo em `pp_orchestrator`).
