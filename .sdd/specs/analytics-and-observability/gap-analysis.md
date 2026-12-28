# Análise de Lacunas (*Gap Analysis*) — `analytics-and-observability`

## 1. Investigação do Estado Atual e Mapeamento Requisito → Ativo

O codebase atual possui **75 testes passando** (`.venv/bin/pytest -q`) e **18 arquivos verificados** no `automation/manifest.sha256` (`verify-integrity` 18/18). A arquitetura em Dois Planos e a separação por motores (`StrategyEngine`, `VisualAssetManager`, `InfraChannelsEngine`) já fornecem padrões consolidados para validação, persistência SQLite, confinamento de caminhos e CLI JSON.

### Mapeamento Requisito → Ativo Existente

| Requisito / Domínio | Ativo(s) Existente(s) | Situação Atual | Lacuna / Restrição (*Tag*) |
| :--- | :--- | :--- | :--- |
| **R1 — Segurança, Stdlib, CLI e Qualidade** | `automation/core/cli.py`, `tests/test_quality_gates.py`, `tests/test_integrity.py` | `cli.py` já executa `verify-integrity` antes de `_dispatch`; `test_core_uses_only_python_stdlib` valida imports via `ast`; `test_no_placeholders_in_automation` bloqueia `TODO/TBD/{{...}}`. | **Constraint**: Novos subcomandos devem passar por `verify-integrity`, usar apenas stdlib (`csv`, `json`, `statistics`, `datetime`) e trazer exemplos literais no `--help` de flags JSON/caminho. |
| **R2 — Portão `latest_approved`** | `automation/core/strategy_engine.py`, `automation/core/state_store.py` (`get_dimension_versions`) | `get_dimension_versions(slug, dim)` retorna `latest_approved` e `active_draft`. `InfraChannelsEngine._require_approved_dimension` já implementa o padrão de bloqueio se `latest_approved is None`. `editorial_and_goals` valida `goals` (`30_days`, `60_days`, `90_days` com `top`, `middle`, `bottom`) e `alert_thresholds`. `business_core` valida `affiliate_programs`, `ticket_min`, `ticket_max`, `min_acceptable_commission`. | **Missing / Constraint**: Não há engine de analytics consumindo `editorial_and_goals` e `business_core`. **Constraint**: `goals[horizon]` nos testes existentes usa inteiros/números simples (`{"top": 5000, "middle": 300, "bottom": 15}`) e `alert_thresholds` usa chaves como `min_ctr_pct`, `min_retention_3s_pct`; o motor deve suportar esse schema exato sem quebrar `StrategyEngine`. |
| **R3 — Ingestão Social (`instagram`, `facebook_cli`, `threads`)** | `automation/core/contracts.py`, `automation/core/security_guard.py`, `automation/core/state_store.py` | `ConnectorName` já define `INSTAGRAM`, `FACEBOOK_CLI`, `THREADS`. `SecurityGuard.validate_external_action` suporta `ActionClass.READ`: valida `ProjectBinding` (`RN-SEC-04`), **não** exige `idempotency_key` nem `evidence_ids`, **não** bloqueia `existing_readonly`, e grava em `external_actions` + `audit_log`. | **Missing**: Não existem contratos/estruturas nem tabelas SQLite para `social_metrics_snapshots`, nem validação numérica (`>= 0`, percentuais `[0, 100]`, `period_start <= period_end`). |
| **R4 — Importação Marketplaces (CSV/JSON)** | `automation/core/state_store.py` (`resolve_confined_path`), `automation/core/contracts.py` | `resolve_confined_path` já bloqueia `PathTraversalError` fora do workspace. `hashlib` já é usado em `integrity.py`, `media_inspect.py` e `infra_channels_engine.py`. | **Missing**: Não há parser stdlib (`csv`, `json`) para relatórios de afiliação, nem tabela SQLite para registros de fundo de funil e controle de deduplicação por `file_sha256` + `audit_log`. |
| **R5 — Motor de KPIs, Termômetro 30/60/90 e Recomendações** | `automation/core/strategy_engine.py`, `automation/core/infra_channels_engine.py` | Padrão de exportação confinada em `workspaces/<slug>/exports/` já existe em `StrategyEngine.export_dossier` e `InfraChannelsEngine._write_channel_exports`. | **Missing**: Não existe motor de cálculo de KPIs (topo/meio/fundo, CTR, taxa de conversão, EPC, ticket médio real), classificação `on_track` / `warning` / `critical`, gerador de recomendações consultivas nem exportador JSON/MD em `exports/analytics/`. |
| **R6 — Skills, Roteamento e Melhoria Herdada** | `automation/skills/pp_orchestrator/SKILL.md`, `automation/skills/pp_infra_channels/SKILL.md`, `automation/manifest.sha256`, `tests/test_skills_conformity.py` | `test_skills_conformity.py` valida `skill.yaml` (`name`, `title`, `description`, `category`, `include_in_prompt == False` para especialistas) e `SKILL.md`. `manifest.sha256` lista os 18 arquivos protegidos. | **Missing**: Criar `automation/skills/pp_analytics/{skill.yaml,SKILL.md}`; atualizar `pp_orchestrator/SKILL.md` com rota para `pp_analytics`; atualizar `pp_infra_channels/SKILL.md` com fallback de Direct Upload no painel Cloudflare Pages; regenerar `manifest.sha256`. |

---

## 2. Análise Detalhada de Impacto nos Arquivos Existentes

- **`automation/core/contracts.py`**: Impacto **baixo/aditivo**. Pode receber novos `ValidationError` específicos (ou reutilizar `ValidationError` com `code` explícito, ex.: `PRECONDITION_FAILED`, `DUPLICATE_IMPORT`, `INVALID_METRIC`) e dataclasses tipadas opcionais para snapshots sociais e importações de marketplace. Nenhuma quebra nos enums (`ActionClass`, `ConnectorName`, `WorkspaceMode`) ou exceções existentes.
- **`automation/core/config.py`**: Impacto **nulo**. `validate_project_slug`, `load_project_config` e `save_project_config` já atendem integralmente; sem alterações necessárias.
- **`automation/core/security_guard.py`**: Impacto **nulo ou mínimo**. `validate_external_action` já trata `ActionClass.READ` exatamente como exigido (`RN-SEC-04` sem `idempotency_key`, compatível com `zero`, `existing_readonly` e `existing_active`). Deve ser reutilizado diretamente sem alterar sua assinatura ou regras.
- **`automation/core/state_store.py`**: Impacto **médio/aditivo**. Seguir o mesmo padrão de `_ensure_strategy_schema` e `_ensure_infra_schema`: adicionar `_ensure_analytics_schema(db_path)` (e criar as tabelas também em `_init_schema`) com:
  1. `social_metric_snapshots` (canal, `account_id`, janela `period_start`/`period_end`, métricas normalizadas, `created_at`)
  2. `marketplace_imports` (`import_id`, `project_slug`, `marketplace`, `source_relpath`, `file_sha256` `UNIQUE(project_slug, file_sha256)`, `row_count`, `totals_json`, `created_at`)
  3. `marketplace_metrics` (registros normalizados de cliques, pedidos, receita bruta, comissão líquida por data/programa)
  Nenhuma alteração nas tabelas existentes (`project_metadata`, `research_consents`, `external_actions`, `audit_log`, `strategy_dimensions`, `visual_assets`, `published_endpoints`, `channel_states`).
- **`automation/core/strategy_engine.py`**: Impacto **nulo**. Consumido apenas em modo leitura via `StateStore.get_dimension_versions(project_slug, "editorial_and_goals")["latest_approved"]` e `["business_core"]["latest_approved"]`.
- **`automation/core/media_inspect.py` e `automation/core/infra_channels_engine.py`**: Impacto **nulo**. Nenhum acoplamento direto necessário.
- **`automation/core/cli.py`**: Impacto **médio/aditivo**. Adicionar novos subcomandos (ex.: `analytics-ingest-social`, `analytics-import-marketplace`, `analytics-report`) com `--help` contendo exemplos literais para flags JSON e de caminho, todos protegidos pelo gate `verify-integrity` já existente em `_dispatch()`.
- **`automation/skills/pp_orchestrator/SKILL.md`**: Impacto **mínimo/aditivo**. Adicionar 1 linha na seção `Roteamento de Skills Especialistas` direcionando métricas, importação de vendas e diagnóstico de performance para `pp_analytics` após `validate-skill-access`.
- **`automation/skills/pp_infra_channels/SKILL.md`**: Impacto **mínimo/aditivo** (melhoria herdada do Smoke Test 3). Documentar fallback oficial de Direct Upload via painel da Cloudflare Pages quando `/opt/hatch/bin/cloudflare` não possuir os escopos `page.read`/`page.write`, mantendo `pages-register-url` e `channels-confirm`.
- **`automation/manifest.sha256`**: Impacto **obrigatório de atualização**. Incluirá o novo módulo (`core/analytics_engine.py`), a nova skill (`skills/pp_analytics/SKILL.md`, `skills/pp_analytics/skill.yaml`) e os arquivos atualizados (`cli.py`, `state_store.py`, `contracts.py`, `pp_orchestrator/SKILL.md`, `pp_infra_channels/SKILL.md`) via `build-manifest`.
- **75 testes existentes (`tests/`)**: Regressão esperada **zero**. Atenção especial a `test_integrity.py` (que verifica `manifest.sha256` sincronizado), `test_skills_conformity.py` (que exige `include_in_prompt: false` em `pp_analytics/skill.yaml` e categoria válida) e `test_quality_gates.py` (stdlib pura via `ast` e zero placeholders).

---

## 3. Opções de Abordagem de Implementação

### Opção A: Estender Componentes Existentes (`strategy_engine.py` ou `infra_channels_engine.py`)
- **Racional**: Reaproveitar `StrategyEngine` para leitura de metas e geração de relatórios em `exports/`.
- **Prós**: ✅ Menos arquivos novos no núcleo; reaproveita helpers de formatação.
- **Contras**: ❌ Viola responsabilidade única (mistura definição estratégica/WCAG ou deploy Cloudflare com ingestão CSV/JSON e cálculo de KPIs); aumenta acoplamento e risco de regressão nos testes da Feature 2/3.

### Opção B: Novo Módulo Dedicado (`analytics_engine.py`) + Extensão Mínima de Persistência/CLI
- **Racional**: Criar `automation/core/analytics_engine.py` (`AnalyticsEngine`) isolado para ingestão social, parser CSV/JSON de marketplaces, cálculo de KPIs/termômetro/recomendações e exportação JSON/MD, estendendo apenas `state_store.py` (novas tabelas via `_ensure_analytics_schema`), `contracts.py` (se necessário) e `cli.py` (subcomandos).
- **Prós**: ✅ Separação limpa de responsabilidades espelhando `StrategyEngine` e `InfraChannelsEngine`; facilita testes unitários isolados e offline; risco mínimo de regressão nos 75 testes existentes.
- **Contras**: ❌ Adiciona 1 novo módulo Python no `automation/core/` e exige atualização do `manifest.sha256`.

### Opção C: Abordagem Híbrida com Reuso de `SecurityGuard` e `StateStore`
- **Racional**: Igual à Opção B na criação de `AnalyticsEngine`, mas delegando explicitamente a validação de `--account-id` social ao `SecurityGuard.validate_external_action` (`ActionClass.READ`) e o confinamento de arquivos CSV/JSON ao `resolve_confined_path` do `StateStore`, evitando qualquer duplicação de lógica de segurança.
- **Prós**: ✅ Máxima aderência DRY/KISS e às invariantes `RN-SEC-01`..`06`; zero duplicação de guardas; mantém `security_guard.py` intacto.
- **Contras**: ❌ Exige atenção na fase de design para alinhar o contrato de `ExternalActionEnvelope` no modo `READ` (ex.: `action_id` gerado ou determinístico quando chamado via CLI de ingestão).

---

## 4. Complexidade, Riscos e Recomendações para a Fase de Design

- **Esforço Estimado**: **M (3–5 dias / 1 ciclo focado)** — segue exatamente os padrões já estabelecidos nas Features 2 e 3 (`Engine` dedicado + `StateStore` aditivo + `CLI` + `Skill` + `pytest` offline), usando apenas stdlib.
- **Risco**: **Baixo** — tecnologia 100% conhecida (Python 3.12 stdlib, SQLite, `csv`, `json`), escopo fechado (somente leitura/consultivo sobre estratégia, sem chamadas de rede).

### Recomendações para o Design (`design.md`)
1. **Abordagem preferida**: **Opção C (Híbrida)** — criar `automation/core/analytics_engine.py` (`AnalyticsEngine`) reutilizando `SecurityGuard.validate_external_action(ActionClass.READ)` para `--account-id`, `resolve_confined_path` para CSV/JSON e `StateStore` com `_ensure_analytics_schema` para retrocompatibilidade de workspaces existentes.
2. **Alinhamento de contratos de metas (`Research Needed` / Decisão de Design)**: Definir no `design.md` o mapeamento exato entre `editorial_and_goals.goals[horizon]` (`top`, `middle`, `bottom`) + `alert_thresholds` (`min_ctr_pct`, `min_retention_3s_pct`, etc.) e os KPIs calculados (alcance/impressões/views vs. `top`; cliques/CTR/retenção vs. `middle`; pedidos/conversão/comissão/EPC vs. `bottom` + referência de `business_core.min_acceptable_commission` e faixa `ticket_min`..`ticket_max`), garantindo tratamento seguro para chaves opcionais.
3. **Normalização CSV/JSON**: Especificar no `design.md` o conjunto exato de colunas aceitas (e eventuais aliases explícitos) para CSV/JSON de marketplaces, formato numérico (ponto decimal vs. vírgula, rejeição de `NaN`/`Inf`/negativos) e política de resposta em reimportação com mesmo `file_sha256`.
