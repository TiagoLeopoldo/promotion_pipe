# Requirements Document

## Introduction
A Feature 6 (`scheduling-and-publishing`) conclui a esteira `promotion_pipe` com o subsistema determinístico de agendamento editorial, geração de planos de publicação `sensitive_write` sob governança HITL (`RN-SEC-04` e `RN-SEC-05`), confirmação pós-execução com trilha de auditoria, exportação de calendário e fila de publicação, além da skill especialista `pp_publishing` e seu roteamento no `pp_orchestrator`.

## Requirements

### Requirement 1: Portão de Consumo Exclusivo de Peças Aprovadas e Integridade de Mídia
**Objective:** As an operator, I want scheduling and publishing plans to consume only approved content pieces with verified on-disk media integrity, so that no unapproved draft, rejected piece, or corrupted/missing media file ever reaches distribution.

#### Acceptance Criteria
1. When a scheduling or publishing plan operation is requested for a `content_piece`, the Scheduling and Publishing Subsystem shall consume exclusively pieces in `approved` status exposed by the Feature 5 consumable pieces gate (`list_consumable_pieces`).
2. If the target `content_piece` is in `draft` or `rejected` status or does not exist in `business.db`, then the Scheduling and Publishing Subsystem shall reject the operation with an explicit precondition error.
3. When scheduling a `content_piece` that references media files (such as `reels_short` final video or attached approved media layers) and again when generating its publishing plan, the Scheduling and Publishing Subsystem shall recompute the on-disk SHA-256 hash of every referenced media file and verify confinement inside `workspaces/<project_slug>/`.
4. If any referenced media file is missing from disk, escapes the confined workspace, or exhibits a SHA-256 hash mismatch against the persisted record, then the Scheduling and Publishing Subsystem shall block the scheduling or plan generation immediately and record the failure in `audit_log`.

### Requirement 2: Calendário Editorial, Fuso Horário Nacional e Anticolisão
**Objective:** As an operator, I want all scheduled slots to enforce Brazilian official timezone (`America/Sao_Paulo`), channel-format compatibility, anti-collision windows, and editorial cadence checks, so that publications are predictable and never cannibalize each other.

#### Acceptance Criteria
1. When scheduling a publication slot, the Scheduling and Publishing Subsystem shall require `scheduled_at` in strict ISO-8601 format with explicit offset/timezone matching `America/Sao_Paulo` (`-03:00`, validated via `datetime.fromisoformat` and `zoneinfo.ZoneInfo("America/Sao_Paulo")`).
2. If `scheduled_at` lacks timezone information, uses an invalid ISO-8601 format, or does not match `America/Sao_Paulo`, then the Scheduling and Publishing Subsystem shall reject the scheduling request with a deterministic validation error.
3. When scheduling a `content_piece` to a target channel (`instagram`, `facebook_cli`, `threads`, or `whatsapp`), the Scheduling and Publishing Subsystem shall validate compatibility between the piece's `content_format` (`reels_short`, `carousel`, `threads_post`) and the target channel, rejecting incompatible combinations.
4. When scheduling a publication slot for `(project_slug, channel, target_account_id)`, the Scheduling and Publishing Subsystem shall verify that no other active slot (`scheduled` or `planned`) exists within the configurable minimum anti-collision window (default `15` minutes), blocking colliding schedules.
5. When scheduling a publication slot, the Scheduling and Publishing Subsystem shall evaluate the approved `weekly_cadence` in `editorial_and_goals` (when present) and emit a structured cadence warning or block according to the configured cadence policy.
6. The Scheduling and Publishing Subsystem shall enforce the publishing queue state machine `scheduled -> planned -> published | manual_confirmed | failed | canceled` and allow rescheduling from `failed` or `canceled` back to `scheduled` (requiring a new unused `idempotency_key` when generating the new publishing plan).

### Requirement 3: Planos de Publicação `sensitive_write` para Conectores Nativos com HITL
**Objective:** As an operator, I want native channel publishing plans (`instagram`, `facebook_cli`, `threads`) to pass `RN-SEC-04` and `RN-SEC-05` gates and produce exact CLI execution hints, so that external writes remain strictly bounded, idempotent, and human-approved.

#### Acceptance Criteria
1. When generating a publishing plan for `instagram`, `facebook_cli`, or `threads`, the Scheduling and Publishing Subsystem shall validate the action through `SecurityGuard.validate_external_action` as `ActionClass.SENSITIVE_WRITE`, enforcing `ProjectBinding` account scope (`RN-SEC-04`), a unique unused `idempotency_key` (`RN-SEC-05`), non-empty `evidence_ids` referencing the approved piece and on-disk media SHA-256, and `hitl_approved=True`.
2. While a workspace is in `existing_readonly` mode, the Scheduling and Publishing Subsystem shall block all publishing plan generation for `sensitive_write` actions (`RN-SEC-05`).
3. When `SecurityGuard` approves a publishing plan for a native connector, the Scheduling and Publishing Subsystem shall generate a deterministic plan containing the exact `command_hint` for `/opt/hatch/bin/instagram-cli`, `/opt/hatch/bin/facebook-cli`, or `/opt/hatch/bin/threads-cli`, along with the confined media paths and SHA-256 hashes, and transition the queue item to `planned`.
4. The Scheduling and Publishing Subsystem shall never invoke `/opt/hatch/bin/*` binaries directly inside the automated `pytest` suite or core planning commands.

### Requirement 4: Plano de Publicação WhatsApp via Navegador com HITL e Fallback Manual
**Objective:** As an operator, I want WhatsApp distribution to generate a deterministic HITL-governed browser execution package for WhatsApp Web in Meta Muse with a documented manual fallback, so that WhatsApp publishing is traceable even without a native VM connector.

#### Acceptance Criteria
1. When generating a publishing plan for `whatsapp`, the Scheduling and Publishing Subsystem shall classify the operation as `sensitive_write` governed by HITL, requiring an unused `idempotency_key`, `hitl_approved=True`, non-empty `evidence_ids` (piece and media SHA-256), and blocking execution while the workspace is in `existing_readonly` mode.
2. When generating a WhatsApp publishing plan, the Scheduling and Publishing Subsystem shall produce a deterministic browser execution package for WhatsApp Web (Meta Muse) containing target recipient/group identifier, formatted message text, validated HTTPS link, confined media path and SHA-256 (when applicable), and structured browser steps.
3. The WhatsApp publishing package shall include a documented fallback path to `manual_confirmed` status for cases where the WhatsApp Web browser session is not authenticated.

### Requirement 5: Confirmação Pós-Execução (`publish-confirm`) e Trilha de Auditoria
**Objective:** As an operator, I want to record post-execution outcomes (`published`, `failed`, or `manual_confirmed`) with publication evidence, so that the editorial queue and append-only audit log reflect real execution state.

#### Acceptance Criteria
1. When `publish-confirm` is invoked for a `planned` queue item, the Scheduling and Publishing Subsystem shall validate and persist the final status (`published`, `failed`, or `manual_confirmed`), publication evidence (such as published post ID, published URL, or dispatch receipt), and optional error reason when `failed`.
2. If `publish-confirm` is invoked for an item not in `planned` status, or without required evidence for `published` / `manual_confirmed`, or without a reason for `failed`, then the Scheduling and Publishing Subsystem shall reject the confirmation with a deterministic validation error.
3. When any scheduling, planning, rescheduling, cancellation, or confirmation transition occurs, the Scheduling and Publishing Subsystem shall append an immutable event entry to `audit_log` in `business.db`.

### Requirement 6: Exportação do Calendário Editorial e Fila de Publicação
**Objective:** As an operator, I want deterministic JSON and Markdown exports of the editorial calendar and publishing queue confined to the project workspace, so that schedules and statuses can be reviewed and audited offline.

#### Acceptance Criteria
1. When exporting the editorial calendar and publishing queue for a project, the Scheduling and Publishing Subsystem shall write deterministic JSON and Markdown files confined under `workspaces/<project_slug>/exports/publishing/`.
2. The exported calendar and queue artifacts shall include project metadata, scheduled slots ordered chronologically in `America/Sao_Paulo`, queue statuses, target channels/accounts, piece IDs, media SHA-256 references, and confirmation evidences.

### Requirement 7: Interface CLI, Segurança e Conformidade Arquitetural
**Objective:** As a developer and operator, I want all scheduling and publishing CLI subcommands to enforce integrity and security invariants with clear `--help` examples and zero external core dependencies, so that the Meta Muse runtime remains deterministic and hardened.

#### Acceptance Criteria
1. When any new Scheduling and Publishing CLI subcommand is invoked, the CLI shall execute the `verify-integrity` gate (`RN-SEC-01`) before running operations and enforce invariants `RN-SEC-01` through `RN-SEC-06`.
2. The CLI shall provide explicit literal examples in `--help` for all new JSON and file-path flags.
3. The `automation/core/` package shall remain 100% Python 3.12 Standard Library with zero third-party imports (verified by static `ast` test) and zero placeholders under `automation/`.
4. The automated `pytest` suite shall remain 100% offline and deterministic (zero real network calls, real browser launches, or `/opt/hatch/bin/*` invocations) with zero regressions across all 95 existing tests.

### Requirement 8: Skill Especialista (`pp_publishing`) e Roteamento no Orquestrador
**Objective:** As an operator using Meta Muse, I want a dedicated distribution specialist skill and orchestrator routing, so that scheduling, HITL publishing plans, and WhatsApp Web browser guidance are executed consistently.

#### Acceptance Criteria
1. The repository shall include `automation/skills/pp_publishing/skill.yaml` with `name: pp_publishing`, `category: "Work and knowledge"`, and `include_in_prompt: false`.
2. The `automation/skills/pp_publishing/SKILL.md` file shall incorporate the **Head de Distribuição & Social Media Ops** profile (channel peak windows, anti-cannibalization spacing, native format adaptation, HITL flow for CLI connectors, and guided WhatsApp Web execution in the Muse browser) and standardized CLI commands (`cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`).
3. The `automation/skills/pp_orchestrator/SKILL.md` file shall include minimal routing instructions directing scheduling and publishing requests to `pp_publishing` after `validate-skill-access`.
