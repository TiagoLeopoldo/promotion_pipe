# Design Document — Feature 6 (`scheduling-and-publishing`)

## Overview
**Purpose**: A Feature 6 (`scheduling-and-publishing`) conclui a esteira `promotion_pipe` entregando o subsistema determinístico de calendário editorial, fila de publicação com verificação contínua de integridade em disco, geração de planos `sensitive_write` governados por HITL (`RN-SEC-04` e `RN-SEC-05`) para conectores nativos e WhatsApp Web no navegador do Meta Muse, confirmação pós-execução e exportação auditável.
**Users**: O operador/afiliado (via Meta Muse e CLI) e a skill especialista `pp_publishing` (roteada por `pp_orchestrator`).
**Impact**: Adiciona persistência dedicada (`publishing_queue`) em `business.db` e lógica de domínio isolada em dois novos módulos (`_publishing_store.py` e `publishing_engine.py`), preservando integralmente os módulos das Features 1 a 5 e os 95 testes existentes.

### Goals
- Consumir exclusivamente `content_pieces` em status `approved` (via `ContentEngine.list_consumable_pieces`) com recomputação obrigatória de SHA-256 em disco no agendamento e na geração do plano.
- Impor fuso horário oficial `America/Sao_Paulo` (`-03:00`), compatibilidade canal-formato, anticolisão configurável (padrão `15` min) e verificação de cadência semanal (`weekly_cadence`).
- Garantir governança `RN-SEC-04` e `RN-SEC-05` para `instagram`, `facebook_cli`, `threads` e `whatsapp` (via navegador com fallback `manual_confirmed`), trilha *append-only* em `audit_log` e exportação JSON/Markdown em `exports/publishing/`.

### Non-Goals
- Execução real de publicações em redes sociais, abertura de navegador real ou invocação de `/opt/hatch/bin/*` dentro do núcleo Python ou da suíte `pytest`.
- Alteração de peças aprovadas da Feature 5 ou de dimensões estratégicas da Feature 2.
- Modificação de `contracts.py`, `config.py`, `state_store.py`, `_content_store.py`, `content_engine.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py` ou `analytics_engine.py`.

---

## Architecture

### Existing Architecture Analysis
O sistema segue a **Arquitetura em Dois Planos**:
- **Plano 1 (`automation/`)**: Imutável em runtime, validado por `manifest.sha256` (`RN-SEC-01`) e restrito a Python 3.12 Standard Library em `automation/core/`.
- **Plano 2 (`workspaces/<project_slug>/`)**: Estado isolado por projeto em `business.db`, `config.json` e `exports/`.

Na Feature 5, o padrão de separar persistência (`_content_store.py`) e regras de negócio (`content_engine.py`) permitiu evoluir o `business.db` sem inflar `state_store.py`. A Feature 6 adota exatamente essa convenção.

### Architecture Pattern & Boundary Map

```mermaid
flowchart LR
    CLI["cli.py (gate verify-integrity)"] --> PE["PublishingEngine"]
    PE --> PS["_PublishingStore (publishing_queue)"]
    PE --> CE["ContentEngine (list_consumable_pieces)"]
    PE --> CS["_ContentStore (media_layers)"]
    PE --> SS["StateStore (binding, idempotency, editorial_and_goals, audit_log)"]
    PE --> SG["SecurityGuard (validate_external_action: IG/FB/Threads)"]
    PS --> DB[("business.db")]
    SS --> DB
    PE --> EXP["workspaces/<slug>/exports/publishing/"]
    ORCH["pp_orchestrator"] -->|validate-skill-access| PUB["pp_publishing"]
    PUB --> CLI
```

**Architecture Integration**:
- **Selected pattern**: Abordagem Híbrida (Opção C) — novos módulos coesos `_publishing_store.py` e `publishing_engine.py` compondo `StateStore`, `SecurityGuard`, `ContentEngine` e `_ContentStore`.
- **Domain/feature boundaries**: A Feature 6 é dona exclusiva da tabela `publishing_queue`, das validações de calendário/fuso/anticolisão, dos planos de publicação e das exportações em `exports/publishing/`. Nunca muta `content_pieces` ou `strategy_dimensions`.
- **Existing patterns preserved**: Confinamento via `resolve_confined_path`, hashes SHA-256 com normalização, `ExternalActionEnvelope` para conectores nativos e `audit_log` *append-only*.
- **Steering compliance**: 100% Python 3.12 Standard Library (`zoneinfo.ZoneInfo`, `datetime`, `hashlib`, `sqlite3`, `json`, `argparse`, `dataclasses`, `uuid`), zero placeholders e `RN-SEC-01` a `RN-SEC-06`.

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| CLI | `argparse` (Python 3.12 stdlib) | Subcomandos `publish-*` com `--help` literal | Gate `verify-integrity` automático |
| Domain Engine | `zoneinfo.ZoneInfo`, `datetime`, `hashlib` (stdlib) | Fuso `America/Sao_Paulo`, anticolisão, SHA-256 em disco | Zero dependências externas |
| Persistence | `sqlite3` (`business.db`) | Tabela `publishing_queue` e leitura/escrita via `StateStore` | Isolado por `project_slug` |
| Security | `SecurityGuard` + `StateStore` | `RN-SEC-04`/`05` em conectores nativos e `whatsapp` guiado | `ConnectorName` preservado |
| Skills | YAML + Markdown (`pp_publishing`) | Perfil Head de Distribuição e comandos CLI | `include_in_prompt: false` |

---

## System Flows

### Máquina de Estados da Fila de Publicação

```mermaid
stateDiagram-v2
    [*] --> scheduled: publish-schedule (peça approved + SHA-256 OK)
    scheduled --> planned: publish-plan (HITL + idempotency_key)
    planned --> published: publish-confirm --status published
    planned --> manual_confirmed: publish-confirm --status manual_confirmed
    planned --> failed: publish-confirm --status failed
    scheduled --> canceled: publish-cancel
    planned --> canceled: publish-cancel
    failed --> scheduled: publish-reschedule
    canceled --> scheduled: publish-reschedule
```

*Nota de fluxo*: O reagendamento (`failed | canceled -> scheduled`) limpa o plano anterior e exige uma **nova `idempotency_key` inédita** no próximo `publish-plan`.

---

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1, 1.2 | Portão exclusivo `approved` (`list_consumable_pieces`) | `PublishingEngine`, `ContentEngine` | `schedule_publication` | `scheduled` |
| 1.3, 1.4 | Recomputação SHA-256 em disco e confinamento | `PublishingEngine`, `_ContentStore` | `_verify_piece_media_on_disk` | `scheduled`, `planned` |
| 2.1, 2.2 | Fuso `America/Sao_Paulo` (`-03:00`) estrito | `PublishingEngine` | `_parse_sao_paulo_iso` | `scheduled`, `reschedule` |
| 2.3 | Compatibilidade canal × formato | `PublishingEngine` | `CHANNEL_FORMAT_MATRIX` | `scheduled` |
| 2.4, 2.5 | Anticolisão configurável (15m) e `weekly_cadence` | `PublishingEngine`, `_PublishingStore`, `StateStore` | `_check_anti_collision`, `_evaluate_weekly_cadence` | `scheduled`, `reschedule` |
| 2.6 | Máquina de estados e reagendamento | `PublishingEngine`, `_PublishingStore` | `reschedule_publication`, `cancel_publication` | State Diagram |
| 3.1–3.4 | Planos `sensitive_write` nativos (`IG`, `FB`, `Threads`) | `PublishingEngine`, `SecurityGuard` | `generate_publish_plan` | `planned` |
| 4.1–4.3 | Plano WhatsApp Web HITL + fallback `manual_confirmed` | `PublishingEngine`, `StateStore` | `_plan_whatsapp_browser` | `planned` |
| 5.1–5.3 | Confirmação pós-execução e `audit_log` | `PublishingEngine`, `_PublishingStore`, `StateStore` | `confirm_publication` | `published \| manual_confirmed \| failed` |
| 6.1, 6.2 | Exportação JSON/Markdown em `exports/publishing/` | `PublishingEngine` | `export_publishing_calendar` | Export |
| 7.1–7.4 | CLI `verify-integrity`, `--help`, stdlib, 95 testes | `cli.py`, `manifest.sha256` | `publish-*` subparsers | CLI |
| 8.1–8.3 | Skill `pp_publishing` e roteamento em `pp_orchestrator` | `pp_publishing/`, `pp_orchestrator/SKILL.md` | `validate-skill-access` | Orchestration |

---

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|-----------|--------------|--------|--------------|------------------|-----------|
| `_PublishingStore` | Persistence | CRUD SQLite de `publishing_queue` em `business.db` | 1.1, 2.4, 2.6, 5.1 | `StateStore` (P0) | State |
| `PublishingEngine` | Domain | Validação de calendário, SHA-256, planos HITL, confirmação e export | 1.1–6.2 | `_PublishingStore` (P0), `ContentEngine` (P0), `SecurityGuard` (P0), `StateStore` (P0) | Service |
| `cli.py` (extensão) | Interface | Subcomandos `publish-*` atrás de `verify-integrity` | 7.1, 7.2 | `PublishingEngine` (P0) | CLI |
| `pp_publishing` + `pp_orchestrator` | Skills | Guia operacional de distribuição e roteamento | 8.1–8.3 | `cli.py` (P0) | Skill YAML/MD |

### Domain & Persistence

#### `_PublishingStore` (`automation/core/_publishing_store.py`)
| Field | Detail |
|-------|--------|
| Intent | Persistência isolada da tabela `publishing_queue` em `workspaces/<slug>/business.db` |
| Requirements | 1.1, 2.4, 2.6, 5.1, 5.3 |

- **Responsibilities & Constraints**: Inicializa o schema `publishing_queue` via `CREATE TABLE IF NOT EXISTS`, garante unicidade de `(project_slug, queue_id)`, lista slots ativos por janela temporal e atualiza status/plano/evidências de forma transacional.
- **Dependencies**: Outbound: `StateStore` (reutiliza `_db_path`, `_connect` e `append_audit_log`).

#### `PublishingEngine` (`automation/core/publishing_engine.py`)
| Field | Detail |
|-------|--------|
| Intent | Orquestra agendamento editorial, validação de mídia, planos `sensitive_write` e exportação |
| Requirements | 1.1–6.2 |

##### Service Interface (Python Typed Contract)
```python
class PublishingEngine:
    def schedule_publication(
        self,
        project_slug: str,
        *,
        piece_id: str,
        channel: str,
        target_account_id: str,
        scheduled_at: str,
        anti_collision_minutes: int = 15,
        strict_cadence: bool = False,
    ) -> dict[str, Any]: ...

    def generate_publish_plan(
        self,
        project_slug: str,
        *,
        queue_id: str,
        idempotency_key: str,
        hitl_approved: bool,
        recipient: str | None = None,
        group_name: str | None = None,
    ) -> dict[str, Any]: ...

    def confirm_publication(
        self,
        project_slug: str,
        *,
        queue_id: str,
        status: Literal["published", "manual_confirmed", "failed"],
        evidence: dict[str, Any] | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]: ...

    def reschedule_publication(
        self,
        project_slug: str,
        *,
        queue_id: str,
        scheduled_at: str,
        anti_collision_minutes: int = 15,
        strict_cadence: bool = False,
    ) -> dict[str, Any]: ...

    def cancel_publication(
        self,
        project_slug: str,
        *,
        queue_id: str,
        reason: str,
    ) -> dict[str, Any]: ...

    def export_publishing_calendar(self, project_slug: str) -> dict[str, str]: ...
```

**Regras de Domínio Críticas**:
1. **Matriz Canal × Formato (`CHANNEL_FORMAT_MATRIX`)**:
   - `instagram`: `{"reels_short", "carousel"}`
   - `facebook_cli`: `{"reels_short", "carousel", "threads_post"}`
   - `threads`: `{"threads_post", "carousel"}`
   - `whatsapp`: `{"reels_short", "carousel", "threads_post"}`
2. **Fuso Horário (`America/Sao_Paulo`)**: `_parse_sao_paulo_iso` valida com `datetime.fromisoformat(scheduled_at)`, exige `dt.tzinfo is not None` e verifica que o offset de `dt` coincide com `dt.astimezone(ZoneInfo("America/Sao_Paulo")).utcoffset()` (`-03:00`).
3. **Integridade de Mídia em Disco**: Para peças `reels_short` (camada `final_video` aprovada) ou peças com camadas de mídia `approved` registradas, recomputa `hashlib.sha256` do arquivo confinado em `workspaces/<slug>/` tanto em `schedule_publication` quanto em `generate_publish_plan`. Divergência ou ausência lança `ValidationError` e grava evento `MEDIA_INTEGRITY_FAILED` em `audit_log`.
4. **Governança `sensitive_write` (`generate_publish_plan`)**:
   - `instagram`, `facebook_cli`, `threads`: constroem `ExternalActionEnvelope(action_class=ActionClass.SENSITIVE_WRITE, ...)` e delegam para `SecurityGuard.validate_external_action`. Geram `command_hint` determinístico:
     - `instagram`: `/opt/hatch/bin/instagram-cli --account-id <id> post-feed ...` (com `--publish-at <iso>` quando aplicável).
     - `facebook_cli`: `/opt/hatch/bin/facebook-cli --account-id <id> ...` (observando janela nativa de agendamento).
     - `threads`: `/opt/hatch/bin/threads-cli --account-id <id> ...` (publicação imediata assistida na janela agendada).
   - `whatsapp`: valida `binding.mode != WorkspaceMode.EXISTING_READONLY` (`ReadOnlyModeError`), `hitl_approved=True` (`HitlApprovalRequiredError`), `evidence_ids` não vazio (`MissingEvidenceError`), unicidade de `idempotency_key` contra `StateStore.has_idempotency_key` e `_PublishingStore` (`DuplicateIdempotencyKeyError`), exigindo `recipient` ou `group_name` não vazio. Gera pacote de execução no **WhatsApp Web** (Meta Muse Browser) com passos estruturados, mensagem formatada, URL HTTPS validada, mídia confiada + SHA-256 e instrução explícita de fallback para `manual_confirmed`.

### Interface CLI (`automation/core/cli.py`)
Todos os novos subcomandos passam pelo gate `verify-integrity` (`RN-SEC-01`) e incluem exemplos literais no `--help`:
- `publish-schedule`: `--project-slug`, `--piece-id`, `--channel {instagram,facebook_cli,threads,whatsapp}`, `--account-id`, `--scheduled-at`, `--anti-collision-minutes` (default `15`), `--strict-cadence`.
- `publish-plan`: `--project-slug`, `--queue-id`, `--idempotency-key`, `--hitl-approved`, `--recipient`, `--group-name`.
- `publish-confirm`: `--project-slug`, `--queue-id`, `--status {published,manual_confirmed,failed}`, `--evidence-json` / `--evidence-file`, `--reason`.
- `publish-reschedule`: `--project-slug`, `--queue-id`, `--scheduled-at`, `--anti-collision-minutes`, `--strict-cadence`.
- `publish-cancel`: `--project-slug`, `--queue-id`, `--reason`.
- `publish-export`: `--project-slug`.

---

## Data Models

### Physical Data Model (`publishing_queue` em `business.db`)
```sql
CREATE TABLE IF NOT EXISTS publishing_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_slug TEXT NOT NULL,
    queue_id TEXT NOT NULL,
    piece_id TEXT NOT NULL,
    content_format TEXT NOT NULL,
    channel TEXT NOT NULL,
    target_account_id TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    status TEXT NOT NULL,
    idempotency_key TEXT,
    media_hashes_json TEXT NOT NULL,
    plan_json TEXT,
    evidence_json TEXT,
    failure_reason TEXT,
    cadence_warning_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (project_slug, queue_id)
);
```

### Exportação (`workspaces/<project_slug>/exports/publishing/`)
- `calendar.json`: Metadados do projeto, resumo por status/canal e lista `items` ordenada cronologicamente por `scheduled_at` (`America/Sao_Paulo`).
- `calendar.md`: Tabela editorial legível com `queue_id`, `scheduled_at`, `channel`, `target_account_id`, `piece_id`, `status`, SHA-256 de mídia e evidências de confirmação.

---

## Error Handling

- **Pré-condição / Peça não aprovada**: `ValidationError(code="PIECE_NOT_APPROVED")` ao tentar agendar/planejar peça em `draft`, `rejected` ou inexistente.
- **Mídia ausente / SHA-256 divergente / Escape**: `ValidationError(code="MEDIA_INTEGRITY_ERROR")` ou `PathTraversalError` + registro em `audit_log`.
- **Fuso / Formato / Colisão**: `ValidationError(code="INVALID_TIMEZONE" | "INCOMPATIBLE_CHANNEL_FORMAT" | "SCHEDULE_COLLISION" | "CADENCE_EXCEEDED")`.
- **Segurança (`RN-SEC-01..06`)**: `IntegrityError`, `AccountScopeError`, `ReadOnlyModeError`, `DuplicateIdempotencyKeyError`, `MissingEvidenceError`, `HitlApprovalRequiredError`.

---

## Testing Strategy
- **Unitários (`tests/test_publishing_engine.py`)**:
  - Portão `approved` (rejeita `draft`, `rejected`, inexistente); recomputação SHA-256 em disco no agendamento e no plano (detecta arquivo alterado/removido).
  - Validação estrita `America/Sao_Paulo` (`-03:00`), matriz canal × formato, anticolisão (`15` min) e `weekly_cadence` (`cadence_warning` e `--strict-cadence`).
  - Planos `sensitive_write` para `instagram`, `facebook_cli`, `threads` (`RN-SEC-04`, `RN-SEC-05`, `existing_readonly`, `command_hint`) e `whatsapp` (pacote navegador + fallback `manual_confirmed`).
  - Máquina de estados (`scheduled -> planned -> published | manual_confirmed | failed | canceled`, reagendamento exigindo nova `idempotency_key`), `audit_log` e exportação em `exports/publishing/`.
- **CLI e Skills (`tests/test_cli_publishing.py`, `tests/test_skills_conformity.py`)**:
  - Fluxo ponta a ponta via CLI (`publish-schedule` → `publish-plan` → `publish-confirm` → `publish-export`) 100% offline.
  - Verificação de `pp_publishing/skill.yaml`, `SKILL.md` e roteamento em `pp_orchestrator/SKILL.md`.
- **Regressão e Qualidade**:
  - `test_quality_gates.py` (`ast` stdlib-only em `automation/core/`, zero placeholders) e `test_integrity.py` (`manifest.sha256`), mantendo todos os 95 testes existentes verdes.
