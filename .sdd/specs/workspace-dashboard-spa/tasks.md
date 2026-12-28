# Plano de Implementação (TDD) — `workspace-dashboard-spa`

- [ ] 1. Inspeção de schema e preparação da suíte TDD do motor de painel
- [x] 1.1 Inspecionar DDLs e estruturas reais antes de escrever testes ou código
  - Inspecionar os DDLs e chaves JSON reais em `automation/core/state_store.py`, `automation/core/_content_store.py`, `automation/core/_publishing_store.py`, `quarantine/` e `exports/analytics/` (sem modificar nenhum desses arquivos).
  - Mapear nomes exatos de tabelas opcionais, colunas, chaves de `payload_json`, `evidence_json`, `totals_json` e estrutura dos relatórios `analytics_{30,60,90}_days_report.json`.
  - _Requirements: 1.3, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7_

- [x] 1.2 Escrever suíte de testes unitários e de segurança em `tests/test_dashboard_engine.py` (TDD — fase *Red*)
  - Cobrir 0 workspaces (modo Onboarding com `zero` e `existing_readonly`), 1 workspace `zero` sem tabelas opcionais e múltiplos workspaces (`zero` + `existing_readonly` + `existing_active`) + 1 workspace corrompido (JSON inválido, DB corrompido e escape por symlink externo) isolado em `invalid_workspaces[]` sem *stack trace*.
  - Verificar garantia estrita de *read-only* comparando hash SHA-256 de `business.db` e `config.json` antes e depois da exportação.
  - Cobrir cálculo determinístico de frescor (*Atualizado* / *Atenção* / *Desatualizado*) com `--reference-time`, incluindo timestamp *naive* normalizado para UTC e registro ausente.
  - Cobrir hardening XSS e JSON: quarentena/auditoria com `</script><script>alert(1)</script>`, `\u2028`, `\u2029`, link `javascript:` bloqueado, e redação recursiva de chaves sensíveis e padrões (`Bearer ...`, `sk-...`, `ghp_...`, `AKIA...`) preservando campos estruturais benignos (`schema_version`, `trust_level`, `injection_detected`).
  - Validar conteúdo 100% offline e genérico: zero CDNs/scripts/fontes externas, zero `fetch(`, zero `@import`, zero referência a `127.0.0.1`, presença das 7 categorias, SVG inline `30/60/90` e fallback honesto de cópia (`writeText` → `execCommand("copy")` → caixa selecionada manualmente).
  - _Requirements: 1.3, 1.4, 1.5, 1.6, 2.1, 2.3, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 4.1, 4.2, 4.3, 5.1, 5.2, 5.3, 5.4_

- [ ] 2. Implementar `automation/core/dashboard_engine.py` (TDD — fase *Green*)
- [x] 2.1 Implementar descoberta confinada, leitura SQLite `mode=ro` e redação recursiva
  - Criar `automation/core/dashboard_engine.py` usando exclusivamente Python 3.12 Standard Library, `contracts.py`, `config.py` e `resolve_confined_path`.
  - Validar `--output-dir` via `resolve_confined_path`, rejeitando também `.` (próprio `--root-dir`), `workspaces/` direto e qualquer caminho sob `automation/`, `custom-skills/`, `.sdd/`, `.git/` ou `tests/`.
  - Validar confinamento de cada workspace e seus arquivos (`config.json`, `business.db`) sob `workspaces/<slug>/` bloqueando symlinks externos e capturando `sqlite3.DatabaseError`, `json.JSONDecodeError` e `OSError` em `invalid_workspaces[]` com motivo resumido.
  - Verificar `db_path.is_file()` antes de abrir `sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)` com `contextlib.closing` e checar tabelas opcionais via `sqlite_master`.
  - Normalizar timestamps *naive* para UTC antes de calcular `age_days` em relação a `reference_time`; validar `warning_days > 0` e `stale_days > warning_days` (rejeitando `bool`).
  - Aplicar `_redact_secrets` recursivamente sobre o payload consolidado de `projects[]` (incluindo `config.json`, `payload_json`, `plan_json`, `evidence_json`, `audit_log`, `quarantine` e `product_dossiers`) preservando campos benignos.
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 2.2, 2.3, 5.3, 5.4_

- [x] 2.2 Implementar serialização segura, neutralização JSON e SPA HTML/CSS/JS/SVG offline
  - Implementar `_neutralize_embedded_json` escapando `<` → `\u003c`, `>` → `\u003e`, `&` → `\u0026`, e `\u2028` / `\u2029` para `\\u2028` / `\\u2029` literais dentro de `<script id="dashboard-data" type="application/json">`.
  - Gerar `dashboard.html` 100% autocontida e responsiva com 7 categorias, seletor de projeto, tela de onboarding para 0 projetos, gráfico SVG inline do termômetro `30/60/90` e badges visuais de frescor.
  - Renderizar todo conteúdo dinâmico exclusivamente via DOM (`textContent`/`createTextNode`), validar esquema `https://`/`http://` em links com `rel="noopener noreferrer"`, identificar itens da quarentena como `untrusted` e implementar fallback honesto de cópia (`writeText` → `execCommand("copy")` → seleção manual sem falso *"Copiado"*), além de `<details>` recolhível para comando CLI equivalente.
  - Gravar `dashboard.json` e `dashboard.html` no diretório de saída confinado mantendo conteúdo 100% genérico para qualquer projeto.
  - _Requirements: 1.4, 1.5, 2.1, 2.3, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 4.1, 4.2, 4.3, 5.1, 5.2_

- [ ] 3. Integrar `dashboard-export` na CLI e validar via testes E2E
- [x] 3.1 Escrever testes da CLI em `tests/test_cli_dashboard.py` (TDD — fase *Red*)
  - Verificar `dashboard-export --help` com exemplos literais.
  - Verificar que `verify-integrity` ausente ou adulterado bloqueia `dashboard-export` com código de saída `2`.
  - Verificar bloqueio de `--output-dir` em `../fora`, `.`, `workspaces`, `automation/x`, `custom-skills/x`, `.sdd/x`, `.git/x`, `tests/x` e rejeição de limiares (`bool`, `<= 0`, `stale <= warning`) ou `--reference-time` inválidos.
  - Validar execução E2E em `tmp_path` (`--root-dir`) checando saída JSON (`projects_count`, `invalid_workspaces_count`, `integrity_verified_files`, `json_path`, `html_path`) e geração de `dashboard.json` e `dashboard.html` em `workspaces/_dashboard`.
  - _Requirements: 1.1, 1.2, 1.6, 5.4_

- [x] 3.2 Adicionar subcomando `dashboard-export` em `automation/core/cli.py` (TDD — fase *Green*)
  - Registrar `dashboard-export` com `--output-dir`, `--freshness-warning-days`, `--freshness-stale-days` e `--reference-time`, mantendo exemplos literais no `--help`.
  - Garantir execução prévia pelo gate `verify_integrity` em `_dispatch`, passando o `verified_files` real retornado por `verify_integrity` para o `DashboardEngine` (sem fixar `30` no código).
  - _Requirements: 1.1, 1.2, 1.6, 2.2, 5.4_

- [ ] 4. Atualizar skill `pp_orchestrator`, `README.md` e validar portões finais
- [x] 4.1 (P) Atualizar `automation/skills/pp_orchestrator/SKILL.md` com diretriz enxuta de abertura do painel
  - Adicionar instrução curta e objetiva para que, ao acionar `promotion_pipe` (com ou sem workspace cadastrado), o agente execute `dashboard-export`, atualize o Space `promotion_pipe` existente (sem inventar nomes de APIs internas do Meta Muse) e entregue/abra o acesso ao painel no início da conversa sem alterar agendamentos nem arquivos de negócio.
  - Garantir ausência de placeholders, nomes de contas/produtos específicos e preservação de `pp_orchestrator/skill.yaml` (`include_in_prompt: true` exclusivo).
  - _Requirements: 2.3, 6.1, 6.2_

- [x] 4.2 (P) Atualizar `README.md` com documentação do painel interativo e ressincronização
  - Documentar o uso do painel interativo (Space `promotion_pipe`), as 7 categorias, o significado dos botões honestos de copiar pedido/CLI, o lembrete de ressincronizar `pp_orchestrator` na VM e atualizar o número ilustrativo do manifesto de `29` para `30`.
  - _Requirements: 2.3, 6.3_

- [x] 4.3 Regenerar manifesto, rodar portões de qualidade e confirmar preservação de módulos intactos
  - Executar `build-manifest` e `verify-integrity` confirmando exatamente `30` arquivos em `automation/manifest.sha256`.
  - Executar `tests/test_quality_gates.py` (AST stdlib-only e zero placeholders), `tests/test_skills_conformity.py` e `.venv/bin/python -m pytest -q` validando os 112 testes existentes mais os novos testes 100% offline.
  - Confirmar via `git status` / `git diff` que `analytics_engine.py`, `state_store.py`, `_content_store.py`, `_publishing_store.py`, `content_engine.py`, `publishing_engine.py`, `contracts.py`, `config.py`, `security_guard.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, demais skills `pp_*`, `AGENTS.md` e as 4 specs históricas homologadas permaneceram intactos.
  - _Requirements: 1.1, 2.2, 6.2_
