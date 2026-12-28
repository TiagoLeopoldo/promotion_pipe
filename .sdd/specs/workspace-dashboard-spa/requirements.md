# Documento de Requisitos — `workspace-dashboard-spa`

## Introdução

A especificação incremental (*delta spec*) `workspace-dashboard-spa` adiciona ao `promotion_pipe` a capacidade de gerar, de forma determinística e exclusivamente em modo leitura, um painel interativo SPA autocontido (`dashboard.json` e `dashboard.html`) para o Space `promotion_pipe` no Meta Muse. O painel centraliza a visibilidade de um ou múltiplos projetos (bem como o fluxo de onboarding quando ainda não há projetos cadastrados), mantendo intactas todas as especificações históricas homologadas, os invariantes de segurança (`RN-SEC-01` a `RN-SEC-06`) e a restrição de Python 3.12 Standard Library no núcleo.

---

## Requisitos

### Requirement 1: Geração Determinística e Somente Leitura do Painel (`dashboard-export`)
**Objective:** As an Operador / Afiliado, I want to export `dashboard.json` and `dashboard.html` deterministically without mutating workspace data, so that I can inspect the state of zero, one, or multiple projects safely.

#### Acceptance Criteria
1. When the operator or orchestrator invokes `dashboard-export`, the Dashboard System shall verify Plan 1 integrity (`verify-integrity`) before reading any workspace or writing any output file.
2. When `dashboard-export` is executed, the Dashboard System shall write `dashboard.json` and `dashboard.html` exclusively inside a confined output path under `--root-dir` (defaulting to a safe path compatible with `.gitignore`, without being scanned as a project or invalid workspace, and blocking writes to `automation/`, `custom-skills/`, `.sdd/`, `.git/`, and `tests/`).
3. While `dashboard-export` reads project state, the Dashboard System shall operate strictly in read-only mode, never modifying `config.json`, `business.db`, `publishing_queue`, `content_pieces`, or scheduled tasks.
4. Where zero workspaces are registered under `workspaces/`, the Dashboard System shall generate an onboarding view explaining the two initialization modes (`zero` and `existing_readonly`) with ready-to-copy Meta Muse chat prompts.
5. Where one or multiple workspaces are registered under `workspaces/`, the Dashboard System shall include all valid projects in the exported payload and provide a project selector in the SPA interface.
6. If a workspace directory contains malformed or incomplete configuration, then the Dashboard System shall report the condition cleanly without crashing the export of valid workspaces or exposing raw internal stack traces.

---

### Requirement 2: Autocontenção Offline, Portabilidade e Neutralidade de Conteúdo
**Objective:** As an Operador using Meta Muse Spaces, I want a 100% self-contained offline HTML interface and generic codebase, so that the dashboard runs inside the sandbox for any affiliate project without external dependencies.

#### Acceptance Criteria
1. The Dashboard System shall generate `dashboard.html` with all HTML, CSS, JavaScript, and SVG assets inline, containing zero external CDNs, zero external fonts, zero external scripts, and zero network requests.
2. The Dashboard System shall be implemented in `automation/core/` using exclusively Python 3.12 Standard Library modules and zero placeholder tokens.
3. The Dashboard System, skills, default HTML, and documentation shall remain 100% generic for any project, containing no hardcoded account handles, brand names, specific product names, or fixed third-party prices.

---

### Requirement 3: Interface SPA Organizada em 7 Categorias Funcionais
**Objective:** As an Operador / Afiliado, I want a modern, minimalist, and intuitive SPA organized into 7 subject categories, so that I can monitor operations, freshness, alerts, and audit records without reading raw JSON or SQLite tables.

#### Acceptance Criteria
1. The Dashboard SPA shall organize project information into seven navigable categories: **Visão Geral**, **Canais & Páginas**, **Conteúdo & Vídeo**, **Agenda & Alertas**, **Análise & Frescor**, **Auditoria & Registros**, and **Como Usar (Manual Simples)**.
2. When **Visão Geral** is selected, the Dashboard SPA shall display the workspace mode, integrity status (`verify-integrity`), key operational counts, and a *"Precisa da sua atenção agora"* block highlighting stale data items and pending post-publish alerts.
3. When **Canais & Páginas** is selected, the Dashboard SPA shall display linked accounts from `ProjectBinding`, the published Cloudflare Pages URL, and the status of each configured channel.
4. When **Conteúdo & Vídeo** is selected, the Dashboard SPA shall display content piece counts by status (`draft`, `approved`, `rejected`), active video production mode (`image_local_edit` vs. `flow_clips_local_edit`), FinOps-blocked scenes, product dossier age, and conditional `comment_automation` status.
5. When **Agenda & Alertas** is selected, the Dashboard SPA shall display the editorial calendar in `-03:00`, publishing queue status, post-publish sub-states (`automation_status`, `native_ai_label_status`), and structured alerts.
6. When **Análise & Frescor** is selected, the Dashboard SPA shall display the dates of the latest social metric collections and marketplace imports, an inline SVG chart of the `30/60/90`-day thermometer, and visual freshness badges (*Atualizado* / *Atenção* / *Desatualizado*) evaluated against configurable thresholds.
7. When **Auditoria & Registros** is selected, the Dashboard SPA shall display a filterable and searchable read-only table of `audit_log`, consent records, and quarantine items explicitly tagged as `untrusted` without exposing secrets or credentials.
8. When **Como Usar (Manual Simples)** is selected, the Dashboard SPA shall explain navigation, color/status meanings, why action buttons copy prompts rather than executing Python directly in the sandbox, and ready-to-use conversation examples.

---

### Requirement 4: Botões Honestos de Ação Compatíveis com Sandbox
**Objective:** As an Operador in the Meta Muse Space sandbox, I want honest action buttons that copy natural-language requests or reveal equivalent CLI commands, so that I can trigger actions safely through the Muse chat without misleading behavior.

#### Acceptance Criteria
1. When the operator clicks a primary action button in the Dashboard SPA, the Dashboard SPA shall attempt to copy a ready-to-paste natural-language request for the Meta Muse chat using `navigator.clipboard.writeText` and display visual confirmation feedback (*"Copiado"*); if clipboard permission is blocked by the browser or Space sandbox, then the Dashboard SPA shall try a local fallback (`execCommand("copy")`) and, if that also fails, display the text selected and visible for manual copying instead of showing a false *"Copiado"* confirmation.
2. Where an advanced user wants the CLI equivalent, the Dashboard SPA shall provide a secondary collapsible option displaying and copying the corresponding CLI command.
3. The Dashboard SPA shall never simulate silent Python or CLI execution in the browser, never suggest a local `127.0.0.1` server on the VM, never trigger paid subscriptions, and never bypass HITL or consent approvals.

---

### Requirement 5: Hardening de Segurança (XSS, Sanitização de Dados e Proteção de Segredos)
**Objective:** As a Security-conscious Operator, I want strict XSS escaping and secret redaction on all exported dashboard data, so that untrusted quarantine or audit texts cannot execute scripts or leak credentials.

#### Acceptance Criteria
1. The Dashboard System shall escape all dynamic text rendered in HTML and neutralize embedded JSON inside `<script type="application/json">` by escaping `</`, `<`, `>`, `&`, `\u2028`, and `\u2029`.
2. When rendering quarantine records or `audit_log` entries, the Dashboard System shall ensure untrusted payloads cannot execute scripts in the browser and are visually identified as `untrusted` when originating from quarantine.
3. The Dashboard System shall redact or omit any secrets, tokens, or credentials from both `dashboard.json` and `dashboard.html`.
4. If an output path or workspace path attempts directory traversal outside `--root-dir` or `workspaces/`, then the Dashboard System shall block the operation via `PathTraversalError`.

---

### Requirement 6: Abertura Obrigatória via `pp_orchestrator` e Documentação no `README.md`
**Objective:** As an Operador, I want `pp_orchestrator` to automatically update and open the `promotion_pipe` Space dashboard whenever `promotion_pipe` is invoked, and clear documentation in `README.md`, so that the dashboard is immediately accessible and easy to maintain.

#### Acceptance Criteria
1. When `promotion_pipe` is triggered (whether a workspace is registered or not), the `pp_orchestrator` skill shall instruct the agent to run `dashboard-export`, update the existing `promotion_pipe` Space (without inventing fake Muse API names in code), and deliver/open access to the dashboard at the beginning of the conversation without modifying schedules or business files.
2. The `pp_orchestrator` skill shall remain the sole skill with `include_in_prompt: true`, preserving full conformity with `tests/test_skills_conformity.py`.
3. The `README.md` documentation shall include a clear, generic section explaining how to use the interactive dashboard (Space `promotion_pipe`), the 7 categories, the meaning of the copy-request buttons, and how to resynchronize `pp_orchestrator` on the VM.
