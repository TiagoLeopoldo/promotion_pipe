# Plano de Implementação (TDD) — `dashboard-ux-plain-language`

- [ ] 1. Conferência de DDLs e preparação da suíte TDD (linguagem simples, minimização e acessibilidade)
- [x] 1.1 Conferir DDLs e colunas reais antes de extrair a camada de coleta
  - Conferir os nomes exatos das colunas de `strategy_dimensions`, `product_dossiers`, `content_pieces`, `publishing_queue` e demais tabelas opcionais em `automation/core/state_store.py`, `automation/core/_content_store.py` e `automation/core/_publishing_store.py` (sem modificar esses arquivos).
  - Confirmar como `brand_identity` armazena `status` (`approved`/`draft`) e `name_candidates` em `payload_json`.
  - _Requirements: 1.3, 5.2_

- [x] 1.2 Atualizar e expandir `tests/test_dashboard_engine.py` com testes TDD (fase *Red*)
  - Atualizar asserções de rótulos de abas para os 7 nomes orientados a tarefa (**Hoje**, **Posts e agenda**, **Produtos e vídeos**, **Canais e página de links**, **Resultados**, **Histórico e segurança**, **Como usar**) e botões guiados em 3 passos sem jargão.
  - Adicionar `test_plain_language_dictionary_and_no_jargon_in_visible_ui` verificando cobertura completa de `PLAIN_LANGUAGE_TERMS` (nenhum termo traduzido repete o identificador técnico em inglês), ausência de jargões nos campos voltados ao usuário no ViewModel embutido (excluindo chaves estruturais como `key`, `tone`, `freshness_status`, `mode_tone`, `severity`) e nos rótulos/frases visíveis de `_dashboard_template.py`.
  - Adicionar `test_html_embedded_json_is_minimized` configurando `brand_identity` no workspace e validando ausência no `dashboard.html` de `project_slug` cru, ID numérico de conta, caminho absoluto da VM, hash de 64 hex, `affiliate_url`/`target_url` crus, `dm_message` bruto, plano completo, detalhes crus de `audit_log`, texto bruto de quarentena e comandos `python3 -m automation.core.cli`, preservando `dashboard.json` completo/redigido.
  - Adicionar testes para datas humanas determinísticas em `-03:00` via `reference_time` (dossiê: *"Conferido hoje"*, *"Conferido ontem"*, *"Conferido há N dias"*; coleta: *"Atualizado hoje"*, *"Última coleta há N dias"*, *"Ainda não foi coletado"*), estado vazio neutro do termômetro `30/60/90` vs. SVG quando há dados suficientes, e acessibilidade/mobile (`role="tablist"`, `role="tab"`, `aria-selected`, `aria-live="polite"`, `<label for=`, `min-height: 44px`, `white-space: nowrap`, `overflow-x: auto`).
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3, 2.4, 3.1, 3.2, 3.3, 3.4, 4.1, 4.2, 4.3_

- [ ] 2. Implementar módulos coesos sob `automation/core/` (TDD — fase *Green*)
- [x] 2.1 Implementar `automation/core/_dashboard_i18n.py`
  - Definir o dicionário único `PLAIN_LANGUAGE_TERMS` cobrindo todos os termos internos e sub-estados em português simples.
  - Implementar formatação de datas humanas locais usando `timezone(timedelta(hours=-3))` e tuplas constantes em português para dias da semana (`weekday()`) e meses, sem chamar `locale.setlocale`, `strftime("%A")` ou `datetime.now()` nos formatadores.
  - Diferenciar mensagens de dossiê (*"Conferido hoje"*, *"Conferido ontem"*, *"Conferido há N dias"*) de mensagens de coleta (*"Atualizado hoje"*, *"Última coleta há N dias"*, *"Ainda não foi coletado"*).
  - Implementar resolução de nomes amigáveis com fallbacks para projeto (`brand_identity` `approved` → `draft` → título derivado), produto (`model_name`), peça (`title` → `model_name` → `"Conteúdo em preparo"`) e canal/conta.
  - _Requirements: 1.1, 1.2, 1.3, 5.1_

- [x] 2.2 Extrair `automation/core/_dashboard_collector.py` mantendo coleta estritamente *read-only*
  - Extrair de `dashboard_engine.py` a descoberta confinada de workspaces, checagem de symlinks, abertura SQLite `URI ?mode=ro` com `contextlib.closing` e `sqlite_master`, leitura de `brand_identity`, `quarantine/` e `exports/analytics/`, cálculo de frescor e `_redact_secrets` recursivo.
  - Garantir Python 3.12 Standard Library pura e zero tokens de placeholder.
  - _Requirements: 1.3, 5.1, 5.2, 5.3_

- [x] 2.3 Implementar `automation/core/_dashboard_template.py` (SPA offline, acessível e mobile-first)
  - Usar string tripla literal sem `{{`/`}}` em CSS/JS (compatível com `test_no_placeholders_in_automation`), com placeholder único `__DASHBOARD_JSON__`.
  - Renderizar texto dinâmico exclusivamente via DOM (`textContent`/`createTextNode`, sem `innerHTML`), validando `https://`/`http://` em links com `rel="noopener noreferrer"`.
  - Construir as 7 abas orientadas a tarefa (**Hoje**, **Posts e agenda**, **Produtos e vídeos**, **Canais e página de links**, **Resultados**, **Histórico e segurança**, **Como usar**), com frase de propósito, ordem *(1) Como estou? → (2) O que precisa de mim? → (3) Qual é o próximo passo?*, estados neutros iniciais e estado vazio honesto do termômetro `30/60/90` quando `thermometer_ready` for `False`.
  - Implementar `role="tablist"`, `role="tab"`, `aria-selected`, navegação por teclado (`ArrowLeft`, `ArrowRight`, `Home`, `End`), `:focus-visible`, `<label for=`, `aria-live="polite"` com feedback persistente (*"Copiado. Agora cole no chat com o Muse."*), guia 1-2-3 visível, fallback manual honesto, alvos de toque `>= 44px`, badges `white-space: nowrap` e barra mobile em linha única (`overflow-x: auto`).
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 3.1, 3.2, 3.3, 3.4, 4.3, 5.1, 5.3_

- [x] 2.4 Refatorar `automation/core/dashboard_engine.py` como fachada pública com ViewModel minimizado
  - Manter `FreshnessThresholds`, `DashboardExportOptions` e `DashboardEngine` preservando o contrato completo e redigido de `dashboard.json` em disco.
  - Construir o ViewModel minimizado em português simples para embutir em `dashboard.html` conforme campos permitidos vs. proibidos (`comment_automation_items[]` apenas com `piece_title`, `has_comment_automation` e `keyword` segura; `published_pages[]` com `https://`/`http://`; `action_prompt` e `onboarding` sem `project_slug` cru nem comandos CLI).
  - Injetar o JSON neutralizado via `.replace("__DASHBOARD_JSON__", neutralized_json, 1)` em passagem única e manter proteção de symlinks e confinamento de `output_dir`.
  - _Requirements: 1.1, 1.2, 1.3, 2.1, 2.2, 2.3, 2.4, 3.3, 4.1, 4.2, 5.1, 5.2, 5.3_

- [ ] 3. Atualizar documentação, regenerar manifesto e validar portões finais
- [x] 3.1 Atualizar `README.md` com as 7 abas orientadas a tarefa e manifesto de 33 arquivos
  - Atualizar a seção do Painel Interativo com os 7 nomes orientados a tarefa (**Hoje**, **Posts e agenda**, **Produtos e vídeos**, **Canais e página de links**, **Resultados**, **Histórico e segurança**, **Como usar**), a descrição dos botões guiados em 3 passos e o ViewModel minimizado no HTML.
  - Atualizar a contagem ilustrativa de arquivos validados do manifesto de `30` para `33`.
  - _Requirements: 2.4, 3.1, 4.1_

- [x] 3.2 Regenerar manifesto, executar suíte completa e validar preservação de módulos
  - Executar `build-manifest` e `verify-integrity` confirmando exatamente `33` arquivos sob `automation/`.
  - Executar `tests/test_quality_gates.py` (AST stdlib-only e zero placeholders), `tests/test_skills_conformity.py`, `tests/test_cli_dashboard.py` e `.venv/bin/python -m pytest -v` (100% offline em `tmp_path`).
  - Confirmar intactos: `cli.py`, `pp_orchestrator/SKILL.md`, `content_engine.py`, `publishing_engine.py`, `analytics_engine.py`, `state_store.py`, `_content_store.py`, `_publishing_store.py`, `contracts.py`, `config.py`, `security_guard.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, demais skills `pp_*`, `AGENTS.md` e as 5 specs históricas homologadas.
  - Nota operacional: a inspeção visual por screenshots em desktop e mobile será realizada manualmente no Space `promotion_pipe` do Meta Muse após o push (sem instalar Playwright/Chromium no repositório).
  - _Requirements: 1.4, 4.2, 5.1, 5.2, 5.3_
