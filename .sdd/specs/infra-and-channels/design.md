# Documento de Design Técnico — `infra-and-channels`

## Overview

**Propósito**: A Feature 3 (`infra-and-channels`) entrega a camada determinística de infraestrutura web (geração de bundle estático e governança de deploy para **Cloudflare Pages**) e o setup semiautomático/guiado dos canais de distribuição (**Instagram**, **Facebook**, **Threads** e **WhatsApp**), consumindo exclusivamente artefatos `approved` e íntegros da Feature 2 (`strategy-and-brand`).

**Usuários**: O operador/afiliado (via fluxo HITL no chat) e o agente Meta Muse (via CLI determinística `automation/core/cli.py` e skill especialista `pp_infra_channels`).

**Impacto**: Estende de forma cirúrgica e 100% retrocompatível `contracts.py`, `config.py`, `state_store.py`, `security_guard.py`, `cli.py` e `pp_orchestrator/SKILL.md`, adiciona `automation/core/infra_channels_engine.py` e `automation/skills/pp_infra_channels/`, mantendo `strategy_engine.py`, `media_inspect.py` e todos os 62 testes existentes intactos.

### Goals
- Garantir que apenas dimensões estratégicas `latest_approved` e ativos visuais `approved` com SHA-256 verificado em disco alimentem páginas públicas e perfis.
- Bloquear sobrescrita acidental de sites na Cloudflare através da trava `RN-SEC-04` estendida (`cloudflare_pages_project_name` + `target_resource`).
- Gerar bundle estático HTML5 + CSS inline enxuto, acessível (paleta WCAG 2.1), protegido contra XSS (`html.escape`) e livre de ficheiros órfãos.
- Gerar planos `sensitive_write` validados para `cloudflare` e `instagram-cli`, planos `read` + checklists guiados para `facebook-cli` e `threads-cli`, e kit guiado para WhatsApp, com máquina de estados granular em `business.db`.

### Non-Goals
- Execução real de chamadas de rede ou invocação direta de `/opt/hatch/bin/*` nos módulos Python ou na suíte `pytest`.
- Analytics avançado, UTMs, encurtadores ou coleta de métricas por cron (Feature 4).
- Dossiê de produtos, Google Flow ou produção de vídeo (Feature 5).
- Agendamento ou publicação contínua de posts/Reels/Stories (Feature 6).

---

## Architecture

### Existing Architecture Analysis
- **Arquitetura em Dois Planos**: Plano 1 (`automation/`) protegido por `manifest.sha256` (`RN-SEC-01`) e dependência unidirecional (`cli.py` e `pp_*` -> `automation/core/`).
- **Núcleo Stdlib Pura**: `automation/core/` utiliza exclusivamente Python 3.12 Standard Library, validado via `ast` em `tests/test_quality_gates.py`.
- **Retrocompatibilidade**: Workspaces criados nas Features 1 e 2 possuem `config.json` sem `cloudflare_pages_project_name` e `business.db` sem tabelas de canais; todas as leituras e migrações devem ser idempotentes.

### Architecture Pattern & Boundary Map

```mermaid
flowchart LR
    M["Meta Muse (pp_orchestrator -> pp_infra_channels)"] --> CLI["automation/core/cli.py (gate RN-SEC-01)"]
    CLI --> CFG["config.py + contracts.py (ProjectBinding / ExternalActionEnvelope)"]
    CLI --> ENG["infra_channels_engine.py (Bundle + Planos + Kits)"]
    ENG --> ST["state_store.py (business.db + audit_log + resolve_confined_path)"]
    ENG --> SG["security_guard.py (RN-SEC-03 / RN-SEC-04 / RN-SEC-05)"]
    SG --> ST
    ENG -. leitura apenas .-> STR["strategy_dimensions (latest_approved) + visual_assets (approved + SHA-256)"]
    ENG --> OUT1["workspaces/<slug>/deploy/cloudflare_pages/"]
    ENG --> OUT2["workspaces/<slug>/exports/channels/"]
```

**Architecture Integration**:
- **Padrão selecionado**: **Opção C — Abordagem Híbrida** (novo motor `infra_channels_engine.py` + extensões cirúrgicas retrocompatíveis nos módulos de contrato, estado, guarda e CLI).
- **Fronteiras preservadas**: `strategy_engine.py` e `media_inspect.py` não são modificados; a Feature 3 lê apenas `latest_approved` e `visual_assets` via `StateStore`.
- **Alinhamento ao Steering**: Mantém stdlib pura, confinamento via `resolve_confined_path`, `audit_log` *append-only*, isolamento `pp_*` (`RN-SEC-06`) e limites reais dos conectores da VM (`muse-runtime.md`).

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|---|---|---|---|
| Runtime / Core | Python 3.12 (Standard Library only) | Motor de bundle, validação de URL, planos e CLI | `html`, `urllib.parse`, `hashlib`, `shutil`, `json`, `re`, `pathlib`, `sqlite3`, `argparse` |
| Persistência | SQLite (`business.db`) + `config.json` | Estado granular de canais, URLs publicadas e binding Pages | Migração idempotente `_ensure_infra_schema` |
| Testes | `pytest` + `pyyaml` (dev only) | Testes unitários, CLI, XSS/URL, `ast` e `manifest.sha256` | 100% offline e determinístico |
| Skills Muse | `pp_infra_channels` + `pp_orchestrator` | Orquestração e execução HITL na VM | `include_in_prompt: false` em `pp_infra_channels` |

---

## System Flows

### Fluxo 1: Pré-condições, Rebuild Limpo do Bundle e Deploy Governado

```mermaid
sequenceDiagram
    participant Op as Operador / Muse
    participant CLI as cli.py (RN-SEC-01)
    participant Eng as InfraChannelsEngine
    participant SG as SecurityGuard
    participant Store as StateStore

    Op->>CLI: infra-bind-pages (--project-slug, --pages-project-name)
    CLI->>Store: Atualiza config.json + audit_log (permitido em zero/readonly/active)
    Op->>CLI: pages-build-bundle (--links-json/--links-file, --social-links-*)
    CLI->>Eng: build_cloudflare_bundle(...)
    Eng->>Store: Valida latest_approved (brand_identity, voice_and_compliance, business_core)
    Eng->>Store: Valida link_page_banner (e logo se approved) + SHA-256 em disco
    Eng->>Eng: Valida URLs https:// (sem @/espaços/controle) + html.escape
    Eng->>Store: Limpa e recria deploy/cloudflare_pages/ + bundle_manifest.json
    Op->>CLI: pages-plan-deploy (--account-id, --idempotency-key, --hitl-approved)
    CLI->>Eng: plan_cloudflare_deploy(...)
    Eng->>SG: validate_external_action(sensitive_write, target_resource=pages_name)
    SG->>Store: Verifica RN-SEC-04/05 + grava external_actions + audit_log
    Eng->>Store: Atualiza channel_states(cloudflare_pages, deploy) -> planned
```

### Fluxo 2: Máquina de Estados por Canal (`(project_slug, channel, step_key)`)

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> planned: gerar plano ou kit/checklist
    planned --> applied: channels-confirm --status applied (com evidence_ids)
    planned --> manual_confirmed: channels-confirm --status manual_confirmed (com evidence_ids)
    applied --> planned: re-planeamento auditado
    manual_confirmed --> planned: re-planeamento auditado
```

> **Regra de Transição**: Qualquer tentativa direta de ir para `applied` ou `manual_confirmed` a partir de `pending` (ou sem `evidence_ids` válidos) é rejeitada com `ValidationError`.

---

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|---|---|---|---|---|
| 1.1–1.6 | Stdlib, `RN-SEC-01`, zero placeholders, `--help` autodescritivo, testes offline | `cli.py`, `manifest.sha256`, `tests/` | `_build_parser`, `verify_integrity` | Fluxo 1 |
| 2.1–2.4 | Portão `latest_approved` + `visual_assets` `approved` + SHA-256 em disco | `InfraChannelsEngine` | `_require_approved_dimension`, `_require_verified_asset` | Fluxo 1 |
| 3.1–3.4 | `cloudflare_pages_project_name` (`RN-SEC-04`), `infra-bind-pages`, retrocompatibilidade | `contracts.py`, `config.py`, `state_store.py`, `security_guard.py`, `cli.py` | `ProjectBinding`, `bind_cloudflare_pages`, `validate_external_action` | Fluxo 1 |
| 4.1–4.9 | Rebuild limpo `deploy/cloudflare_pages/`, `index.html`, `banner`, `logo` opcional, URLs `https://`, CONAR, XSS, manifesto | `InfraChannelsEngine` | `build_cloudflare_bundle`, `validate_https_url` | Fluxo 1 |
| 5.1–5.3 | Plano deploy `cloudflare` (`sensitive_write`) + `pages-register-url` | `InfraChannelsEngine`, `SecurityGuard`, `StateStore` | `plan_cloudflare_deploy`, `register_published_url` | Fluxo 1 |
| 6.1–6.4 | Planos `instagram-cli` (`sensitive_write`), `read`+checklists `facebook-cli`/`threads-cli`, kit WhatsApp | `InfraChannelsEngine`, `SecurityGuard`, `StateStore` | `plan_instagram_step`, `plan_meta_readonly_channel`, `build_whatsapp_kit` | Fluxo 2 |
| 7.1–7.3 | Estado granular `(channel, step_key)` + re-planeamento + `audit_log` | `StateStore`, `cli.py` | `upsert_channel_state`, `confirm_channel_step` | Fluxo 2 |
| 8.1–8.3 | Skill `pp_infra_channels` + roteamento em `pp_orchestrator` | `pp_infra_channels/`, `pp_orchestrator/SKILL.md` | `skill.yaml`, `SKILL.md` | — |

---

## Components and Interfaces

| Component | Domain / Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|---|---|---|---|---|---|
| `contracts.py` / `config.py` | Core Contracts | `ProjectBinding.cloudflare_pages_project_name`, `ExternalActionEnvelope.target_resource`, regex Pages | 3.1–3.3 | `re`, `json` | Data / Validation |
| `state_store.py` | Persistence | `_ensure_infra_schema`, `channel_states`, `published_endpoints`, `bind_cloudflare_pages`, `transition_workspace_mode` | 3.3, 5.3, 7.1–7.3 | `sqlite3`, `resolve_confined_path` | State |
| `security_guard.py` | Security (`RN-SEC-04/05`) | Validação `target_resource == binding.cloudflare_pages_project_name` em `validate_external_action` | 3.4, 5.1–5.2, 6.1–6.2 | `StateStore`, `contracts` | Security Gate |
| `infra_channels_engine.py` | Domain Engine (Novo) | Portão `approved` + SHA-256, gerador de bundle HTML5/CSS, planos e kits de canais | 2.1–2.4, 4.1–4.9, 5.1–5.3, 6.1–6.4 | `StateStore`, `SecurityGuard` | Service |
| `cli.py` | Interface CLI | `--help` atualizado + 6 subcomandos sob `verify-integrity` | 1.2, 1.4–1.5, 3.3, 4–7 | `argparse`, `InfraChannelsEngine` | CLI |
| `pp_infra_channels` & `pp_orchestrator` | Skills Muse | Skill especialista (`include_in_prompt: false`) e roteamento | 8.1–8.3 | `cli.py` | Skill |

### Core Contracts & Persistence

#### `contracts.py` e `config.py`
- **`CLOUDFLARE_PAGES_NAME_PATTERN`**: `re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")`.
- **`ProjectBinding`**:
  - Novo campo opcional `cloudflare_pages_project_name: str | None = None`.
  - `__post_init__` valida o padrão se não for `None`.
  - `from_dict` usa `data.get("cloudflare_pages_project_name")` com default `None` (retrocompatível com Features 1 e 2); `to_dict` **omite** `cloudflare_pages_project_name` quando `None` e inclui `"cloudflare_pages_project_name": self.cloudflare_pages_project_name` quando definido, mantendo 100% de compatibilidade com os testes e `config.json` das Features 1 e 2.
- **`ExternalActionEnvelope`**:
  - Novo campo opcional `target_resource: str | None = None` (default `None`, preservando 100% dos testes existentes).

#### `state_store.py`
- **`_ensure_infra_schema(db_path)`**: Cria de forma idempotente:
  - `channel_states` (`PRIMARY KEY (project_slug, channel, step_key)`)
  - `published_endpoints` (`PRIMARY KEY (project_slug, endpoint_type)`)
- **`bind_cloudflare_pages(project_slug, pages_project_name) -> ProjectBinding`**:
  - Valida formato via `CLOUDFLARE_PAGES_NAME_PATTERN`, atualiza `config.json` atomicamente (mesmo padrão `mkstemp` + `os.replace`) e registra evento `CLOUDFLARE_PAGES_BOUND` no `audit_log`. Permitido em `zero`, `existing_readonly` e `existing_active`.
- **`transition_workspace_mode`**: Preserva `old_binding.cloudflare_pages_project_name` ao construir `new_binding`.
- **`save_published_endpoint` / `get_published_endpoint`**: Persiste e consulta a URL `https://` publicada em `published_endpoints` + `audit_log` (`PUBLISHED_URL_REGISTERED`).
- **`upsert_channel_state` / `get_channel_state` / `list_channel_states`**:
  - Canais válidos: `cloudflare_pages`, `instagram`, `facebook`, `threads`, `whatsapp`.
  - Estados válidos: `pending`, `planned`, `applied`, `manual_confirmed`.
  - Transições permitidas: `pending -> planned`, `planned -> applied | manual_confirmed | planned`, `applied -> planned`, `manual_confirmed -> planned`. Bloqueia `pending -> applied | manual_confirmed` com `ValidationError`.

#### `security_guard.py`
- **`validate_external_action(envelope)`**:
  - Quando `envelope.connector == ConnectorName.CLOUDFLARE` e `envelope.target_resource is not None`:
    - Exige `binding.cloudflare_pages_project_name` não vazio e `envelope.target_resource == binding.cloudflare_pages_project_name`; caso contrário, audita `SECURITY_BLOCKED` e lança `AccountScopeError` (`RN-SEC-04`).
  - Quando `envelope.target_resource is None`, mantém comportamento atual (retrocompatível com os testes da Feature 1).

### Domain Engine (`automation/core/infra_channels_engine.py`)

#### `InfraChannelsEngine`
**Assinatura de Serviço (Python type hints)**:
- `build_cloudflare_bundle(project_slug: str, links: list[dict[str, str]], social_links: dict[str, str] | None = None) -> dict[str, Any]`
- `plan_cloudflare_deploy(project_slug: str, account_id: str, idempotency_key: str, hitl_approved: bool, pages_project_name: str | None = None) -> dict[str, Any]`
- `register_published_url(project_slug: str, published_url: str) -> dict[str, Any]`
- `plan_channel_setup(project_slug: str, channel: str, *, account_id: str | None = None, step_key: str | None = None, idempotency_key: str | None = None, hitl_approved: bool = False) -> dict[str, Any]`
- `confirm_channel_step(project_slug: str, channel: str, step_key: str, status: str, evidence_ids: tuple[str, ...]) -> dict[str, Any]`

**Regras Internas Principais**:
1. **Portão de Pré-condições**:
   - `_require_approved_dimension(project_slug, dim)` usa `store.get_dimension_versions(project_slug, dim)["latest_approved"]`; se `None`, lança `ValidationError` (`PRECONDITION_NOT_MET`).
   - `_require_verified_asset(project_slug, asset_type, required: bool)` exige `status == "approved"` em `visual_assets`, resolve o caminho em `workspaces/<slug>/assets/` via `resolve_confined_path`, recalcula SHA-256 em disco e compara com `asset["sha256"]`. Divergência ou ausência de aprovação lança `ValidationError` (`ASSET_INTEGRITY_MISMATCH` / `ASSET_NOT_APPROVED`).
2. **Schema de `links` / `social_links` e Hardening de URL (`validate_https_url`)**:
   - `links` em `pages-build-bundle` é obrigatoriamente uma lista não vazia de objetos `{"label": "<texto não vazio>", "url": "https://..."}`.
   - `social_links` é opcional e aceita exclusivamente chaves em `{"instagram", "facebook", "threads", "whatsapp"}` com URLs validadas via `validate_https_url`.
   - `validate_https_url`: rejeita strings vazias, espaços ou caracteres de controlo (`\r`, `\n`, `\t`), usa `urllib.parse.urlparse`, exige `scheme == "https"`, `netloc` não vazio e `"@" not in parsed.netloc`.
3. **Rebuild Limpo do Bundle e `bundle_manifest.json` Determinístico**:
   - Remove e recria `workspaces/<slug>/deploy/cloudflare_pages/` via `resolve_confined_path` antes de gravar `index.html`, `assets/banner.<ext>`, opcionalmente `assets/logo.<ext>` (se `logo` estiver `approved` e íntegro em disco) e `bundle_manifest.json`.
   - `index.html`: HTML5 + CSS inline usando cores HEX da `palette` aprovada em `brand_identity`, barra social opcional (`instagram`, `facebook`, `threads`, `whatsapp`), rodapé CONAR extraído de `voice_and_compliance`, e `html.escape(..., quote=True)` em todos os textos e atributos.
   - `bundle_manifest.json`: lista os ficheiros gerados ordenados deterministicamente por caminho POSIX relativo e calcula `bundle_sha256` sobre as linhas `<sha256>  <posix_rel_path>\n`.
4. **Fecho de `RN-SEC-04` e Reverificação de Bundle em `plan_cloudflare_deploy` / `register_published_url`**:
   - `plan_cloudflare_deploy` exige `bundle_manifest.json` existente e recomputa o SHA-256 de todos os ficheiros listados e do `bundle_sha256` consolidado antes de chamar `SecurityGuard`, bloqueando com `ValidationError` (`BUNDLE_INTEGRITY_MISMATCH` / `PRECONDITION_NOT_MET`) se o bundle estiver ausente ou adulterado.
   - `plan_cloudflare_deploy` envia **sempre** `target_resource` como string não-`None` ao `SecurityGuard` (`pages_project_name` se informado, senão `binding.cloudflare_pages_project_name or ""`), garantindo que tanto a ausência de vínculo quanto um nome divergente disparem sempre `AccountScopeError` (`RN-SEC-04`) e registem `SECURITY_BLOCKED` no `audit_log` sem consumir `idempotency_key`.
   - `register_published_url` exige `bundle_manifest.json` válido (recomputado) e estado `cloudflare_pages/deploy` em `planned` ou `applied`, gravando a URL `https://` validada e o `bundle_sha256` correspondente em `published_endpoints` + `audit_log`.
5. **Allowlist de `step_key` por Canal e Protocolo Meta / WhatsApp**:
   - `cloudflare_pages`: `step_key` permitido = `{"deploy"}`.
   - `instagram`: `step_key` permitidos = `{"update-bio", "add-link", "update-link", "set-profile-picture"}`. Todos são `sensitive_write` no `SecurityGuard`, exigindo `--account-id`, `--idempotency-key` e `--hitl-approved`, bloqueados em `existing_readonly`. Valida `len(instagram_bio) <= 150`, `profile_picture` aprovado + SHA-256 em disco (para `set-profile-picture`) e URL publicada em `published_endpoints` (para `add-link`/`update-link`).
   - `facebook`: `step_key` permitido = `{"setup_checklist"}`. Executa `ActionClass.READ` no `SecurityGuard` validando `--account-id` em `facebook_cli` (sem consumir `idempotency_key` e funcionando em `existing_readonly`), exige `facebook_cover` e `profile_picture` em `approved` + SHA-256 em disco, e grava checklist JSON + MD em `workspaces/<slug>/exports/channels/`.
   - `threads`: `step_key` permitido = `{"setup_checklist"}`. Executa `ActionClass.READ` no `SecurityGuard` validando `--account-id` em `threads` (sem consumir `idempotency_key` e funcionando em `existing_readonly`), exige `profile_picture` em `approved` + SHA-256 em disco, e grava checklist JSON + MD em `workspaces/<slug>/exports/channels/`.
   - `whatsapp`: `step_key` permitido = `{"setup_kit"}`. Sem conector/account-id; exige `published_url` em `published_endpoints` e `brand_identity` aprovado (`whatsapp_guided_texts` como `list[str]` ou dict estruturado), gravando kit JSON + MD em `workspaces/<slug>/exports/channels/`.

### Interface CLI (`automation/core/cli.py`)
- Todos os subcomandos passam pelo gate `verify-integrity` (`RN-SEC-01`).
- Atualizar `--help` de `--relative-path` em `visual-asset-register`: `"Caminho relativo à pasta assets/ do workspace (ex.: avatar_test.png, e não assets/avatar_test.png)."`.
- Novos subcomandos com exemplos literais no `--help`:
  - `infra-bind-pages` (`--project-slug`, `--pages-project-name`)
  - `pages-build-bundle` (`--project-slug`, `--links-json` / `--links-file`, opcional `--social-links-json` / `--social-links-file`)
  - `pages-plan-deploy` (`--project-slug`, `--account-id`, `--idempotency-key`, `--hitl-approved`, opcional `--pages-project-name` com default no binding)
  - `pages-register-url` (`--project-slug`, `--published-url`)
  - `channels-plan` (`--project-slug`, `--channel {instagram,facebook,threads,whatsapp}`, `--account-id`, `--step-key`, `--idempotency-key`, `--hitl-approved`)
  - `channels-confirm` (`--project-slug`, `--channel`, `--step-key`, `--status {applied,manual_confirmed}`, `--evidence-ids`)

---

## Data Models

### Physical Data Model (`business.db`)

```sql
CREATE TABLE IF NOT EXISTS channel_states (
    project_slug TEXT NOT NULL,
    channel TEXT NOT NULL,
    step_key TEXT NOT NULL,
    status TEXT NOT NULL,
    evidence_ids_json TEXT NOT NULL,
    plan_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_slug, channel, step_key)
);

CREATE TABLE IF NOT EXISTS published_endpoints (
    project_slug TEXT NOT NULL,
    endpoint_type TEXT NOT NULL,
    url TEXT NOT NULL,
    bundle_sha256 TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (project_slug, endpoint_type)
);
```

---

## Error Handling

- **Pré-condição ausente** (`PRECONDITION_NOT_MET`, exit code 1): dimensão obrigatória sem `latest_approved`, ativo obrigatório não aprovado ou URL Cloudflare Pages ainda não registrada.
- **Adulteração em disco** (`ASSET_INTEGRITY_MISMATCH`, exit code 1): SHA-256 recalculado do arquivo em `assets/` diverge do hash registrado na aprovação.
- **URL inválida / XSS** (`VALIDATION_ERROR`, exit code 1): esquema diferente de `https`, `netloc` vazio, `@` no `netloc`, espaços ou caracteres de controlo.
- **Violação de escopo / HITL / ReadOnly** (`AccountScopeError`, `HitlApprovalRequiredError`, `ReadOnlyModeError`, `DuplicateIdempotencyKeyError`, exit code 3): aplicados pelo `SecurityGuard` com registro `SECURITY_BLOCKED` no `audit_log`.

---

## Testing Strategy

- **Testes Unitários (100% offline)**:
  - Validação de `cloudflare_pages_project_name`, retrocompatibilidade de `config.json` legado e preservação em `transition_workspace_mode`.
  - Portão `latest_approved` (ignorando `draft`), detecção de adulteração de ativo em disco (SHA-256 divergente), rebuild limpo sem arquivos órfãos e inclusão condicional do `logo`.
  - Hardening de URLs (`http://`, `javascript:`, `data:`, `https://user@host`, espaços/controlo) e escape XSS (`<script>`) no `index.html`.
  - Trava `RN-SEC-04` estendida (`target_resource` divergente bloqueado, `target_resource=None` preservando testes da Feature 1).
  - Máquina de estados `channel_states` (incluindo re-planeamento `applied -> planned` e bloqueio de salto `pending -> applied`).
- **Testes de CLI & Qualidade**:
  - Todos os 6 novos subcomandos via `main([...])` em memória, `--help` com exemplos literais e `visual-asset-register --relative-path`.
  - Regressão zero nos 62 testes existentes, `test_core_uses_only_python_stdlib`, `test_no_placeholders_in_automation`, `test_skills_conformity` e `test_integrity` (com `manifest.sha256` atualizado).
