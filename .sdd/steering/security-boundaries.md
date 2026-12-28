# Fronteiras de Segurança e Blindagem

Este documento define a classificação de ações do Meta Muse e os **6 invariantes de segurança obrigatórios** (`RN-SEC-01` a `RN-SEC-06`), aplicados de forma determinística pelo `automation/core/` para impedir burla consciente, acidental ou via *prompt injection*.

## Classificação Oficial de Ações e HITL

Toda ação externa ou de estado no Meta Muse enquadra-se em uma de três classes:
- **`read`**: Leituras internas ou consultas externas autorizadas (ex.: insights, status).
- **`write`**: Mutações locais controladas no Plano 2 (`workspaces/<project_slug>/`) via contratos validados.
- **`sensitive_write`**: Ações externas de impacto irreversível ou público (publicação, edição de perfil/bio, envio de mensagens, compras). Exige aprovação humana (*Human-in-the-Loop* — HITL: `Allow once` / `Deny`) **a cada uso**. É estritamente proibido tentar contornar, simular ou desativar o HITL nativo.

## Os 6 Invariantes de Segurança

### `RN-SEC-01` — Imutabilidade do Plano 1 (`automation/`)
- **Objetivo**: Garantir que código e skills de automação não sejam alterados em runtime por agentes, scripts ou dados externos.
- **Mecanismo determinístico**: Verificação criptográfica via `automation/manifest.sha256` utilizando SHA-256 com normalização de quebra de linha (`\n`) para compatibilidade Windows/Linux.
- **Erro esperado**: Falha de integridade (`IntegrityError`) bloqueando a execução antes de qualquer operação.

### `RN-SEC-02` — Portão de Pesquisa Externa (`ResearchConsent`)
- **Objetivo**: Impedir consultas ou raspagens externas não autorizadas pelo operador.
- **Mecanismo determinístico**: Toda pesquisa externa exige objeto `ResearchConsent` válido contendo `source`, `query_scope`, `purpose`, `approved_by_user=True` e `expires_at` válido em UTC.
- **Erro esperado**: Bloqueio imediato (`ConsentRequiredError` / `ConsentExpiredError`) na ausência ou expiração do consentimento.

### `RN-SEC-03` — Quarentena e Anti-Prompt-Injection
- **Objetivo**: Isolar conteúdo externo não confiável e impedir que textos externos alterem a automação ou disparem escritas.
- **Mecanismo determinístico**: Dados externos entram em `workspaces/<project_slug>/quarantine/` marcados com `trust_level="untrusted"`, passam por sanitização e são bloqueados de gerar qualquer alteração no Plano 1 ou `sensitive_write` direta.
- **Erro esperado**: Rejeição (`UntrustedInputError` / `QuarantineViolationError`) ao tentar promover ou executar conteúdo `untrusted`.

### `RN-SEC-04` — Trava de Escopo de Contas por Projeto (`ProjectBinding`)
- **Objetivo**: Impedir cruzamento acidental ou indevido entre múltiplas contas conectadas na VM (ex.: 4 contas Instagram, 2 contas Threads).
- **Mecanismo determinístico**: Cada projeto declara os `account_id` permitidos em `workspaces/<project_slug>/config.json` (`ProjectBinding`). Toda ação valida se `target_account_id` pertence à lista autorizada do projeto.
- **Erro esperado**: Bloqueio (`AccountScopeError`) para qualquer `target_account_id` fora do binding do projeto.

### `RN-SEC-05` — Idempotência, Evidências e HITL em Escritas
- **Objetivo**: Garantir rastreabilidade, evitar duplicidade de publicações e assegurar aprovação humana em ações sensíveis.
- **Mecanismo determinístico**: Toda escrita externa exige `idempotency_key` única registrada em `business.db`, lista não vazia de `evidence_ids` e `hitl_approved=True` quando a ação for `sensitive_write`.
- **Erro esperado**: Bloqueio (`DuplicateIdempotencyKeyError`, `MissingEvidenceError` ou `HitlApprovalRequiredError`).

### `RN-SEC-06` — Isolamento Absoluto de Skills Legadas
- **Objetivo**: Proteger skills anteriores já existentes na VM e evitar contaminação de contexto ou comportamento.
- **Mecanismo determinístico**: *Allowlist* exclusiva para prefixo `pp_*` na leitura, listagem, busca e invocação de skills; qualquer referência fora de `pp_*` é bloqueada e as skills legadas permanecem intactas.
- **Erro esperado**: Bloqueio (`LegacySkillAccessError`) para qualquer skill sem prefixo `pp_`.
