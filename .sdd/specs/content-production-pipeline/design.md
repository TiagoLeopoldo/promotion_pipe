# Design Document — `content-production-pipeline`

## Overview
**Purpose**: A Feature 5 (`content-production-pipeline`) entrega a esteira determinística de produção de conteúdo e vídeo de alta conversão para marketing de afiliados no `promotion_pipe`. Ela conecta a estratégia e marca aprovadas (Feature 2) e a URL da página de links publicada (Feature 3) ao cadastro factual de produtos (`product_dossier`), à validação de roteiros, legendas e artes/overlays (`content_piece`), ao controle FinOps de retentativas por cena, ao portão de integridade de mídia em 3 camadas e à exportação determinística para consumo futuro pela Feature 6.

**Users**: Operador humano (via Meta Muse) e a skill especialista `pp_content_production` invocada por `pp_orchestrator`, operando exclusivamente através da CLI determinística em `automation/core/cli.py`.

**Impact**: Adiciona o motor `automation/core/content_engine.py`, estende `state_store.py`, `media_inspect.py` e `cli.py`, adiciona a skill `automation/skills/pp_content_production/`, atualiza minimamente `automation/skills/pp_orchestrator/SKILL.md` e atualiza `automation/manifest.sha256`, mantendo intactos `strategy_engine.py`, `infra_channels_engine.py`, `analytics_engine.py`, `config.py` e `security_guard.py`.

### Goals
- Garantir que nenhuma peça de conteúdo seja produzida sem as 4 dimensões obrigatórias da Feature 2 em `approved` e sem `product_dossier` factual cadastrado.
- Validar deterministicamente roteiros (`reels_short` com 6 blocos, `carousel`, `threads_post`), ritmo PT-BR (PPM), áudio, bloqueio de clichês banidos, overlays (`<= 7` palavras/beat, WCAG, *safe zones* `9:16` separados do prompt de vídeo), legenda por canal, coerência de funil (*message match*) e aviso CONAR/IA.
- Aplicar fluxo *keyframe-first* com trava anti-alucinação (`referenced_specs` estritamente contidas no dossiê), controle FinOps (`max_retries_per_scene`, padrão `2`, com desbloqueio humano auditado) e portão de integridade de mídia em 3 camadas (`scene_image`/`overlay_art`, `scene_clip`, `final_video`) 100% em Python 3.12 Standard Library.
- Expor máquina de estados (`draft -> approved | rejected`, `rejected -> draft`) e exportação determinística (JSON + Markdown) apenas para peças `approved` em `reels_short` com Camada 3 íntegra.

### Non-Goals
- Chamadas reais a APIs externas de geração de imagem/vídeo (Google Flow, Veo, etc.) ou invocação de `/opt/hatch/bin/*` nos testes `pytest`.
- Agendamento ou publicação real nas redes sociais (escopo exclusivo da Feature 6).
- Alteração de lógica interna de `strategy_engine.py`, `infra_channels_engine.py`, `analytics_engine.py`, `config.py` ou `security_guard.py`.

## Architecture

### Existing Architecture Analysis
O sistema segue a **Arquitetura em Dois Planos**:
- **Plano 1 (`automation/`)**: Imutável em runtime, protegido por `automation/manifest.sha256` (`RN-SEC-01`), contendo exclusivamente código Python 3.12 Standard Library em `automation/core/` e skills `pp_*` em `automation/skills/`.
- **Plano 2 (`workspaces/<project_slug>/`)**: Estado isolado por projeto em `business.db`, `config.json`, `quarantine/` e `exports/`.

### Architecture Pattern & Boundary Map

```mermaid
graph TB
    CLI[cli.py verify_integrity gate] --> ContentEngine[content_engine.py]
    ContentEngine --> SecurityGuard[security_guard.py]
    ContentEngine --> StrategyHelper[wcag_contrast_ratio]
    ContentEngine --> MediaInspect[media_inspect.py]
    ContentEngine --> StateStore[state_store.py]
    MediaInspect --> StateStore
    StateStore --> BusinessDB[business.db SQLite]
    ContentEngine --> Exports[exports content JSON MD]
    Orchestrator[pp_orchestrator] --> SkillContent[pp_content_production]
    SkillContent --> CLI
```

**Architecture Integration**:
- **Selected pattern**: Abordagem Híbrida — novo motor de domínio `ContentProductionEngine` em `automation/core/content_engine.py` + extensão incremental de `state_store.py`, `media_inspect.py` e `cli.py`.
- **Domain boundaries**: `content_engine.py` detém regras de pré-condições, *message match*, dossiê de produto, validação de roteiro/legenda/overlays, anti-alucinação, FinOps e máquina de estados; `media_inspect.py` detém inspeção binária de imagens (`PNG`/`JPEG`/`WEBP`) e vídeos (`MP4`/`MOV`/`WEBM`) em stdlib; `state_store.py` detém persistência SQLite confinada e `audit_log`.
- **Existing patterns preserved**: Injeção `(store: StateStore, guard: SecurityGuard)`, gate `verify-integrity` no `_dispatch` da CLI, saída JSON determinística e `resolve_confined_path`.

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
| :--- | :--- | :--- | :--- |
| CLI & Core | Python 3.12 Standard Library | Motor de regras, parser binário `struct`, CLI `argparse` | Zero imports externos (`ast` gate) |
| Persistence | SQLite (`sqlite3`) | Tabelas de dossiê, peças, cenas, 3 camadas de mídia e `audit_log` | Mesmo `business.db` por projeto |
| Testing | `pytest` + `pyyaml` (dev only) | Testes offline determinísticos, headers binários via `struct` | Zero chamadas de rede ou `ffprobe` |

## System Flows

### Fluxo Keyframe-First, FinOps e Portão de Integridade em 3 Camadas

```mermaid
stateDiagram-v2
    [*] --> Layer1_Registered: scene_image or overlay_art
    Layer1_Registered --> Layer1_Approved: media_review approved
    Layer1_Registered --> Scene_Retry: media_review rejected
    Layer1_Approved --> Layer2_Registered: scene_clip requires L1 approved
    Layer2_Registered --> Layer2_Approved: media_review approved
    Layer2_Registered --> Scene_Retry: media_review rejected
    Scene_Retry --> Layer1_Registered: retries below max_retries_per_scene
    Scene_Retry --> Scene_Blocked: retries reached max_retries_per_scene
    Scene_Blocked --> Layer1_Registered: content_scene_unblock with reason
    Layer2_Approved --> Layer3_Registered: final_video requires all L1 L2 approved
    Layer3_Registered --> Layer3_Approved: media_review approved
    Layer3_Approved --> Piece_Approved: content_piece_transition approved
```

**Flow Decisions**:
- Cada rejeição na Camada 1 ou Camada 2 incrementa `retry_count` da cena em `content_scenes`. Ao atingir `max_retries_per_scene` (padrão `2`), `is_blocked` passa para `1` e novas tentativas de registro na cena são bloqueadas até execução explícita de `content-scene-unblock` com `--operator-confirmed` e `--reason` não vazio, que define `is_blocked = 0` e reinicia `retry_count = 0` na cena (preservando todo o histórico de rejeições e o desbloqueio no `audit_log`) para liberar uma nova janela controlada de tentativas.
- Na Camada 2 (`scene_clip`), `register_media_layer` exige `scene_image` da cena em estado `approved` **e** recomputa seu SHA-256 em disco antes de aceitar o clipe.
- Na Camada 3 (`final_video`) e na transição `content-piece-transition --decision approved` para `reels_short`, o sistema recomputa o SHA-256 em disco do `final_video` e de todas as mídias referenciadas (Camadas 1 e 2), bloqueando imediatamente se houver divergência ou adulteração pós-aprovação.

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
| :--- | :--- | :--- | :--- | :--- |
| 1.1, 1.2 | Portão `latest_approved` das 4 dimensões | `ContentProductionEngine`, `StateStore` | `_load_approved_strategy_context` | Pré-condições |
| 1.3, 1.4 | Coerência de funil (*message match*) | `ContentProductionEngine`, `StateStore` | `_validate_funnel_coherence` | Pré-condições |
| 2.1, 2.2, 2.3, 2.4 | Dossiê factual + URL HTTPS estrita + trava de roteiro | `ContentProductionEngine`, `StateStore`, `cli.py` | `save_product_dossier`, `content-product-save` | Cadastro de produto |
| 3.1, 3.2, 3.3, 3.4, 3.5, 3.6 | Formatos, 6 blocos, PPM, clichês, overlays WCAG, legenda, CONAR | `ContentProductionEngine`, `cli.py` | `create_content_piece`, `content-piece-create` | Validação determinística |
| 4.1, 4.2, 4.3 | Keyframe-first anti-alucinação + FinOps + desbloqueio | `ContentProductionEngine`, `StateStore`, `cli.py` | `unblock_scene`, `content-scene-unblock` | Keyframe-First / FinOps |
| 5.1, 5.2, 5.3, 5.4 | Portão 3 camadas + SHA-256 + `media_inspect` stdlib | `MediaInspect`, `ContentProductionEngine`, `StateStore` | `inspect_video_duration`, `register_media_layer`, `review_media_layer` | Portão 3 Camadas |
| 6.1, 6.2, 6.3, 6.4 | Máquina de estados, trava Feature 6, export JSON+MD | `ContentProductionEngine`, `StateStore`, `cli.py` | `transition_piece`, `export_piece`, `list_consumable_pieces` | Aprovação / Export |
| 7.1, 7.2, 7.3, 7.4 | CLI `verify-integrity`, `--help` literal, stdlib pura, 0 regressão | `cli.py`, `integrity.py` | `_build_parser`, `_dispatch` | Gate `RN-SEC-01` |
| 8.1, 8.2, 8.3 | Skill `pp_content_production` e roteamento `pp_orchestrator` | `pp_content_production`, `pp_orchestrator` | `skill.yaml`, `SKILL.md` | Descoberta `pp_*` |

## Components and Interfaces

| Component | Domain / Layer | Intent | Req Coverage | Key Dependencies | Contracts |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `ContentProductionEngine` | Core Domain (`content_engine.py`) | Orquestra pré-condições, validações, FinOps, estados e export | 1.1–6.4 | `StateStore` (P0), `SecurityGuard` (P0), `media_inspect` (P0) | Service, State |
| `MediaInspect` (Extensão) | Core Media (`media_inspect.py`) | Valida geometria `9:16` e duração binária `MP4`/`MOV`/`WEBM` em stdlib | 5.1–5.4 | `StateStore` (P1) | Service |
| `StateStore` (Extensão) | Core Persistence (`state_store.py` / `_content_store.py`) | Persiste dossiês, peças, cenas, camadas de mídia e `audit_log` | 1.1–6.4 | `sqlite3` (P0) | State |
| `CLI` (Extensão) | Core Interface (`cli.py`) | Expõe 7 subcomandos sob `verify-integrity` e `--help` literal | 2.1–7.2 | `ContentProductionEngine` (P0), `integrity` (P0) | API/CLI |
| `pp_content_production` | Skills (`automation/skills/`) | Skill especialista com tríade profissional e rubrica de conversão | 8.1–8.3 | `cli.py` (P0) | Skill |

### Core Domain: `ContentProductionEngine` (`automation/core/content_engine.py`)

| Field | Detail |
| :--- | :--- |
| Intent | Motor determinístico para dossiê de produto, roteiro/artes/legenda, FinOps, portão de 3 camadas e exportação |
| Requirements | 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3, 2.4, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 4.1, 4.2, 4.3, 5.1, 5.2, 5.3, 5.4, 6.1, 6.2, 6.3, 6.4 |

**Responsibilities & Constraints**
- Requer `latest_approved` de `business_core`, `audience_profile`, `voice_and_compliance` e `brand_identity` antes de criar dossiê ou peça, e consulta `get_published_endpoint(slug, "cloudflare_pages")` para validar *message match* com a URL publicada da Feature 3 quando disponível.
- Valida `affiliate_url` com padrão estrito HTTPS (`scheme == "https"`, `netloc` não vazio, sem `@` em `netloc`, sem espaços ou `\r`, `\n`, `\t`).
- Valida `approx_price_range` rejeitando promessas de preço fixo (ex.: valores únicos absolutos sem faixa ou termos como `"preço fixo"`, `"garantido por R$"`).
- Calcula `PPM = word_count / (target_duration_sec / 60)` exigindo `target_duration_sec > 0`; usa faixa `[ppm_min, ppm_max]` de `voice_and_compliance` se configurada, ou faixa padrão `[120.0, 165.0]` caso contrário.
- Exige que cada cena de `reels_short` referencie ao menos uma âncora física do dossiê e que `referenced_specs` seja subconjunto estrito das chaves registradas em `product_dossier.specs`.
- Rejeita overlays com `> 7` palavras por *beat*, cores fora da paleta WCAG aprovada de `brand_identity`, ausência de declaração de *safe zones* `9:16` ou mistura de texto de overlay dentro do prompt de vídeo generativo.

**Contracts**: Service [x] / State [x]

##### Service Interface (Python)
```python
class ContentProductionEngine:
    def __init__(self, store: StateStore, guard: SecurityGuard) -> None: ...
    def save_product_dossier(self, project_slug: str, payload: dict[str, Any]) -> dict[str, Any]: ...
    def create_content_piece(
        self, project_slug: str, product_id: str, content_format: str, payload: dict[str, Any]
    ) -> dict[str, Any]: ...
    def register_media_layer(
        self,
        project_slug: str,
        piece_id: str,
        layer: str,
        scene_index: int | None,
        relative_path: str,
        checklist: dict[str, Any],
    ) -> dict[str, Any]: ...
    def review_media_layer(
        self, project_slug: str, piece_id: str, media_id: str, decision: str, reason: str | None = None
    ) -> dict[str, Any]: ...
    def unblock_scene(
        self, project_slug: str, piece_id: str, scene_index: int, operator_confirmed: bool, reason: str
    ) -> dict[str, Any]: ...
    def transition_piece(
        self, project_slug: str, piece_id: str, decision: str, reason: str | None = None
    ) -> dict[str, Any]: ...
    def export_piece(self, project_slug: str, piece_id: str) -> dict[str, str]: ...
    def list_consumable_pieces(self, project_slug: str) -> list[dict[str, Any]]: ...
```
- **Preconditions**: Projeto inicializado em `workspaces/<project_slug>/`; 4 dimensões da Feature 2 aprovadas.
- **Postconditions**: Toda mutação persiste em `business.db` e registra evento correspondente em `audit_log`.
- **Invariants**: Nenhuma peça fora de `approved` é retornada por `list_consumable_pieces`.

### Core Media: `MediaInspect` (`automation/core/media_inspect.py`)

| Field | Detail |
| :--- | :--- |
| Intent | Estende a inspeção binária 100% stdlib para validar proporção `9:16` de imagens e duração de vídeos `MP4`/`MOV`/`WEBM` |
| Requirements | 5.1, 5.2, 5.3, 5.4 |

**Contracts**: Service [x]

##### Service Interface (Python)
```python
def inspect_video_duration(file_path: Path) -> tuple[str, float]:
    """Lê formato ('MP4'|'MOV'|'WEBM') e duração em segundos via struct em stdlib pura."""
def validate_vertical_9_16(width: int, height: int) -> None:
    """Valida proporção vertical 9:16 (tolerância controlada para 1080x1920, 720x1280, etc.)."""
```
- **MP4 / MOV**: Valida box `ftyp`, localiza `moov -> mvhd` (versão `0` e `1`), extrai `timescale > 0` e `duration`, retornando `duration / timescale`.
- **WEBM**: Valida assinatura EBML (`0x1A45DFA3`), navega `Segment (0x18538067) -> Info (0x1549A966)`, extrai `TimestampScale (0x2AD7B1)` e `Duration (0x4489)`, retornando `(duration * timestamp_scale) / 1e9`.

### Core Interface: CLI (`automation/core/cli.py`)

Todos os subcomandos abaixo passam obrigatoriamente por `verify-integrity` (`RN-SEC-01`) no `_dispatch` e possuem exemplos literais explícitos no `--help`:

| Subcomando | Flags Obrigatórias / Principais | Propósito |
| :--- | :--- | :--- |
| `content-product-save` | `--project-slug`, `--payload-json` / `--payload-file` | Registra/atualiza `product_dossier` factual |
| `content-piece-create` | `--project-slug`, `--product-id`, `--format {reels_short,carousel,threads_post}`, `--payload-json` / `--payload-file` | Cria `content_piece` em `draft` após validações |
| `content-media-register` | `--project-slug`, `--piece-id`, `--layer {scene_image,overlay_art,scene_clip,final_video}`, `--scene-index` (opcional p/ `final_video`), `--relative-path`, `--checklist-json` / `--checklist-file` | Registra mídia confinada, valida formato/dimensão/duração e SHA-256 |
| `content-media-review` | `--project-slug`, `--piece-id`, `--media-id`, `--decision {approved,rejected}`, `--reason` | Aprova ou rejeita camada de mídia (acionando FinOps na rejeição) |
| `content-scene-unblock` | `--project-slug`, `--piece-id`, `--scene-index`, `--operator-confirmed`, `--reason` | Desbloqueia cena pausada por `max_retries_per_scene` |
| `content-piece-transition` | `--project-slug`, `--piece-id`, `--decision {approved,rejected,draft}`, `--reason` | Transiciona estado da peça (exige Camada 3 p/ `reels_short`) |
| `content-piece-export` | `--project-slug`, `--piece-id` | Exporta JSON + Markdown em `exports/content/` |

## Data Models

### Physical Data Model (SQLite em `business.db`)
Para preservar a legibilidade de `state_store.py`, `_ensure_content_schema` e os métodos de persistência da Feature 5 serão mantidos em mixin interno `automation/core/_content_store.py` herdado por `StateStore` (mantendo o padrão de `with self._connect(db_path) as conn:`).

- **`product_dossiers`**: `id (PK)`, `project_slug`, `product_id (UNIQUE per project)`, `model_name`, `specs_json`, `physical_traits_json`, `approx_price_range`, `honest_limitation`, `practical_tip`, `affiliate_url`, `created_at`, `updated_at`.
- **`content_pieces`**: `id (PK)`, `project_slug`, `piece_id (UNIQUE per project)`, `product_id (FK)`, `content_format`, `status (draft|approved|rejected)`, `max_retries_per_scene`, `payload_json`, `rejection_reason`, `created_at`, `updated_at`.
- **`content_scenes`**: `id (PK)`, `project_slug`, `piece_id`, `scene_index`, `narrative_block`, `retry_count`, `is_blocked`, `unblock_reason`, `payload_json`, `updated_at`.
- **`content_media_layers`**: `id (PK)`, `project_slug`, `piece_id`, `media_id (UNIQUE per project)`, `layer (scene_image|overlay_art|scene_clip|final_video)`, `scene_index`, `relative_path`, `sha256`, `media_format`, `width`, `height`, `duration_sec`, `status (registered|approved|rejected)`, `checklist_json`, `rejection_reason`, `created_at`, `updated_at`.

## Error Handling
- **Precondition / Validation (`ValidationError`, exit code padrão da CLI)**: Dimensão da Feature 2 ausente/não aprovada, *message match* inconsistente, URL fora do padrão HTTPS estrito, preço fixo prometido, dossiê ausente, 6 blocos incompletos, PPM fora da faixa ou `duration <= 0`, clichê banido detectado, overlay `> 7` palavras ou fora da paleta WCAG/safe-zone, spec alucinada fora do dossiê, arquivo fora do workspace, falha de inspeção binária, divergência de SHA-256, cena bloqueada por FinOps ou tentativa de aprovar `reels_short` sem Camada 3 íntegra.
- **Security (`IntegrityError` / `PathTraversalError` / `SecurityError`)**: Falha no gate `verify-integrity` (`RN-SEC-01`) ou tentativa de travessia de caminho fora de `workspaces/<project_slug>/`.

## Testing Strategy
Todos os testes serão 100% offline e determinísticos, sem rede, sem geração real de mídia e sem `/opt/hatch/bin/*`:
- **Unitários (`test_content_engine.py`)**: Portão das 4 dimensões `latest_approved`, *message match*, hardening de URL `https://`, regra de preço não fixo, 6 blocos de `reels_short`, cálculo de PPM (`120–165` e customizado, `duration <= 0`), bloqueio de `cliches_banir`, overlays (`<= 7` palavras, WCAG, *safe zones*, separação de prompt), legenda, trava anti-alucinação (`referenced_specs`), FinOps (`max_retries_per_scene=2` + desbloqueio auditado) e máquina de estados (`draft -> approved | rejected -> draft`).
- **Mídia Binária (`test_media_inspect_video.py`)**: Construção em memória via `struct` de arquivos `MP4` (`mvhd` v0 e v1) e `WEBM` (EBML `TimestampScale` + `Duration`) em `tmp_path`, validação `9:16` e detecção de SHA-256 corrompido nas 3 camadas.
- **CLI & Conformidade (`test_cli_content.py`, `test_quality_gates.py`, `test_skills_conformity.py`)**: Fluxo ponta a ponta via CLI com `build-manifest` + `verify-integrity`, presença de exemplos literais no `--help`, exportação confinada em `exports/content/`, zero imports externos (`ast`), zero placeholders e conformidade de `pp_content_production` + `pp_orchestrator`.
