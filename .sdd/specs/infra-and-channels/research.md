# Log de Pesquisa e Decisões — `infra-and-channels`

## Resumo da Descoberta
- **Tipo de Feature**: Extensão sobre fundação existente (`core-security-foundation` e `strategy-and-brand`) com novo módulo de infraestrutura e canais.
- **Escopo de Descoberta**: *Light discovery* focada em pontos de integração internos (`contracts.py`, `config.py`, `state_store.py`, `security_guard.py`, `strategy_engine.py`, `media_inspect.py`, `cli.py`) e limites reais dos conectores da VM documentados em `.sdd/steering/muse-runtime.md`.

## Tópicos Investigados e Decisões Fechadas

### 1. Contrato de `whatsapp_guided_texts` na Feature 2
- **Achado**: Em `automation/core/strategy_engine.py` (`_validate_brand_identity_strict`), `whatsapp_guided_texts` é validado como `list[str]` não vazia.
- **Decisão**: O gerador de kit WhatsApp suportará nativamente `list[str]` (mapeando nome a partir de `selected_name`, descrição a partir de `facebook_description` ou do primeiro item da lista e mensagem de boas-vindas a partir dos itens de `whatsapp_guided_texts`), aceitando também objeto estruturado caso presente, com fallback determinístico e **sem alterar `strategy_engine.py`**.

### 2. Trava `RN-SEC-04` Estendida sem Quebra de Regressão
- **Achado**: `ExternalActionEnvelope` em `contracts.py` é validado por testes da Feature 1 com `ConnectorName.CLOUDFLARE` sem projeto Pages configurado.
- **Decisão**: Adicionar campo opcional `target_resource: str | None = None` em `ExternalActionEnvelope` (default `None`) e `cloudflare_pages_project_name: str | None = None` em `ProjectBinding` (default `None`). Em `SecurityGuard.validate_external_action`, quando `connector == ConnectorName.CLOUDFLARE` e `target_resource` for informado (caso dos planos de deploy Pages), exigir `binding.cloudflare_pages_project_name` configurado e idêntico a `target_resource`, lançando `AccountScopeError` (`RN-SEC-04`) em qualquer ausência ou divergência.

### 3. Padrão de Subcomandos CLI e `--help` Autodescritivo
- **Achado**: Todos os subcomandos passam pelo gate `verify-integrity` (`RN-SEC-01`) antes do dispatch em `cli.py`.
- **Decisão**: Padronizar 6 novos subcomandos (`infra-bind-pages`, `pages-build-bundle`, `pages-plan-deploy`, `pages-register-url`, `channels-plan`, `channels-confirm`) com exemplos literais nas flags JSON e de caminho, além da atualização do `--help` de `--relative-path` em `visual-asset-register`.

### 4. Persistência Retrocompatível em `state_store.py`
- **Achado**: `StateStore` já usa `_ensure_strategy_schema` para migração idempotente em `business.db`, e `transition_workspace_mode` reescreve `config.json` ao transicionar `existing_readonly -> existing_active`.
- **Decisão**: Introduzir `_ensure_infra_schema` criando `channel_states` (`PRIMARY KEY (project_slug, channel, step_key)`) e `published_endpoints` (`PRIMARY KEY (project_slug, endpoint_type)`) via `CREATE TABLE IF NOT EXISTS`, e preservar `cloudflare_pages_project_name` em `transition_workspace_mode`.
