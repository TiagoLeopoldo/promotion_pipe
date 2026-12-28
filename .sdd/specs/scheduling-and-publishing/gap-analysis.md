# Gap Analysis — Feature 6 (`scheduling-and-publishing`)

## 1. Investigação do Estado Atual

### Ativos Existentes Relevantes
- **Núcleo (`automation/core/`)**:
  - [contracts.py](file:///home/tiagonldev/promotion_pipe/automation/core/contracts.py): Define `PromotionPipeError`, `ValidationError`, `ActionClass` (`READ`, `WRITE`, `SENSITIVE_WRITE`), `ConnectorName` (`CLOUDFLARE`, `INSTAGRAM`, `FACEBOOK_CLI`, `THREADS`), `WorkspaceMode` (`ZERO`, `EXISTING_READONLY`, `EXISTING_ACTIVE`), `ProjectBinding` e `ExternalActionEnvelope`.
  - [security_guard.py](file:///home/tiagonldev/promotion_pipe/automation/core/security_guard.py): Implementa `SecurityGuard.validate_external_action` aplicando `RN-SEC-03` (quarentena), `RN-SEC-04` (`ProjectBinding`), `RN-SEC-05` (`existing_readonly`, `evidence_ids`, `idempotency_key`, `hitl_approved=True` para `SENSITIVE_WRITE`) e `RN-SEC-06` (`validate_skill_access` apenas `pp_*`).
  - [state_store.py](file:///home/tiagonldev/promotion_pipe/automation/core/state_store.py): Gerencia `business.db` por projeto, `external_actions`, `idempotency_keys`, `audit_log` (*append-only*), `strategy_dimensions` (onde reside `editorial_and_goals` com `weekly_cadence`), `channel_states` e `published_endpoints`.
  - [_content_store.py](file:///home/tiagonldev/promotion_pipe/automation/core/_content_store.py) e [content_engine.py](file:///home/tiagonldev/promotion_pipe/automation/core/content_engine.py): Persistem `content_pieces`, `content_scenes`, `content_media_layers` e expõem `list_consumable_pieces(project_slug)` (retorna exclusivamente peças `approved`), além de `_verify_on_disk_sha256` e confinamento via `resolve_confined_path` ([config.py](file:///home/tiagonldev/promotion_pipe/automation/core/config.py)).
  - [infra_channels_engine.py](file:///home/tiagonldev/promotion_pipe/automation/core/infra_channels_engine.py): Referência consolidada de geração de planos `SENSITIVE_WRITE` com `command_hint` para `/opt/hatch/bin/{instagram-cli,facebook-cli,threads-cli}` e tratamento guiado para `whatsapp` (em `setup_kit`).
  - [cli.py](file:///home/tiagonldev/promotion_pipe/automation/core/cli.py): Subcomandos com gate `verify-integrity` (`RN-SEC-01`) automático antes da execução.
  - [pp_orchestrator/SKILL.md](file:///home/tiagonldev/promotion_pipe/automation/skills/pp_orchestrator/SKILL.md): Contém roteamento explícito para `pp_strategy_brand`, `pp_infra_channels`, `pp_analytics` e `pp_content_production`.
  - [manifest.sha256](file:///home/tiagonldev/promotion_pipe/automation/manifest.sha256): Manifesto criptográfico do Plano 1 (`automation/`).

### Base de Testes Existente
- **95 testes passando** em 21 arquivos sob `tests/` (`.venv/bin/python -m pytest -q`: `95 passed`).
- Inclui testes transversais obrigatórios: `test_quality_gates.py` (verificação estática `ast` de zero imports externos em `automation/core/` e zero placeholders), `test_integrity.py` (`manifest.sha256`), `test_skills_conformity.py` (schema YAML e regras de `include_in_prompt`) e `test_cli.py`.

---

## 2. Mapa Requisito-para-Ativo e Lacunas Identificadas

| Requisito | Ativos Existentes Reutilizáveis | Lacunas / Restrições | Tag |
| :--- | :--- | :--- | :--- |
| **Req 1**: Portão `approved` + SHA-256 em disco | `ContentEngine.list_consumable_pieces`, `_ContentStore.get_content_piece`, `list_content_media_layers`, `resolve_confined_path` | Sem tabela/módulo de fila de publicação; verificação de SHA-256 em disco precisa ser invocada explicitamente no agendamento e no plano de publicação. | `Missing` |
| **Req 2**: Calendário `America/Sao_Paulo`, compatibilidade canal-formato, anticolisão e máquina de estados | `StateStore.get_dimension_versions` (`editorial_and_goals` / `weekly_cadence`), `zoneinfo.ZoneInfo` (stdlib Python 3.12) | Tabela `publishing_queue` inexistente em `business.db`; falta parser estrito `-03:00` / `America/Sao_Paulo`, matriz `(content_format -> channel)`, checagem de janela anticolisão (default 15 min) e máquina `scheduled -> planned -> published \| failed \| canceled` (com reagendamento `failed \| canceled -> scheduled`). | `Missing` / `Unknown` |
| **Req 3**: Planos `sensitive_write` para conectores nativos (`instagram`, `facebook_cli`, `threads`) | `SecurityGuard.validate_external_action`, `ConnectorName`, `ActionClass.SENSITIVE_WRITE`, `ProjectBinding`, padrão `command_hint` de `infra_channels_engine.py` | Falta engine de publicação para montar `ExternalActionEnvelope` com evidências da peça + SHA-256 e gerar `command_hint` exato por conector e formato (`reels_short`, `carousel`, `threads_post`). | `Missing` / `Unknown` |
| **Req 4**: Plano WhatsApp (`sensitive_write` + HITL + navegador + fallback `manual_confirmed`) | `SecurityGuard` (`existing_readonly`, `idempotency_key`, `hitl_approved`, `evidence_ids`) | `ConnectorName` atual só possui `cloudflare`, `instagram`, `facebook_cli`, `threads` (sem `whatsapp`). `ProjectBinding` não exige conta WhatsApp no `connector_accounts`. Precisa definir como `SecurityGuard` valida `whatsapp` (ex.: validação dedicada de `SENSITIVE_WRITE` + `idempotency_key` + `hitl_approved` + `existing_readonly` sem exigir `ProjectBinding` de CLI nativa, ou extensão controlada de `ConnectorName`). | `Constraint` / `Unknown` |
| **Req 5**: `publish-confirm` e `audit_log` | `StateStore.append_audit_log`, padrão `channels-confirm` em `infra_channels_engine.py` | Falta método e subcomando `publish-confirm` validando transição `planned -> published \| failed \| manual_confirmed` e evidências obrigatórias. | `Missing` |
| **Req 6**: Exportação JSON e Markdown | Padrão `export_piece` em `content_engine.py` e `resolve_confined_path` | Falta exportador confinado a `workspaces/<project_slug>/exports/publishing/`. | `Missing` |
| **Req 7**: CLI, `RN-SEC-01..06`, `--help`, stdlib, 95 testes | `cli.py`, `integrity.py`, `test_quality_gates.py` | Novos subcomandos precisam de exemplos literais no `--help`, registro no `cli.py` e atualização de `automation/manifest.sha256` ao final. | `Constraint` |
| **Req 8**: Skill `pp_publishing` e roteamento | `automation/skills/pp_content_production/`, `pp_orchestrator/SKILL.md`, `test_skills_conformity.py` | Criar `pp_publishing/skill.yaml` + `SKILL.md` e adicionar 1 linha de roteamento em `pp_orchestrator/SKILL.md`. | `Missing` |

---

## 3. Opções de Implementação Avaliadas

### Opção A: Estender `infra_channels_engine.py` e `state_store.py` diretamente
- **Descrição**: Adicionar tabela `publishing_queue` e métodos de calendário/publicação dentro de `state_store.py` e `infra_channels_engine.py`.
- **Prós**: Menos arquivos novos; reaproveita helpers locais de `infra_channels_engine.py`.
- **Contras**: `state_store.py` já possui ~61 KB e `infra_channels_engine.py` ~32 KB; misturar setup de infraestrutura/canais (Feature 3) com fila editorial, calendário e distribuição de peças (Feature 6) aumenta acoplamento e risco de regressão nos testes da Feature 3.

### Opção B: Criar módulos dedicados (`_publishing_store.py` + `publishing_engine.py`) sem tocar em `state_store.py`
- **Descrição**: Seguir exatamente o padrão modular adotado na Feature 5 (`_content_store.py` + `content_engine.py`), mantendo `state_store.py` e `infra_channels_engine.py` intactos.
- **Prós**: Separação limpa de responsabilidades; risco próximo de zero de regressão nos 95 testes existentes; fácil de testar isoladamente; respeita o limite de tamanho e coesão dos módulos.
- **Contras**: Um par extra de arquivos em `automation/core/`, exigindo interface clara com `StateStore` (para `audit_log`, `idempotency_keys`, `load_binding`, `editorial_and_goals`) e `_ContentStore`/`ContentEngine` (para `list_consumable_pieces`, `content_media_layers`).

### Opção C: Abordagem Híbrida (`_publishing_store.py` + `publishing_engine.py` + extensão mínima em `cli.py` e opcionalmente `contracts.py`)
- **Descrição**:
  - Novos módulos coesos `_publishing_store.py` (persistência SQLite `publishing_queue` em `business.db`) e `publishing_engine.py` (regras de calendário, fuso `America/Sao_Paulo`, anticolisão, SHA-256, geração de planos HITL e `publish-confirm`).
  - Extensão mínima e aditiva apenas em `cli.py` (novos subcomandos), `pp_orchestrator/SKILL.md` (1 rota), criação de `pp_publishing/` e atualização final de `manifest.sha256`.
  - Mantém `contracts.py`, `security_guard.py`, `state_store.py`, `_content_store.py`, `content_engine.py` e `infra_channels_engine.py` preservados (ou com extensão estritamente aditiva se necessário para WhatsApp).
- **Prós**: Preserva 100% da compatibilidade dos 95 testes existentes; isola a complexidade da Feature 6; reutiliza `SecurityGuard`, `StateStore` e `ContentEngine` via composição.
- **Contras**: Requer atenção na governança `RN-SEC-05` do canal `whatsapp` caso não se adicione `whatsapp` em `ConnectorName` (resolvível validando `existing_readonly`, `evidence_ids`, `idempotency_key` e `hitl_approved` via método dedicado no `SecurityGuard` ou no engine sem quebrar `ProjectBinding`).

---

## 4. Esforço e Risco

- **Esforço**: **M (3–5 dias equivalentes / 1 ciclo focado)** — Os padrões de store separado, engine determinística, `SecurityGuard`, exportação e CLI já estão maduros nas Features 1–5.
- **Risco**: **Low–Medium** — O núcleo é 100% stdlib/SQLite/offline; os únicos pontos de atenção são a modelagem exata do WhatsApp sob `RN-SEC-05` sem quebrar `ProjectBinding` existente e a sintaxe exata dos `command_hint` para os conectores `/opt/hatch/bin/*`.

---

## 5. Recomendações para a Fase de Design

1. **Abordagem Recomendada**: **Opção C (Híbrida)** — Criar `automation/core/_publishing_store.py` e `automation/core/publishing_engine.py` seguindo o padrão da Feature 5 (`_content_store.py` + `content_engine.py`), compondo `StateStore`, `SecurityGuard` e `ContentEngine` sem alterar assinaturas existentes.
2. **Itens para Pesquisa/Definição no Design (`Research Needed`)**:
   - **WhatsApp sob `RN-SEC-04`/`RN-SEC-05`**: Definir se `SecurityGuard` receberá um método aditivo (ex.: `validate_guided_sensitive_write`) para `whatsapp` (que não possui conta em `ProjectBinding.connector_accounts`) garantindo `existing_readonly`, `idempotency_key` única em `business.db`, `evidence_ids` e `hitl_approved=True`, preservando `ConnectorName` intacto para os testes da Feature 1.
   - **Estrutura real de `weekly_cadence` em `editorial_and_goals`**: Verificar o formato exato usado nos testes existentes da Feature 2 para calcular a cadência semanal sem falsos positivos.
   - **Flags exatas de `/opt/hatch/bin/{instagram-cli,facebook-cli,threads-cli}`**: Consolidar os `command_hint` de publicação/agendamento alinhados com `muse-runtime.md` e `infra_channels_engine.py`.
