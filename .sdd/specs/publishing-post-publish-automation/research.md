# Log de Pesquisa e Decisões — `publishing-post-publish-automation`

## Resumo
- **Feature**: `publishing-post-publish-automation`
- **Escopo de Descoberta**: Extensão (*Light Discovery* sobre `content_engine.py`, `publishing_engine.py`, `_publishing_store.py`, `cli.py`, skills e testes).
- **Principais Achados**:
  - `content_pieces.payload_json` e `publishing_queue.plan_json` / `evidence_json` já suportam dicionários JSON arbitrários sem alteração em `_content_store.py`, `_publishing_store.py` ou no schema SQLite de `business.db`.
  - A suíte atual possui 107 testes verdes (`107 passed in 13.40s`); apenas `test_cli_reels_short_video_spec_and_export` em `tests/test_cli_content.py` usa CTA de palavra-chave sem contrato `comment_automation`.
  - `automation/manifest.sha256` registra exatamente 29 arquivos e deve permanecer com 29 arquivos.

## Avaliação de Padrões Arquiteturais

| Opção | Descrição | Pontos Fortes | Riscos / Limitações | Notas |
|---|---|---|---|---|
| Opção A / C (Selecionada) | Estender `content_engine.py`, `publishing_engine.py` e `cli.py` sem novos arquivos em `automation/` | Mantém 29 arquivos no manifesto; zero migração SQLite; reutiliza `ValidationError` e `audit_log` | Requer funções auxiliares bem isoladas para evitar crescimento excessivo dos motores | Aprovada pelo operador |
| Opção B (Descartada) | Criar novo módulo em `automation/core/` | Isolamento físico de arquivo | Viola a regra obrigatória de não criar arquivos sob `automation/` | Incompatível com manifesto de 29 arquivos |

## Decisões de Design

### Decisão 1: Schema canônico de `comment_automation` em `payload_json`
- **Contexto**: Necessidade de validar o contrato de automação comentário → DM na criação, aprovação e agendamento de `reels_short` sem alterar `_content_store.py`.
- **Abordagem Selecionada**: Armazenar `comment_automation` diretamente no `payload` de `reels_short` (persistido em `payload_json`).
- **Trade-offs**: Zero migração de banco e compatibilidade imediata com `export_piece` e `PublishingEngine`; exige revalidação no `schedule_publication` para cobrir peças legadas aprovadas antes desta evolução.

### Decisão 2: Sub-estados e alertas em `evidence_json` + retorno CLI + exportações
- **Contexto**: `publish-confirm` precisa registrar `automation_status` e `native_ai_label_status` independentemente do status principal `published`, sem alterar `_publishing_store.py`.
- **Abordagem Selecionada**: Persistir `automation_status`, `native_ai_label_status` e `alerts` dentro de `evidence_json` (além de expô-los no retorno da CLI, no `audit_log` e nas exportações `calendar.json`/`calendar.md`), aceitando flags CLI opcionais ou chaves dentro de `--evidence-json`/`--evidence-file` com detecção de conflito.
- **Trade-offs**: Mantém `_publishing_store.py` e o schema de `business.db` 100% intactos e preserva retrocompatibilidade para chamadas legadas com fallback seguro.

## Riscos e Mitigações
- **Falso positivo na detecção de CTA por palavra-chave**: Mitigado exigindo combinação de verbo/intenção de comentário com promessa de envio de link ou DM (preservando CTAs genéricos como `"comente o que achou"`).
- **Regressão em teste existente (`test_cli_reels_short_video_spec_and_export`)**: Mitigado atualizando o payload do teste para incluir um contrato `comment_automation` válido, mantendo o CTA existente.
