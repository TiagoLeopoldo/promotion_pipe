# Documento de Design Técnico — `dashboard-ux-plain-language`

## Visão Geral

**Propósito**: Evoluir o painel SPA offline do `promotion_pipe` para uma experiência em português simples, orientada a tarefas, acessível (teclado e leitor de tela) e compacta em dispositivos móveis, reduzindo a carga cognitiva do operador e minimizando os dados embutidos no `dashboard.html`.

**Usuários**: Operadores e afiliados utilizando desktop ou celular no Meta Muse Space `promotion_pipe`, que precisam responder rapidamente: *(1) Como estou?*, *(2) O que precisa de mim?* e *(3) Qual é o próximo passo?* — sem decodificar jargões técnicos, timestamps ISO ou IDs numéricos.

**Impacto**: Refatora `automation/core/dashboard_engine.py` em 4 módulos coesos sob `automation/core/` (`_dashboard_i18n.py`, `_dashboard_collector.py`, `_dashboard_template.py`, `dashboard_engine.py`), elevando `automation/manifest.sha256` de `30` para `33` arquivos. Mantém `dashboard.json` completo/redigido em disco e embute um **ViewModel minimizado** no `dashboard.html`, preservando intactos `cli.py`, `pp_orchestrator/SKILL.md`, todos os módulos de negócio, stores e as 5 specs históricas homologadas.

---

## Arquitetura e Fronteiras

```mermaid
graph TB
    CLI[cli.py dashboard-export] --> Engine[dashboard_engine.py Fachada]
    Engine --> Collector[_dashboard_collector.py SQLite RO]
    Engine --> I18n[_dashboard_i18n.py Dicionario e Datas]
    Engine --> ViewModel[ViewModel Minimizado]
    Engine --> JsonDisk[dashboard.json Completo Redigido]
    ViewModel --> Neutralizer[Neutralizacao JSON]
    Neutralizer --> Template[_dashboard_template.py SPA Offline]
    Template --> HtmlDisk[dashboard.html Minimizado]
```

**Integração Arquitetural**:
- **Python 3.12 Standard Library pura**: Nenhum import externo em `automation/core/` (AST verde).
- **Zero placeholders**: `_dashboard_template.py` usa string tripla literal sem `{{`/`}}` em CSS/JS, injetando o JSON neutralizado via `.replace("__DASHBOARD_JSON__", neutralized_json, 1)` em uma única passagem.
- **Módulos preservados**: `cli.py`, `pp_orchestrator/SKILL.md`, `content_engine.py`, `publishing_engine.py`, `analytics_engine.py`, `state_store.py`, `_content_store.py`, `_publishing_store.py`, `contracts.py`, `config.py`, `security_guard.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, demais skills `pp_*` e `AGENTS.md` permanecem intocados.

---

## Rastreabilidade de Requisitos

| Requisito | Resumo | Componentes | Interfaces / Contratos |
| :--- | :--- | :--- | :--- |
| 1.1, 1.2, 1.3 | Dicionário único, datas humanas `-03:00` e nomes amigáveis | `_dashboard_i18n.py`, `_dashboard_collector.py` | `PLAIN_LANGUAGE_TERMS`, `format_human_datetime`, `format_relative_age`, `resolve_friendly_names` |
| 1.4 | Teste automatizado anti-jargão | `tests/test_dashboard_engine.py` | Varredura do dicionário + textos visíveis do ViewModel e `_dashboard_template.py` |
| 2.1, 2.2, 2.3, 2.4 | Tela **Hoje**, ordem de decisão, estados neutros e botões guiados (`aria-live`) | `_dashboard_template.py`, `dashboard_engine.py` | `build_html_viewmodel`, `copyTextWithFallback` |
| 3.1, 3.2, 3.3, 3.4 | 7 abas por tarefa, mobile compacto (`>= 44px`), estado vazio SVG `30/60/90`, **Como usar** curto | `_dashboard_template.py`, `dashboard_engine.py` | `has_sufficient_thermometer_data`, CSS responsivo |
| 4.1, 4.2 | Minimização do JSON embutido no HTML e teste automatizado | `dashboard_engine.py`, `tests/test_dashboard_engine.py` | Campos permitidos vs. proibidos no ViewModel |
| 4.3 | Acessibilidade (`tablist`, `tab`, `aria-selected`, setas, foco, `<label>`, alternativa SVG) | `_dashboard_template.py` | Navegação por teclado e atributos ARIA |
| 5.1, 5.2, 5.3 | Modularização em 4 arquivos, *read-only*, XSS/confinamento/redação | Todos os 4 módulos | `DashboardEngine`, `_redact_secrets`, `_neutralize_embedded_json` |

---

## Componentes e Interfaces

### 1. `_dashboard_i18n.py` — Dicionário Único, Datas Humanas e Nomes Amigáveis

#### Tabela Completa de Tradução (`PLAIN_LANGUAGE_TERMS`)
| Termo / Chave Interna | Tradução em Português Simples |
| :--- | :--- |
| `zero` | `Projeto novo (em preparo)` |
| `existing_readonly` | `Conta conectada (só leitura)` |
| `existing_active` | `Conta conectada (pronta para publicar)` |
| `workspace` | `projeto` |
| `social_collection` | `leitura das redes sociais` |
| `marketplace_import` | `relatório de vendas` |
| `draft` | `em rascunho` |
| `approved` | `aprovado` |
| `rejected` | `rejeitado` |
| `scheduled` | `agendado` |
| `planned` | `aguardando sua confirmação` |
| `published` | `publicado` |
| `failed` | `falhou` |
| `canceled` / `cancelled` | `cancelado` |
| `manual_confirmed` | `confirmado manualmente` |
| `not_applicable` | `não se aplica` |
| `comment_automation` | `resposta automática nos comentários` |
| `native_ai_label` | `aviso de conteúdo feito com IA` |
| `active_verified` | `ativa e conferida` |
| `pending_manual_action` | `precisa da sua confirmação no aplicativo` |
| `present` | `ativo` |
| `added_via_edit` | `ativado na edição` |
| `pending_manual_app` | `precisa ativar no aplicativo` |
| `fresh` | `Atualizado` |
| `warning` | `Atenção` |
| `stale` | `Desatualizado` |
| `FinOps` | `limite de tentativas de geração` |
| `endpoint` | `página publicada` |
| `ProjectBinding` | `contas conectadas do projeto` |
| `connector` | `rede conectada` |
| `quarantine` | `conteúdo externo em revisão` |
| `untrusted` | `origem externa não verificada` |
| `injection_detected` | `texto suspeito bloqueado por segurança` |
| `audit_log` | `histórico de ações` |
| `consent` | `autorização de pesquisa` |
| `HITL` | `sua confirmação` |
| `sandbox` | `ambiente protegido do painel` |
| `image_local_edit` | `montagem com fotos do produto` |
| `flow_clips_local_edit` | `montagem com clipes em movimento` |
| `dashboard-export` | `atualizar o painel` |
| `verify-integrity` | `conferência de integridade do sistema` |

#### Datas Humanas em `-03:00`
- Fuso fixo via stdlib: `BRT_TZ = timezone(timedelta(hours=-3))` (zero dependência de `zoneinfo`/`tzdata`).
- Todas as comparações de *"Hoje"*, *"Amanhã"* e *"Ontem"* convertem tanto o timestamp alvo quanto `reference_time` (recebido por parâmetro, nunca `datetime.now()` dentro do formatador) para `BRT_TZ` e comparam `.date()`.
- Exemplos determinísticos:
  - Mesmo dia em `-03:00`: `"Hoje às 17h47"` (ou `"Hoje às 17h"` se minuto `== 0`).
  - Dia seguinte em `-03:00`: `"Amanhã, terça-feira, às 20h"`.
  - Dia anterior em `-03:00`: `"Ontem às 14h30"`.
  - Demais datas: `"25/12 às 18h"` (dia/mês + hora).
  - Idade relativa de coleta: `0` dias → `"Atualizado hoje"`; `1` dia → `"Atualizado ontem"`; `N > 1` dias → `"Última coleta há N dias"`; ausente (`None`) → `"Ainda não foi coletado"`.

#### Nomes Amigáveis e Fallbacks
- **Projeto (`resolve_project_display_name`)**: Consulta `strategy_dimensions` onde `project_slug = ? AND dimension = 'brand_identity'`, ordenando por `CASE WHEN status = 'approved' THEN 0 ELSE 1 END, version DESC`. Faz `json.loads(payload_json)` e verifica `isinstance(candidates, list)` e primeiro item `str` não vazio. Fallback: `project_slug.replace("_", " ").title()`.
- **Produto**: `product_dossiers.model_name` não vazio; fallback `"Produto cadastrado"`.
- **Peça / Post**: `content_pieces.payload_json.get("title")` não vazio; fallback `product_dossiers.model_name` (via `product_id`); fallback final `"Conteúdo em preparo"`.
- **Canal**: Mapa fixo (`instagram` → `"Instagram"`, `facebook_cli` → `"Facebook"`, `threads` → `"Threads"`, `whatsapp` → `"WhatsApp"`, `cloudflare` → `"Página de links"`). Contas exibidas apenas como contagem amigável (`"1 conta conectada"` / `"N contas conectadas"`).

---

### 2. `_dashboard_collector.py` — Coleta *Read-Only* e Redação

- Mantém integralmente a lógica de confinamento (`resolve_confined_path`), proteção contra symlinks, abertura SQLite `URI ?mode=ro` via `contextlib.closing`, checagem de tabelas opcionais via `sqlite_master` (incluindo `strategy_dimensions`), normalização UTC, cálculo de frescor e `_redact_secrets` recursivo.
- Expõe `DashboardCollector(root_dir)` retornando os dados brutos redigidos para `dashboard.json` (incluindo `brand_identity` para resolução de nome amigável).

---

### 3. `dashboard_engine.py` — Fachada Pública e ViewModel Minimizado para HTML

#### Contrato do ViewModel Embutido no `<script id="dashboard-data">`
- **Campos permitidos (raiz)**: `schema_version`, `generated_at_human`, `integrity_summary` (`status_ok`: bool, `summary_text`: str), `onboarding` (`active`: bool, `modes`: lista com títulos/descrições/pedidos prontos), `projects[]`, `invalid_workspaces_summary` (`count`: int, `message`: str sem `project_slug` cru nem *stack trace*).
- **Campos permitidos por projeto em `projects[]`**:
  - `key` (identificador opaco de seleção na UI, ex.: `proj_0`, `proj_1`, **não** é `project_slug` técnico nem caminho), `display_name`, `mode_label`, `mode_tone` (`neutral`/`ok`/`warn`), `header_summary`.
  - `today`: `next_publication` (título da peça, canal amigável, `when_human`, `status_label`, `tone`) ou `None`; `upcoming_summary` (até 3 próximas em linguagem simples); `attention_items[]` (cada item com `title`, `what_happened`, `why_it_matters`, `consequence`, `severity`, `action_label`, `action_prompt`); `plain_summary` (lista de frases curtas).
  - `posts`: `summary_text`, `items[]` (`piece_title`, `channel_label`, `when_human`, `status_label`, `tone`, `post_publish_summary`, `alerts_text[]`).
  - `products_and_videos`: `summary_text`, `counts` (`draft`, `approved`, `rejected`), `video_modes_summary`, `finops_blocked_count`, `dossiers[]` (`name`, `age_label`, `freshness_status`, `freshness_badge`), `comment_automation_items[]` (`piece_title`, `has_comment_automation`: bool, `keyword`: str segura).
  - `channels_and_links`: `summary_text`, `connected_channels[]` (`channel_label`, `accounts_count_label`), `published_pages[]` (`label`, `url` validada `https://`/`http://`, `updated_human`), `channel_steps_summary[]`.
  - `results`: `freshness_items[]` (`label`, `status`, `badge_text`, `when_human`), `thermometer_ready`: bool, `thermometer_empty_reason`: str, `thermometer_horizons[]` (`horizon_label`, `status_label`, `tone`, `progress_pct`, `summary_text`), `next_step_prompt`.
  - `history_and_safety`: `items[]` (`kind_label`, `trust_label`, `is_untrusted`: bool, `when_human`, `summary_text`).
- **Campos estritamente proibidos no JSON embutido em `dashboard.html`**:
  - IDs numéricos de conta (`target_account_id`, `connector_accounts` com IDs), caminhos absolutos (`/home/`, `/tmp/`, `~/workspace`), hashes completos (64 chars hex), `plan` completo de publicação, `affiliate_url` / `target_url` crus, `dm_message` bruto, `payload` interno de peças, comandos CLI (`python3 -m automation.core.cli`), `details` crus de `audit_log`, e `sanitized_text` bruto de quarentena.

#### Critério Objetivo de Dados Suficientes do Termômetro `30/60/90`
- `thermometer_ready = True` **somente se** houver pelo menos 1 relatório em `exports/analytics/analytics_{30,60,90}_days_report.json` **e** pelo menos 1 atividade real registrada (1 post `published` em `publishing_queue`, ou 1 registro em `social_metric_snapshots`, ou 1 registro em `marketplace_imports`).
- Caso contrário, `thermometer_ready = False` e a aba **Resultados** exibe um cartão neutro explicando por que ainda não há gráfico, quando ele passa a aparecer e que estar vazio no início é normal.

---

### 4. `_dashboard_template.py` — SPA Offline, Acessibilidade e Mobile Compacto

- **7 Abas Orientadas a Tarefa**:
  1. `Hoje`
  2. `Posts e agenda`
  3. `Produtos e vídeos`
  4. `Canais e página de links`
  5. `Resultados`
  6. `Histórico e segurança`
  7. `Como usar`
- **Estrutura de Cada Aba**: Frase curta de propósito no topo → (1) *Como estou?* → (2) *O que precisa de mim?* → (3) *Qual é o próximo passo?* (com botão guiado em 3 passos: *Toque para copiar → Cole no chat com o Muse → Confirme quando ele pedir*).
- **Estados Neutros vs. Alerta**: Zero posts agendados, zero coletas ou zero relatórios usam badge/cartão neutro informativo; estilo vermelho (`badge-stale`) é reservado apenas para falhas reais, itens desatualizados após o limiar ou alertas pós-publicação pendentes.
- **Botões e `aria-live`**:
  - Verbos claros (*"Copiar pedido para ..."*), sem termos `sandbox`, `HITL` ou `CLI` na explicação principal.
  - Região `<div id="copy-status" class="sr-live" aria-live="polite"></div>` anunciando *"Copiado. Agora cole no chat com o Muse."* de forma persistente até a próxima ação, ou exibindo caixa com texto selecionado para cópia manual se `writeText` e `execCommand("copy")` falharem.
- **Acessibilidade e Mobile**:
  - `role="tablist"` na barra de abas, `role="tab"` e `aria-selected` em cada botão, suporte a teclado (`ArrowLeft`, `ArrowRight`, `Home`, `End`) movendo foco e seleção.
  - `:focus-visible` com contorno claro de alto contraste.
  - `<label for="audit-search">` e `<label for="audit-filter">` associados explicitamente.
  - Status sempre acompanhado de texto/ícone textual (nunca só cor); SVG do termômetro com `role="img"`, `aria-label` descritivo e `<title>` interno.
  - Mobile (`@media (max-width: 640px)`): barra de abas em linha única com `overflow-x: auto` (sem empilhar várias linhas), botões e selects com `min-height: 44px; min-width: 44px`, badges com `white-space: nowrap`, cartões e tabelas responsivos sem overflow horizontal da página.

---

## Estratégia de Testes (Sem Playwright)

1. **Teste Anti-Jargão (`test_plain_language_dictionary_and_no_jargon_in_visible_ui`)**:
   - Valida que todos os termos obrigatórios do Req 1.1 possuem entrada não vazia em `PLAIN_LANGUAGE_TERMS` e não repetem o termo técnico inglês.
   - Extrai do `dashboard.html` gerado: (a) o ViewModel JSON embutido (todas as strings voltadas ao usuário) e (b) as strings literais visíveis de rótulos/títulos/manual em `_dashboard_template.py` (excluindo identificadores de código CSS/JS), garantindo ausência de jargões técnicos (`existing_active`, `existing_readonly`, `ProjectBinding`, `FinOps`, `HITL`, `sandbox`, `CLI`, `audit_log`, `quarantine`, `untrusted`, `injection_detected`, `verify-integrity`, `dashboard-export`, `not_applicable`, `comment_automation`, `native_ai_label`, `image_local_edit`, `flow_clips_local_edit`, timestamps ISO).
2. **Teste de Minimização do JSON Embutido (`test_html_embedded_json_is_minimized`)**:
   - Popula um workspace completo com ID numérico de conta (`"9988776655"`), caminho absoluto (`/home/user/vm/secret`), hash de 64 hex, `affiliate_url` (`"https://loja.exemplo/afiliado-segredo"`), `dm_message` bruto, plano completo, detalhes de `audit_log` e texto bruto de quarentena.
   - Verifica que `dashboard.json` mantém a estrutura completa redigida, enquanto `dashboard.html` (incluindo `<script id="dashboard-data">`) **não contém** nenhum desses dados internos proibidos.
3. **Testes de Datas Humanas, Acessibilidade, Estado Vazio e Mobile**:
   - Verifica formatação `-03:00` (*"Hoje às ..."*, *"Amanhã, ..."*, *"Atualizado hoje"*, *"Última coleta há 9 dias"*, *"Ainda não foi coletado"*).
   - Verifica `role="tablist"`, `role="tab"`, `aria-selected`, `aria-live="polite"`, `<label for=`, `min-height: 44px`, `white-space: nowrap`, estado vazio do termômetro `30/60/90` vs. SVG quando há dados suficientes, e todos os portões existentes (`ast` stdlib-only, zero placeholders, `123` testes sem regressão).
4. **Inspeção Visual Pós-Push**: Documentada para verificação manual com screenshots desktop e mobile diretamente no Meta Muse Space após o push.
