# Documento de Design — `strategy-and-brand`

## Overview

**Propósito**: A especificação `strategy-and-brand` (Feature 2) estende o núcleo determinístico da Feature 1 para conduzir, validar, versionar e exportar as 7 dimensões estratégicas e de marca do `promotion_pipe`, além de controlar o ciclo de artefatos visuais e a transição segura de contas existentes (`existing_readonly -> existing_active`).

**Usuários**: O operador humano (afiliado), a skill especialista `pp_strategy_brand` (descoberta sob demanda via `pp_orchestrator`) e as futuras Features 3 a 6 (que consumirão o dossiê estratégico e os ativos visuais aprovados).

**Impacto**: Adota a **Opção C (Abordagem Híbrida)** aprovada no `gap-analysis.md`: cria dois novos módulos coesos em `automation/core/` (`strategy_engine.py` e `media_inspect.py`), estende de forma retrocompatível `contracts.py`, `config.py`, `state_store.py`, `security_guard.py` e `cli.py`, adiciona `automation/skills/pp_strategy_brand/` e atualiza minimamente `pp_orchestrator/SKILL.md`.

### Goals
- Manter 100% Python 3.12 Standard Library em `automation/core/` (aprovado no teste `ast`) e zero placeholders sob `automation/`.
- Suportar ciclo progressivo (`draft` leve → `approved` rigoroso) com versionamento incremental (`1, 2, 3...`), imutabilidade de versões aprovadas anteriores e exportação JSON + Markdown em `workspaces/<project_slug>/exports/`.
- Garantir validação determinística de soma 100% dos pilares editoriais, limites de bio (`<= 150` Instagram), contraste WCAG 2.1 (`>= 4.5`) e dimensões PNG/JPEG/WEBP sem dependências externas.
- Blindar `evidencia_pesquisada` (`RN-SEC-02`/`RN-SEC-03` sem `injection_detected`) e a transição `existing_readonly -> existing_active`.

### Non-Goals
- Chamadas reais aos conectores `/opt/hatch/bin/*`, alteração real de perfis Meta ou deploy Cloudflare (Feature 3).
- Coleta de métricas, crons de analytics, geração de vídeos no Google Flow ou publicação real (Features 4–6).

---

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1, 1.2, 1.3, 1.4 | Stdlib-only, `verify-integrity`, zero placeholders, `--help` JSON | `cli`, QualityGates | `_build_parser` | CliIntegrityGate |
| 2.1, 2.2, 2.3, 2.4 | `draft` vs `approved`, versionamento imutável, exportação | `strategy_engine`, `state_store` | `save_dimension_draft`, `approve_dimension`, `export_strategy_dossier` | StrategyLifecycleFlow |
| 3.1, 3.2, 3.3 | `business_core` e limites numéricos | `strategy_engine` | `validate_business_core` | StrategyLifecycleFlow |
| 4.1, 4.2, 4.3 | `audience_profile` e dicionário PT-BR | `strategy_engine` | `validate_audience_profile` | — |
| 5.1, 5.2 | `voice_and_compliance` e regras CONAR/IA | `strategy_engine` | `validate_voice_and_compliance` | — |
| 6.1, 6.2, 6.3, 6.4 | `market_intelligence` e vínculo `RN-SEC-02`/`03` | `strategy_engine`, `security_guard` | `validate_market_intelligence` | MarketEvidenceGate |
| 7.1, 7.2, 7.3 | `editorial_and_goals`, soma 100% e metas 30/60/90 | `strategy_engine` | `validate_editorial_and_goals` | — |
| 8.1, 8.2, 8.3, 8.4 | `brand_identity`, bio IG `<= 150` e contraste WCAG | `strategy_engine` | `validate_brand_identity`, `wcag_contrast_ratio` | — |
| 9.1, 9.2, 9.3, 9.4 | `visual_assets` máquina de estados e parser PNG/JPEG/WEBP | `media_inspect`, `state_store` | `inspect_image_dimensions`, `VisualAssetManager` | VisualAssetFlow |
| 10.1, 10.2, 10.3, 10.4 | `existing_account_audit` e transição `existing_readonly -> existing_active` | `config`, `state_store`, `security_guard` | `transition_to_existing_active` | ModeTransitionFlow |
| 11.1, 11.2, 11.3 | `pp_strategy_brand` (`include_in_prompt: false`) e roteamento | MuseArtifacts | `pp_strategy_brand`, `pp_orchestrator` | — |

---

## Architecture

### Architecture Pattern & Boundary Map

```mermaid
graph TB
    Orch[pp_orchestrator] --> SkillSB[pp_strategy_brand]
    SkillSB --> CLI[CLI Deterministica]
    CLI --> Int[Integrity RN-SEC-01]
    CLI --> Strat[strategy_engine]
    CLI --> Media[media_inspect]
    Strat --> Guard[security_guard]
    Guard --> Store[state_store]
    Media --> Store
    Store --> DB[business_db e config_json]
    Store --> Exports[exports e assets]
```

**Integração Arquitetural (Opção C — Híbrida)**:
- `strategy_engine.py`: Concentra contratos/validadores das 7 dimensões, cálculo WCAG 2.1 e exportação confinada (JSON + Markdown).
- `media_inspect.py`: Concentra parser binário PNG/JPEG/WEBP e máquina de estados de `visual_assets`.
- Extensões cirúrgicas em `contracts.py`, `config.py`, `state_store.py`, `security_guard.py` e `cli.py`, preservando 100% de compatibilidade com os 50 testes da Feature 1.

---

## System Flows

### Máquina de Estados de Dimensões e Artefatos Visuais

```mermaid
stateDiagram-v2
    [*] --> draft: save_draft v1
    draft --> draft: save_draft mesma versao
    draft --> approved: approve validacao rigorosa
    approved --> draft: edit cria versao N mais 1
```

```mermaid
stateDiagram-v2
    [*] --> briefing_ready: create_briefing
    briefing_ready --> generated: register_file PNG JPEG WEBP
    generated --> approved: review approve
    generated --> rejected: review reject motivo obrigatorio
    rejected --> generated: register_file reiteracao
```

---

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|-----------|--------------|--------|--------------|------------------|-----------|
| `strategy_engine` | Domain/Service | Validação `draft`/`approve` das 7 dimensões, WCAG 2.1 e exportação | 2.1–2.4, 3–8, 10.1 | `contracts`, `security_guard`, `state_store` (P0) | Service |
| `media_inspect` | Domain/Media | Parser PNG/JPEG/WEBP stdlib pura e ciclo `visual_assets` | 9.1–9.4 | `contracts`, `state_store` (P0) | Service |
| `contracts` & `config` (ext.) | Domain | `WorkspaceMode.EXISTING_ACTIVE` mantendo `init` restrito | 10.2 | stdlib | Service |
| `state_store` (ext.) | Persistence | Tabelas `strategy_dimensions`, `visual_assets` e transição atômica | 2.3, 9.2, 10.3 | `sqlite3` (P0) | State |
| `security_guard` (ext.) | Security | Validação `evidencia_pesquisada` e portão `existing_active` | 6.2, 6.3, 10.3, 10.4 | `state_store` (P0) | Service |
| `cli` (ext.) | Interface | Novos subcomandos + `--help` com exemplos JSON literais | 1.2, 1.4 | `strategy_engine`, `media_inspect` (P0) | CLI |
| `pp_strategy_brand` | Agent | Skill especialista (`include_in_prompt: false`) + roteamento | 11.1–11.3 | `cli` (P1) | — |

### `strategy_engine.py` — Contratos Principais

- **Dimensões suportadas (`DimensionName`)**: `business_core`, `audience_profile`, `voice_and_compliance`, `market_intelligence`, `editorial_and_goals`, `brand_identity`, `existing_account_audit`.
- **Ciclo de versionamento**:
  - Se não existir versão para `(project_slug, dimension)`: cria `version = 1` em `draft`.
  - Se a última versão estiver em `draft`: atualiza o payload dessa versão `draft`.
  - Se a última versão estiver em `approved`: **nunca** sobrescreve; cria nova linha com `version = last_version + 1` em `draft`, mantendo a versão `approved` anterior intacta.
  - Consulta e exportação (`StateStore` e `strategy-export`) separam explicitamente `latest_approved` (versão oficial para consumo pelas Features 3–6) de `active_draft` (versão em edição), preservando estado e versão de cada uma.
- **Portão `approve`**:
  - `business_core`: `0 < estimated_avg_commission_pct <= 100`, `0 < ticket_min <= ticket_max`, `min_acceptable_commission > 0`, nicho/subnicho/PUV/programas/funil não vazios.
  - `audience_profile`: personas primária e secundária com contexto e consciência; dores, desejos, objeções, provas não vazios; `termos_usar` e `cliches_banir` não vazios.
  - `voice_and_compliance`: `formality_level` inteiro `1..5`, `narration_ppm > 0`, regras `do`/`dont` não vazias, flags booleanas `True` para `conar_disclosure`, `no_unverified_claims`, `ai_media_labeling` e `product_factual_fidelity`.
  - `market_intelligence`: cada item classificado em `{"hipotese_interna", "evidencia_pesquisada"}`. Tanto em `strategy-save-draft` quanto em `strategy-approve`, todo item `evidencia_pesquisada` passa pelo `SecurityGuard` exigindo `ResearchConsent` válido (`RN-SEC-02`), `quarantine_record_ids` resolvidos via `resolve_confined_path` em `workspaces/<project_slug>/quarantine/` com existência real e `injection_detected=False` (`RN-SEC-03`), e `evidence_ids` não vazio.
  - `editorial_and_goals`: cada pilar com `name` não vazio sem duplicados (case-insensitive) e `weight_pct > 0`, com `sum(weight_pct) == 100`; cadência semanal, metas `30/60/90` dias e *thresholds* numéricos presentes.
  - `brand_identity`: `3 <= len(name_candidates) <= 5` com racional + `selected_name` não vazio; `len(instagram_bio) <= 150`; `threads_bio`, `facebook_description`, `whatsapp_guided_texts` não vazios; paleta com os 8 papéis (`primary`, `secondary`, `bg_light`, `bg_dark`, `text_primary`, `text_on_dark`, `cta_bg`, `cta_text`) em `^#[0-9A-Fa-f]{6}$`.
- **Fórmula WCAG 2.1 (stdlib pura)**:
  - Para cada canal `c` em `{R/255, G/255, B/255}`: `c_lin = c / 12.92` se `c <= 0.04045` senão `((c + 0.055) / 1.055) ** 2.4`.
  - Luminância relativa: `L = 0.2126 * R_lin + 0.7152 * G_lin + 0.0722 * B_lin`.
  - Razão de contraste: `(max(L1, L2) + 0.05) / (min(L1, L2) + 0.05)`.
  - Pares obrigatórios no `approve` com contraste `>= 4.5`: `(text_primary, bg_light)`, `(text_on_dark, bg_dark)` e `(cta_text, cta_bg)`.
- **Exportação**: `export_strategy_dossier(project_slug)` grava `dossier.json` e `dossier.md` confinados em `workspaces/<project_slug>/exports/` via `resolve_confined_path`, separando claramente `latest_approved` e `active_draft` (com `status` e `version` explícitos) para cada dimensão.

### `media_inspect.py` — Parser Binário e `visual_assets`

- **Tipos suportados (`VisualAssetType`)**: `logo`, `profile_picture`, `facebook_cover`, `link_page_banner`.
- **Estados (`VisualAssetStatus`)**: `briefing_ready`, `generated`, `approved`, `rejected`.
- **Transições válidas**:
  - `briefing_ready -> generated` (via `visual-asset-register`)
  - `generated -> approved` | `generated -> rejected` (via `visual-asset-review`, que aceita exclusivamente estado `generated`; rejeição exige `rejection_reason` não vazio; bloqueia `briefing_ready -> approved` e `rejected -> approved`)
  - `rejected -> generated` (via `visual-asset-register` em reiteração após ajuste)
  - `visual-asset-register` aceita exclusivamente estados `briefing_ready` ou `rejected` (nunca sobrescreve silenciosamente um ativo `approved`; para substituir um ativo já aprovado, é obrigatório gerar novo briefing via `visual-asset-brief`, retornando a `briefing_ready` com registro no `audit_log`).
- **Parser binário em Python stdlib pura (`inspect_image_dimensions(file_path)`)**:
  - **PNG**: valida magic bytes `\x89PNG\r\n\x1a\n` e chunk `IHDR` no offset 12..24 (`width, height = struct.unpack(">II", data[16:24])`).
  - **JPEG**: valida `\xff\xd8`, trata bytes `0xFF` repetidos de preenchimento, ignora marcadores sem comprimento (`0x01`, `0xD0..0xD9`), interrompe em `SOS` (`0xDA`) e lê comprimento `>H` nos marcadores `SOF0` (`0xC0`), `SOF1` (`0xC1`) e `SOF2` (`0xC2`), extraindo `height, width = struct.unpack(">HH", segment[5:9])`.
  - **WEBP**: valida `RIFF` (0..4) + `WEBP` (8..12); lê chunk header (12..16):
    - `VP8 `: valida assinatura interna `\x9d\x01\x2a` em `23..26` e extrai `width` e `height` (14 bits little-endian em `26..30`).
    - `VP8L`: valida byte `0x2F` no offset `20` e extrai 28 bits empacotados em `21..25` (`(bits & 0x3FFF) + 1`, `((bits >> 14) & 0x3FFF) + 1`).
    - `VP8X`: extrai 24 bits little-endian + 1 em `24..27` (width) e `27..30` (height).
  - Rejeita arquivo inexistente, fora de `workspaces/<project_slug>/assets/` ou com cabeçalho inválido/dimensões `<= 0`. Em qualquer rejeição de dimensão ou proporção, o erro inclui em `details` os valores medidos (`width`, `height`, `ratio`) e os limites esperados.
- **Regras determinísticas de dimensões e proporção (`width / height`) por tipo de ativo**:
  - `logo`: maior lado `>= 512`, menor lado `>= 256`, proporção `0.5..3.0`.
  - `profile_picture`: `>= 320x320`, proporção `0.95..1.05` (`1:1`).
  - `facebook_cover`: `>= 820x312`, proporção `1.5..3.0` (horizontal).
  - `link_page_banner`: `>= 1000x300`, proporção `1.5..4.0` (horizontal).

### Transição Controlada `existing_readonly -> existing_active`

- **Regra de criação**: `parse_workspace_mode(mode, allow_active=False)` mantém `init-workspace` restrito a `{zero, existing_readonly}`.
- **Mecanismo atômico de transição**:
  1. Verificar `binding.mode == WorkspaceMode.EXISTING_READONLY` (rejeitar `zero` ou já `existing_active`).
  2. Verificar `existing_account_audit` em `strategy_dimensions` com `status == "approved"`.
  3. Exigir `operator_confirmed == True`.
  4. Backup em memória do conteúdo atual de `config.json`; gravar novo `config.json` com `mode = "existing_active"` via arquivo temporário + `os.replace`.
  5. Em transação SQLite única no `business.db`: atualizar `project_metadata.mode = 'existing_active'` e inserir evento `WORKSPACE_MODE_TRANSITIONED` no `audit_log`.
  6. Em caso de falha no SQLite, restaurar imediatamente o backup de `config.json` e propagar o erro.

---

## Data Models

### Novas Tabelas SQLite em `business.db` (`CREATE TABLE IF NOT EXISTS` retrocompatível)

- **`strategy_dimensions`**:
  - `id INTEGER PRIMARY KEY AUTOINCREMENT`
  - `project_slug TEXT NOT NULL`
  - `dimension TEXT NOT NULL`
  - `version INTEGER NOT NULL`
  - `status TEXT NOT NULL` (`'draft'` | `'approved'`)
  - `payload_json TEXT NOT NULL`
  - `created_at TEXT NOT NULL`
  - `updated_at TEXT NOT NULL`
  - `UNIQUE(project_slug, dimension, version)`
- **`visual_assets`**:
  - `asset_type TEXT NOT NULL`
  - `project_slug TEXT NOT NULL`
  - `status TEXT NOT NULL` (`'briefing_ready'` | `'generated'` | `'approved'` | `'rejected'`)
  - `briefing_json TEXT NOT NULL`
  - `relative_path TEXT`
  - `sha256 TEXT`
  - `width INTEGER`
  - `height INTEGER`
  - `rejection_reason TEXT`
  - `updated_at TEXT NOT NULL`
  - `PRIMARY KEY (project_slug, asset_type)`

---

## CLI Interface (`cli.py` — Novos Subcomandos e `--help` Autodescritivo)

Todos os subcomandos passam pelo gate `verify_integrity` (`RN-SEC-01`) antes da execução:

| Subcomando | Parâmetros Principais | Comportamento |
|------------|-----------------------|---------------|
| `init-workspace` (atualizado) | `--connector-accounts` | `--help` atualizado com exemplo literal `'{"instagram": ["ig_1"], "threads": ["th_1"]}'` |
| `strategy-save-draft` | `--project-slug`, `--dimension`, `--payload-json` ou `--payload-file` | Salva/atualiza rascunho (`draft`); `--payload-file` confinado ao workspace e exemplo JSON literal no `--help` |
| `strategy-approve` | `--project-slug`, `--dimension` | Executa validação rigorosa da dimensão e transiciona para `approved` |
| `strategy-export` | `--project-slug` | Exporta `dossier.json` e `dossier.md` em `workspaces/<project_slug>/exports/` |
| `visual-asset-brief` | `--project-slug`, `--asset-type`, `--payload-json` ou `--payload-file` | Cria/atualiza briefing (`briefing_ready`) com exemplo JSON no `--help` |
| `visual-asset-register` | `--project-slug`, `--asset-type`, `--relative-path` | Valida arquivo em `assets/`, SHA-256 e dimensões PNG/JPEG/WEBP (`generated`) |
| `visual-asset-review` | `--project-slug`, `--asset-type`, `--decision`, `--reason` | Transiciona para `approved` ou `rejected` (motivo obrigatório) |
| `transition-active` | `--project-slug`, `--operator-confirmed` | Transiciona `existing_readonly -> existing_active` atomicamente |

---

## Testing Strategy

- **Unitários (TDD)**:
  - Validação leve em `draft` vs rigorosa em `approve` para todas as 7 dimensões; versionamento `approved -> draft (v+1)` preservando versão anterior.
  - Limites numéricos de `business_core`, soma exata `100%` e nomes únicos/`>0` em `editorial_and_goals`, bio Instagram `<= 150`, cálculo WCAG 2.1 para os 3 pares.
  - Parser binário de cabeçalhos reais PNG, JPEG e WEBP + rejeição de arquivo corrompido ou fora de `assets/`.
- **Segurança e Transição**:
  - `evidencia_pesquisada` bloqueada sem `ResearchConsent` (`RN-SEC-02`), sem `QuarantineRecord`, com `injection_detected=True` (`RN-SEC-03`) ou sem `evidence_ids`.
  - Bloqueio de `existing_active` em `init-workspace`, bloqueio de transição a partir de `zero` ou sem `existing_account_audit` aprovado/confirmação, e rollback de `config.json` em falha simulada do SQLite.
- **CLI, Conformidade e Regressão**:
  - `--help` contendo exemplos literais JSON, todos os subcomandos passando por `verify-integrity`, conformidade YAML de `pp_strategy_brand` (`include_in_prompt: false`) e 50 testes da Feature 1 verdes.
