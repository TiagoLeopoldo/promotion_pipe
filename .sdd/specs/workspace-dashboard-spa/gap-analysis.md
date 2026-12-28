# Análise de Lacunas (*Gap Analysis*) — `workspace-dashboard-spa`

## 1. Investigação do Estado Atual e Mapa de Delta (**ADDED / MODIFIED / PRESERVED**)

### 1.1 Inventário do Delta Exato

| Classificação | Alvo / Artefato | Detalhamento |
| :--- | :--- | :--- |
| **ADDED** | `automation/core/dashboard_engine.py` *(ou extensão — ver Seção 3)* | Motor determinístico somente leitura para agregar estado de 0, 1 ou N projetos, avaliar frescor e gerar `dashboard.json` + `dashboard.html` (SPA offline autocontida). |
| **ADDED** | Artefatos de saída `dashboard.json` e `dashboard.html` | Gerados sob caminho confinado (`workspaces/` ou pasta controlada sob `--root-dir` quando houver 0 workspaces). |
| **ADDED** | Suíte de testes do painel (`tests/test_dashboard_engine.py` / `tests/test_cli_dashboard.py`) | Cobertura para 0/1/N projetos, modo estritamente *read-only* sobre `business.db`, hardening XSS/JSON, redação de segredos, confinamento de caminho e offline/stdlib. |
| **MODIFIED** | `automation/core/cli.py` | Novo subcomando `dashboard-export` protegido pelo gate obrigatório `verify_integrity(...)` em `_dispatch`. |
| **MODIFIED** | `automation/skills/pp_orchestrator/SKILL.md` | Instrução explícita para rodar `dashboard-export`, atualizar o Space `promotion_pipe` existente (sem inventar nomes falsos de API do Muse) e abrir/entregar o acesso ao painel logo no início da conversa sem alterar agendamentos nem arquivos de negócio. |
| **MODIFIED** | `README.md` | Nova seção documentando o painel interativo (Space `promotion_pipe`), as 7 categorias, o significado dos botões de copiar pedido e a ressincronização de `pp_orchestrator` na VM (além da contagem do manifesto se passar de 29 para 30). |
| **MODIFIED** | `automation/manifest.sha256` | Regeneração determinística via `build-manifest` após alterações no Plano 1. |
| **PRESERVED** | Specs históricas homologadas | `.sdd/specs/content-production-pipeline/`, `.sdd/specs/scheduling-and-publishing/`, `.sdd/specs/content-video-default-spec/`, `.sdd/specs/publishing-post-publish-automation/` e demais specs anteriores intactas. |
| **PRESERVED** | Schema SQLite de `business.db` e módulos de domínio | Nenhuma migração de schema; `contracts.py`, `security_guard.py`, `config.py`, `analytics_engine.py`, `content_engine.py`, `publishing_engine.py`, `state_store.py`, `_content_store.py`, `_publishing_store.py` e demais skills `pp_*` preservados sem quebra de contrato. |
| **PRESERVED** | Suíte existente (`112 passed`) | Zero regressão nos 112 testes atuais (`pytest -q`). |

---

## 2. Mapeamento de Dados Reais Disponíveis (Sem Migrar Schema SQLite)

Todos os dados necessários para popular as 7 categorias da SPA já existem em `config.json`, `business.db`, `quarantine/` e `exports/`, sem necessidade de criar tabelas ou alterar colunas:

| Categoria da SPA | Fontes Reais Disponíveis | Lacunas / Observações Técnicas |
| :--- | :--- | :--- |
| **1. Visão Geral** | `config.json` (`ProjectBinding.mode`), `verify_integrity` (gate CLI), contagens de `content_pieces`, `publishing_queue`, `social_metric_snapshots`, `marketplace_imports`, `publishing_queue.evidence_json` (`alerts`) e `exports/analytics/analytics_*_report.json`. | **Gap (Leitura):** Agregar em um único resumo de atenção (*"Precisa da sua atenção agora"*) combinando itens desatualizados + alertas pós-publicação. |
| **2. Canais & Páginas** | `config.json` (`connector_accounts`, `cloudflare_pages_project_name`), `business.db` (`published_endpoints`, `channel_states`). | **Gap (Leitura):** `state_store.py` possui `get_published_endpoint` e `list_channel_states`, mas `channel_states` / `published_endpoints` podem não existir em workspaces `zero` recém-criados (requer checagem de tabela via `sqlite_master`). |
| **3. Conteúdo & Vídeo** | `business.db`: `content_pieces` (`status`, `content_format`, `payload_json` com modo `image_local_edit` / `flow_clips_local_edit` e `comment_automation`), `content_scenes` (`is_blocked`, `retry_count`), `product_dossiers` (`updated_at`, `created_at` para idade do dossiê). | **Gap (Leitura):** `_content_store.py` possui `list_content_pieces` e `list_content_scenes`, mas **não** possui `list_product_dossiers` nem helper para listar cenas bloqueadas por projeto. |
| **4. Agenda & Alertas** | `business.db`: `publishing_queue` (`queue_id`, `piece_id`, `channel`, `target_account_id`, `scheduled_at` em `-03:00`, `status`, `evidence_json` contendo `automation_status`, `native_ai_label_status` e `alerts`, `failure_reason`, `cadence_warning_json`). | **Gap (Leitura):** `_publishing_store.py` possui `list_queue_items`, mas `_ensure_schema` executa `CREATE TABLE IF NOT EXISTS` (escrita). Leitura estrita *read-only* deve evitar `CREATE TABLE`. |
| **5. Análise & Frescor** | `business.db`: `social_metric_snapshots` (`period_end`, `created_at`, métricas), `marketplace_imports` (`marketplace`, `created_at`, `row_count`, `totals_json`), `strategy_dimensions` (`editorial_and_goals` para metas `30/60/90`) e `exports/analytics/analytics_{30,60,90}_days_report.json` (`thermometer`, `kpis`, `recommendations`). | **Gap (Leitura + Cálculo):** `state_store.py` possui `list_social_snapshots`, mas **não** possui `list_marketplace_imports`. Falta lógica de cálculo de frescor (*Atualizado* / *Atenção* / *Desatualizado*) com limiares configuráveis e geração do SVG inline do termômetro `30/60/90`. |
| **6. Auditoria & Registros** | `business.db`: `audit_log` (`id`, `event_type`, `details_json`, `created_at`), `research_consents` (`consent_id`, `source`, `query_scope`, `purpose`, `approved_by_user`, `created_at`, `expires_at`); arquivos `workspaces/<slug>/quarantine/*.json` (`record_id`, `source`, `sanitized_text`, `injection_detected`, `trust_level='untrusted'`, `ingested_at`). | **Gap (Leitura + Segurança):** `state_store.py` possui `read_audit_log`, mas **não** possui `list_consents` nem `list_quarantine_records`. É obrigatório aplicar redação de eventuais chaves/segredos e escape XSS estrito em `sanitized_text` e `details_json`. |
| **7. Como Usar (Manual)** | Conteúdo estático genérico embutido na SPA (explicação das cores, sandbox, exemplos de prompts prontos). | **Missing:** Precisa ser construído no template HTML/JS da SPA sem termos específicos de projeto/marca. |

### Restrição Crítica Descoberta para Modo Somente Leitura
Nos módulos atuais (`_content_store.py`, `_publishing_store.py`, `state_store.py`), métodos como `list_content_pieces`, `list_queue_items`, `list_social_snapshots` e `list_channel_states` chamam `_ensure_*_schema(db_path)` antes do `SELECT`, executando `CREATE TABLE IF NOT EXISTS` dentro de uma transação de escrita. Em workspaces recém-criados (que só possuem o schema base de `_init_schema`), chamar esses métodos modificaria `business.db` no disco.
- **Solução necessária no Design:** Abrir `business.db` em modo SQLite somente leitura (`sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)`) e verificar a existência de tabelas opcionais via `SELECT name FROM sqlite_master WHERE type='table' AND name=?`, tratando tabelas ausentes como coleções vazias `[]`.

---

## 3. Avaliação de Trade-Off: Novo Arquivo (`dashboard_engine.py`, 29 → 30) vs. Estender Módulos Existentes

### Verificação Factual nos Testes Existentes
A busca em `tests/` (`grep -rn -E "29|manifest" tests/`) confirmou que **nenhum teste existente fixa o número literal `29`** para `automation/manifest.sha256`:
- `tests/test_integrity.py` valida `build_manifest` e `verify_integrity` em um diretório temporário com 2 arquivos (`core/mod_a.py`, `core/mod_b.py`).
- `tests/test_quality_gates.py` valida dinamicamente todos os `.py` em `automation/core/` (`CORE_DIR.rglob("*.py")`) e todos os arquivos em `automation/` (`AUTOMATION_DIR.rglob("*")`).
- `tests/test_skills_conformity.py` valida dinamicamente todas as pastas `pp_*` em `automation/skills/`.
- O literal `29` aparece apenas em texto ilustrativo no `README.md` (linha 45), refletindo o total atual de entradas em `automation/manifest.sha256`.

### Comparação das Opções

1. **Opção A — Estender `analytics_engine.py` + `cli.py` (mantém 29 arquivos no manifesto)**
   - **Prós:** Não altera a contagem de 29 arquivos do `manifest.sha256`.
   - **Contras:** `analytics_engine.py` já possui 688 linhas focadas em ingestão social/marketplace e cálculo do termômetro `30/60/90`. Acoplar nele leitura cross-domain (canais, conteúdo, agenda, quarentena, auditoria, onboarding de 0 projetos) e geração de HTML/CSS/JS/SVG SPA viola o princípio de responsabilidade única, aumenta a complexidade cognitiva e dobra o tamanho do módulo.

2. **Opção B — Criar `automation/core/dashboard_engine.py` + estender `cli.py` (manifesto passa de 29 → 30 arquivos)**
   - **Prós:** Segue fielmente a arquitetura do projeto (`strategy_engine.py`, `infra_channels_engine.py`, `analytics_engine.py`, `content_engine.py`, `publishing_engine.py`); isola a responsabilidade de agregação *read-only* e renderização SPA; mantém `analytics_engine.py` intacto; facilita testes unitários dedicados; zero impacto nos 112 testes existentes.
   - **Contras:** Aumenta o manifesto de 29 para 30 arquivos e requer atualizar o texto ilustrativo no `README.md`.

3. **Opção C — Abordagem Híbrida (`dashboard_engine.py` novo com leituras SQLite `mode=ro` próprias + `cli.py`)**
   - **Prós:** Além de todos os benefícios da Opção B, evita alterar `state_store.py`, `_content_store.py` e `_publishing_store.py` apenas para adicionar métodos de listagem *read-only* sem `CREATE TABLE`, mantendo esses módulos 100% preservados.
   - **Contras:** Duplica consultas `SELECT` simples no `dashboard_engine.py` (mitigável mantendo helpers enxutos apenas para leitura `ro`).

**Recomendação para o Design:** **Opção C (ou B)** — criar `automation/core/dashboard_engine.py` dedicado (30 arquivos no manifesto), usando conexões SQLite `mode=ro` e `resolve_confined_path` para leitura segura e zero mutação em `business.db`.

---

## 4. Impacto em `pp_orchestrator/SKILL.md` e `tests/test_skills_conformity.py`

A inspeção de `tests/test_skills_conformity.py` e `tests/test_quality_gates.py` confirma:
- `test_skills_yaml_conformity_and_prompt_exclusivity` valida a estrutura de `skill.yaml` (`name`, `title`, `description`, `category`, `include_in_prompt`) e exige que `prompt_enabled == ["pp_orchestrator"]`.
- `test_muse_manual_exists_and_root_agents_untouched` verifica `automation/muse/MUSE_AGENTS.md` e o `AGENTS.md` raiz.
- `test_no_placeholders_in_automation` proíbe `TODO`, `TBD`, `FIXME`, `{{...}}` e `<preencher>` em qualquer arquivo sob `automation/`.

**Conclusão:** Atualizar `automation/skills/pp_orchestrator/SKILL.md` **não gera impacto negativo** em `tests/test_skills_conformity.py`, desde que:
1. `automation/skills/pp_orchestrator/skill.yaml` permaneça com `include_in_prompt: true` (e todas as demais skills com `false`).
2. O texto de `SKILL.md` não introduza tokens de placeholder, nomes específicos de contas/produtos/marcas, nem nomes fictícios de APIs internas do Meta Muse.
3. O manifesto `automation/manifest.sha256` seja atualizado após a edição.

---

## 5. Complexidade, Riscos e Itens para a Fase de Design

- **Esforço Estimado:** **M (3–5 dias equivalentes)** — padrão arquitetural já consolidado na CLI e nos engines; maior volume está no design visual da SPA autocontida (7 categorias, SVG inline, responsividade, acessibilidade, botões de cópia) e nos testes de hardening XSS.
- **Risco:** **Low** — escopo fechado, 100% Python Standard Library, sem migração de schema SQLite e sem dependências externas.
- **Itens a detalhar no `design.md`:**
  1. Contrato exato de `dashboard-export` (argumentos CLI: `--output-dir` opcional sob `--root-dir`, `--freshness-warning-days`, `--freshness-stale-days`, comportamento com 0, 1 e N workspaces).
  2. Esquema completo de `dashboard.json` (incluindo versão de schema, `generated_at`, `integrity_status`, `projects[]`, `onboarding`).
  3. Regras determinísticas de escape XSS em HTML e neutralização de `<script type="application/json">` (`</`, `<`, `>`, `&`, `\u2028`, `\u2029`), além da lista de chaves/padrões redigidos para proteção de segredos.
  4. Cálculo dos badges de frescor (*Atualizado* / *Atenção* / *Desatualizado*) e layout do gráfico SVG inline do termômetro `30/60/90`.
