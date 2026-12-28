# Análise de Gap e Impacto — `infra-and-channels` (Feature 3)

## 1. Investigação do Estado Atual

### Ativos de Domínio Existentes
- **Núcleo (`automation/core/`)**: 100% Python 3.12 Standard Library, validado estaticamente via `ast` em `tests/test_quality_gates.py`:
  - `contracts.py`: Hierarquia `PromotionPipeError`, `ActionClass`, `ConnectorName` (`cloudflare`, `instagram`, `facebook_cli`, `threads`), `WorkspaceMode`, `ProjectBinding`, `ExternalActionEnvelope`.
  - `config.py`: `validate_project_slug`, `parse_workspace_mode`, `load_project_config`, `save_project_config`.
  - `state_store.py`: `resolve_confined_path`, `StateStore` com `business.db` (`project_metadata`, `research_consents`, `external_actions`, `audit_log`, `strategy_dimensions`, `visual_assets`) e migração idempotente `_ensure_strategy_schema`.
  - `security_guard.py`: `SecurityGuard` aplicando `RN-SEC-01` a `RN-SEC-06`, `validate_external_action`, `validate_skill_access`, `transition_to_existing_active`.
  - `strategy_engine.py`: `StrategyEngine` com dimensões `business_core`, `voice_and_compliance`, `brand_identity` (incluindo `palette` validada em WCAG 2.1, `instagram_bio <= 150`, `threads_bio`, `facebook_description`, `whatsapp_guided_texts`), `save_draft`, `approve_dimension` e `export_dossier`.
  - `media_inspect.py`: Parser binário PNG/JPEG/WEBP em stdlib pura (`inspect_image_dimensions`), `validate_asset_geometry` e registro/revisão em `visual_assets` (`logo`, `profile_picture`, `facebook_cover`, `link_page_banner`).
  - `cli.py`: Parser `argparse` com portão global `verify_integrity` (`RN-SEC-01`) antes do dispatch de todos os subcomandos.
  - `integrity.py` e `automation/manifest.sha256`: Manifesto criptográfico com 15 entradas atualmente.
- **Skills e Manual**: `automation/skills/pp_orchestrator/` (`include_in_prompt: true`), `automation/skills/pp_strategy_brand/` (`include_in_prompt: false`) e `automation/muse/MUSE_AGENTS.md`.
- **Suíte de Testes (`tests/`)**: **62 testes passando** em 11 arquivos (`test_quality_gates.py`, `test_skills_conformity.py`, `test_integrity.py`, `test_contracts_and_config.py`, `test_security_guard.py`, `test_state_store.py`, `test_cli.py`, `test_strategy_engine.py`, `test_media_inspect.py`, `test_strategy_foundation_extensions.py`, `test_cli_strategy.py`).

### Padrões e Fronteiras Críticas
- Dependência unidirecional: `cli.py` e `skills/pp_*` consomem `automation/core/`; zero imports externos em `automation/core/`.
- Escritas no Plano 2 confinadas via `resolve_confined_path`, atômicas em `config.json` e auditadas no `audit_log` (*append-only*).
- Qualquer adição ou edição em `automation/` exige atualização de `automation/manifest.sha256` para manter `test_integrity.py` e `verify-integrity` verdes.

---

## 2. Mapa Requisito-para-Ativo e Impacto nos 62 Testes Existentes

| Requisito | Ativo(s) Afetado(s) | Status / Tag | Impacto no Código e nos 62 Testes Existentes |
| :--- | :--- | :--- | :--- |
| **Req. 1** (Stdlib, `RN-SEC-01`, `--help`, testes offline) | `cli.py`, `manifest.sha256`, `tests/` | `[Estender]` / `[Constraint]` | Atualizar `--help` de `--relative-path` em `visual-asset-register` (não quebra testes existentes). Regenerar `manifest.sha256` após edições em `automation/`. Manter `test_core_uses_only_python_stdlib` e `test_no_placeholders_in_automation` verdes. |
| **Req. 2** (Portão `approved` + SHA-256 em disco) | `state_store.py`, `strategy_engine.py`, `media_inspect.py` | `[Reutilizar]` / `[Novo]` | Reutiliza `get_dimension_versions` (`latest_approved`) e `get_visual_asset` sem alterar `strategy_engine.py` nem `media_inspect.py`. Nova camada de validação recalcula SHA-256 do arquivo em `assets/` antes de gerar bundle ou planos. |
| **Req. 3** (Trava `cloudflare_pages_project_name` + `infra-bind-pages` + retrocompatibilidade) | `contracts.py`, `config.py`, `state_store.py`, `security_guard.py`, `cli.py` | `[Estender]` / `[Constraint]` | **Ponto crítico de regressão**: `ProjectBinding` deve aceitar `cloudflare_pages_project_name: str \| None = None` como opcional para não quebrar `config.json` de Features 1–2 nem os testes de `test_contracts_and_config.py` / `test_cli.py`. O subcomando dedicado `infra-bind-pages` (atrás de `verify-integrity`) configura/atualiza o campo com validação de formato Cloudflare Pages e registra no `audit_log`. Em `state_store.py`, `transition_workspace_mode` deve preservar `cloudflare_pages_project_name` ao reescrever `config.json`. Em `security_guard.py`, `validate_external_action` deve validar o projeto Pages quando um alvo Pages for exigido/informado, sem quebrar testes legados da Feature 1 que testam `validate-action` genérico com `cloudflare`. |
| **Req. 4** (Gerador de bundle Cloudflare Pages + `logo` opcional) | `automation/core/infra_channels_engine.py` (novo) | `[Novo]` | Módulo novo em stdlib pura (`html.escape`, `urllib.parse`, `hashlib`, `shutil`, `json`) gravando em `workspaces/<slug>/deploy/cloudflare_pages/` via `resolve_confined_path`, copiando `assets/banner.<ext>` e, quando houver `logo` `approved` com SHA-256 validado em disco, copiando `assets/logo.<ext>` e exibindo no cabeçalho do `index.html`. Zero impacto nos 62 testes existentes. |
| **Req. 5** (Plano deploy `cloudflare` + registro URL) | `security_guard.py`, `state_store.py`, `cli.py` | `[Estender]` / `[Novo]` | Submete plano de deploy ao `SecurityGuard` como `sensitive_write` (`RN-SEC-04` conta + projeto Pages; `RN-SEC-05` `idempotency_key`, `evidence_ids` com hash do bundle, `hitl_approved=True`; bloqueado em `existing_readonly`). Persiste URL `https://` validada em `business.db` + `audit_log`. |
| **Req. 6** (Planos Instagram + Checklists Facebook/Threads + Kit WhatsApp) | `infra_channels_engine.py`, `security_guard.py`, `cli.py` | `[Novo]` | Instagram (`instagram-cli`) gera planos `sensitive_write` (`update-bio`, `add-link`/`update-link`, `set-profile-picture`). Facebook (`facebook-cli`) e Threads (`threads-cli`) geram planos `read` + checklists JSON/MD em `exports/channels/`. WhatsApp gera kit JSON/MD em `exports/channels/`. |
| **Req. 7** (Estado dos canais em `business.db`) | `state_store.py` | `[Estender]` | Adicionar migração idempotente (`_ensure_infra_schema`) criando tabela `channel_states` (e registro de URL publicada) sem alterar tabelas existentes nem quebrar `business.db` criados pelas Features 1–2. |
| **Req. 8** (Skill `pp_infra_channels` + roteamento) | `automation/skills/pp_infra_channels/`, `pp_orchestrator/SKILL.md` | `[Novo]` / `[Estender]` | `test_skills_conformity.py` exige `skill.yaml` + `SKILL.md` válidos, `name == dir.name`, `category` válida e `include_in_prompt: false` (exclusivo de `pp_orchestrator`). |

---

## 3. Opções de Abordagem de Implementação

### Opção A: Estender `strategy_engine.py` e `security_guard.py` diretamente
- **Descrição**: Colocar geração de bundle HTML, planos de canais e kits dentro de `strategy_engine.py`.
- **Trade-offs**:
  - ✅ Menos arquivos novos no repositório e no `manifest.sha256`.
  - ❌ Viola responsabilidade única: mistura motor estratégico/marca (Feature 2) com geração de HTML, deploy Cloudflare Pages e protocolos de canais (Feature 3), aumentando acoplamento e risco de regressão em `strategy_engine.py`.

### Opção B: Módulo isolado sem estender `contracts.py`, `state_store.py` e `security_guard.py`
- **Descrição**: Criar `infra_channels_engine.py` com seu próprio JSON de estado e validação própria de conta/projeto Pages.
- **Trade-offs**:
  - ✅ Zero alterações em `contracts.py`, `state_store.py` e `security_guard.py`.
  - ❌ Duplicação de persistência fora de `business.db`/`audit_log` e risco de burlar `SecurityGuard` (`RN-SEC-04` / `RN-SEC-05`), contrariando a arquitetura do `promotion_pipe`.

### Opção C: Abordagem Híbrida (Recomendada)
- **Descrição**: Criar `automation/core/infra_channels_engine.py` dedicado à Feature 3 (portão `approved` + SHA-256 em disco, gerador determinístico de bundle HTML5/CSS, gerador de planos Cloudflare/Instagram/Facebook/Threads e kit WhatsApp) combinado com extensões mínimas e retrocompatíveis em:
  - `contracts.py` / `config.py` (`cloudflare_pages_project_name` opcional em `ProjectBinding`);
  - `state_store.py` (`_ensure_infra_schema` para `channel_states` e preservação do campo Pages em `transition_workspace_mode`);
  - `security_guard.py` (validação `RN-SEC-04` estendida para destino Pages);
  - `cli.py` (melhoria de `--help` + subcomandos da Feature 3);
  - `pp_infra_channels/` + roteamento em `pp_orchestrator/SKILL.md` + `manifest.sha256`.
- **Trade-offs**:
  - ✅ Separação limpa de responsabilidades, testabilidade isolada e aderência total ao `SecurityGuard` e `business.db`.
  - ✅ Risco mínimo de regressão nos 62 testes existentes.
  - ❌ Exige coordenação cuidadosa das interfaces entre `infra_channels_engine.py`, `state_store.py` e `security_guard.py` na fase de design.

---

## 4. Complexidade e Risco

- **Esforço estimado**: **M (3–5 dias)** — Estende padrões já consolidados nas Features 1 e 2 (stdlib pura, `StateStore`, `SecurityGuard`, `argparse`, skills `pp_*`), adicionando geração determinística de HTML5/CSS e máquina de estados por canal.
- **Risco técnico**: **Baixo–Médio** — Tecnologia 100% conhecida (stdlib Python 3.12); o principal ponto de atenção é garantir retrocompatibilidade de `ProjectBinding`/`validate_external_action` com os 62 testes das Features 1 e 2 e fidelidade exata aos limites reais das CLIs da VM (`cloudflare`, `instagram-cli`, `facebook-cli`, `threads-cli`).

---

## 5. Recomendações e Itens de Pesquisa para a Fase de Design

1. **Abordagem preferida**: Adotar a **Opção C (Híbrida)**, mantendo `strategy_engine.py` e `media_inspect.py` intactos (somente consumo via `StateStore` + verificação SHA-256 em disco).
2. **Itens a definir no `design.md` (*Research Needed*)**:
   - **Contrato de `whatsapp_guided_texts` em `brand_identity`**: Definir como o gerador do kit WhatsApp extrai nome, descrição e mensagem de boas-vindas de `whatsapp_guided_texts` (lista de strings ou objetos estruturados) com fallback determinístico.
   - **Escopo exato da trava `RN-SEC-04` em `validate_external_action`**: Definir como `ExternalActionEnvelope` sinaliza o destino Cloudflare Pages (ex.: `target_resource` opcional ou método dedicado `validate_cloudflare_pages_deploy`) para não quebrar testes existentes de `validate-action`.
   - **Nomenclatura dos subcomandos CLI e flags**: Padronizar `infra-bind-pages` e os demais subcomandos da Feature 3 (ex.: `pages-build-bundle`, `pages-plan-deploy`, `pages-register-url`, `channels-plan`, `channels-confirm`) com exemplos literais no `--help`.
   - **Esquema exato de `channel_states` e `published_urls` em `business.db`**: Definir chaves primárias, transições permitidas (`pending` -> `planned` -> `applied` | `manual_confirmed`) e payload de `audit_log`.
