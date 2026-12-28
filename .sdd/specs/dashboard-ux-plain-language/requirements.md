# Documento de Requisitos — `dashboard-ux-plain-language`

## Introdução

A especificação incremental (*delta spec*) `dashboard-ux-plain-language` evolui o painel SPA offline gerado pelo `promotion_pipe` (`automation/core/dashboard_engine.py`) para oferecer uma experiência em português simples, orientada a tarefas, acessível e móvel, com minimização rigorosa de dados técnicos no HTML embutido e separação modular limpa sob `automation/core/`, mantendo intactas todas as especificações históricas homologadas, os invariantes de segurança (`RN-SEC-01` a `RN-SEC-06`) e a restrição de Python 3.12 Standard Library.

---

## Requisitos

### Requirement 1: Dicionário Único de Linguagem Simples, Datas Humanas e Nomes Amigáveis
**Objective:** As an Operador / Afiliado, I want all status labels, dates, and entity names in the main dashboard view to use plain Portuguese and human-friendly labels, so that I can understand my operation immediately without decoding technical jargon or ISO timestamps.

#### Acceptance Criteria
1. The Dashboard Presentation Layer shall translate all internal technical identifiers and statuses (`existing_active`, `existing_readonly`, `zero`, `workspace`, `social_collection`, `marketplace_import`, `draft`, `approved`, `rejected`, `planned`, `published`, `failed`, `canceled`, `not_applicable`, `comment_automation`, `native_ai_label`, `FinOps`, `endpoint`, `ProjectBinding`, `connector`, `quarantine`, `untrusted`, `injection_detected`, `audit_log`, `consent`, `HITL`, `sandbox`, `image_local_edit`, `flow_clips_local_edit`, `dashboard-export`, `verify-integrity`) into plain Portuguese via a single centralized dictionary.
2. When rendering dates or timestamps in the main view, the Dashboard Presentation Layer shall format them in local `-03:00` human-readable and relative Portuguese phrasing (such as *"Hoje às 17h47"*, *"Amanhã, terça-feira, às 20h"*, *"Última coleta há 9 dias"*, or *"Ainda não foi coletado"*).
3. When displaying projects, products, content pieces, or channels in the main view, the Dashboard Presentation Layer shall show recognizable friendly names with human-readable fallbacks when missing, keeping internal IDs out of the primary view.
4. The Dashboard System shall include an automated anti-jargon test covering the centralized dictionary and the visible user-facing text of the primary view without triggering false positives on CSS/JS implementation tokens.

---

### Requirement 2: Tela Inicial "Hoje", Ordem de Decisão e Botões Guiados
**Objective:** As an Operador / Afiliado, I want the initial "Hoje" screen and every view to answer how I am doing, what needs me, and what to do next with clear guided buttons, so that I can act with confidence and zero cognitive overload.

#### Acceptance Criteria
1. Each screen of the Dashboard SPA shall present information in the order: (1) how the operation is doing, (2) what needs user action, and (3) what the next step is, avoiding standalone numbers without context.
2. When the **Hoje** screen is displayed, the Dashboard SPA shall show a simple status header, a primary **Próxima publicação** card with a summary of upcoming posts, a **Precisa da sua atenção** block explaining what happened, why it matters, the consequence of not resolving it, and a single specific action button, plus a plain-language summary.
3. While an operation is in a normal initial state (such as zero scheduled posts or zero metric collections), the Dashboard SPA shall display neutral/informative states, reserving red alert styling exclusively for required user actions or real failures.
4. When rendering action buttons, the Dashboard SPA shall use clear action verbs (*"Copiar pedido para ..."*), display a 3-step guide (*Toque para copiar → Cole no chat com o Muse → Confirme quando ele pedir*), show persistent feedback (*"Copiado. Agora cole no chat com o Muse."*) announced via `aria-live`, provide an honest manual-copy fallback if clipboard access is blocked, and omit terms such as `sandbox`, `HITL`, and `CLI` from the primary explanation.

---

### Requirement 3: Navegação Orientada a Tarefa, Mobile Compacto e Estados Vazios Honestos
**Objective:** As an Operador using desktop or mobile devices, I want task-oriented navigation, compact mobile layout, and honest empty states for analytics, so that I can browse cleanly on any screen without misleading charts.

#### Acceptance Criteria
1. The Dashboard SPA shall organize navigation into seven task-oriented tabs: **Hoje**, **Posts e agenda**, **Produtos e vídeos**, **Canais e página de links**, **Resultados**, **Histórico e segurança**, and **Como usar**, each beginning with a short purpose sentence and ending with a useful next step.
2. When viewed on mobile viewports, the Dashboard SPA shall render a compact single-row horizontal scrollable tab bar or compact menu without multi-line stacking before content, touch targets of at least `44px`, non-breaking badges (such as *"Atualizado hoje"* instead of *"Atualizado (0d)"*), and responsive cards/tables with zero horizontal overflow.
3. Where sufficient real analytics report data exists, the **Resultados** tab shall render the `30/60/90`-day thermometer as an inline SVG chart with a textual alternative; otherwise, it shall display an honest empty state explaining why no chart is shown yet.
4. The **Como usar** tab shall present a concise guide free of technical jargon.

---

### Requirement 4: Minimização do JSON Embutido no HTML e Acessibilidade
**Objective:** As a Security- and Accessibility-conscious Operator, I want internal VM/account identifiers omitted from the HTML embedded JSON and full keyboard/screen-reader accessibility, so that exported HTML stays minimal, safe, and usable by everyone.

#### Acceptance Criteria
1. When generating `dashboard.html`, the Dashboard System shall omit from the embedded JSON in the standard HTML: numeric account IDs, absolute VM paths, full cryptographic hashes, full publishing plans, raw affiliate links, internal payloads, unused CLI commands, unshown audit details, and raw quarantine texts beyond the required plain-language summary.
2. The Dashboard System shall include an automated test verifying the absence of those internal data fields from the exported `dashboard.html`.
3. The Dashboard SPA shall implement keyboard and screen-reader accessibility: `role="tablist"`, `role="tab"`, `aria-selected`, arrow-key tab navigation, visible focus indicators, `<label>` associations on form inputs, status indicators never conveyed by color alone, textual alternatives for SVG graphics, and zero reliance on hover.

---

### Requirement 5: Modularização Enxuta, Segurança Mantida e Zero Impacto Operacional
**Objective:** As a Maintainer, I want `dashboard_engine.py` split into cohesive Standard Library modules without altering business modules, security guarantees, or existing workflows, so that the codebase remains clean, auditable, and regression-free.

#### Acceptance Criteria
1. The Dashboard System shall organize its logic into cohesive modules under `automation/core/` (separating read-only collection, plain-language presentation/dictionary, inline HTML/CSS/JS/SVG template, and export/minimization) using exclusively Python 3.12 Standard Library and zero placeholder tokens under `automation/`.
2. The Dashboard System shall remain strictly read-only over `business.db` and `config.json`, preserving all existing business engines, stores, contracts, security guards, skills (except if minimal alignment is needed), and historical specifications untouched.
3. The Dashboard System shall preserve all XSS protections (DOM `textContent`, neutralized embedded JSON, `https://`/`http://` link validation), path confinement, recursive secret redaction, 100% offline execution, and generic project-neutral content.
