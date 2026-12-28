# Research & Design Decisions — Feature 6 (`scheduling-and-publishing`)

## Summary
- **Feature**: `scheduling-and-publishing`
- **Discovery Scope**: Extension (integração com `StateStore`, `SecurityGuard`, `ContentEngine`, `cli.py` e skills `pp_*`)
- **Key Findings**:
  - `ConnectorName` e `ProjectBinding` podem permanecer 100% intactos tratando `whatsapp` como `sensitive_write` guiado no `PublishingEngine` reutilizando `StateStore` (`load_binding`, `has_idempotency_key`, `append_audit_log`).
  - `editorial_and_goals.weekly_cadence` já segue o formato de dicionário `{canal: meta_semanal_int}` (ex.: `{"instagram": 5, "threads": 7, "facebook_cli": 3}`).
  - A arquitetura modular `_publishing_store.py` + `publishing_engine.py` espelha o padrão consolidado da Feature 5 (`_content_store.py` + `content_engine.py`), preservando os 95 testes existentes.

## Design Decisions

### Decision 1: WhatsApp sob `RN-SEC-05` sem alterar `ConnectorName`
- **Context**: `ConnectorName` em `contracts.py` contempla apenas conectores nativos (`cloudflare`, `instagram`, `facebook_cli`, `threads`). Adicionar `whatsapp` a `ConnectorName` exigiria alterar contratos base da Feature 1.
- **Selected Approach**: Manter `contracts.py` e `ProjectBinding` intocados. Para `whatsapp`, o `PublishingEngine` executa validação determinística equivalente a `SENSITIVE_WRITE`: bloqueio em `existing_readonly`, exigência de `hitl_approved=True`, `evidence_ids` não vazios (peça + SHA-256 de mídia quando aplicável), verificação de unicidade de `idempotency_key` contra `external_actions` e `publishing_queue`, e registro imutável em `audit_log`.
- **Trade-offs**: Regressão zero em `test_contracts_and_config.py` e `test_security_guard.py`, mantendo governança `RN-SEC-05` integral.

### Decision 2: Política de Cadência Semanal (`weekly_cadence`)
- **Context**: `editorial_and_goals.weekly_cadence` armazena metas numéricas por canal (ex.: `{"instagram": 5, "threads": 7, "facebook_cli": 3}`).
- **Selected Approach**: No `publish-schedule`, contabilizar slots ativos (`scheduled`, `planned`, `published`, `manual_confirmed`) na mesma semana ISO (`%G-W%V` em `America/Sao_Paulo`) para o canal alvo. Se exceder a meta, retornar `cadence_warning` estruturado no payload sem bloquear por padrão, permitindo `--strict-cadence` para bloqueio explícito quando desejado.

### Decision 3: Conectores Nativos e `command_hint`
- **Context**: `muse-runtime.md` define `/opt/hatch/bin/instagram-cli` (exige `--account-id`, suporta `post-feed`, `post-story`, `--publish-at`), `/opt/hatch/bin/facebook-cli` (agendamento 10 min a 29 dias para Página) e `/opt/hatch/bin/threads-cli` (exige `--account-id`, sem agendamento nativo).
- **Selected Approach**: Gerar `command_hint` determinístico parametrizado por canal, `account_id`, caminhos confinados de mídia, legenda/texto e `scheduled_at` (quando suportado nativamente), nunca executando `/opt/hatch/bin/*` diretamente no core ou no `pytest`.
