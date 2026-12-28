# Design Document — `content-video-default-spec`

## Overview
**Purpose**: Esta especificação incremental evolui a esteira de vídeo da Feature 5 (`content-production-pipeline`) para padronizar a produção de vídeos curtos (`reels_short`) com dois modos explícitos (`image_local_edit` como padrão de custo zero de créditos do Google Flow e `flow_clips_local_edit` como modo opcional) e uma especificação padrão genérica (`DEFAULT_VIDEO_SPEC`), aplicável automaticamente e parcialmente sobrescrevível sob travas obrigatórias.
**Users**: Operadores de qualquer projeto no `promotion_pipe` via CLI ou via skill especialista `pp_content_production` no Meta Muse, além de usuários não técnicos que consultam o `README.md`.
**Impact**: Estende exclusivamente `automation/core/content_engine.py`, `automation/skills/pp_content_production/SKILL.md`, `README.md` e a suíte de testes (`tests/test_content_engine.py`, `tests/test_cli_content.py`), mantendo intactos todos os demais módulos do núcleo, `.sdd/specs/content-production-pipeline/` e o total de 29 arquivos em `automation/manifest.sha256`.

### Goals
- Definir `image_local_edit` como padrão e `flow_clips_local_edit` como opcional para `reels_short`, rejeitando modos fora desse conjunto.
- Aplicar `DEFAULT_VIDEO_SPEC` (imutável globalmente via `copy.deepcopy`) em todo `reels_short`, com merge parcial validado estritamente por tipo e travas obrigatórias não violáveis.
- Bloquear valores monetários explícitos em overlays e roteiro falado de `reels_short`, mantendo `approx_price_range` restrito ao `product_dossier`.
- Garantir compatibilidade integral com os 101 testes existentes e com o consumo pela Feature 6 (`publishing_engine.py`).

### Non-Goals
- Criar novos arquivos sob `automation/` ou alterar `_content_store.py`, `contracts.py`, `publishing_engine.py` ou `pp_orchestrator/SKILL.md`.
- Adicionar dependências externas fora da Python 3.12 Standard Library.
- Implementar renderização real de vídeo/áudio (`ffmpeg`/TTS/Google Flow) dentro do `automation/core/`.

---

## Architecture

### Existing Architecture Analysis
O núcleo determinístico da Feature 5 reside em `automation/core/content_engine.py` (`ContentProductionEngine`), que valida pré-condições estratégicas, persiste `product_dossier` e `content_piece` via `StateStore`/`ContentStoreMixin` (`_content_store.py`), controla FinOps de retentativas e verifica integridade SHA-256 em 3 camadas de mídia. `content_pieces.payload_json` já armazena qualquer payload JSON serializável, e `PublishingEngine` (`automation/core/publishing_engine.py`) consome peças `approved` exigindo apenas `final_video` aprovado para `reels_short`.

### Architecture Pattern & Boundary Map

```mermaid
flowchart LR
    CLI["CLI / Skill pp_content_production"] --> Engine["ContentProductionEngine (content_engine.py)"]
    Engine --> ModeGate["Validador production_mode"]
    Engine --> SpecMerge["Merge + Validação Estrita DEFAULT_VIDEO_SPEC"]
    Engine --> PriceGate["Bloqueio de Valor Monetário (overlays + roteiro)"]
    Engine --> LayerGate["Camada 3 (final_video) por modo"]
    Engine --> Store["ContentStoreMixin (business.db - intacto)"]
    Engine --> Export["export_piece (JSON + Markdown)"]
    Store --> Pub["PublishingEngine (intacto)"]
```

**Architecture Integration**:
- **Selected pattern**: Extensão direta de `ContentProductionEngine` em `automation/core/content_engine.py` (Opção A aprovada).
- **Domain/feature boundaries**: Regras de vídeo (`DEFAULT_VIDEO_SPEC`, `production_mode`, bloqueio de preço em vídeo e regra de Camada 3) ficam encapsuladas em `content_engine.py`; persistência permanece em `_content_store.py` (intacto) e publicação permanece em `publishing_engine.py` (intacto).
- **Existing patterns preserved**: `ValidationError` determinístico, verificação de SHA-256 em disco, `resolve_confined_path`, `carousel`/`threads_post` inalterados e `manifest.sha256` com 29 arquivos.
- **Steering compliance**: 100% Python 3.12 Standard Library (`copy`, `math`, `re`), zero placeholders, genérico para qualquer projeto (sem nomes de marcas ou perfis específicos).

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|---|---|---|---|
| Core Engine | Python 3.12 Standard Library (`copy`, `math`, `re`) | Constantes, merge profundo, validação de tipos e regex | Zero imports externos |
| Persistência | SQLite via `_content_store.py` (intacto) | Armazena `production_mode` e `video_spec` em `payload_json` | Sem migração de schema |
| Skill & Docs | Markdown (`SKILL.md`, `README.md`) | Alinhamento operacional e guia acessível | Conteúdo genérico |
| Testes | `pytest` (offline/determinístico) | Cobertura unitária e CLI de regressão + delta | `101` testes preservados |

---

## System Flows

```mermaid
flowchart TD
    A["create_content_piece (reels_short)"] --> B["Resolver production_mode (default: image_local_edit)"]
    B --> C{"Modo válido?"}
    C -- Não --> E1["ValidationError"]
    C -- Sim --> D["copy.deepcopy(DEFAULT_VIDEO_SPEC) + merge/validação payload.video_spec"]
    D --> F{"Tipos e travas válidos?"}
    F -- Não --> E2["ValidationError"]
    F -- Sim --> G["Validar blocos, PPM, cenas, overlays e ausência de preço explícito"]
    G --> H["Persistir em business.db (payload_json)"]

    I["register_media_layer (final_video)"] --> J{"production_mode"}
    J -- image_local_edit --> K["Exigir scene_image approved + SHA-256; validar scene_clip se existir"]
    J -- flow_clips_local_edit --> L["Exigir scene_clip approved + SHA-256 por cena"]
```

---

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|---|---|---|---|---|
| 1.1–1.6 | Dois modos (`image_local_edit` padrão, `flow_clips_local_edit` opcional) e regra da Camada 3 | `ContentProductionEngine` | `VALID_PRODUCTION_MODES`, `register_media_layer` | Fluxo de criação e Camada 3 |
| 2.1–2.4 | `DEFAULT_VIDEO_SPEC` genérico, `deepcopy`, sobrescrita parcial validada e JSON/MD | `ContentProductionEngine` | `_resolve_video_spec`, `export_piece` | Fluxo de criação e exportação |
| 3.1–3.3 | Fidelidade física e bloqueio de preço explícito em overlays e roteiro falado | `ContentProductionEngine` | `_validate_no_explicit_price_in_video` | Validação `reels_short` |
| 4.1–4.3 | Roteiro herói leve e narração frase a frase medida | `DEFAULT_VIDEO_SPEC` | `script_narration` | `DEFAULT_VIDEO_SPEC` |
| 5.1–5.3 | Zoom estratégico em alta resolução, sem deslize lateral, duração > fala | `DEFAULT_VIDEO_SPEC`, `_validate_video_spec_guardrails` | `motion_zoom.lateral_slide_enabled` | Validação de travas |
| 6.1–6.3 | Overlays minimalistas, `#publi` na 1ª tela e selo IA/publicidade | `DEFAULT_VIDEO_SPEC`, `_validate_video_spec_guardrails` | `visual_overlays.require_publi_first_screen`, `require_ai_disclosure_badge` | Validação de travas |
| 7.1–7.3 | Legenda de acessibilidade sem fundo e lo-fi `0.5` (`0.0 < ratio <= 1.0`) | `DEFAULT_VIDEO_SPEC`, `_validate_video_spec_guardrails` | `accessibility_subtitles.subtitle_bg_enabled`, `audio.lofi_volume_ratio` | Validação de travas |
| 8.1–8.2 | Alinhamento de `pp_content_production/SKILL.md` e `README.md` | `SKILL.md`, `README.md` | Documentação | — |
| 9.1–9.4 | Stdlib-only, 29 arquivos no manifesto, módulos intactos, 101 testes verdes | Suíte `pytest`, `manifest.sha256` | `test_quality_gates.py`, `build-manifest` | — |

---

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|---|---|---|---|---|---|
| `ContentProductionEngine` | `automation/core/content_engine.py` | Resolver `production_mode` e `DEFAULT_VIDEO_SPEC`, validar travas/preço e exportar | 1–7, 9 | `StateStore` (P0), `SecurityGuard` (P0) | Service, State |
| `pp_content_production/SKILL.md` | `automation/skills/pp_content_production/` | Documentar modos e especificação padrão editável | 8.1 | — | Doc |
| `README.md` | Raiz do repositório | Explicar fluxo de vídeo para não técnicos + sync na VM | 8.2 | — | Doc |

### Core / `ContentProductionEngine` (`automation/core/content_engine.py`)

#### Interfaces e Contratos
- **Constantes públicas**:
  - `VALID_PRODUCTION_MODES = ("image_local_edit", "flow_clips_local_edit")`
  - `DEFAULT_VIDEO_PRODUCTION_MODE = "image_local_edit"`
  - `DEFAULT_VIDEO_SPEC: dict[str, Any]` (imutável por convenção; nunca retornado diretamente sem `copy.deepcopy`).
- **Padrões de preço explícito em vídeo (`EXPLICIT_VIDEO_PRICE_PATTERNS`)**:
  - Bloqueia `R$\s*\d`, `\bBRL\s*\d`, `\d+(?:[.,]\d+)?\s*reais\b` (case-insensitive) em `overlays[i]["text"]` e em todos os `narrative_blocks` de `reels_short`.
  - Permite menções textuais sem valor fixo (ex.: `"confira o preço atualizado no anúncio"`).
- **Resolução e validação de `production_mode`**:
  - Em `create_content_piece`, para `content_format == "reels_short"`, lê `payload.get("production_mode", DEFAULT_VIDEO_PRODUCTION_MODE)`. Se não for `str` ou não pertencer a `VALID_PRODUCTION_MODES`, lança `ValidationError`.
- **Merge e validação estrita de `video_spec`**:
  - `_resolve_video_spec(raw_override: Any) -> dict[str, Any]`:
    1. Inicia com `resolved = copy.deepcopy(DEFAULT_VIDEO_SPEC)`.
    2. Se `raw_override is None`, retorna `resolved`.
    3. Se `not isinstance(raw_override, dict)`, lança `ValidationError`.
    4. Para cada `(section_key, section_val)` em `raw_override.items()`:
       - Se `section_key` não existir em `resolved`, lança `ValidationError` (evita chaves arbitrárias não reconhecidas).
       - Se `isinstance(resolved[section_key], dict)`: exige `isinstance(section_val, dict)` (caso contrário `ValidationError`), e para cada `(k, v)` valida compatibilidade estrita de tipo com o valor padrão correspondente:
         - Se o padrão for `bool`: exige `isinstance(v, bool)`.
         - Se o padrão for `int` ou `float` (não `bool`): exige `not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v)`.
         - Se o padrão for `str`: exige `isinstance(v, str) and bool(v.strip())`.
         - Se o padrão for `list`: exige `isinstance(v, list)` com itens não vazios.
       - Atualiza apenas as chaves fornecidas em `resolved[section_key]`.
    5. Executa `_validate_video_spec_guardrails(resolved)` verificando as travas obrigatórias:
       - `resolved["product_fidelity"]["allow_price_in_video"] is False`
       - `resolved["motion_zoom"]["lateral_slide_enabled"] is False`
       - `resolved["visual_overlays"]["require_publi_first_screen"] is True`
       - `resolved["visual_overlays"]["require_ai_disclosure_badge"] is True`
       - `resolved["accessibility_subtitles"]["subtitle_bg_enabled"] is False`
       - `ratio = resolved["audio"]["lofi_volume_ratio"]`: `not isinstance(ratio, bool) and isinstance(ratio, (int, float)) and math.isfinite(ratio) and 0.0 < float(ratio) <= 1.0`.
- **Regra de Camada 3 (`register_media_layer` para `final_video`)**:
  - Lê `mode = piece["payload"].get("production_mode", DEFAULT_VIDEO_PRODUCTION_MODE)`.
  - Se `mode == "image_local_edit"`: para cada cena em `list_content_scenes`, exige ao menos uma `scene_image` `approved` com SHA-256 íntegro em disco; se houver `scene_clip` `approved` para a cena, verifica também seu SHA-256 em disco (garantindo retrocompatibilidade com `test_finops_retries_unblock_3_layers_sha256_and_export`).
  - Se `mode == "flow_clips_local_edit"`: mantém a exigência obrigatória de `scene_clip` `approved` com SHA-256 íntegro em disco para cada cena.
- **Compatibilidade com Feature 6 (`publishing_engine.py`)**:
  - Confirmado que `PublishingEngine` consome `list_consumable_pieces` (`status == "approved"`) e valida exclusivamente `layer == "final_video"` aprovado para `reels_short`. Peças criadas em `image_local_edit` (sem `scene_clip`) são publicadas/agendadas normalmente sem qualquer alteração em `publishing_engine.py`.

---

## Data Models

### Schema Canônico de `DEFAULT_VIDEO_SPEC`

```python
DEFAULT_VIDEO_SPEC: dict[str, Any] = {
    "product_fidelity": {
        "identical_to_listing": True,
        "require_same_day_listing_recheck": True,
        "require_dimensions_capacity_material_color": True,
        "allow_price_in_video": False,  # trava obrigatória
        "product_main_focus_multiple_angles": True,
        "prohibit_single_image_loop": True,
        "respect_basic_physics": True,
        "prohibit_invented_features": True,
    },
    "script_narration": {
        "structure": "light_hero_journey",
        "required_beats": [
            "problem",
            "discovery",
            "size_and_capacity",
            "honest_limitation",
            "verdict_with_score",
            "keyword_cta",
        ],
        "explain_function_and_size_in_audio": True,
        "coherent_audience_language": True,
        "spell_out_measurements_in_speech": True,
        "ensure_cta_pronunciation": True,
        "phrase_by_phrase_measured_duration": True,
    },
    "motion_zoom": {
        "strategic_moderate_zoom": True,
        "lateral_slide_enabled": False,  # trava obrigatória
        "high_res_render_before_zoom": True,
        "extend_video_beyond_narration": True,
    },
    "visual_overlays": {
        "minimalist_one_info_per_beat": True,
        "animation": "rise_fade_in_and_fade_out_synced",
        "clean_font_semitransparent_bg_with_padding": True,
        "require_publi_first_screen": True,  # trava obrigatória
        "require_ai_disclosure_badge": True,  # trava obrigatória
    },
    "accessibility_subtitles": {
        "exact_phrase_synced_by_measured_duration": True,
        "subtitle_bg_enabled": False,  # trava obrigatória
        "font_color": "white",
        "outline_style": "thin_dark_with_light_shadow",
        "avoid_overlapping_overlays_and_badges": True,
    },
    "audio": {
        "narration_language": "pt-BR",
        "voice_foreground": True,
        "lofi_track_policy": "free_original_audible",
        "lofi_volume_ratio": 0.5,  # faixa válida: 0.0 < ratio <= 1.0
    },
}
```

### Persistência e Exportação (`export_piece`)
- **Banco (`business.db`)**: `enriched_payload["production_mode"]` e `enriched_payload["video_spec"]` são gravados em `content_pieces.payload_json` e retornados em `piece["payload"]`.
- **Exportação JSON (`exports/content/<piece_id>.json`)**:
  - `bundle["piece"]["payload"]["production_mode"]` e `bundle["piece"]["payload"]["video_spec"]` (cópia profunda).
  - Para `reels_short`, incluir também `bundle["video_production"] = {"production_mode": ..., "video_spec": copy.deepcopy(...)}` para leitura direta por consumidores externos.
- **Exportação Markdown (`exports/content/<piece_id>.md`)**:
  - Para `reels_short`, adicionar as linhas:
    - `- **Modo de produção**: <production_mode>`
    - `- **Lo-fi volume ratio**: <lofi_volume_ratio>`
    - `- **Travas obrigatórias de vídeo**: preço fora do vídeo (allow_price_in_video=False), sem deslize lateral (lateral_slide_enabled=False), #publi na 1ª tela, selo IA/publicidade, legenda sem fundo`

---

## Error Handling
- Todas as violações de `production_mode`, tipo inválido em `video_spec`, quebra de trava obrigatória ou presença de valor monetário explícito em `reels_short` lançam `ValidationError` determinístico com mensagem clara em português indicando o campo e a regra violada.

---

## Testing Strategy
- **Unit Tests (`tests/test_content_engine.py`)**:
  1. Default `production_mode == "image_local_edit"` e aplicação automática de `DEFAULT_VIDEO_SPEC` sem mutar o padrão global.
  2. Aceitação de `flow_clips_local_edit` e rejeição de qualquer `production_mode` inválido.
  3. Sobrescrita parcial válida (ex.: `{"audio": {"lofi_volume_ratio": 0.35}}`) e rejeição de tipos inválidos (`bool` em `lofi_volume_ratio`, `NaN`/`inf`, subseção não-`dict`).
  4. Rejeição de cada trava obrigatória violada (`allow_price_in_video=True`, `lateral_slide_enabled=True`, `require_publi_first_screen=False`, `require_ai_disclosure_badge=False`, `subtitle_bg_enabled=True`, `lofi_volume_ratio <= 0` ou `> 1.0`).
  5. Bloqueio de valor monetário explícito (`R$ 99,90`, `BRL 100`, `50 reais`) em overlay e roteiro de `reels_short`, permitindo menção textual sem valor fixo.
  6. Camada 3 (`final_video`) em `image_local_edit` sem `scene_clip` (somente `scene_image` aprovada) vs. `flow_clips_local_edit` exigindo `scene_clip`.
  7. Presença de `production_mode` e `video_spec` em `export_piece` (JSON e Markdown).
- **CLI Tests (`tests/test_cli_content.py`)**:
  - Fluxo CLI criando e exportando `reels_short` em `image_local_edit` com `video_spec` customizado válido e verificando JSON/MD exportados.
- **Quality & Integrity Gates**:
  - `tests/test_quality_gates.py` (AST stdlib-only e zero placeholders), `tests/test_skills_conformity.py` e `verify-integrity` com exatamente **29** arquivos em `automation/manifest.sha256`.
