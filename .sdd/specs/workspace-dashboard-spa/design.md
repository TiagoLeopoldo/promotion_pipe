# Documento de Design Técnico — `workspace-dashboard-spa`

## Visão Geral

**Propósito**: A especificação `workspace-dashboard-spa` entrega um gerador determinístico e exclusivamente em modo leitura (`dashboard-export`) capaz de consolidar o estado operacional de 0, 1 ou múltiplos projetos do `promotion_pipe` em `dashboard.json` e em uma SPA HTML/CSS/JS/SVG 100% offline (`dashboard.html`) compatível com o Space `promotion_pipe` no Meta Muse.

**Usuários**: Operadores e afiliados utilizando o Meta Muse em VM Linux (para visualização executiva, acompanhamento de frescor de dados, alertas pós-publicação, auditoria e cópia segura de pedidos no chat) e usuários avançados que desejam consultar os comandos CLI equivalentes.

**Impacto**: Adiciona `automation/core/dashboard_engine.py`, o subcomando `dashboard-export` em `automation/core/cli.py`, a diretriz de abertura automática em `automation/skills/pp_orchestrator/SKILL.md` e a documentação em `README.md`, passando `automation/manifest.sha256` de 29 para 30 arquivos sem alterar nenhum módulo de negócio, schema SQLite ou especificação histórica homologada.

### Objetivos
- Exportar `dashboard.json` e `dashboard.html` de forma determinística e estritamente *read-only* para 0, 1 ou N projetos.
- Garantir execução 100% offline/autocontida no sandbox do Meta Muse e 100% Python 3.12 Standard Library no núcleo.
- Aplicar hardening contra XSS (DOM `textContent` + neutralização de JSON embutido) e redação recursiva de segredos.
- Fornecer botões honestos de ação com fallback de cópia no sandbox e abertura obrigatória via `pp_orchestrator`.

### Não-Objetivos
- Não criar servidor HTTP local (`127.0.0.1`) nem executar Python/CLI diretamente a partir do navegador.
- Não migrar ou alterar o schema de `business.db`, nem escrever em `config.json`, `publishing_queue`, `content_pieces` ou crons.
- Não acoplar nomes de contas, marcas, produtos ou preços fixos de terceiros, nem inventar nomes de APIs internas do Meta Muse.

---

## Arquitetura

### Análise da Arquitetura Existente
O sistema segue a **Arquitetura em Dois Planos**: Plano 1 (`automation/`, imutável em runtime e protegido por `manifest.sha256` / `verify-integrity`) e Plano 2 (`workspaces/<project_slug>/`, isolado por projeto com `config.json`, `business.db`, `quarantine/` e `exports/`). Todos os subcomandos da CLI passam obrigatoriamente pelo portão `verify_integrity` antes de qualquer operação. Os módulos existentes (`analytics_engine.py`, `state_store.py`, `_content_store.py`, `_publishing_store.py`, etc.) não devem ser alterados neste delta.

### Mapa de Arquitetura e Fronteiras

```mermaid
graph TB
    CLI[cli.py dashboard-export] --> Integrity[integrity.py verify_integrity]
    CLI --> DashEngine[dashboard_engine.py DashboardEngine]
    DashEngine --> PathGuard[resolve_confined_path]
    DashEngine --> Scanner[Workspace Scanner]
    Scanner --> Config[config.json]
    Scanner --> SQLiteRO[business.db URI mode=ro]
    Scanner --> Quarantine[quarantine json]
    Scanner --> AnalyticsExp[exports analytics json]
    DashEngine --> Redactor[Recursive Secret Redactor]
    Redactor --> JsonOut[dashboard.json]
    Redactor --> SpaRender[SPA HTML CSS JS SVG Inline]
    SpaRender --> HtmlOut[dashboard.html]
```

**Integração Arquitetural**:
- **Padrão selecionado**: **Opção C (Híbrida)** — módulo dedicado `automation/core/dashboard_engine.py` com conexões SQLite `mode=ro` próprias e extensão mínima apenas em `cli.py`, `pp_orchestrator/SKILL.md` e `README.md`.
- **Fronteiras preservadas**: `dashboard_engine.py` consome apenas `contracts.py`, `config.py`, `state_store.resolve_confined_path` e Python 3.12 Standard Library; não importa nem modifica `state_store.py`, `_content_store.py`, `_publishing_store.py` ou `analytics_engine.py`.
- **Conformidade com Steering**: Mantém zero imports externos (validado por AST em `test_quality_gates.py`), zero placeholders e isolamento estrito entre Plano 1 e Plano 2.

### Stack Tecnológica

| Camada | Escolha / Versão | Papel na Feature | Notas |
| :--- | :--- | :--- | :--- |
| CLI / Orquestração | `argparse` (Python 3.12 stdlib) | Subcomando `dashboard-export` em `cli.py` | Protegido por `verify_integrity` |
| Motor de Agregação | `dashboard_engine.py` (Python 3.12 stdlib) | Varredura, leitura `ro`, frescor, redação, renderização | `sqlite3`, `json`, `html`, `re`, `datetime`, `pathlib` |
| Persistência Lida | SQLite `mode=ro` + JSON local | Leitura de `business.db`, `config.json`, `quarantine/`, `exports/` | Zero DDL/DML |
| Interface SPA | HTML5 + CSS3 + JS ES2020 + SVG inline | Painel offline 7 categorias + Onboarding | Sem CDNs, fontes externas ou fetch |

---

## Fluxos do Sistema

```mermaid
sequenceDiagram
    participant Agent as pp_orchestrator
    participant CLI as cli.py
    participant Int as verify_integrity
    participant Eng as DashboardEngine
    participant DB as business.db mode=ro
    participant Out as workspaces/_dashboard

    Agent->>CLI: dashboard-export --root-dir ...
    CLI->>Int: Verifica manifest.sha256
    Int-->>CLI: integrity ok
    CLI->>Eng: export_dashboard(options)
    Eng->>Eng: Valida output_dir e limiares
    Eng->>Eng: Escaneia workspaces validos
    loop Para cada slug valido
        Eng->>DB: SELECT em tabelas existentes via sqlite_master
        DB-->>Eng: Dados somente leitura
        Eng->>Eng: Calcula frescor e aplica redacao recursiva
    end
    Eng->>Out: Grava dashboard.json e dashboard.html
    Eng-->>CLI: Resultado JSON com contagens e caminhos
```

**Decisões de Fluxo**:
- Se `verify_integrity` falhar, `cli.py` aborta imediatamente com código de saída `2` antes de ler qualquer workspace.
- Se um subdiretório com nome de `project_slug` válido tiver `config.json` ou `business.db` ausente ou corrompido, o erro é registrado de forma resumida em `invalid_workspaces[]` sem interromper a exportação dos demais projetos nem vazar *stack traces*.

---

## Rastreabilidade de Requisitos

| Requisito | Resumo | Componentes | Interfaces | Fluxos |
| :--- | :--- | :--- | :--- | :--- |
| 1.1, 1.3 | Gate de integridade e leitura estritamente *read-only* | `cli.py`, `DashboardEngine` | `verify_integrity`, `export_dashboard` | Fluxo Sequencial |
| 1.2, 5.4 | Confinamento de saída e bloqueio de diretórios protegidos | `DashboardEngine` | `_resolve_safe_output_dir` | Fluxo Sequencial |
| 1.4, 1.5, 1.6 | Suporte a 0 (Onboarding), 1 ou N projetos e `invalid_workspaces` | `DashboardEngine`, SPA | `DashboardExportResult` | Fluxo Sequencial |
| 2.1, 2.2, 2.3 | SPA offline inline, stdlib pura e conteúdo 100% genérico | `DashboardEngine`, `pp_orchestrator`, `README.md` | `_render_spa_html` | - |
| 3.1 – 3.8 | 7 categorias da SPA, SVG `30/60/90` e badges de frescor | `DashboardEngine`, SPA | `_compute_freshness`, `_render_svg` | - |
| 4.1, 4.2, 4.3 | Botões honestos com fallback de cópia e CLI recolhível | SPA JS | `copyTextWithFallback` | - |
| 5.1, 5.2, 5.3 | Hardening XSS, escape JSON embutido e redação recursiva | `DashboardEngine`, SPA JS | `_neutralize_embedded_json`, `_redact_secrets` | - |
| 6.1, 6.2, 6.3 | Abertura obrigatória via `pp_orchestrator` e manual no `README.md` | `pp_orchestrator/SKILL.md`, `README.md` | `dashboard-export` | - |

---

## Componentes e Interfaces

| Componente | Camada | Intenção | Requisitos | Dependências (P0/P1) | Contratos |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `DashboardEngine` | Core (`automation/core/dashboard_engine.py`) | Agrega estado *read-only*, calcula frescor, redige segredos e gera JSON/HTML | 1.1–1.6, 2.1–2.3, 3.1–3.8, 5.1–5.4 | `contracts.py` (P0), `config.py` (P0), `state_store.resolve_confined_path` (P0) | Service, Batch |
| `cli.py` (`dashboard-export`) | Interface CLI (`automation/core/cli.py`) | Expõe argumentos CLI, aciona `verify_integrity` e retorna JSON determinístico | 1.1, 1.2, 1.6, 5.4 | `DashboardEngine` (P0), `integrity.py` (P0) | CLI |
| SPA Offline (`dashboard.html`) | Apresentação (embutida em `dashboard_engine.py`) | Renderiza 7 categorias, seletor de projeto, onboarding, SVG e botões de cópia | 1.4, 1.5, 2.1, 2.3, 3.1–3.8, 4.1–4.3, 5.1, 5.2 | JSON embutido neutralizado (P0) | State / UI |
| `pp_orchestrator/SKILL.md` | Skill (`automation/skills/pp_orchestrator/SKILL.md`) | Instrui abertura automática do painel no Space `promotion_pipe` | 2.3, 6.1, 6.2 | `cli.py` (P0) | Documentação Operacional |
| `README.md` | Documentação | Documenta uso do painel, 7 categorias, botões, VM sync e manifesto (30) | 2.3, 6.3 | - | Documentação |

### Core: `DashboardEngine` (`automation/core/dashboard_engine.py`)

#### Responsabilidades e Restrições
- **Descoberta segura de workspaces**: Escaneia apenas subdiretórios diretos de `<root_dir>/workspaces/` cujo nome satisfaça `PROJECT_SLUG_PATTERN` (`^[a-z0-9]+(?:_[a-z0-9]+)*$`), ignorando `_dashboard`, diretórios ocultos (`.`) e arquivos avulsos.
- **Saída segura e confinada**: Se `--output-dir` for omitido, usa `<root_dir>/workspaces/_dashboard`. Qualquer `--output-dir` informado é resolvido com `resolve_confined_path(root_dir, output_dir)` e rejeitado com `ValidationError` / `PathTraversalError` se apontar para `automation`, `custom-skills`, `.sdd`, `.git` ou `tests` (ou seus descendentes).
- **Leitura SQLite estritamente *read-only***: Antes de abrir `business.db`, verifica `db_path.is_file()`. Abre com `sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)` dentro de `contextlib.closing`. Consulta `sqlite_master` para cada tabela opcional (`published_endpoints`, `channel_states`, `content_pieces`, `content_scenes`, `product_dossiers`, `publishing_queue`, `social_metric_snapshots`, `marketplace_imports`, `strategy_dimensions`, `research_consents`) e retorna `[]` caso a tabela não exista.

#### Contratos de Serviço e CLI
```python
@dataclass(frozen=True)
class FreshnessThresholds:
    warning_days: int = 7
    stale_days: int = 14

@dataclass(frozen=True)
class DashboardExportOptions:
    root_dir: Path
    output_dir: Path | None = None
    thresholds: FreshnessThresholds = FreshnessThresholds()
    reference_time: datetime | None = None
    integrity_verified_files: int = 0
```
- **Contrato CLI (`dashboard-export`)**:
  - `--root-dir <path>`: herdado do parser raiz.
  - `--output-dir <relpath>`: opcional, caminho relativo confinado sob `--root-dir` (default: `workspaces/_dashboard`).
  - `--freshness-warning-days <int>`: inteiro estritamente `> 0` (rejeita `bool`/<=0; default `7`).
  - `--freshness-stale-days <int>`: inteiro estritamente `> warning_days` (default `14`).
  - `--reference-time <iso8601>`: opcional em UTC/offset para cálculo determinístico de idades e frescor em testes (default: `datetime.now(timezone.utc)`).
  - `--help` deve conter exemplos literais completos de execução.
- **Saída JSON da CLI**: Retorna `{"status": "ok", "projects_count": N, "invalid_workspaces_count": M, "integrity_verified_files": K, "json_path": "...", "html_path": "..."}`, onde `K` vem do resultado real de `verify_integrity` (sem hardcodar `30`).

### Apresentação: SPA Offline (`dashboard.html`)

- **Layout e Navegação**: Design minimalista, responsivo (desktop com barra lateral/abas e mobile com navegação compacta), seletor de projeto no topo (oculto ou substituído por banner de boas-vindas quando `projects.length === 0`), e 7 abas fixas:
  1. `Visão Geral`: modo (`zero` / `existing_readonly` / `existing_active`), status de integridade (`verify_integrity`), cartões de métricas-chave e bloco *"Precisa da sua atenção agora"* (itens em *Atenção*/*Desatualizado* + alertas pós-publicação pendentes + cenas bloqueadas por FinOps).
  2. `Canais & Páginas`: contas vinculadas por conector (`ProjectBinding`), URL publicada na Cloudflare Pages (`published_endpoints`) e estados dos passos por canal (`channel_states`).
  3. `Conteúdo & Vídeo`: contagens por status (`draft`/`approved`/`rejected`), distribuição por modo (`image_local_edit` vs. `flow_clips_local_edit`), cenas bloqueadas por FinOps (`content_scenes.is_blocked`), idade de cada `product_dossiers` e status condicional de `comment_automation`.
  4. `Agenda & Alertas`: lista ordenada por `scheduled_at` em `-03:00`, status da fila (`scheduled`/`planned`/`published`/`failed`/`cancelled`), sub-estados `automation_status` e `native_ai_label_status`, além dos alertas estruturados.
  5. `Análise & Frescor`: datas da última coleta social e última importação de marketplace, gráfico **SVG inline** do termômetro `30/60/90` dias (exibindo `overall_status` e barras proporcionais de progresso/alcance por etapa `top`/`middle`/`bottom` para os horizontes disponíveis em `exports/analytics/`) e badges de frescor (*Atualizado* / *Atenção* / *Desatualizado*).
  6. `Auditoria & Registros`: tabela *read-only* com busca textual e filtro por tipo (`audit_log`, `research_consents`, `quarantine`), exibindo badge explícito `untrusted` nos registros da quarentena (e indicador quando `injection_detected` for verdadeiro).
  7. `Como Usar`: guia direto explicando cores/badges, o motivo de os botões copiarem pedidos para o chat (sandbox sem execução Python direta no navegador) e exemplos genéricos prontos para colar no Muse.
- **Botões Honestos de Ação e Fallback de Cópia**:
  - Função `copyTextWithFallback(text, triggerButton, fallbackBox)`:
    1. Tenta `await navigator.clipboard.writeText(text)` quando disponível em contexto seguro; se resolver, exibe *"Copiado"* temporariamente no botão.
    2. Se `writeText` falhar ou não existir, tenta `document.execCommand("copy")` via `<textarea>` temporário fora da tela; se retornar `true`, exibe *"Copiado"*.
    3. Se ambos falharem (bloqueio de permissão do iframe/Space), **não** exibe *"Copiado"*: abre/exibe uma caixa com o texto já selecionado e mensagem honesta *"Copie manualmente o texto selecionado abaixo"*.
  - Cada ação traz um botão secundário recolhível (`<details>`) exibindo o comando CLI equivalente e um botão próprio de cópia com o mesmo fallback.

---

## Modelos de Dados e Regras de Cálculo

### Esquema de `dashboard.json`
```json
{
  "schema_version": "1.0",
  "generated_at": "2026-12-28T20:32:33+00:00",
  "reference_time": "2026-12-28T20:32:33+00:00",
  "integrity": {
    "status": "ok",
    "verified_files": 30
  },
  "freshness_thresholds": {
    "warning_days": 7,
    "stale_days": 14
  },
  "onboarding": {
    "active": false,
    "modes": ["zero", "existing_readonly"]
  },
  "projects": [],
  "invalid_workspaces": []
}
```
Cada item de `projects[]` consolida: `project_slug`, `mode`, `integrity_status`, `attention_items[]`, `channels` (`binding`, `published_endpoints`, `channel_states`), `content` (`counts_by_status`, `video_modes`, `finops_blocked_scenes`, `product_dossiers`, `comment_automation_pieces`), `publishing` (`queue_items`, `pending_alerts`), `analytics` (`last_social_collection_at`, `last_marketplace_import_at`, `freshness`, `thermometer_reports`), e `audit` (`audit_log`, `consents`, `quarantine`).

### Regra Determinística de Frescor
Para cada item temporal avaliado (`social_collection`, `marketplace_import`, `product_dossier`):
- Calcula `age_days = max(0, int((reference_time - item_utc_dt).total_seconds() // 86400))`.
- Se `item_utc_dt` ausente (`None`): status `stale` (badge **Desatualizado**, motivo `"sem registro"`).
- Se `age_days <= warning_days`: status `fresh` (badge **Atualizado**).
- Se `warning_days < age_days <= stale_days`: status `warning` (badge **Atenção**).
- Se `age_days > stale_days`: status `stale` (badge **Desatualizado**).

---

## Segurança e Hardening

1. **Neutralização de JSON Embutido**: Ao serializar `dashboard.json` dentro de `<script id="dashboard-data" type="application/json">...</script>`, substituir obrigatoriamente:
   - `<` → `\u003c` (neutraliza `</script>` e tags HTML)
   - `>` → `\u003e`
   - `&` → `\u0026`
   - `\u2028` → `\u2028` escapado
   - `\u2029` → `\u2029` escapado
2. **Prevenção de XSS na SPA**: Todos os textos dinâmicos (incluindo `quarantine.sanitized_text`, `audit_log.details`, `failure_reason`, `project_slug`, URLs) são inseridos exclusivamente via `element.textContent` ou `document.createTextNode(...)`. Links (`published_endpoints.url`) aceitam apenas esquemas `https://` ou `http://` antes de atribuir `href`, com `rel="noopener noreferrer"`. Nunca usar `innerHTML` para dados dinâmicos.
3. **Política de Redação Recursiva de Segredos**:
   - Antes de gravar `dashboard.json` e embutir em `dashboard.html`, percorrer recursivamente dicionários e listas de `config.json`, `audit_log`, `evidence_json` e `quarantine`:
   - Qualquer chave cujo nome em minúsculas contenha `token`, `secret`, `password`, `api_key`, `authorization`, `cookie`, `credential`, `private_key`, `access_token`, `refresh_token` ou `session` tem seu valor substituído por `"[REDACTED]"`.
   - Qualquer string contendo padrões de credenciais (`Bearer\s+[A-Za-z0-9._-]+`, `sk-[A-Za-z0-9]{16,}`, `ghp_[A-Za-z0-9]{20,}`, `AKIA[0-9A-Z]{16}`) tem o trecho substituído por `"[REDACTED]"`.

---

## Tratamento de Erros

- **Integridade violada (`IntegrityError`)**: Interrompe antes da leitura/gravação, saída JSON com `exit_code = 2`.
- **Caminho proibido ou traversal (`PathTraversalError` / `ValidationError`)**: `--output-dir` fora de `--root-dir` ou apontando para `automation/`, `custom-skills/`, `.sdd/`, `.git/` ou `tests/` aborta imediatamente (`exit_code = 3` ou `1`).
- **Limiares inválidos / data inválida (`ValidationError`)**: `--freshness-warning-days <= 0`, `stale_days <= warning_days` ou `--reference-time` malformado retornam `VALIDATION_ERROR` (`exit_code = 1`).
- **Workspace individual inválido**: Não interrompe os demais; entra em `invalid_workspaces[]` com `{"project_slug": slug, "reason": "..."}` sem expor *stack trace*.

---

## Estratégia de Testes

- **Testes Unitários (`tests/test_dashboard_engine.py`)**:
  - 0 workspaces (modo Onboarding gerado, sem erro), 1 workspace `zero` sem tabelas opcionais, e múltiplos workspaces (`zero` + `existing_readonly` + `existing_active`) + 1 workspace corrompido em `invalid_workspaces[]`.
  - Garantia estrita de *read-only*: verificar `sha256` de `business.db` e `config.json` antes e depois de `dashboard-export` (idênticos, zero mutação).
  - Cálculo de frescor com `--reference-time` determinístico (*Atualizado*, *Atenção*, *Desatualizado*).
  - Hardening XSS e neutralização JSON: payload de quarentena contendo `</script><script>alert(1)</script>`, `\u2028`, `\u2029` e chaves/tokens (`Bearer ...`, `ghp_...`, `api_key`) deve sair neutralizado e redigido em `dashboard.json` e `dashboard.html`.
  - Offline: `dashboard.html` não contém `http://`/`https://` em tags `<script>`, `<link>`, `@import` ou `fetch(`.
- **Testes de CLI e Portões (`tests/test_cli_dashboard.py`, `tests/test_quality_gates.py`, `tests/test_skills_conformity.py`)**:
  - Bloqueio por `verify-integrity` ausente/adulterado (`exit_code = 2`), bloqueio de `--output-dir` em `automation/`, `tests/`, `.git/`, `.sdd/`, `custom-skills/`.
  - `test_core_uses_only_python_stdlib`, `test_no_placeholders_in_automation`, `test_skills_yaml_conformity_and_prompt_exclusivity` e suíte completa (`112` existentes + novos) 100% verde.
