# Requirements Document

## Introduction
A Feature 5 (`content-production-pipeline`) implementa a esteira determinística de produção de conteúdo e vídeo de alta conversão para marketing de afiliados no `promotion_pipe`. O sistema conecta os artefatos estratégicos aprovados da Feature 2 e a URL da página de links da Feature 3 ao cadastro factual de produtos (`product_dossier`), à geração e validação de roteiros, legendas e artes/overlays (`content_piece`), ao controle de orçamento de retentativas (*keyframe-first* + FinOps), ao portão de integridade de mídia em 3 camadas no `business.db`, à máquina de estados com portão humano (HITL) e à exportação determinística para consumo futuro pela Feature 6, além da skill especialista `pp_content_production`.

## Requirements

### Requirement 1: Portão de Pré-Condições e Coerência de Funil (Message Match)
**Objective:** As an operator, I want content production to consume only approved brand/strategy artifacts and validate funnel coherence, so that no piece is created with unapproved drafts or broken conversion messaging.

#### Acceptance Criteria
1. When a product dossier or content piece creation is requested for a project, the Content Production Pipeline shall load exclusively `latest_approved` versions of `business_core`, `audience_profile`, `voice_and_compliance`, and `brand_identity` from `business.db`.
2. If any of `business_core`, `audience_profile`, `voice_and_compliance`, or `brand_identity` lacks an `approved` record in `business.db`, then the Content Production Pipeline shall block the operation with an explicit precondition error and never consume `draft` or `rejected` versions.
3. When validating funnel coherence (*message match*) for a `content_piece`, the Content Production Pipeline shall verify alignment between the piece CTA, the approved profile bio from `brand_identity`, and the published links page URL from Feature 3 when available in `business.db`.
4. If the piece CTA or funnel reference contradicts the approved `brand_identity` bio or an unavailable/unapproved link reference when strict funnel validation is requested, then the Content Production Pipeline shall report the *message match* inconsistency and block approval.

### Requirement 2: Dossiê Factual de Produto (`product_dossier`)
**Objective:** As an operator, I want a verified factual product dossier persisted before any script is created, so that scripts and AI media prompts never hallucinate specifications, prices, or affiliate links.

#### Acceptance Criteria
1. When registering a `product_dossier`, the Content Production Pipeline shall require and persist in `business.db` the exact product name/model, verifiable technical specifications, real physical characteristics (color, form factor, dimensions/ports/buttons), approximate price range without fixed-price promises, at least one honest limitation with a practical usage tip, and an affiliate URL validated with strict HTTPS rules (`scheme == "https"`, non-empty `netloc`, no `@` in `netloc`, and no whitespace or control characters `\r`, `\n`, `\t`).
2. If an affiliate URL fails the strict HTTPS validation (`scheme == "https"`, non-empty `netloc`, no `@` in `netloc`, no whitespace or control characters `\r`, `\n`, `\t`) or if required factual fields (including at least one honest limitation and practical tip) are missing or empty, then the Content Production Pipeline shall reject the `product_dossier` registration.
3. If the approximate price field promises an exact fixed price or violates the non-fixed-price rule, then the Content Production Pipeline shall reject the `product_dossier` registration.
4. If a user attempts to create a product `content_piece` without a valid persisted `product_dossier` in `business.db`, then the Content Production Pipeline shall block script creation.

### Requirement 3: Motor de Roteiro, Legenda e Artes de Alta Conversão (`content_piece`)
**Objective:** As an operator, I want deterministic validation of scripts, captions, audio direction, and modern overlays across supported formats, so that every content piece meets conversion, Portuguese pacing, WCAG, and CONAR/AI compliance rules.

#### Acceptance Criteria
1. The Content Production Pipeline shall support the content formats `reels_short`, `carousel`, and `threads_post`.
2. Where the format is `reels_short`, the Content Production Pipeline shall require all 6 mandatory narrative blocks: (1) visual hook `0–3s`, (2) product + value anchoring, (3) real physical demonstration in use, (4) specifications translated into user benefit, (5) honesty/real limitation + emotional tone, and (6) realistic verdict + consultative CTA.
3. When validating a `reels_short` script, the Content Production Pipeline shall require `target_duration_sec > 0` (preventing division by zero), calculate estimated PT-BR narration pace (`PPM = word_count / (target_duration_sec / 60)`), and verify it falls within the custom range from `voice_and_compliance` or the default range `120–165 PPM` when no custom range is defined, alongside audio/soundtrack direction and mandatory CONAR/AI disclosure.
4. When validating any `content_piece`, the Content Production Pipeline shall scan script beats, overlays, and captions against `audience_profile.cliches_banir` and block the piece if any banned cliché is detected.
5. When validating overlay/art specifications for a `content_piece`, the Content Production Pipeline shall enforce short texts (`<= 7` words per beat), alignment with the approved WCAG palette from `brand_identity`, adherence to `9:16` safe zones, and strict separation between overlay specs and generative video prompts.
6. When validating the posting caption (*legenda*) per channel, the Content Production Pipeline shall require a first-line micro-hook, niche SEO keywords, a low-friction CTA, zero banned clichés, and mandatory CONAR disclosure.

### Requirement 4: Fluxo Keyframe-First e FinOps de Retentativas
**Objective:** As an operator, I want scene storyboards anchored in real product physical descriptions with a strict retry budget per scene, so that AI generation avoids hallucinations and infinite cost loops.

#### Acceptance Criteria
1. When generating or registering a scene storyboard for a `reels_short`, the Content Production Pipeline shall require each scene to reference at least one physical anchor from the `product_dossier` and declare `referenced_specs` as a strict subset of the specification keys/values registered in the `product_dossier`, deterministically rejecting any invented or unverified specifications.
2. When a scene media asset is rejected, the Content Production Pipeline shall increment the scene retry counter in `business.db` and enforce the configurable ceiling `max_retries_per_scene` (default `2`).
3. If a scene reaches `max_retries_per_scene` rejections, then the Content Production Pipeline shall automatically pause/block that scene for human decision rather than allowing further automated retries; the operator may explicitly unblock the scene only with human confirmation and a mandatory reason recorded in `audit_log`.

### Requirement 5: Portão de Integridade de Mídia em 3 Camadas
**Objective:** As an operator, I want cryptographic and structural verification across keyframe images, scene clips, and the final video, so that only authentic, uncorrupted, and spec-compliant media enters approval.

#### Acceptance Criteria
1. When registering Layer 1 (`scene_image` or `overlay_art`), the Content Production Pipeline shall verify the file path is confined inside `workspaces/<project_slug>/`, inspect binary format and dimensions (e.g., `9:16`) via `media_inspect.py`, compute and persist the on-disk SHA-256 hash, and require the product fidelity checklist in `business.db` and `audit_log`.
2. When registering Layer 2 (`scene_clip`), the Content Production Pipeline shall verify that the scene's Layer 1 keyframe is already `approved`, validate clip duration within script tolerance via `media_inspect.py`, persist the on-disk SHA-256 hash, and require the real-use/artifact-free checklist in `business.db` and `audit_log`.
3. When registering Layer 3 (`final_video`), the Content Production Pipeline shall verify that all referenced scene clips and overlay arts are `approved` with intact on-disk SHA-256 hashes, validate the final video's on-disk SHA-256 hash, total duration versus script PPM, `9:16` safe zones, and CONAR/AI disclosure in `business.db` and `audit_log`.
4. If any media file is located outside the confined project workspace, fails binary inspection, or exhibits a SHA-256 mismatch on disk, then the Content Production Pipeline shall reject the registration or transition and record the failure in `audit_log`.

### Requirement 6: Máquina de Estados, Portão Humano e Exportação Determinística
**Objective:** As an operator, I want an explicit human approval state machine and deterministic production package export, so that Feature 6 only consumes fully approved and verified content.

#### Acceptance Criteria
1. The Content Production Pipeline shall enforce the `content_piece` state machine `draft -> approved | rejected` and `rejected -> draft` for revision, requiring a non-empty `--reason` whenever transitioning to `rejected`.
2. Where the `content_piece` format is `reels_short`, the Content Production Pipeline shall block transition to `approved` unless Layer 3 (`final_video`) is registered, intact on disk, and `approved`.
3. While a `content_piece` is in any state other than `approved`, the Content Production Pipeline shall prevent it from being exposed as consumable by downstream publishing (Feature 6).
4. When exporting a `content_piece` production package, the Content Production Pipeline shall generate deterministic JSON and Markdown artifacts confined to `workspaces/<project_slug>/exports/content/`.

### Requirement 7: Interface CLI, Segurança e Conformidade Arquitetural
**Objective:** As a developer and operator, I want all CLI subcommands to enforce integrity and security invariants with clear help examples and zero external core dependencies, so that the Meta Muse runtime remains deterministic and hardened.

#### Acceptance Criteria
1. When any new Content Production CLI subcommand is invoked, the CLI shall execute the `verify-integrity` gate (`RN-SEC-01`) before running operations and enforce invariants `RN-SEC-01` through `RN-SEC-06`.
2. The CLI shall provide explicit literal examples in `--help` for all new JSON and file-path flags.
3. The `automation/core/` package shall remain 100% Python 3.12 Standard Library with zero third-party imports (verified by static `ast` test) and zero placeholders under `automation/`.
4. The automated `pytest` suite shall remain 100% offline and deterministic (zero real network calls, real media generation, or `/opt/hatch/bin/*` invocations) with zero regressions across the 84 existing tests.

### Requirement 8: Skill Especialista (`pp_content_production`) e Roteamento
**Objective:** As an operator using Meta Muse, I want a dedicated specialist skill with the creative/photography/motion triad and standardized CLI commands, so that the orchestrator routes content production tasks accurately.

#### Acceptance Criteria
1. The repository shall include `automation/skills/pp_content_production/skill.yaml` with `name: pp_content_production`, `category: "Work and knowledge"`, and `include_in_prompt: false`.
2. The `automation/skills/pp_content_production/SKILL.md` file shall incorporate the professional triad (Direct-Response Creative Director + Product Photography Director + Editorial Motion Designer), the end-to-end conversion rubric (video, audio, overlay, caption, and profile/funnel coherence), and standardized CLI commands (`cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`).
3. The `automation/skills/pp_orchestrator/SKILL.md` file shall include minimal routing instructions directing content production requests to `pp_content_production` after `validate-skill-access`.
