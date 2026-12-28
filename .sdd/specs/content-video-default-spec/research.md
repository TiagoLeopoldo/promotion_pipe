# Research & Design Decisions — `content-video-default-spec`

## Summary
- **Feature**: `content-video-default-spec`
- **Discovery Scope**: Extension (delta sobre a Feature 5 `content-production-pipeline`, Opção A aprovada)
- **Key Findings**:
  - `ContentStoreMixin` (`automation/core/_content_store.py`) persiste `content_pieces.payload_json` como JSON genérico, permitindo armazenar `production_mode` e `video_spec` sem alterar o esquema SQLite nem tocar `_content_store.py`.
  - `PublishingEngine` (`automation/core/publishing_engine.py`, linhas 102–128) valida apenas `status == "approved"` e `layer == "final_video"` para `reels_short`, confirmando compatibilidade total com `image_local_edit` sem `scene_clip`.
  - O teste legado `test_finops_retries_unblock_3_layers_sha256_and_export` cria um `reels_short` sem `production_mode` e registra `scene_clip` antes de `final_video`; a Camada 3 em `image_local_edit` deve exigir `scene_image` aprovada por cena e verificar SHA-256 de `scene_clip` apenas se existirem.

## Research Log

### Persistência e Exportação em `content_engine.py` e `_content_store.py`
- **Context**: Verificar se `production_mode` e `video_spec` exigem migração de banco ou alteração em `_content_store.py`.
- **Sources Consulted**: `automation/core/_content_store.py` (linhas 1–140), `automation/core/content_engine.py` (linhas 295–330 e 575–613).
- **Findings**: `create_content_piece_record` grava `enriched_payload` em `content_pieces.payload_json` e `get_content_piece` o retorna desserializado em `piece["payload"]`. `export_piece` inclui `piece` integralmente no JSON exportado.
- **Implications**: Zero alterações em `_content_store.py`; basta enriquecer `enriched_payload` em `content_engine.py` e adicionar as linhas correspondentes no Markdown de `export_piece`.

### Consumo pela Feature 6 (`publishing_engine.py`)
- **Context**: Confirmar que peças `reels_short` sem `scene_clip` (modo `image_local_edit`) são aceitas na publicação.
- **Sources Consulted**: `automation/core/publishing_engine.py` (linhas 102–128).
- **Findings**: O motor de publicação consulta `list_consumable_pieces` e verifica exclusivamente a presença de `final_video` aprovado entre as camadas de mídia.
- **Implications**: `publishing_engine.py` e `_publishing_store.py` permanecem intactos.

### Validação de Preço e Compatibilidade com Testes Legados
- **Context**: Garantir que o bloqueio de valores monetários explícitos em `reels_short` não quebre nenhum dos 101 testes existentes.
- **Sources Consulted**: `tests/test_content_engine.py`, `tests/test_cli_content.py`, `tests/test_content_store.py`, `tests/test_publishing_engine.py`.
- **Findings**: Todas as 6 ocorrências de `R$` nos testes estão em `approx_price_range` do `product_dossier`. Nenhuma ocorre em `overlays` ou `narrative_blocks`.
- **Implications**: Regex de bloqueio de preço explícito (`R$ <valor>`, `BRL <valor>`, `<valor> reais`) pode ser aplicada em `overlays` e `narrative_blocks` de `reels_short` sem impacto regressivo.

## Architecture Pattern Evaluation

| Option | Description | Strengths | Risks / Limitations | Notes |
|--------|-------------|-----------|---------------------|-------|
| **Opção A (Selecionada)** | Estender `automation/core/content_engine.py` diretamente | Mantém 29 arquivos no `manifest.sha256`; zero alterações em `_content_store.py` | Requer helpers bem isolados para manter legibilidade | Aprovada pelo operador |
| Opção B | Novo módulo `_video_spec.py` | Separação em arquivo próprio | Viola regra de não criar arquivos sob `automation/` | Descartada |

## Design Decisions

### Decision: Cópia profunda e validação estrita de `video_spec`
- **Context**: `payload["video_spec"]` permite sobrescrita parcial sem mutar `DEFAULT_VIDEO_SPEC` e com tipos arbitrários vindos de JSON externo.
- **Selected Approach**: Usar `copy.deepcopy(DEFAULT_VIDEO_SPEC)` por peça e helper recursivo que rejeita tipos inesperados (`ValidationError`), valida booleanos com `isinstance(v, bool)` e `lofi_volume_ratio` com `not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(v) and 0.0 < v <= 1.0`.
- **Rationale**: Evita `TypeError`/`AttributeError` em entradas malformadas e impede mutação acidental do padrão global entre chamadas.

### Decision: Regra da Camada 3 (`final_video`) por `production_mode`
- **Context**: `image_local_edit` não usa Google Flow (`scene_clip`), mas testes legados sem `production_mode` registram `scene_clip`.
- **Selected Approach**: Em `image_local_edit`, exigir `scene_image` aprovada (SHA-256 íntegro) por cena e verificar SHA-256 de `scene_clip` aprovados apenas se existirem; em `flow_clips_local_edit`, exigir `scene_clip` aprovado por cena.
- **Rationale**: Preserva 100% dos 101 testes existentes e habilita o fluxo de custo zero de Flow.

## Risks & Mitigations
- **Drift de manifesto SHA-256**: Regenerar `automation/manifest.sha256` ao final da implementação mantendo exatamente 29 arquivos.
- **Valores booleanos tratados como `int`/`float` em Python**: Checar `not isinstance(v, bool)` explicitamente na validação de `lofi_volume_ratio`.
