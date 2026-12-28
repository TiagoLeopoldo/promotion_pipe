# Plano de Implementação (TDD) — `publishing-post-publish-automation`

> **Ordem estrita de execução:** TDD (Red → Green → Refactor) em cada bloco funcional, preservando `_publishing_store.py`, `_content_store.py`, `contracts.py`, `config.py`, `security_guard.py`, `state_store.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, `analytics_engine.py`, `pp_orchestrator/SKILL.md`, `AGENTS.md` e as 3 specs históricas homologadas.

- [x] 1. Contrato condicional de automação comentário → DM na produção de conteúdo
- [x] 1.1 Escrever testes unitários e atualizar o caso CLI de `reels_short` para o contrato condicional (TDD Red)
  - Cobrir detecção de CTA por palavra-chave prometendo link/DM em `narrative_blocks`, `caption.text`, `caption` string e `overlays`, bloqueando criação e aprovação sem `comment_automation`.
  - Cobrir CTAs diretos para bio/links e CTAs genéricos de engajamento (ex.: `"comente o que achou"`) sem contrato, confirmando liberação como `not_applicable`.
  - Cobrir validação quando `comment_automation` é fornecido explicitamente (mesmo sem CTA detectado): `keyword` não vazia, `target_url` `https://` válida sem espaços, marcadores de publicidade/afiliado em `dm_message` e tipos estritos (`str`, `dict`, `bool` estrito).
  - Cobrir bloqueio de `manychat_free` (inclusive com espaços/maiúsculas) combinado com `pre_publish`, bloqueio de `pre_publish` pago sem provedor pago ou sem trava dupla, e aceitação com provedor pago + trava dupla.
  - Atualizar `test_cli_reels_short_video_spec_and_export` em `tests/test_cli_content.py` adicionando contrato `comment_automation` válido ao payload existente para validar o fluxo E2E.
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3, 2.4_

- [x] 1.2 Implementar detecção de CTA e validação estrita do contrato `comment_automation` (TDD Green)
  - Implementar detecção combinada sobre `narrative_blocks`, `caption` e `overlays` sem bloquear engajamento genérico.
  - Aplicar **Trava 2**: validar tipos estritos (`str` antes de `.strip()`, `dict` para o contrato, `is True` para `allow_paid_pre_publish` e `operator_confirmed_paid_plan`), normalizar `provider.strip().lower() == "manychat_free"` e validar `target_url` via `urllib.parse.urlparse` (`scheme == "https"`, `netloc` não vazio e sem espaços).
  - Integrar validação na criação e na aprovação (`transition_piece`) de `reels_short` e confirmar todos os testes de conteúdo verdes.
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3, 2.4_

- [x] 2. Revalidação no agendamento, plano pós-publicação, sub-estados e alertas na publicação
- [x] 2.1 Escrever testes unitários para o fluxo pós-publicação e sub-estados (TDD Red)
  - Cobrir bloqueio no agendamento (`schedule_publication`) para `reels_short` legado aprovado com CTA de palavra-chave sem contrato válido.
  - Cobrir geração de `post_publish_instructions` no planejamento de `instagram` + `reels_short` (`native_ai_label_check` com `republish_allowed=False` e `comment_automation_activation` conforme aplicabilidade) e exigência da trava dupla em `pre_publish` pago.
  - Cobrir **Trava 1** (validação da evidência obrigatória antes de injetar sub-estados/`alerts`, impedindo passagem de `{}` vazio), **Trava 3** (`status != "published"` com sub-estados omitidos → `"not_applicable"` sem alertas, e validação de enum/conflito quando informados) e fallback seguro em `published` (`pending_manual_app` / `pending_manual_action` em `instagram` + `reels_short`, `not_applicable` nos demais).
  - Cobrir emissão de `alerts` estruturados no retorno, no `audit_log` e nas exportações `calendar.json` e `calendar.md`, além da **Trava 4** (itens `scheduled`/`planned` sem `evidence` e legados exportados sem erro, agregando pendências apenas de `published`).
  - _Requirements: 1.1, 1.4, 2.2, 2.3, 3.1, 3.2, 3.3, 4.1, 4.2, 4.3, 4.4_

- [x] 2.2 Implementar validação pós-publicação, sub-estados e alertas no motor de publicação (TDD Green)
  - Reutilizar a validação do contrato `comment_automation` no agendamento sem criar importação circular (**Trava 4**) e manter `_publishing_store.py` intacto.
  - Anexar `post_publish_instructions` ao plano de `instagram` + `reels_short` e aplicar trava dupla em `pre_publish` pago no planejamento.
  - Implementar **Trava 1**, **Trava 3**, detecção de conflito entre flag CLI e `evidence_json`, geração de `alerts` estruturados e registro em `evidence_json` e `audit_log` preservando `status == "published"`.
  - Atualizar exportação (`calendar.json` e `calendar.md`) com **Trava 4** e confirmar todos os testes unitários do motor de publicação verdes.
  - _Requirements: 1.1, 1.4, 2.2, 2.3, 3.1, 3.2, 3.3, 4.1, 4.2, 4.3, 4.4_

- [x] 3. Exposição de flags e compatibilidade na CLI de publicação
- [x] 3.1 Escrever testes E2E da CLI para flags pagas, sub-estados e exportação (TDD Red)
  - Cobrir `publish-plan` com `--allow-paid-pre-publish` e `--operator-confirmed-paid-plan` (bloqueio sem ambas e aprovação com ambas).
  - Cobrir `publish-confirm` com `--automation-status` e `--native-ai-label-status`, detecção de conflito com `--evidence-json` e retorno com `alerts`.
  - Cobrir `publish-export` com pendências pós-publicação e itens `scheduled` sem erro, além de verificar exemplos literais no `--help` (**Trava 5**).
  - _Requirements: 2.2, 2.3, 4.1, 4.2, 4.3, 4.4_

- [x] 3.2 Implementar as novas flags opcionais na CLI preservando retrocompatibilidade e `--help` literal (TDD Green)
  - Adicionar `--allow-paid-pre-publish`, `--operator-confirmed-paid-plan` em `publish-plan` e `--automation-status`, `--native-ai-label-status` em `publish-confirm` com exemplos literais no `--help` (**Trava 5**).
  - Propagar `alerts` no JSON de saída de `publish-confirm` quando houver pendências e confirmar todos os testes CLI verdes.
  - _Requirements: 2.2, 2.3, 4.1, 4.2, 4.3, 4.4_

- [x] 4. Alinhamento genérico de skills e documentação
- [x] 4.1 (P) Atualizar `pp_content_production/SKILL.md` e `pp_publishing/SKILL.md` com conteúdo 100% genérico
  - Documentar em `pp_content_production/SKILL.md` a regra condicional do contrato de automação (CTA por palavra-chave vs. bio/link direto) e o padrão `manychat_free` + `post_publish_specific_reel`.
  - Documentar em `pp_publishing/SKILL.md` o checklist pós-publicação do Instagram (ativação no Reel publicado e verificação/adição do rótulo nativo de IA sem republicar), sub-estados independentes do `publish-confirm` e trava contra plano pago automático.
  - Garantir ausência de nomes de contas, marcas, produtos específicos, preços fixos de terceiros ou tokens de placeholder.
  - _Requirements: 5.1, 5.2, 5.3, 6.1_

- [x] 4.2 (P) Atualizar `README.md` para usuários não técnicos com lembrete de ressincronização na VM
  - Explicar em linguagem acessível como funciona a resposta automática no plano gratuito (anexada após o Reel sair), a conferência do rótulo nativo de IA no app (sem republicar), os alertas sem perder o registro `published` e o lembrete de ressincronizar `pp_content_production` e `pp_publishing` em `~/workspace/custom-skills/` + rodar `verify-integrity`.
  - Garantir conteúdo 100% genérico sem contas, marcas ou preços fixos.
  - _Requirements: 5.1, 5.4_

- [x] 5. Portões finais de integridade, qualidade e regressão
  - Regenerar `automation/manifest.sha256` via `build-manifest` e validar `verify-integrity` confirmando exatamente **29** arquivos sob `automation/`.
  - Executar `test_quality_gates.py` (AST stdlib-only e zero placeholders), `test_skills_conformity.py` e toda a suíte `.venv/bin/python -m pytest -q` (107 existentes + novos testes, 100% offline/determinística).
  - Confirmar que nenhum arquivo fora do escopo delta foi alterado.
  - _Requirements: 6.1, 6.2, 6.3_
