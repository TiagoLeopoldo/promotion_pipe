# Implementation Plan — `scheduling-and-publishing`

- [x] 1. Persistência SQLite confinada da fila de publicação (TDD)
- [x] 1.1 Escrever testes unitários e implementar `_PublishingStore` para `publishing_queue` em `business.db`
  - Criar testes isolados em `tmp_path` (`tests/test_publishing_store.py`) com fechamento explícito de conexões SQLite (`contextlib.closing` ou `try/finally: conn.close()`), validando criação da tabela `publishing_queue`, inserção, consulta por `queue_id`, listagem por janela temporal/canal/conta e atualização transacional de status, `plan_json`, `evidence_json`, `failure_reason` e `idempotency_key`.
  - Testar também detecção de `idempotency_key` já utilizada tanto em `external_actions` quanto em `publishing_queue`.
  - Implementar `automation/core/_publishing_store.py` em Python 3.12 Standard Library pura compondo `StateStore` (`_db_path`, `_connect`, `append_audit_log`), sem alterar `state_store.py` nem `contracts.py`.
  - _Requirements: 1.1, 2.4, 2.6, 5.1, 5.3, 7.3, 7.4_

- [x] 2. Portão de peças aprovadas, integridade de mídia e calendário editorial (TDD)
- [x] 2.1 Escrever testes e implementar portão `list_consumable_pieces` e recomputação de SHA-256 em disco
  - Em `tests/test_publishing_engine.py` (100% offline em `tmp_path` com conexões SQLite fechadas explicitamente), testar que `schedule_publication` aceita exclusivamente peças `approved` expostas por `ContentEngine.list_consumable_pieces` e bloqueia peças em `draft`, `rejected` ou inexistentes.
  - Testar recomputação obrigatória do SHA-256 em disco de toda mídia referenciada (`final_video` de `reels_short` ou camadas `approved` anexadas) tanto no agendamento (`schedule_publication`) quanto na geração do plano (`generate_publish_plan`), bloqueando imediatamente e gravando evento em `audit_log` quando houver arquivo ausente, fora do workspace confinado ou com hash adulterado.
  - Implementar `_verify_piece_media_on_disk` e o portão inicial de `schedule_publication` em `automation/core/publishing_engine.py`.
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 7.3, 7.4_

- [x] 2.2 Escrever testes e implementar fuso `America/Sao_Paulo`, compatibilidade canal × formato, anticolisão e `weekly_cadence`
  - Testar validação estrita de `scheduled_at` em ISO-8601 no fuso `America/Sao_Paulo` (`-03:00` via `datetime.fromisoformat` + `zoneinfo.ZoneInfo("America/Sao_Paulo")`), rejeitando strings sem timezone, formatos inválidos ou offsets divergentes (ex.: UTC `+00:00`).
  - Testar matriz `CHANNEL_FORMAT_MATRIX` bloqueando combinações inválidas entre `content_format` (`reels_short`, `carousel`, `threads_post`) e `channel` (`instagram`, `facebook_cli`, `threads`, `whatsapp`).
  - Testar janela mínima de anticolisão configurável (padrão `15` minutos) por `(project_slug, channel, target_account_id)` contra slots ativos (`scheduled` e `planned`), permitindo agendamento fora da janela ou em outra conta/canal.
  - Testar avaliação de `weekly_cadence` de `editorial_and_goals` na mesma semana ISO: emitir `cadence_warning` estruturado ao exceder a meta sem bloquear por padrão, e bloquear explicitamente quando `strict_cadence=True`.
  - Implementar `_parse_sao_paulo_iso`, `_check_anti_collision`, `_evaluate_weekly_cadence` e completar `schedule_publication` em `automation/core/publishing_engine.py`.
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 7.3, 7.4_

- [x] 3. Planos `sensitive_write` HITL, máquina de estados, confirmação e exportação (TDD)
- [x] 3.1 Escrever testes e implementar planos HITL para conectores nativos (`instagram`, `facebook_cli`, `threads`) e WhatsApp Web
  - Testar geração de plano para `instagram`, `facebook_cli` e `threads` via `SecurityGuard.validate_external_action` (`ActionClass.SENSITIVE_WRITE`), validando `RN-SEC-04` (`ProjectBinding`), `RN-SEC-05` (`idempotency_key` inédita, `evidence_ids` da peça + SHA-256, `hitl_approved=True`), bloqueio em `existing_readonly`, transição `scheduled -> planned` e geração determinística de `command_hint` para `/opt/hatch/bin/{instagram-cli,facebook-cli,threads-cli}` sem invocação real de binários.
  - Testar geração de plano para `whatsapp` como `sensitive_write` guiado: bloqueio em `existing_readonly`, exigência de `hitl_approved=True`, `evidence_ids` não vazios, `idempotency_key` inédita, `recipient` ou `group_name` obrigatório, pacote determinístico de execução no WhatsApp Web (mensagem formatada, link HTTPS validado, mídia confinada + SHA-256, passos no navegador) e instrução explícita de fallback para `manual_confirmed`.
  - Implementar `generate_publish_plan` e seus builders em `automation/core/publishing_engine.py`.
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 4.1, 4.2, 4.3, 7.3, 7.4_

- [x] 3.2 Escrever testes e implementar `publish-confirm`, reagendamento/cancelamento, `audit_log` e exportação
  - Testar `confirm_publication` (`planned -> published | manual_confirmed | failed`), exigindo evidências (ID/URL/comprovante) para `published` e `manual_confirmed`, exigindo `--reason` para `failed`, e bloqueando confirmação fora do estado `planned`.
  - Testar `cancel_publication` (`scheduled | planned -> canceled` com motivo obrigatório) e `reschedule_publication` (`failed | canceled -> scheduled` validando fuso e anticolisão), garantindo explicitamente que a `idempotency_key` utilizada no plano anterior **permanece bloqueada contra reuso** (exigindo nova `idempotency_key` inédita no próximo `publish-plan`).
  - Testar registro *append-only* em `audit_log` para todas as transições e exportação determinística (`calendar.json` e `calendar.md`) confinada em `workspaces/<project_slug>/exports/publishing/`.
  - Implementar `confirm_publication`, `cancel_publication`, `reschedule_publication` e `export_publishing_calendar` em `automation/core/publishing_engine.py`.
  - _Requirements: 2.6, 5.1, 5.2, 5.3, 6.1, 6.2, 7.3, 7.4_

- [x] 4. Subcomandos CLI atrás de `verify-integrity` com exemplos literais no `--help` (TDD)
- [x] 4.1 Escrever testes ponta a ponta da CLI e integrar os 6 subcomandos em `cli.py`
  - Criar `tests/test_cli_publishing.py` executando o fluxo completo via `cli.main` em `tmp_path` (`--root-dir`): `publish-schedule` -> `publish-plan` -> `publish-confirm` -> `publish-export`, além de `publish-cancel` e `publish-reschedule` (validando rejeição de `idempotency_key` repetida após reagendamento), falha imediata quando `verify-integrity` (`RN-SEC-01`) detectar adulteração e verificação de exemplos literais no `--help` para todas as novas flags JSON e de caminho.
  - Registrar `publish-schedule`, `publish-plan`, `publish-confirm`, `publish-reschedule`, `publish-cancel` e `publish-export` em `automation/core/cli.py`.
  - _Requirements: 7.1, 7.2, 7.3, 7.4_

- [x] 5. Skill `pp_publishing`, roteamento no `pp_orchestrator`, manifesto e portões finais
- [x] 5.1 (P) Criar skill especialista `pp_publishing` e adicionar roteamento mínimo em `pp_orchestrator`
  - Criar `automation/skills/pp_publishing/skill.yaml` (`name: pp_publishing`, `category: "Work and knowledge"`, `include_in_prompt: false`) e `automation/skills/pp_publishing/SKILL.md` com o perfil de **Head de Distribuição & Social Media Ops** (janelas de pico por canal, espaçamento anticanibalização, adaptação nativa de formato, fluxo HITL para conectores CLI, execução guiada no WhatsApp Web pelo navegador do Muse com fallback `manual_confirmed`) e comandos padronizados (`cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`).
  - Atualizar minimamente `automation/skills/pp_orchestrator/SKILL.md` adicionando o roteamento final para `pp_publishing` após `validate-skill-access`.
  - _Requirements: 8.1, 8.2, 8.3_

- [x] 5.2 Regerar `manifest.sha256`, validar `verify-integrity` e rodar suíte completa de testes e portões de qualidade
  - Executar `python3 -m automation.core.cli --root-dir . build-manifest` e `verify-integrity` (confirmando `29` arquivos verificados).
  - Executar `.venv/bin/python -m pytest -q` garantindo regressão zero nos **95 testes existentes**, todos os novos testes da Feature 6 verdes, teste estático `ast` stdlib-only em `automation/core/` verde e zero placeholders sob `automation/`.
  - _Requirements: 7.1, 7.3, 7.4_
