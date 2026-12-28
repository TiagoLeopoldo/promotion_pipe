# Research & Design Decisions — `content-production-pipeline`

## Summary
- **Feature**: `content-production-pipeline` (Feature 5)
- **Discovery Scope**: Extension (Arquitetura em Dois Planos existente)
- **Key Findings**:
  1. `strategy_engine.py` já persiste `latest_approved` para `business_core`, `audience_profile` (`language_dictionary.cliches_banir`), `voice_and_compliance` (`narration_ppm`, `compliance.*`) e `brand_identity` (`instagram_bio`, `threads_bio`, `facebook_description`, `palette`).
  2. `state_store.py` já possui `get_published_endpoint` (Feature 3), `resolve_confined_path` e `audit_log`, permitindo estender `business.db` sem criar um segundo banco.
  3. `media_inspect.py` já realiza inspeção binária 100% stdlib de `PNG`/`JPEG`/`WEBP`; a extensão para `MP4`/`MOV` (`ftyp` + `moov/mvhd`) e `WEBM` (EBML `0x1A45DFA3` + `Segment/Info`) garante testes offline determinísticos sem depender de `ffprobe`.

## Research Log

### 1. Inspeção Binária de Vídeo em Python 3.12 Stdlib (`MP4`/`MOV` e `WEBM`)
- **Context**: A suíte `pytest` deve ser 100% offline e determinística, sem invocar `ffprobe` ou binários externos, enquanto `automation/core/` é estritamente Python Standard Library (`ast` gate).
- **Sources Consulted**: `automation/core/media_inspect.py`, especificações ISO BMFF (ISOBMFF `ftyp`/`moov`/`mvhd`) e Matroska/WebM EBML.
- **Findings**:
  - **MP4 / MOV (ISO BMFF)**: Contêineres iniciam com box `ftyp` (4 bytes tamanho + `b"ftyp"`). O box `moov` contém `mvhd`: versão `0` usa `timescale` (uint32) e `duration` (uint32) em 32 bits; versão `1` usa `timescale` (uint32) e `duration` (uint64) em 64 bits. `duration_sec = duration / timescale`.
  - **WEBM (EBML)**: Inicia com `0x1A45DFA3`. Dentro de `Segment` (`0x18538067`) -> `Info` (`0x1549A966`), `TimestampScale` (`0x2AD7B1`, padrão `1_000_000` ns) e `Duration` (`0x4489`, float32 ou float64 big-endian) determinam `duration_sec = (duration * timestamp_scale) / 1_000_000_000`.
- **Implications**: `media_inspect.py` pode inspecionar imagens (`PNG`/`JPEG`/`WEBP`) e vídeos (`MP4`/`MOV`/`WEBM`) usando apenas `struct`, permitindo gerar cabeçalhos binários mínimos válidos nos testes em `tmp_path`.

### 2. Contratos de Pré-Condições e Message Match (Features 2 e 3)
- **Context**: Requisito 1 exige consumo exclusivo de `latest_approved` da Feature 2 e validação de *message match* com bio e URL da página de links da Feature 3.
- **Sources Consulted**: `automation/core/strategy_engine.py`, `automation/core/state_store.py`.
- **Findings**:
  - `StateStore.get_dimension_versions(slug, dim)["latest_approved"]` retorna `None` quando não há versão aprovada.
  - `StateStore.get_published_endpoint(slug, "cloudflare_pages")` retorna o registro publicado da Feature 3 (quando disponível).
- **Implications**: O portão de pré-condições pode validar as 4 dimensões obrigatórias em tempo O(1) por dimensão e verificar coerência entre CTA da peça, bio aprovada e URL da página de links.

## Design Decisions

### Decision 1: Abordagem Híbrida (`content_engine.py` + extensões incrementais)
- **Context**: Escolher entre estender `strategy_engine.py`, isolar tudo em novo store ou adotar abordagem híbrida.
- **Selected Approach**: Criar `automation/core/content_engine.py` (`ContentProductionEngine(store, guard)`) e estender incrementalmente `state_store.py` (ou mixin `_content_store.py`), `media_inspect.py` e `cli.py`, mantendo intactos `strategy_engine.py`, `infra_channels_engine.py`, `analytics_engine.py`, `config.py` e `security_guard.py`.
- **Rationale**: Preserva separação de responsabilidades, reutiliza `StateStore`, `SecurityGuard` e `wcag_contrast_ratio` e zera risco de regressão nos 84 testes existentes.

### Decision 2: Subcomandos CLI Padronizados sob `verify-integrity`
- **Context**: Expor o ciclo completo de produto, peça, mídia em 3 camadas, FinOps e exportação na CLI.
- **Selected Approach**: 7 subcomandos dedicados (`content-product-save`, `content-piece-create`, `content-media-register`, `content-media-review`, `content-scene-unblock`, `content-piece-transition`, `content-piece-export`), todos executando `verify-integrity` no `_dispatch` e exibindo exemplos literais no `--help`.

## Risks & Mitigations
- **Risco**: `state_store.py` crescer além de ~1.800 linhas e perder legibilidade.
  - **Mitigação**: Avaliar mixin interno `automation/core/_content_store.py` herdado por `StateStore` (ou seção delimitada em `state_store.py`), mantendo conexões SQLite fechadas via `with self._connect(...)`.
- **Risco**: Esqueçer de atualizar `automation/manifest.sha256` ao adicionar novos arquivos.
  - **Mitigação**: Incluir regeneração de `manifest.sha256` (`build-manifest`) e verificação via `test_integrity.py` como etapa explícita de validação.
