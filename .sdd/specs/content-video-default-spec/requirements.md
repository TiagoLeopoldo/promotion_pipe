# Requirements Document

## Introduction
Esta especificação incremental (*delta spec*) evolui a esteira de vídeo da Feature 5 (`content-production-pipeline`) no `promotion_pipe`, mantendo `.sdd/specs/content-production-pipeline/` intacta como registro histórico homologado. O objetivo é padronizar a produção de vídeos curtos (`reels_short`) com dois modos explícitos de produção — adotando `image_local_edit` como padrão (custo zero de créditos do Google Flow) e `flow_clips_local_edit` como modo opcional — e introduzir a especificação padrão de vídeo (`DEFAULT_VIDEO_SPEC`), genérica para qualquer projeto, aplicável automaticamente, parcialmente sobrescrevível sob travas obrigatórias, persistida no banco do projeto e exposta nas exportações JSON e Markdown, além do alinhamento da skill `pp_content_production` e do `README.md`.

## Requirements

### Requirement 1: Modos de Produção de Vídeo (`production_mode`)
**Objective:** As an operator, I want explicit video production modes with local image-based editing as the default, so that short videos are produced with zero Google Flow credit cost unless real product motion is essential.

#### Acceptance Criteria
1. The Content Production Pipeline shall support exactly two video production modes for `reels_short`: `image_local_edit` and `flow_clips_local_edit`.
2. When a `reels_short` content piece is created or exported without an explicit `production_mode`, the Content Production Pipeline shall assign `image_local_edit` as the default mode.
3. Where `production_mode` is `image_local_edit`, the Content Production Pipeline shall orient the production flow toward multiple distinct product angles obtained/generated from the verified listing photos and specifications, assembled locally in code (strategic zoom, animated text overlays, synchronized accessibility subtitles, phrase-by-phrase narration, and lo-fi beat) with zero Google Flow credit cost.
4. Where `production_mode` is `flow_clips_local_edit`, the Content Production Pipeline shall restrict Google Flow usage solely to generating motion clips from keyframes when real product movement is essential to sell, followed by the same local assembly in code.
5. When registering Layer 3 (`final_video`), if `production_mode` is `image_local_edit`, then the Content Production Pipeline shall require an approved `scene_image` (with intact on-disk SHA-256) for each scene, without requiring `scene_clip` (while still verifying on-disk SHA-256 of any approved `scene_clip` if present); if `production_mode` is `flow_clips_local_edit`, then the Content Production Pipeline shall require an approved `scene_clip` (with intact on-disk SHA-256) for each scene.
6. If a `production_mode` value outside `{"image_local_edit", "flow_clips_local_edit"}` is provided, then the Content Production Pipeline shall reject the operation with a deterministic validation error.

### Requirement 2: Especificação Padrão de Vídeo (`DEFAULT_VIDEO_SPEC`) e Sobrescrita Validada
**Objective:** As an operator, I want a generic, immutable-default video specification automatically applied to `reels_short` with validated partial overrides, so that every video follows consistent quality standards while remaining customizable per piece or project.

#### Acceptance Criteria
1. When a `reels_short` content piece is created, the Content Production Pipeline shall apply `DEFAULT_VIDEO_SPEC` automatically using generic parameters applicable to any project (without hardcoding specific brand or profile names).
2. When `payload["video_spec"]` is provided with partial overrides, the Content Production Pipeline shall merge the overrides into a copy of `DEFAULT_VIDEO_SPEC` without mutating the global default specification.
3. The Content Production Pipeline shall persist the resolved `video_spec` and `production_mode` with the `content_piece` in `business.db` and expose both in the deterministic JSON and Markdown exports.
4. If any override in `payload["video_spec"]` violates a mandatory guardrail (such as enabling price in video, enabling lateral slide, removing `#publi` from the first screen, removing the AI/advertising badge, adding a background color to accessibility subtitles, or setting `lofi_volume_ratio` outside the valid range), then the Content Production Pipeline shall reject the `content_piece` creation or validation with a deterministic error.

### Requirement 3: Fidelidade do Produto e Proibição de Preço no Vídeo
**Objective:** As an operator, I want strict product fidelity and price exclusion in video content, so that videos accurately represent the real product and comply with affiliate non-fixed-price rules.

#### Acceptance Criteria
1. The `DEFAULT_VIDEO_SPEC` shall enforce that the portrayed product is identical to the sold item in details and dimensions, requiring consultation of real listing and manufacturer images/specs before generation and same-day listing re-verification (dimensions with orientation, capacity, material, and color).
2. The `DEFAULT_VIDEO_SPEC` shall enforce that the product remains the main focus, whole and visible occupying most of the frame across multiple distinct angles (prohibiting single-image loops), respecting basic physics and prohibiting invented features.
3. While `reels_short` content is validated or produced, the Content Production Pipeline shall keep `approx_price_range` restricted to `product_dossier` for internal reference/verification and shall reject explicit monetary values (such as `R$` followed by a value, `BRL` with a value, or numeric values in `reais`) in both `reels_short` overlays and spoken script (`narrative_blocks`), as well as `video_spec` overrides that allow price in video, while permitting textual mentions without a fixed value (e.g., "confira o preço atualizado no anúncio").

### Requirement 4: Roteiro, Narração Frase a Frase e Ritmo de Fala
**Objective:** As an operator, I want a structured light hero's-journey review script and phrase-level measured narration, so that the audio is natural, honest, and accurately timed to the visual editing.

#### Acceptance Criteria
1. The `DEFAULT_VIDEO_SPEC` shall define a light hero's-journey review structure covering problem, discovery, size and capacity, honest limitation, verdict with score, and keyword CTA.
2. The `DEFAULT_VIDEO_SPEC` shall require that the audio explains what the product does and its size without needing to show every feature, uses coherent language for the real audience without forced arguments, spells out measurements in full in speech, and ensures correct CTA pronunciation.
3. The `DEFAULT_VIDEO_SPEC` shall require phrase-by-phrase narration generation with the real duration of each phrase measured to drive subtitle and overlay synchronization.

### Requirement 5: Movimentação, Zoom Estratégico e Duração do Vídeo
**Objective:** As an operator, I want controlled strategic zoom without lateral panning and sufficient video duration, so that the viewer sees cited product details smoothly without visual jitter or premature cutoffs.

#### Acceptance Criteria
1. The `DEFAULT_VIDEO_SPEC` shall enforce strategic, moderate zoom that follows the narration to highlight cited details without hiding the product, and shall require high-resolution rendering prior to zoom to avoid visual jitter.
2. The `DEFAULT_VIDEO_SPEC` shall prohibit lateral slide/pan movement (`lateral_slide` disabled as a mandatory guardrail).
3. The `DEFAULT_VIDEO_SPEC` shall require the final video duration to extend slightly beyond the end of the narration so the video never ends before speech finishes.

### Requirement 6: Textos Visuais (Overlays) e Transparência (`#publi` e Selo IA)
**Objective:** As an operator, I want minimalist, well-timed visual overlays with mandatory advertising and AI disclosures, so that the video remains clean, readable, and compliant.

#### Acceptance Criteria
1. The `DEFAULT_VIDEO_SPEC` shall require minimalist overlays showing one piece of information at a time without clutter, rendered with a clean font, semi-transparent background, and edge padding.
2. The `DEFAULT_VIDEO_SPEC` shall specify smooth rise + fade-in animation synchronized to the exact narration timestamp and fade-out exit.
3. The `DEFAULT_VIDEO_SPEC` shall enforce `#publi` visibility starting on the first screen and a discreet AI and advertising disclosure badge throughout the piece as mandatory non-overridable guardrails.

### Requirement 7: Legenda de Acessibilidade e Mixagem de Áudio
**Objective:** As an operator, I want high-contrast non-overlapping accessibility subtitles and balanced Brazilian Portuguese narration over lo-fi audio, so that videos are accessible and pleasant to listen to.

#### Acceptance Criteria
1. The `DEFAULT_VIDEO_SPEC` shall require accessibility subtitles matching the exact phrase-by-phrase narration synchronized by measured phrase durations, styled with white font, thin dark outline, light shadow, no background color, and positioned without overlapping highlight overlays or disclosure badges.
2. The `DEFAULT_VIDEO_SPEC` shall specify a free, original, audible lo-fi beat at `0.5` (`50%`) of the voice volume by default (`lofi_volume_ratio`), with Brazilian Portuguese (`pt-BR`) narration in the foreground.
3. If an override sets `lofi_volume_ratio` outside the valid numeric range (`> 0.0` and `<= 1.0`) or attempts to enable a subtitle background color, then the Content Production Pipeline shall reject the override.

### Requirement 8: Alinhamento da Skill `pp_content_production` e do `README.md`
**Objective:** As a non-technical operator, I want the specialist skill and repository README to clearly document the two production modes, default video parameters, and chat customization examples, so that I can request and adjust videos easily and keep the VM synchronized.

#### Acceptance Criteria
1. The `automation/skills/pp_content_production/SKILL.md` file shall document both production modes (`image_local_edit` as default and `flow_clips_local_edit` as optional), the `DEFAULT_VIDEO_SPEC` standards, and an explicit note that parameters remain editable per piece or per project, without mentioning specific brand or profile names.
2. The `README.md` file shall include an accessible section for non-technical users explaining how the video production flow works (`image_local_edit` vs. `flow_clips_local_edit`), the standardized default parameters, short examples of how to request or edit parameters in chat, and the reminder to re-sync `pp_content_production` into `~/workspace/custom-skills/` and run `verify-integrity` after updating the repository on the VM.

### Requirement 9: Restrições Arquiteturais, Integridade e Retrocompatibilidade
**Objective:** As a maintainer, I want all changes to preserve the zero-dependency Standard Library core, existing integrity manifest file count, and all 101 existing tests, so that the Meta Muse runtime remains hardened and regression-free.

#### Acceptance Criteria
1. The `automation/core/` package shall remain 100% Python 3.12 Standard Library with zero external imports (verified by static `ast` test) and zero placeholders under `automation/`.
2. The implementation shall not create any new files under `automation/`, maintaining `automation/manifest.sha256` at 29 tracked files after manifest regeneration in the implementation phase.
3. The files `contracts.py`, `config.py`, `security_guard.py`, `state_store.py`, `_content_store.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, `analytics_engine.py`, `_publishing_store.py`, `publishing_engine.py`, `pp_orchestrator/SKILL.md`, and `AGENTS.md` shall remain untouched.
4. All 101 existing tests in the `pytest` suite shall remain passing, 100% offline and deterministic.
