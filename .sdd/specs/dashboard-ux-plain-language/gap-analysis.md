# Análise de Lacunas (*Gap Analysis*) — `dashboard-ux-plain-language`

## 1. Mapeamento do Delta Exato (**ADDED / MODIFIED / PRESERVED**) — Rodadas 1 a 4

| Classificação | Alvo / Artefato | Detalhamento (Rodadas 1 a 4) |
| :--- | :--- | :--- |
| **ADDED** | `automation/core/_dashboard_i18n.py` | **Rodada 1:** Dicionário único de linguagem simples (31+ termos técnicos traduzidos), formatador de datas humanas locais em `-03:00` e relativas (*"Hoje às 17h47"*, *"Amanhã, terça-feira, às 20h"*, *"Última coleta há 9 dias"*, *"Ainda não foi coletado"*), e resolvedor de nomes amigáveis com fallbacks. |
| **ADDED** | `automation/core/_dashboard_collector.py` | **Rodada 4 (Modularização):** Coleta *read-only* isolada (`sqlite3` `URI ?mode=ro` + `sqlite_master`), descoberta confinada de workspaces, cálculo de frescor, leitura de `brand_identity` / `product_dossiers` / `content_pieces` / `publishing_queue` e redação recursiva de segredos. |
| **ADDED** | `automation/core/_dashboard_template.py` | **Rodadas 2, 3 e 4:** Template HTML5/CSS3/JS/SVG inline 100% offline (sem `{{`/`}}`), tela inicial **Hoje**, 7 abas orientadas a tarefa, mobile compacto (`>= 44px`, rolagem horizontal única, zero overflow), estados neutros iniciais, botões guiados em 3 passos com feedback persistente (`aria-live`), acessibilidade (`tablist`/`tab`/`aria-selected`/setas/`<label>`/alternativa SVG) e estado vazio honesto do termômetro `30/60/90`. |
| **ADDED** | Novos testes em `tests/test_dashboard_engine.py` | Testes anti-jargão (dicionário + camada principal visível sem falso positivo em CSS/JS), teste de minimização do JSON embutido no HTML, testes de datas humanas `-03:00`, nomes amigáveis, acessibilidade e estado vazio do termômetro. |
| **MODIFIED** | `automation/core/dashboard_engine.py` | **Rodada 4:** Deixa de concentrar 1.300 linhas e passa a atuar como fachada pública (`DashboardEngine`, `DashboardExportOptions`, `FreshnessThresholds`), montando o modelo de apresentação minimizado para o HTML e preservando `dashboard.json` completo e redigido. |
| **MODIFIED** | `tests/test_dashboard_engine.py` | Atualização das asserções de UI/HTML das antigas 7 abas para as 7 abas orientadas a tarefa (**Hoje**, **Posts e agenda**, **Produtos e vídeos**, **Canais e página de links**, **Resultados**, **Histórico e segurança**, **Como usar**) e adaptação ao JSON minimizado no HTML. |
| **MODIFIED** | `automation/manifest.sha256` | Atualizado via `build-manifest` para incluir os novos submódulos `_dashboard_*.py` sob `automation/core/`. |
| **MODIFIED** | `README.md` | Atualização dos nomes das 7 abas orientadas a tarefa, descrição dos botões guiados e contagem ilustrativa de arquivos do manifesto. |
| **PRESERVED** | `automation/core/cli.py` e `automation/skills/pp_orchestrator/SKILL.md` | Contrato CLI `dashboard-export` e diretriz de abertura do Space `promotion_pipe` permanecem compatíveis e inalterados. |
| **PRESERVED** | Núcleo de negócio, stores e specs históricas | `content_engine.py`, `publishing_engine.py`, `analytics_engine.py`, `state_store.py`, `_content_store.py`, `_publishing_store.py`, `contracts.py`, `config.py`, `security_guard.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, demais skills `pp_*`, `AGENTS.md` e todas as specs históricas (incluindo `.sdd/specs/workspace-dashboard-spa/`) permanecem intactos. |

---

## 2. Campos Amigáveis Reais vs. Fallbacks Humanos

A inspeção de `state_store.py`, `strategy_engine.py`, `_content_store.py`, `content_engine.py`, `_publishing_store.py` e `contracts.py` confirmou os seguintes campos reais:

| Entidade | Campo(s) Real(is) Disponível(is) | Fallback Humano Quando Ausente | Oculto na Camada Principal |
| :--- | :--- | :--- | :--- |
| **Projeto** | `strategy_dimensions` (`dimension='brand_identity'`, `name_candidates[0]`) ou `config.json` (`project_slug`) | `project_slug.replace("_", " ").title()` (ex.: `meu_projeto` → `"Meu Projeto"`) | `project_slug` técnico cru e caminhos absolutos |
| **Produto** | `product_dossiers.model_name` | `"Produto cadastrado"` | `product_id`, `affiliate_url` cru |
| **Peça / Post** | `content_pieces.payload_json["title"]` ou `model_name` via `product_id` | `model_name` do produto vinculado → `"Conteúdo em preparo"` | `piece_id`, `payload_json` interno |
| **Canal / Conta** | `channel` (`instagram`, `facebook_cli`, `threads`, `whatsapp`, `cloudflare`) | Mapa fixo (`"Instagram"`, `"Facebook"`, `"Threads"`, `"WhatsApp"`, `"Página de links"`) + contagem amigável (`"1 conta conectada"`) | `target_account_id` numérico e IDs de conta em `ProjectBinding` |

---

## 3. Impacto nos Testes Existentes e Equilíbrio de Minimização do JSON no HTML

### Impacto em `tests/test_dashboard_engine.py` e `tests/test_cli_dashboard.py`
- **`tests/test_cli_dashboard.py` (4 testes):** Não lê nomes de abas nem estrutura interna de HTML; testa `--help`, gate `verify-integrity`, confinamento `--output-dir` e saída JSON da CLI (`projects_count`, `invalid_workspaces_count`, `integrity_verified_files`, `json_path`, `html_path`). **Impacto zero.**
- **`tests/test_dashboard_engine.py` (7 testes):**
  - Testes que validam `dashboard.json` (`onboarding`, `projects`, `invalid_workspaces`, `read-only` SHA-256, `freshness`, redação de segredos e confinamento) continuam válidos se mantivermos o contrato de `dashboard.json` intacto.
  - `test_html_is_offline_generic_and_has_honest_copy_fallback` hoje verifica os rótulos antigos das 7 abas (`"Visão Geral"`, `"Canais & Páginas"`, etc.) e `"Comando CLI equivalente"`. Esse teste precisará ser atualizado para os novos rótulos orientados a tarefa (**Hoje**, **Posts e agenda**, etc.) e para o novo padrão de botões sem jargão.

### Equilíbrio: Minimização do JSON Embutido vs. Seção Opcional *"Para quem é técnico"*
- **Decisão recomendada para o Design:**
  - **`dashboard.json` (arquivo em disco):** mantém o contrato estruturado completo (redigido por `_redact_secrets`) para auditoria/CLI e compatibilidade retroativa.
  - **JSON embutido no `<script id="dashboard-data">` do `dashboard.html`:** recebe exclusivamente um **ViewModel minimizado** em português simples. Ficam **fora** do JSON embutido no HTML: `target_account_id` / IDs numéricos de conta, caminhos absolutos da VM, `bundle_sha256` / `content_hash` completos, `plan` completo de publicação, `affiliate_url` cru, `payload` interno de peças, comandos CLI não usados, `details` crus de `audit_log` e `sanitized_text` bruto de quarentena (mantendo apenas um resumo seguro e traduzido quando necessário).
  - **Seção *"Para quem é técnico"*:** omitir comandos CLI e IDs internos do HTML padrão para garantir 100% de aderência ao teste de minimização do HTML exportado, mantendo no máximo um resumo técnico de alto nível (ex.: modo operacional traduzido e status de verificação do sistema) sem vazar dados internos.

---

## 4. Proposta de Modularização Enxuta sob `automation/core/`

Atualmente `automation/core/dashboard_engine.py` tem **1.300 linhas** (misturando coleta SQLite, lógica de negócio/frescor, redação e 450+ linhas de HTML/CSS/JS inline). A separação recomendada em **4 módulos coesos** (todos Python 3.12 Standard Library, sem `{{`/`}}` para manter `test_no_placeholders_in_automation` e `test_core_uses_only_python_stdlib` verdes):

1. `automation/core/_dashboard_i18n.py` — Dicionário único de tradução (`PLAIN_LANGUAGE_TERMS`), formatador de datas humanas `-03:00` / relativas e resolvedor de nomes amigáveis + fallbacks.
2. `automation/core/_dashboard_collector.py` — Descoberta confinada de workspaces, leitura SQLite `URI ?mode=ro` + `sqlite_master`, leitura de `brand_identity`, `quarantine/` e `exports/analytics/`, cálculo de frescor e `_redact_secrets`.
3. `automation/core/_dashboard_template.py` — Template HTML/CSS/JS/SVG inline 100% offline usando string tripla literal + `.replace("__DASHBOARD_JSON__", ...)` (zero f-strings com `{{`/`}}`), acessibilidade completa e layout mobile compacto.
4. `automation/core/dashboard_engine.py` — Fachada pública (`FreshnessThresholds`, `DashboardExportOptions`, `DashboardEngine`), construção do ViewModel minimizado para `dashboard.html`, neutralização `_neutralize_embedded_json` e escrita confinada de `dashboard.json` e `dashboard.html`.

**Impacto no manifesto:** `automation/manifest.sha256` passará de `30` para `33` arquivos após `build-manifest`.

---

## 5. Complexidade, Riscos e Itens para a Fase de Design

- **Esforço Estimado:** **M (3–5 dias equivalentes)** — modularização direta de código existente + evolução estruturada da SPA e testes.
- **Risco:** **Low** — escopo fechado, *read-only*, zero alteração em módulos de negócio ou schema SQLite.
- **Itens para detalhar no `design.md`:**
  1. Tabela completa do dicionário único (`PLAIN_LANGUAGE_TERMS`) e regras de formatação de datas humanas em `-03:00`.
  2. Esquema exato do ViewModel minimizado embutido no `dashboard.html` (lista explícita de campos permitidos vs. proibidos).
  3. Regras de acessibilidade (`tablist`/`tab`/`aria-selected`/setas/`aria-live`/`<label>`), layout mobile (`>= 44px`, zero overflow) e critério objetivo de "dados suficientes" para exibir o SVG do termômetro `30/60/90`.
