# Registro de Pesquisa e Decisões de Design — `strategy-and-brand`

## Resumo
- **Feature**: `strategy-and-brand`
- **Escopo de Descoberta**: Extensão sobre a Feature 1 (`core-security-foundation`), adotando a **Opção C (Híbrida)** aprovada no `gap-analysis.md`.
- **Principais Descobertas**:
  - É possível calcular contraste WCAG 2.1 e extrair dimensões de imagens PNG, JPEG e WEBP com 100% de precisão usando apenas `struct` e `math` da Python 3.12 Standard Library.
  - DBs criados pela Feature 1 podem ser atualizados sem migração destrutiva executando `CREATE TABLE IF NOT EXISTS` idempotente antes de acessar `strategy_dimensions` ou `visual_assets`.
  - A transição `existing_readonly -> existing_active` exige coordenação entre arquivo (`config.json`) e banco (`business.db`) com rollback determinístico se o commit SQLite falhar.

## Decisões de Design

### Decisão: Parser Binário de Dimensões de Imagem em Stdlib Pura (`media_inspect.py`)
- **Contexto**: Evitar Pillow/PIL no runtime da VM mantendo validação determinística de `logo`, `profile_picture`, `facebook_cover` e `link_page_banner`.
- **Abordagem Selecionada**: Leitura binária direta via `struct`:
  - **PNG**: assinatura `\x89PNG\r\n\x1a\n` + chunk `IHDR` (offset 16..24, `>II` big-endian).
  - **JPEG**: assinatura `\xff\xd8` + varredura de marcadores `0xFF` até `SOF0` (`0xC0`) / `SOF2` (`0xC2`) (altura e largura `>HH` após precisão).
  - **WEBP**: assinatura `RIFF....WEBP` + subchunks `VP8 ` (lossy), `VP8L` (lossless) ou `VP8X` (extended).
- **Trade-offs**: Cobre os 3 formatos web padrão sem dependências externas; formatos não suportados são rejeitados deterministicamente.

### Decisão: Consistência Atômica `config.json` ↔ `business.db` na Transição de Modo
- **Contexto**: `existing_readonly -> existing_active` altera tanto `config.json` quanto `project_metadata` e `audit_log`.
- **Abordagem Selecionada**: Validar pré-condições (`mode == existing_readonly`, `existing_account_audit` em `approved`, `operator_confirmed=True`), gravar `config.json` via arquivo temporário + `os.replace`, executar `UPDATE project_metadata` + `INSERT audit_log` em transação SQLite única e restaurar o conteúdo anterior de `config.json` em caso de exceção no SQLite.
