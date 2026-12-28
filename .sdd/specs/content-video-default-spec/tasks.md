# Plano de Implementação (TDD) — `content-video-default-spec`

- [x] 1. Escrever testes TDD no motor de conteúdo (`tests/test_content_engine.py`) antes de alterar o código
  - Confirmar os nomes reais dos campos de overlay (`overlays[i]["text"]`) e de `narrative_blocks` (`MANDATORY_REELS_BLOCKS`) em `automation/core/content_engine.py`.
  - Cobrir atribuição padrão de `production_mode = "image_local_edit"` e aplicação automática de `DEFAULT_VIDEO_SPEC` sem mutação do padrão global após sobrescrita parcial válida.
  - Cobrir aceitação de `flow_clips_local_edit` e rejeição de qualquer `production_mode` inválido.
  - Cobrir rejeição de tipos inválidos em `video_spec` (`bool` em `lofi_volume_ratio`, `NaN`/`inf`, subseção não-`dict`, chave desconhecida e lista com item vazio ou não-string).
  - Cobrir rejeição de violações das travas obrigatórias (`allow_price_in_video=True`, `lateral_slide_enabled=True`, `require_publi_first_screen=False`, `require_ai_disclosure_badge=False`, `subtitle_bg_enabled=True`, `lofi_volume_ratio <= 0.0` ou `> 1.0`).
  - Cobrir bloqueio de valores monetários explícitos (`R$ 99,90`, `BRL 100`, `50 reais`) em overlays e roteiro falado de `reels_short`, permitindo `"confira o preço atualizado no anúncio"` e `"1 foto real"`.
  - Cobrir Camada 3 (`final_video`) em `image_local_edit` sem `scene_clip` (somente `scene_image` aprovada) vs. `flow_clips_local_edit` exigindo `scene_clip` aprovado, preservando `test_finops_retries_unblock_3_layers_sha256_and_export`.
  - Cobrir exposição de `production_mode` e `video_spec` em `export_piece` (JSON e Markdown), incluindo fallback para peça `reels_short` legada sem esses campos persistidos.
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 2.1, 2.2, 2.3, 2.4, 3.1, 3.2, 3.3, 4.1, 4.2, 4.3, 5.1, 5.2, 5.3, 6.1, 6.2, 6.3, 7.1, 7.2, 7.3_

- [x] 2. Implementar especificação padrão, validação e modos de vídeo em `automation/core/content_engine.py`
- [x] 2.1 Definir constantes, `DEFAULT_VIDEO_SPEC` e validação estrita de merge e travas
  - Definir `VALID_PRODUCTION_MODES`, `DEFAULT_VIDEO_PRODUCTION_MODE = "image_local_edit"` e `DEFAULT_VIDEO_SPEC` genérico (sem nomes de marcas ou perfis específicos), usando apenas biblioteca padrão Python 3.12 (`copy`, `math`, `re`).
  - Implementar resolução de `video_spec` com `copy.deepcopy`, validação estrita de tipos (rejeitando subseções não-`dict`, chaves desconhecidas, `bool` em campos numéricos, `NaN`/`inf` e listas vazias ou com itens vazios/não-string) e validação das travas obrigatórias (`allow_price_in_video=False`, `lateral_slide_enabled=False`, `require_publi_first_screen=True`, `require_ai_disclosure_badge=True`, `subtitle_bg_enabled=False`, `0.0 < lofi_volume_ratio <= 1.0`).
  - _Requirements: 1.1, 1.2, 2.1, 2.2, 2.4, 3.1, 3.2, 4.1, 4.2, 4.3, 5.1, 5.2, 5.3, 6.1, 6.2, 6.3, 7.1, 7.2, 7.3, 9.1_

- [x] 2.2 Integrar `production_mode`, bloqueio de preço explícito, regra da Camada 3 e exportação JSON/Markdown
  - Validar `production_mode` e bloquear valores monetários explícitos (`R$\s*\d`, `\bBRL\s*\d`, `\d+(?:[.,]\d+)?\s*reais\b`) nos textos reais de `overlays` e `narrative_blocks` de `reels_short`, mantendo `approx_price_range` restrito ao `product_dossier` e evitando falso positivo em `"1 foto real"`.
  - Persistir `production_mode` e `video_spec` em `enriched_payload` na criação de `reels_short` (sem alterar `_content_store.py`).
  - Atualizar a validação da Camada 3 (`final_video`) em `register_media_layer` para exigir `scene_image` aprovada (e verificar SHA-256 de `scene_clip` se existir) em `image_local_edit`, mantendo `scene_clip` obrigatório em `flow_clips_local_edit`.
  - Atualizar `export_piece` para expor `production_mode` e `video_spec` no JSON (`bundle["video_production"]`) e no Markdown exportado, aplicando fallback `image_local_edit` + `copy.deepcopy(DEFAULT_VIDEO_SPEC)` para peças `reels_short` legadas sem esses campos.
  - _Requirements: 1.2, 1.3, 1.4, 1.5, 1.6, 2.3, 3.3, 9.1, 9.3, 9.4_

- [x] 3. Adicionar teste TDD de fluxo CLI para `reels_short` em `tests/test_cli_content.py`
  - Testar criação e exportação via CLI de peça `reels_short` em `image_local_edit` com `video_spec` parcial válido, verificando `production_mode` e `video_spec` no JSON e Markdown gerados em `tmp_path`.
  - _Requirements: 1.2, 2.2, 2.3, 9.4_

- [x] 4. Alinhar skill `pp_content_production` e documentação acessível no `README.md`
- [x] 4.1 (P) Atualizar `automation/skills/pp_content_production/SKILL.md`
  - Documentar os dois modos (`image_local_edit` como padrão com custo zero de Google Flow vs. `flow_clips_local_edit` opcional), o resumo de `DEFAULT_VIDEO_SPEC` e a nota explícita de que todo parâmetro é genérico e editável por peça ou projeto, sem nomes de marcas/perfis específicos e sem placeholders.
  - _Requirements: 8.1, 9.1_

- [x] 4.2 (P) Atualizar `README.md` com guia acessível da esteira de vídeo
  - Adicionar seção para usuários não técnicos explicando os 2 modos de produção de vídeo (`image_local_edit` padrão vs. `flow_clips_local_edit` opcional), os parâmetros padronizados, exemplos curtos de pedidos/ajustes no chat e o lembrete de ressincronizar `pp_content_production` em `~/workspace/custom-skills/` e rodar `verify-integrity` após atualizar o repositório na VM.
  - _Requirements: 8.2_

- [x] 5. Executar portões finais de integridade, qualidade e regressão completa
  - Regenerar `automation/manifest.sha256` via `build-manifest` e validar via `verify-integrity` confirmando exatamente **29** arquivos rastreados (nenhum arquivo novo sob `automation/`).
  - Confirmar que os arquivos protegidos (`contracts.py`, `config.py`, `security_guard.py`, `state_store.py`, `_content_store.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, `analytics_engine.py`, `_publishing_store.py`, `publishing_engine.py`, `pp_orchestrator/SKILL.md`, `AGENTS.md`) permaneceram intactos.
  - Executar `.venv/bin/python -m pytest -q` confirmando todos os 101 testes existentes e os novos testes verdes (100% offline/determinístico), incluindo `tests/test_quality_gates.py` e `tests/test_skills_conformity.py`.
  - _Requirements: 9.1, 9.2, 9.3, 9.4_
