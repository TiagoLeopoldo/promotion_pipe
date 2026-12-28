# Documento de Design Técnico — `analytics-and-observability`

## Overview

**Propósito**: A Feature 4 (`analytics-and-observability`) entrega a camada determinística de ingestão de métricas sociais, importação de relatórios de fundo de funil de marketplaces de afiliação, consolidação de KPIs, termômetro de metas `30/60/90` dias e recomendações consultivas estruturadas, além da skill especialista `pp_analytics`, roteamento no `pp_orchestrator` e documentação de fallback em `pp_infra_channels`.

**Usuários**: O operador/afiliado (via revisão consultiva de relatórios e decisões manuais de ajuste) e o agente Meta Muse (via CLI determinística `automation/core/cli.py` e skill `pp_analytics`).

**Impacto**: Mantém `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, `config.py` e `security_guard.py` intactos; adiciona `automation/core/analytics_engine.py` e `automation/skills/pp_analytics/`; estende de forma aditiva e retrocompatível `contracts.py`, `state_store.py`, `cli.py`, `pp_orchestrator/SKILL.md`, `pp_infra_channels/SKILL.md` e `manifest.sha256`.

### Goals
- Consumir exclusivamente `latest_approved` de `editorial_and_goals` (obrigatório) e `business_core` (opcional, com `business_core_available: false` quando ausente).
- Ingerir snapshots sociais (`instagram`, `facebook_cli`, `threads`) validando `--account-id` em `ActionClass.READ` (`RN-SEC-04`), datas `YYYY-MM-DD` e limites numéricos finitos (`math.isfinite`).
- Importar relatórios CSV/JSON de marketplaces confinados via `resolve_confined_path`, com parser stdlib pura e deduplicação por `file_sha256` (`DUPLICATE_IMPORT`).
- Calcular KPIs com proteção contra divisão por zero (`0.0`), classificar termômetro (`on_track`, `warning`, `critical`), gerar recomendações consultivas sem mutar `strategy_dimensions` e exportar JSON/Markdown em `workspaces/<project_slug>/exports/analytics/`.

### Non-Goals
- Coleta automática via cron em background ou chamadas reais de rede na suíte `pytest`.
- Alteração automática de `strategy_dimensions` ou pesos editoriais.
- Dossiê de produtos, roteiros, Google Flow ou edição de vídeo (Feature 5).
- Agendamento ou publicação de conteúdo nas redes sociais (Feature 6).

---

## Architecture

### Existing Architecture Analysis
- **Arquitetura em Dois Planos**: `automation/` é imutável em runtime (`RN-SEC-01`, `manifest.sha256`); dados e exportações ficam isolados em `workspaces/<project_slug>/`.
- **Núcleo Stdlib Pura**: `automation/core/` usa exclusivamente Python 3.12 Standard Library, validado via `ast` em `tests/test_quality_gates.py`.
- **Retrocompatibilidade**: Workspaces das Features 1–3 recebem as novas tabelas via migração idempotente `_ensure_analytics_schema` no `StateStore`.

### Architecture Pattern & Boundary Map

```mermaid
flowchart LR
    M["Meta Muse (pp_orchestrator -> pp_analytics)"] --> CLI["automation/core/cli.py (gate RN-SEC-01)"]
    CLI --> ENG["analytics_engine.py (Ingestão + Importação + KPIs + Termômetro)"]
    ENG --> SG["security_guard.py (ActionClass.READ / RN-SEC-04)"]
    ENG --> ST["state_store.py (business.db + audit_log + resolve_confined_path)"]
    SG --> ST
    ENG -. leitura apenas .-> STR["strategy_dimensions (latest_approved)"]
    ENG --> EXP["workspaces/<slug>/exports/analytics/ (JSON + Markdown)"]
```

**Architecture Integration**:
- **Padrão selecionado**: **Opção C — Abordagem Híbrida** (`AnalyticsEngine` dedicado + reuso de `SecurityGuard`, `resolve_confined_path` e `StateStore`).
- **Fronteiras preservadas**: `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, `config.py` e `security_guard.py` permanecem inalterados.
- **Alinhamento ao Steering**: Stdlib pura (`csv`, `json`, `statistics`, `math`, `datetime`, `hashlib`), `audit_log` *append-only* e isolamento `pp_*` (`RN-SEC-06`).

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|---|---|---|---|
| Runtime / Core | Python 3.12 (Standard Library only) | Ingestão social, parser CSV/JSON, KPIs, termômetro e CLI | `csv`, `json`, `math`, `statistics`, `datetime`, `hashlib`, `sqlite3`, `argparse`, `uuid` |
| Persistência | SQLite (`business.db`) | Snapshots sociais, importações/métricas de marketplace e `audit_log` | Migração idempotente `_ensure_analytics_schema` |
| Testes | `pytest` + `pyyaml` (dev only) | Testes unitários, CLI, segurança, `ast` e `manifest.sha256` | 100% offline e determinístico |
| Skills Muse | `pp_analytics`, `pp_orchestrator`, `pp_infra_channels` | Roteamento, execução CLI e fallback Cloudflare | `include_in_prompt: false` em `pp_analytics` |

---

## System Flows

### Fluxo 1: Ingestão Social (`ActionClass.READ`) e Importação Marketplace (CSV/JSON)

```mermaid
sequenceDiagram
    participant CLI as cli.py (RN-SEC-01)
    participant Eng as AnalyticsEngine
    participant SG as SecurityGuard
    participant Store as StateStore

    alt Ingestão Social
        CLI->>Eng: ingest_social_snapshot(slug, channel, account_id, period_start, period_end, metrics)
        Eng->>SG: validate_external_action(ActionClass.READ, connector=channel, target_account_id=account_id)
        SG->>Store: Valida ProjectBinding (RN-SEC-04) + grava external_actions/audit_log
        Eng->>Eng: Valida datas YYYY-MM-DD, math.isfinite, >= 0, retention_pct in [0, 100]
        Eng->>Store: save_social_snapshot + append_audit_log
    else Importação Marketplace
        CLI->>Eng: import_marketplace_report(slug, marketplace, file_path)
        Eng->>Store: resolve_confined_path(workspace_dir, file_path)
        Eng->>Eng: Calcula file_sha256 + parse CSV/JSON (stdlib) + valida colunas e finitude
        Eng->>Store: Verifica duplicidade (file_sha256) -> se existir, erro DUPLICATE_IMPORT
        Eng->>Store: save_marketplace_import + append_audit_log
    end
```

### Fluxo 2: Consolidação de KPIs, Termômetro `30/60/90` e Exportação Consultiva

```mermaid
flowchart TD
    A["generate_report(slug, horizon, period_start?, period_end?)"] --> B{"editorial_and_goals\nlatest_approved existe?"}
    B -- Não --> ERR["Erro PRECONDITION_FAILED"]
    B -- Sim --> C["Lê business_core latest_approved (opcional)"]
    C --> D["Agrega social_metric_snapshots + marketplace_metrics"]
    D --> E["Calcula KPIs (divisão por 0 -> 0.0)"]
    E --> F["Avalia metas top/middle/bottom + alert_thresholds -> on_track/warning/critical"]
    F --> G["Gera recomendações consultivas (sem mutar strategy_dimensions)"]
    G --> H["Exporta JSON + Markdown em exports/analytics/ + audit_log"]
```

---

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|---|---|---|---|---|
| 1.1–1.5 | Stdlib pura, `verify-integrity`, zero placeholders, `--help` com exemplos, `pytest` offline | `cli.py`, `analytics_engine.py`, `tests/*` | `_build_parser`, `_dispatch` | Fluxo 1, 2 |
| 2.1–2.3 | Portão `latest_approved` (`editorial_and_goals` obrigatório, `business_core` opcional) | `analytics_engine.py`, `state_store.py` | `get_dimension_versions`, `generate_report` | Fluxo 2 |
| 3.1–3.5 | Ingestão social, `ActionClass.READ` (`RN-SEC-04`), datas ISO-8601, `math.isfinite`, `[0, 100]` | `analytics_engine.py`, `security_guard.py`, `state_store.py` | `ingest_social_snapshot`, `save_social_snapshot` | Fluxo 1 |
| 4.1–4.6 | Importação CSV/JSON confinada, normalização numérica, `file_sha256` anti-duplicação | `analytics_engine.py`, `state_store.py`, `contracts.py` | `import_marketplace_report`, `resolve_confined_path`, `save_marketplace_import` | Fluxo 1 |
| 5.1–5.5 | KPIs (div/0 -> `0.0`), termômetro `30/60/90`, recomendações consultivas, export JSON/MD | `analytics_engine.py`, `state_store.py` | `generate_report`, `_evaluate_thermometer`, `_build_recommendations` | Fluxo 2 |
| 6.1–6.4 | Skill `pp_analytics`, roteamento `pp_orchestrator`, fallback `pp_infra_channels`, `manifest.sha256` | `pp_analytics/*`, `pp_orchestrator/SKILL.md`, `pp_infra_channels/SKILL.md`, `manifest.sha256` | CLI `pp_analytics` | — |

---

## Components and Interfaces

| Component | Domain / Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|---|---|---|---|---|---|
| `AnalyticsEngine` | `automation/core/analytics_engine.py` | Ingestão social, parser CSV/JSON, KPIs, termômetro, recomendações e exportação | 1.1, 2.1–5.5 | `StateStore` (P0), `SecurityGuard` (P0) | `ValidationError`, `ExternalActionEnvelope` |
| `StateStore` (extensão) | `automation/core/state_store.py` | Schema SQLite analítico (`_ensure_analytics_schema`) e queries agregadas | 3.5, 4.4–4.6, 5.5 | `sqlite3` (P0) | Tabelas `social_metric_snapshots`, `marketplace_imports`, `marketplace_metrics` |
| `contracts.py` (extensão) | `automation/core/contracts.py` | Constantes/códigos de erro (`DUPLICATE_IMPORT`, `PRECONDITION_FAILED`) se necessário | 2.3, 4.5 | — | `ValidationError` |
| `cli.py` (extensão) | `automation/core/cli.py` | Subcomandos `analytics-ingest-social`, `analytics-import-marketplace`, `analytics-report` | 1.2, 1.4 | `AnalyticsEngine` (P0) | JSON stdout + exit codes determinísticos |
| `pp_analytics` + skills | `automation/skills/` | Skill especialista, roteamento no orquestrador e fallback Cloudflare | 6.1–6.4 | `cli.py` (P0) | `skill.yaml` (`include_in_prompt: false`) |

### `AnalyticsEngine` (`automation/core/analytics_engine.py`)

- **Responsabilidade**: Orquestrar validação, normalização, cálculos e geração de relatórios sem mutar `strategy_dimensions`.
- **Contratos de Métodos Públicos**:
  - `ingest_social_snapshot(project_slug: str, channel: str, account_id: str, period_start: str, period_end: str, metrics: dict[str, Any]) -> dict[str, Any]`
    - Valida `channel in {"instagram", "facebook_cli", "threads"}`.
    - Valida `period_start` e `period_end` com regex estrita `^\d{4}-\d{2}-\d{2}$` seguida de `datetime.date.fromisoformat` (evitando formatos compactos como `20261228` aceitos no Python 3.12, timestamps ou strings inválidas) e `period_start <= period_end`.
    - Chama `SecurityGuard.validate_external_action` com `ExternalActionEnvelope(action_id=f"analytics_read_{uuid.uuid4().hex[:12]}", project_slug=project_slug, action_class=ActionClass.READ, connector=ConnectorName(channel), target_account_id=account_id)`.
    - Valida `reach`, `impressions`, `views`, `bio_link_clicks`, `engagement` (finitos via `math.isfinite`, `>= 0`) e `retention_pct` (finito, em `[0.0, 100.0]`).
  - `import_marketplace_report(project_slug: str, marketplace: str, file_path: str) -> dict[str, Any]`
    - Resolve `file_path` via `resolve_confined_path(store.workspace_dir(project_slug), file_path)`. Rejeita extensões diferentes de `.csv` e `.json` ou arquivo inexistente.
    - Calcula `file_sha256` do conteúdo bruto em bytes.
    - Normaliza linhas/registros exigindo colunas `clicks`, `orders`, `gross_revenue`, `net_commission` (opcionais: `date` validada com regex `^\d{4}-\d{2}-\d{2}$` + `datetime.date.fromisoformat` se presente, `program` string); rejeita arquivos CSV sem linhas de dados ou JSON vazio (`[]`) com `ValidationError`.
    - Normalização numérica: aceita ponto decimal (`123.45`) e vírgula decimal simples (`123,45` quando sem ponto); rejeita strings malformadas, booleanos, negativos, `NaN` e `Inf` (`math.isfinite`).
    - Se `file_sha256` já existir para `project_slug`, levanta `ValidationError(..., code="DUPLICATE_IMPORT")`.
  - `generate_report(project_slug: str, horizon: str, period_start: str | None = None, period_end: str | None = None) -> dict[str, Any]`
    - Valida `horizon in {"30_days", "60_days", "90_days"}` e datas opcionais (`^\d{4}-\d{2}-\d{2}$` + `datetime.date.fromisoformat`, `period_start <= period_end`). Quando `period_start`/`period_end` forem informados, `social_metric_snapshots` são filtrados por `period_start >= filter_start AND period_end <= filter_end` (conforme os limites fornecidos) e `marketplace_metrics` são filtrados por `metric_date` dentro do intervalo (omitindo linhas sem `metric_date` quando filtro de data estiver ativo); quando nenhum filtro de data for passado, agrega todos os registros do projeto.
    - Exige `latest_approved` de `editorial_and_goals` (se ausente, `ValidationError(..., code="PRECONDITION_FAILED")`).
    - Lê `latest_approved` de `business_core` se existir (`business_core_available: True/False`).
    - Calcula KPIs com proteção contra divisão por zero (`0.0` quando denominador `== 0`):
      - Topo: `total_reach`, `total_impressions`, `total_views`, `total_engagement`
      - Meio: `social_clicks` (`bio_link_clicks`), `marketplace_clicks`, `total_clicks` (`social_clicks + marketplace_clicks`), `ctr_pct` (`(social_clicks / total_impressions) * 100` se `total_impressions > 0` senão `0.0`), `avg_retention_pct` (`statistics.fmean` das retenções registradas ou `0.0`)
      - Fundo: `total_orders`, `total_gross_revenue`, `total_net_commission`, `conversion_rate_pct` (`(total_orders / total_clicks) * 100` se `total_clicks > 0` senão `0.0`), `epc` (`total_net_commission / total_clicks` se `total_clicks > 0` senão `0.0`), `avg_ticket` (`total_gross_revenue / total_orders` se `total_orders > 0` senão `0.0`).
    - **Mapeamento Determinístico de Termômetro**:
      - `goals[horizon]["top"]` vs `total_reach` (ou `total_views` se `total_reach == 0` e `total_views > 0`).
      - `goals[horizon]["middle"]` vs `total_clicks`.
      - `goals[horizon]["bottom"]` vs `total_orders`.
      - Classificação por meta (protegida contra `target <= 0`: se `target <= 0`, não divide por zero e classifica como `on_track` quando `measured >= 0` ou emite alerta seguro): `ratio = measured / target` → `>= 1.0` → `on_track`; `>= 0.70` → `warning`; `< 0.70` → `critical`.
      - `alert_thresholds`: suporta dinamicamente `min_ctr_pct` (vs `ctr_pct`), `min_retention_3s_pct` / `min_retention_pct` (vs `avg_retention_pct`) e `min_conversion_rate_pct` (vs `conversion_rate_pct`). Classificação (protegida contra `threshold <= 0`): `measured >= threshold` → `on_track`; `measured >= 0.70 * threshold` → `warning`; `< 0.70 * threshold` → `critical`.
      - Status geral: `critical` se houver qualquer indicador `critical`; senão `warning` se houver qualquer `warning`; senão `on_track`.
    - **Comparativos `business_core` (quando `business_core_available == True`)**: compara `avg_commission_per_order` vs `min_acceptable_commission` e `avg_ticket` vs `[ticket_min, ticket_max]`, gerando alertas consultivos em caso de desvio.
    - **Recomendações Estruturadas**: lista de objetos `{category, severity, trigger_indicator, measured_value, expected_threshold, suggested_action}` gerados deterministicamente para cada indicador em `warning` ou `critical`.
    - **Exportação Confinada**: grava `workspaces/<project_slug>/exports/analytics/analytics_<horizon>_report.json` e `.md` via `resolve_confined_path`, e registra evento em `audit_log`.

### CLI (`automation/core/cli.py`)
- Todos os novos subcomandos executam após `verify_integrity` (`RN-SEC-01`) em `_dispatch`:
  1. `analytics-ingest-social`: `--project-slug`, `--channel {instagram,facebook_cli,threads}`, `--account-id`, `--period-start`, `--period-end`, `--metrics-json` ou `--metrics-file` (com exemplo literal no `--help`).
  2. `analytics-import-marketplace`: `--project-slug`, `--marketplace`, `--file-path` (relativo ao workspace, com exemplo literal no `--help`).
  3. `analytics-report`: `--project-slug`, `--horizon {30_days,60_days,90_days}`, opcionais `--period-start`, `--period-end` (com exemplo literal `YYYY-MM-DD` no `--help`).

---

## Data Models

### Schema SQLite (`_ensure_analytics_schema` + `_init_schema` em `state_store.py`)

```sql
CREATE TABLE IF NOT EXISTS social_metric_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_slug TEXT NOT NULL,
    channel TEXT NOT NULL,
    account_id TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    reach INTEGER NOT NULL,
    impressions INTEGER NOT NULL,
    views INTEGER NOT NULL,
    retention_pct REAL NOT NULL,
    bio_link_clicks INTEGER NOT NULL,
    engagement INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS marketplace_imports (
    import_id TEXT PRIMARY KEY,
    project_slug TEXT NOT NULL,
    marketplace TEXT NOT NULL,
    source_relpath TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    totals_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(project_slug, file_sha256)
);

CREATE TABLE IF NOT EXISTS marketplace_metrics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    import_id TEXT NOT NULL,
    project_slug TEXT NOT NULL,
    marketplace TEXT NOT NULL,
    metric_date TEXT,
    program TEXT,
    clicks INTEGER NOT NULL,
    orders INTEGER NOT NULL,
    gross_revenue REAL NOT NULL,
    net_commission REAL NOT NULL,
    created_at TEXT NOT NULL
);
```

---

## Error Handling & Testing Strategy

- **Erros Determinísticos**: Todos os erros retornam JSON estruturado via `PromotionPipeError` (`ValidationError`, `AccountScopeError`, `PathTraversalError`, `IntegrityError`) com exit codes determinísticos (`1`, `2`, `3`).
- **Estratégia de Testes Offline (`pytest`)**:
  - `test_analytics_engine.py`: ingestão social nos 3 modos (`zero`, `existing_readonly`, `existing_active`), bloqueio `RN-SEC-04`, rejeição de `NaN`/`Inf`/negativos/datas inválidas/retenção `> 100`, importação CSV e JSON (incluindo vírgula decimal BR), rejeição `DUPLICATE_IMPORT` por SHA-256, confinamento `PathTraversalError`, portão `latest_approved` (drafts ignorados, `business_core` opcional com `business_core_available: false`), divisão por zero (`0.0`), classificação `on_track`/`warning`/`critical`, recomendações consultivas sem mutar `strategy_dimensions`, exportação JSON/MD.
  - `test_cli_analytics.py`: execução dos 3 novos subcomandos CLI, gate `verify-integrity` (`RN-SEC-01`) e presença de exemplos literais no `--help`.
  - Regressão zero nos **75 testes existentes**, `test_quality_gates.py` (`ast` stdlib pura, zero placeholders) e `test_skills_conformity.py` (`pp_analytics` com `include_in_prompt: false`).
