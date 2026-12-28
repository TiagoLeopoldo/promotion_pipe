# Registro de Pesquisa e Decisões de Design — `analytics-and-observability`

## Summary
- **Feature**: `analytics-and-observability` (Feature 4)
- **Discovery Scope**: Extension (extensão sobre `core-security-foundation`, `strategy-and-brand` e `infra-and-channels`)
- **Key Findings**:
  - `SecurityGuard.validate_external_action` já implementa `ActionClass.READ` compatível com `zero`, `existing_readonly` e `existing_active` sem exigir `idempotency_key` ou `evidence_ids`, permitindo reuso direto na ingestão social (`RN-SEC-04`).
  - `StrategyEngine` valida `editorial_and_goals.goals` com chaves `30_days`, `60_days`, `90_days` contendo `top`, `middle`, `bottom` numéricos e `alert_thresholds` como dicionário numérico (`min_ctr_pct`, `min_retention_3s_pct`, etc.).
  - `StateStore` utiliza o padrão de migração idempotente (`_ensure_strategy_schema`, `_ensure_infra_schema`), permitindo adicionar tabelas de analytics sem quebrar workspaces existentes.

## Research Log

### 1. Reuso de `SecurityGuard` em `ActionClass.READ`
- **Context**: Necessidade de validar `--account-id` na ingestão de métricas sociais (`instagram`, `facebook_cli`, `threads`) nos 3 modos de workspace.
- **Sources Consulted**: `automation/core/security_guard.py` (`validate_external_action`), `automation/core/contracts.py` (`ExternalActionEnvelope`).
- **Findings**: Em `ActionClass.READ`, `validate_external_action` valida `ProjectBinding` (`RN-SEC-04`), não bloqueia `existing_readonly`, não exige `idempotency_key` nem `evidence_ids`, e registra o evento em `external_actions` + `audit_log`.
- **Implications**: `AnalyticsEngine` deve construir um `ExternalActionEnvelope` com `action_id` único (ex.: `f"analytics_read_{uuid.uuid4().hex[:12]}"`), `action_class=ActionClass.READ`, `connector=ConnectorName(channel)` e `target_account_id=account_id`, delegando integralmente a `SecurityGuard`.

### 2. Alinhamento com `editorial_and_goals` e `business_core`
- **Context**: Mapear `latest_approved` de `editorial_and_goals` e `business_core` para o termômetro `30/60/90` dias.
- **Sources Consulted**: `automation/core/strategy_engine.py`, `tests/test_strategy_engine.py`.
- **Findings**: `goals[horizon]` possui `top`, `middle` e `bottom` numéricos; `alert_thresholds` possui limiares como `min_ctr_pct` e `min_retention_3s_pct`. `business_core` possui `min_acceptable_commission`, `ticket_min`, `ticket_max` e `affiliate_programs`, podendo estar ausente em projetos que aprovaram apenas `editorial_and_goals`.
- **Implications**: O motor deve tratar `editorial_and_goals` como pré-condição obrigatória e `business_core` como referência financeira opcional (`business_core_available: bool`).

## Architecture Pattern Evaluation

| Option | Description | Strengths | Risks / Limitations | Notes |
|--------|-------------|-----------|---------------------|-------|
| A — Extend Existing | Adicionar analytics em `strategy_engine.py` | Menos arquivos | Viola SRP e acopla estratégia a CSV/KPIs | Descartada |
| B — Isolated Engine | Novo módulo sem reuso de `SecurityGuard` | Isolamento total | Duplica lógica de `ProjectBinding` | Descartada |
| **C — Hybrid (Selecionada)** | `AnalyticsEngine` dedicado + reuso de `SecurityGuard`, `resolve_confined_path` e `StateStore._ensure_analytics_schema` | DRY, KISS, zero regressão em módulos existentes | Exige coordenação de schema no `StateStore` | Aprovada no `gap-analysis.md` |

## Design Decisions

### Decision: Normalização Numérica Segura (Stdlib)
- **Context**: Relatórios CSV/JSON de marketplaces brasileiros frequentemente usam vírgula decimal (`123,45`), além do risco de `NaN`/`Inf` em JSON ou floats inválidos.
- **Selected Approach**: Helper único de parsing numérico em `analytics_engine.py`: converte string removendo espaços; se contiver `,` e não contiver `.`, substitui `,` por `.`; converte para `float` (ou `int` quando aplicável) e valida `math.isfinite(val)` e `val >= 0`.
- **Trade-offs**: Simples, determinístico e 100% stdlib; formatos com separador de milhar ambíguo (ex.: `1.234,56`) são rejeitados explicitamente em vez de adivinhados, evitando erros silenciosos de escala financeira.

## Risks & Mitigations
- **Divisão por zero em KPIs derivados**: Mitigado com guarda explícita retornando `0.0` quando `impressions == 0`, `clicks == 0` ou `orders == 0`.
- **Reimportação acidental de relatório de marketplace**: Mitigado com constraint `UNIQUE(project_slug, file_sha256)` em `marketplace_imports` e erro explícito `DUPLICATE_IMPORT` antes de inserir linhas.
- **Quebra de `verify-integrity`**: Mitigado regenerando `automation/manifest.sha256` via `build-manifest` após todas as edições em `automation/`.
