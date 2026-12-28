# Plano de Implementação — `analytics-and-observability` (Feature 4)

## 1. Persistência Analítica, Contratos e Ingestão Social (`ActionClass.READ`) (TDD)

- [x] 1.1 Escrever testes unitários de persistência analítica e ingestão social em `tmp_path` (`tests/test_analytics_engine.py`)
  - Testar migração idempotente `_ensure_analytics_schema` (`social_metric_snapshots`, `marketplace_imports`, `marketplace_metrics`) em `business.db` isolado em `tmp_path`, com fechamento explícito de conexões SQLite e retrocompatibilidade com workspaces das Features 1–3.
  - Testar `ingest_social_snapshot` para `instagram`, `facebook_cli` e `threads` nos 3 modos de binding (`zero`, `existing_readonly`, `existing_active`), validando `ActionClass.READ` via `SecurityGuard` (`RN-SEC-04`, sem exigir `idempotency_key`) e bloqueio `AccountScopeError` para `--account-id` não autorizado.
  - Testar rejeição determinística de datas inválidas (inclusive formato compacto `20261228`, timestamps ou `period_start > period_end`), valores negativos, `NaN`/`Inf`/`-Inf` (`math.isfinite`), `retention_pct` fora de `[0, 100]` e canal inválido, garantindo zero persistência parcial.
  - _Requirements: 1.5, 3.1, 3.2, 3.3, 3.4, 3.5_

- [x] 1.2 Implementar extensões em `contracts.py`, `state_store.py` e base de `analytics_engine.py` (`ingest_social_snapshot`)
  - Manter `config.py`, `security_guard.py`, `strategy_engine.py`, `media_inspect.py` e `infra_channels_engine.py` intactos.
  - Adicionar `_ensure_analytics_schema` (e criação em `_init_schema`) e métodos de persistência/consulta agregada em `state_store.py` (`save_social_snapshot`, `list_social_snapshots`, `has_marketplace_import_sha256`, `save_marketplace_import`, `list_marketplace_metrics`) com fechamento explícito de conexões.
  - Criar `automation/core/analytics_engine.py` em Python 3.12 Standard Library pura com validação estrita de datas (`^\d{4}-\d{2}-\d{2}$` + `datetime.date.fromisoformat`), finitude numérica (`math.isfinite`) e `ingest_social_snapshot`.
  - _Requirements: 1.1, 3.1, 3.2, 3.3, 3.4, 3.5_

## 2. Importação de Marketplaces (CSV/JSON), Confinamento e Deduplicação SHA-256 (TDD)

- [x] 2.1 Escrever testes unitários de importação CSV/JSON de marketplaces em `tmp_path` (`tests/test_analytics_engine.py`)
  - Testar importação válida de CSV (incluindo vírgula decimal brasileira `123,45`) e JSON com colunas obrigatórias (`clicks`, `orders`, `gross_revenue`, `net_commission`) e opcionais (`date` em `YYYY-MM-DD`, `program`), validando totais persistidos e registro no `audit_log`.
  - Testar bloqueio de path traversal (`PathTraversalError`) via `resolve_confined_path`, arquivo inexistente, extensão não suportada, CSV sem linhas de dados, JSON vazio (`[]`), colunas obrigatórias ausentes, `date` inválida (`20261228`), valores negativos, `NaN`/`Inf` e strings malformadas (ex.: separador ambíguo).
  - Testar deduplicação por `file_sha256`: segunda importação do mesmo conteúdo falha deterministicamente com `DUPLICATE_IMPORT` sem duplicar linhas nem totais.
  - _Requirements: 1.5, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

- [x] 2.2 Implementar `import_marketplace_report` em `automation/core/analytics_engine.py`
  - Implementar parser stdlib pura (`csv`, `json`) com normalização numérica segura, validação de finitude (`math.isfinite`), verificação de arquivo não vazio, cálculo de `file_sha256` e rejeição explícita `DUPLICATE_IMPORT` antes da persistência em `business.db` + `audit_log`.
  - _Requirements: 1.1, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

## 3. Motor de KPIs, Termômetro 30/60/90 Dias e Recomendações Consultivas (TDD)

- [x] 3.1 Escrever testes unitários do portão `latest_approved`, KPIs, termômetro e exportação em `tmp_path` (`tests/test_analytics_engine.py`)
  - Testar portão de pré-condições: bloqueio `PRECONDITION_FAILED` quando `editorial_and_goals` estiver apenas em `draft` ou ausente; consumo exclusivo de `latest_approved` ignorando `draft` mais recente; funcionamento normal quando `business_core` não possui versão `approved` (`business_core_available: false`).
  - Testar cálculo de KPIs com proteção contra divisão por zero (`impressions == 0`, `clicks == 0`, `orders == 0` retornando `0.0`), proteção contra `target <= 0` / `threshold <= 0` no termômetro, e filtragem determinística por `period_start`/`period_end` (incluindo omissão de linhas sem `metric_date` quando filtro ativo e agregação total quando sem filtro).
  - Testar classificação `on_track` / `warning` / `critical`, geração de recomendações consultivas estruturadas, garantia de não mutação de `strategy_dimensions`, e exportação JSON + Markdown confinada em `workspaces/<project_slug>/exports/analytics/`.
  - _Requirements: 1.5, 2.1, 2.2, 2.3, 5.1, 5.2, 5.3, 5.4, 5.5_

- [x] 3.2 Implementar `generate_report` em `automation/core/analytics_engine.py`
  - Implementar consolidação de topo/meio/fundo, mapeamento determinístico de `goals[horizon]` (`top`/`middle`/`bottom`) e `alert_thresholds`, comparativos opcionais de `business_core`, geração de recomendações consultivas somente leitura e exportação determinística JSON/Markdown confinada em `exports/analytics/` + `audit_log`.
  - _Requirements: 1.1, 2.1, 2.2, 2.3, 5.1, 5.2, 5.3, 5.4, 5.5_

## 4. Subcomandos CLI, Skills, Melhoria Herdada e Portões Finais (TDD)

- [x] 4.1 Escrever testes da CLI (`tests/test_cli_analytics.py`) e validar conformidade de skills (`tests/test_skills_conformity.py`)
  - Testar via `main(["--root-dir", str(tmp_path), ...])` os subcomandos `analytics-ingest-social`, `analytics-import-marketplace` e `analytics-report`, validando saída JSON, código de saída determinístico e gate `verify-integrity` (`RN-SEC-01`).
  - Validar que `--help` de todas as novas flags JSON e de caminho de arquivo exibe exemplo literal claro.
  - Verificar conformidade de `pp_analytics` (`include_in_prompt: false`, `category: "Work and knowledge"`), roteamento em `pp_orchestrator/SKILL.md` e documentação de fallback Direct Upload em `pp_infra_channels/SKILL.md`.
  - _Requirements: 1.2, 1.4, 1.5, 6.1, 6.2, 6.3_

- [x] 4.2 Atualizar `automation/core/cli.py`, criar `automation/skills/pp_analytics/` e atualizar `pp_orchestrator` e `pp_infra_channels`
  - Registrar `analytics-ingest-social`, `analytics-import-marketplace` e `analytics-report` em `cli.py` com exemplos literais no `--help`, atrás do gate `verify-integrity`.
  - Criar `automation/skills/pp_analytics/skill.yaml` e `SKILL.md` enxuto com comandos padronizados (`cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`).
  - Atualizar minimamente `automation/skills/pp_orchestrator/SKILL.md` (roteamento para `pp_analytics` após `validate-skill-access`) e `automation/skills/pp_infra_channels/SKILL.md` (fallback oficial de Direct Upload via painel Cloudflare Pages quando `/opt/hatch/bin/cloudflare` não possuir `page.read`/`page.write`, mantendo `pages-register-url` e `channels-confirm`).
  - _Requirements: 1.2, 1.3, 1.4, 6.1, 6.2, 6.3_

- [x] 4.3 Regenerar `automation/manifest.sha256` e validar todos os portões finais
  - Executar `build-manifest` e `verify-integrity` confirmando `21` arquivos verificados (`RN-SEC-01`).
  - Executar `.venv/bin/pytest -q` confirmando 100% dos testes novos + regressão zero nos **75 testes existentes**, `ast` stdlib pura e zero placeholders sob `automation/`.
  - _Requirements: 1.1, 1.2, 1.3, 1.5, 6.4_
