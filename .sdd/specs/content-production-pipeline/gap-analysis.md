# Gap Analysis — `content-production-pipeline`

## 1. Investigação do Estado Atual

### Módulos e Responsabilidades Existentes em `automation/core/`
- **`contracts.py`**: Define exceções tipadas (`PromotionPipeError`, `ValidationError`, `IntegrityError`, `SecurityError` e subclasses para `RN-SEC-01`..`RN-SEC-06`), enums (`WorkspaceMode`, `ConnectorName`, `ActionClass`) e `ProjectBinding`.
- **`config.py`**: Validação de `project_slug` (`snake_case`), parsing de `WorkspaceMode` e leitura/gravação de `config.json`.
- **`integrity.py`**: Construção e verificação criptográfica de `automation/manifest.sha256` (atualmente com 21 entradas) usando SHA-256 normalizado com `\n`.
- **`security_guard.py`**: Aplicação determinística de `RN-SEC-01` a `RN-SEC-06` (`verify-integrity`, `ResearchConsent`, quarentena `untrusted`, `ProjectBinding`, `idempotency_key` + `evidence_ids` + HITL, allowlist `pp_*`).
- **`state_store.py`** (1.493 linhas): Persistência SQLite em `workspaces/<project_slug>/business.db` com `resolve_confined_path`, `audit_log`, e esquemas incrementais:
  - `_ensure_strategy_schema` (Feature 2): `strategy_dimensions` (com `get_dimension_versions` retornando `latest_approved` e `active_draft`) e `visual_assets` (`logo`, `profile_picture`, `facebook_cover`, `link_page_banner`).
  - `_ensure_infra_schema` (Feature 3): `published_endpoints` (`get_published_endpoint`), `channel_states`, `cloudflare_bindings`.
  - `_ensure_analytics_schema` (Feature 4): `social_snapshots`, `marketplace_imports`.
- **`media_inspect.py`** (305 linhas): Inspeção binária 100% stdlib para `PNG`, `JPEG` e `WEBP` (`inspect_image_dimensions`), validação geométrica de ativos da Feature 2 (`validate_asset_geometry`), e `VisualAssetManager` (`briefing_ready -> generated -> approved | rejected`).
- **`strategy_engine.py`**: Validações estritas das dimensões da Feature 2 (`business_core`, `audience_profile`, `voice_and_compliance`, `editorial_and_goals`, `brand_identity`, `existing_account_audit`), contraste WCAG (`wcag_contrast_ratio`) e exportação determinística de dossiê.
- **`infra_channels_engine.py` & `analytics_engine.py`**: Padrão consolidado de motores de domínio desacoplados recebendo `(store: StateStore, guard: SecurityGuard)` e exportando pacotes JSON + Markdown em `workspaces/<project_slug>/exports/`.
- **`cli.py`** (615 linhas): Parser `argparse` com exemplos literais em `--help`, gate obrigatório `verify-integrity` no `_dispatch` (exceto `verify-integrity` e `build-manifest`) e saída JSON determinística.

### Skills e Testes Existentes
- **Skills (`automation/skills/`)**: `pp_orchestrator` (`include_in_prompt: true`), `pp_strategy_brand`, `pp_infra_channels` e `pp_analytics` (`include_in_prompt: false`, categoria `"Work and knowledge"`).
- **Suíte de Testes (`tests/`)**: **84 testes passando** (`0` falhas), incluindo:
  - `test_quality_gates.py`: exige 100% Python Standard Library em `automation/core/` (via `ast`) e zero placeholders (`TODO`, `TBD`, `FIXME`, `{{...}}`, `<preencher>`) em `automation/`.
  - `test_skills_conformity.py`: exige `skill.yaml` válido e `include_in_prompt: true` **apenas** em `pp_orchestrator`.
  - `test_integrity.py` e testes de CLI que copiam `automation/` e validam `manifest.sha256`.

---

## 2. Mapa Requisito → Ativo Existente e Lacunas

| Requisito | Ativos Existentes Reutilizáveis | Lacunas Identificadas |
| :--- | :--- | :--- |
| **Req. 1: Portão de Pré-Condições e Message Match** | `StateStore.get_dimension_versions` (`latest_approved` de `business_core`, `audience_profile`, `voice_and_compliance`, `brand_identity`); `StateStore.get_published_endpoint` (URL publicada na Feature 3). | **[Missing]** Validador dedicado de pré-condições agregadas (4 dimensões obrigatórias em `approved`) e motor de verificação de coerência de funil (*message match* CTA ↔ bio ↔ URL da página de links). |
| **Req. 2: Dossiê Factual de Produto (`product_dossier`)** | `StateStore` (`business.db`, `audit_log`), `ValidationError` em `contracts.py`. | **[Missing]** Tabela `product_dossiers` em `business.db`, contrato de campos factuais obrigatórios, validação de esquema `https://`, bloqueio de promessa de preço fixo, exigência de limitação honesta + dica prática e bloqueio de roteiro sem dossiê. |
| **Req. 3: Motor de Roteiro, Legenda e Artes (`content_piece`)** | `StrategyEngine` (`wcag_contrast_ratio` e `audience_profile.cliches_banir` já existem em `strategy_engine.py`). | **[Missing]** Tabela `content_pieces`, validadores de formatos (`reels_short` com 6 blocos narrativos, `carousel`, `threads_post`), cálculo de PPM PT-BR, direção de áudio, aviso CONAR/IA, regras de overlay (`<= 7` palavras/beat, WCAG, *safe zones* `9:16`, separação do prompt de vídeo) e validador de legenda por canal. |
| **Req. 4: Fluxo Keyframe-First e FinOps de Retentativas** | `StateStore` (`audit_log`), `product_dossier` (após Req. 2). | **[Missing]** Estrutura de storyboard por cena, detector de alucinação de specs ausentes do dossiê, contador de retentativas por cena em `business.db` e trava automática em `max_retries_per_scene` (padrão `2`). |
| **Req. 5: Portão de Integridade em 3 Camadas** | `inspect_image_dimensions` (`media_inspect.py`), `resolve_confined_path` (`state_store.py`), `hashlib.sha256`. | **[Missing]** Tabelas/registros das 3 camadas (`scene_image`/`overlay_art`, `scene_clip`, `final_video`), validação `9:16` em `media_inspect.py`, e **[Research Needed]** inspeção binária de duração/formato de vídeo (`MP4`/`MOV`/`WEBM`) 100% em Python stdlib (sem depender de `/opt/hatch/bin/*` ou `ffprobe` externo nos testes offline). |
| **Req. 6: Máquina de Estados, Portão Humano e Exportação** | Padrão de máquina de estados de `VisualAssetManager` (`media_inspect.py`) e exportação JSON+MD de `AnalyticsEngine`/`StrategyEngine`. | **[Missing]** Máquina de estados `draft -> approved | rejected` (`rejected -> draft` com `--reason`), bloqueio de aprovação de `reels_short` sem Camada 3 íntegra, filtro de consumo apenas `approved` para Feature 6, e exportação confinada em `workspaces/<project_slug>/exports/content/`. |
| **Req. 7: CLI, Segurança e Conformidade** | `cli.py` (`_build_parser`, `_dispatch` com `verify-integrity`), `test_quality_gates.py`, `integrity.py`. | **[Constraint]** Novos subcomandos exigem exemplos literais em `--help`, gate `verify-integrity` (`RN-SEC-01`), zero imports externos em `automation/core/`, zero placeholders e atualização obrigatória de `automation/manifest.sha256` (de 21 para 23+ entradas). |
| **Req. 8: Skill `pp_content_production` e Roteamento** | `automation/skills/pp_orchestrator/SKILL.md`, `test_skills_conformity.py`. | **[Missing]** Criar `automation/skills/pp_content_production/{skill.yaml,SKILL.md}` com a tríade profissional e rubrica; atualizar roteamento em `pp_orchestrator/SKILL.md` após `validate-skill-access`. |

---

## 3. Opções de Implementação e Trade-offs

### Opção A: Estender Componentes Existentes (`strategy_engine.py` + `media_inspect.py` + `state_store.py`)
- **Estratégia**: Adicionar regras de `product_dossier` e `content_piece` dentro de `strategy_engine.py` e estender `media_inspect.py` com as 3 camadas de vídeo.
- **Prós**: Menos arquivos novos; reuso imediato de `wcag_contrast_ratio`.
- **Contras**: Sobrecarga cognitiva em `strategy_engine.py` (misturando estratégia Feature 2 com produção de conteúdo/storyboard Feature 5) e acoplamento excessivo em `media_inspect.py`.

### Opção B: Criar Componentes Totalmente Isolados (Novo Store + Novo Engine + Novo Media Inspector)
- **Estratégia**: Criar um banco/store separado para conteúdo e um inspetor de mídia independente.
- **Prós**: Isolamento total de arquivos.
- **Contras**: Quebra a convenção do projeto de um único `business.db` via `StateStore`, duplicaria `resolve_confined_path`, `audit_log` e inspeção PNG/JPEG/WEBP.

### Opção C: Abordagem Híbrida (Recomendada)
- **Estratégia**:
  1. **Criar módulo dedicado `automation/core/content_engine.py`** (`ContentProductionEngine(store, guard)`) seguindo o padrão exato de `InfraChannelsEngine` e `AnalyticsEngine`, reutilizando `wcag_contrast_ratio` (de `strategy_engine.py` ou helper compartilhado).
  2. **Estender `state_store.py`** com `_ensure_content_schema` e métodos CRUD/transição para `product_dossiers`, `content_pieces`, `content_scenes` e `content_media_layers` no mesmo `business.db` + `audit_log`.
  3. **Estender `media_inspect.py`** com validação de geometria `9:16` (`scene_image`/`overlay_art`) e inspeção binária stdlib de duração/container de vídeo para `scene_clip` e `final_video`.
  4. **Estender `cli.py`** com os subcomandos da Feature 5 sob o gate `verify-integrity`, criar `automation/skills/pp_content_production/`, atualizar `pp_orchestrator/SKILL.md` e regenerar `automation/manifest.sha256`.
- **Prós**: Separação limpa de responsabilidades, reuso integral de `StateStore`, `SecurityGuard` e `media_inspect.py`, e zero impacto regressivo nas Features 1–4.
- **Contras**: Exige coordenação cuidadosa da interface entre `content_engine.py`, `state_store.py` (já com ~1.500 linhas) e `media_inspect.py`.

---

## 4. Estimativa de Esforço e Risco

- **Esforço**: **M (3–7 dias)** — Reaproveita integralmente a arquitetura de `StateStore`, `SecurityGuard`, `media_inspect.py` e `cli.py`, concentrando a complexidade nas regras de negócio determinísticas (6 blocos, PPM, WCAG/safe-zones, FinOps e portão de 3 camadas).
- **Risco**: **Medium** — Principais pontos de atenção: (1) inspeção binária de duração de vídeo em stdlib pura sem `ffprobe` nos testes offline; (2) manutenção da integridade de `manifest.sha256` e zero regressão nos 84 testes existentes (especialmente `test_quality_gates.py` e `test_skills_conformity.py`).

---

## 5. Recomendações para a Fase de Design

- **Abordagem Preferida**: **Opção C (Híbrida)** — Novo `automation/core/content_engine.py` + extensão incremental de `state_store.py`, `media_inspect.py` e `cli.py`.
- **Itens de Pesquisa para o Design (*Research Needed*)**:
  1. **Parser binário stdlib de duração de vídeo (`MP4`/`MOV` box `mvhd` e `WEBM` EBML `Duration`)**: definir suporte determinístico em `media_inspect.py` para validar duração de `scene_clip` e `final_video` sem dependências externas nem chamadas de subprocesso nos testes `pytest`.
  2. **Granularidade dos subcomandos CLI e contratos JSON**: definir nomes exatos dos subcomandos (ex.: `content-product-save`, `content-piece-create`, `content-scene-register`, `content-media-register`, `content-piece-transition`, `content-piece-export`) e seus exemplos literais no `--help`.
  3. **Modularização de `state_store.py`**: avaliar se métodos de schema/queries da Feature 5 ficam em `state_store.py` mantendo o padrão existente ou em mixin/helper interno para preservar legibilidade.
