# Plano de Implementação — `infra-and-channels` (Feature 3)

## 1. Contratos, Persistência Retrocompatível e Trava `RN-SEC-04` Estendida (TDD)

- [x] 1.1 Escrever testes unitários de contratos, retrocompatibilidade, persistência e guarda `RN-SEC-04` em `tmp_path`
  - Testar `ProjectBinding.from_dict` com `config.json` legado sem `cloudflare_pages_project_name`, `to_dict()` omitindo o campo quando `None`, e validação do regex `^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$`.
  - Testar `bind_cloudflare_pages` em modos `zero`, `existing_readonly` e `existing_active` com registro no `audit_log`, além da preservação do campo em `transition_workspace_mode`.
  - Testar `_ensure_infra_schema` (`channel_states` e `published_endpoints`) em `business.db` isolado em `tmp_path` com fecho explícito de conexões SQLite, incluindo bloqueio do salto `pending -> applied` e permissão de re-planeamento (`applied -> planned`, `manual_confirmed -> planned`).
  - Testar `SecurityGuard.validate_external_action` com `target_resource` ausente (`""`) ou divergente disparando `AccountScopeError` (`RN-SEC-04`) e registrando `SECURITY_BLOCKED` no `audit_log` sem consumir `idempotency_key`, preservando compatibilidade quando `target_resource=None`.
  - _Requirements: 1.6, 3.1, 3.2, 3.3, 3.4, 7.1, 7.2, 7.3_

- [x] 1.2 Implementar extensões retrocompatíveis em `contracts.py`, `config.py`, `state_store.py` e `security_guard.py`
  - Adicionar `CLOUDFLARE_PAGES_NAME_PATTERN`, `cloudflare_pages_project_name` opcional em `ProjectBinding` (omitido em `to_dict()` quando `None`) e `target_resource: str | None = None` em `ExternalActionEnvelope`.
  - Implementar `_ensure_infra_schema`, `bind_cloudflare_pages`, `save_published_endpoint`, `get_published_endpoint`, `upsert_channel_state`, `get_channel_state` e `list_channel_states` em `state_store.py`, preservando `cloudflare_pages_project_name` em `transition_workspace_mode`.
  - Estender `SecurityGuard.validate_external_action` para validar `target_resource == binding.cloudflare_pages_project_name` quando `connector == ConnectorName.CLOUDFLARE` e `target_resource is not None`.
  - _Requirements: 1.1, 3.1, 3.2, 3.3, 3.4, 7.1, 7.2, 7.3_

## 2. Motor de Bundle Estático Cloudflare Pages e Portão `approved` + SHA-256 (TDD)

- [x] 2.1 Escrever testes unitários do portão de pré-condições, hardening de URL/XSS e gerador de bundle em `tmp_path`
  - Testar bloqueio quando `brand_identity`, `voice_and_compliance` ou `business_core` estiverem apenas em `draft` (sem `latest_approved`), e bloqueio quando `link_page_banner` ou `logo` não estiverem `approved` ou tiverem arquivo adulterado em `assets/` (SHA-256 divergente).
  - Testar rejeição de URLs `http://`, `javascript:`, `data:`, strings vazias, `https://user@host`, espaços e caracteres de controlo (`\r`, `\n`, `\t`), além de escape XSS (`<script>`) no `index.html` e validação do schema de `links` e `social_links`.
  - Testar rebuild limpo de `deploy/cloudflare_pages/` (remoção de arquivo órfão `banner.png` ao trocar para `banner.webp`, remoção de `logo` revogado), inclusão condicional de `assets/logo.<ext>` no cabeçalho acima do título/banner, paleta WCAG 2.1 inline, rodapé CONAR e cálculo determinístico de `bundle_manifest.json`.
  - _Requirements: 1.6, 2.1, 2.2, 2.3, 2.4, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9_

- [x] 2.2 Implementar `InfraChannelsEngine` (portão `approved`, `validate_https_url` e `build_cloudflare_bundle`) em `automation/core/infra_channels_engine.py`
  - Implementar exclusivamente em Python 3.12 Standard Library sem alterar `strategy_engine.py` ou `media_inspect.py`.
  - Garantir confinamento via `resolve_confined_path`, limpeza determinística do diretório do bundle, geração de `index.html`, cópia de `assets/banner.<ext>` e `assets/logo.<ext>` (opcional) e gravação de `bundle_manifest.json` ordenado por caminho POSIX relativo.
  - _Requirements: 1.1, 2.1, 2.2, 2.3, 2.4, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9_

## 3. Planos de Deploy Cloudflare, Setup de Canais Meta e Kit WhatsApp (TDD)

- [x] 3.1 Escrever testes unitários de deploy Cloudflare, canais Meta (`instagram`, `facebook`, `threads`) e kit WhatsApp em `tmp_path`
  - Testar `plan_cloudflare_deploy` exigindo `bundle_manifest.json` íntegro (bloqueando adulteração de `index.html`), bloqueando `--pages-project-name` divergente ou ausência de vínculo (`RN-SEC-04`), bloqueando `existing_readonly` (`RN-SEC-05`), exigindo `hitl_approved=True` e gravando estado `planned` em `channel_states`.
  - Testar `register_published_url` exigindo `bundle_manifest.json` válido e estado `planned`/`applied`, validando URL `https://` e gravando em `published_endpoints` + `audit_log`.
  - Testar `plan_channel_setup` para `instagram` (`update-bio` `<= 150`, `add-link`/`update-link` exigindo URL publicada, `set-profile-picture` exigindo SHA-256 em disco, bloqueado em `existing_readonly`), `facebook` (`setup_checklist` com `ActionClass.READ` funcionando em `existing_readonly`), `threads` (`setup_checklist` com `ActionClass.READ` funcionando em `existing_readonly`) e `whatsapp` (`setup_kit` com `list[str]` nativo de `whatsapp_guided_texts` e URL publicada obrigatória), além de `confirm_channel_step`.
  - _Requirements: 1.6, 3.4, 5.1, 5.2, 5.3, 6.1, 6.2, 6.3, 6.4, 7.1, 7.2, 7.3_

- [x] 3.2 Implementar `plan_cloudflare_deploy`, `register_published_url`, `plan_channel_setup` e `confirm_channel_step` em `automation/core/infra_channels_engine.py`
  - Implementar reverificação completa de `bundle_manifest.json` em `plan_cloudflare_deploy` e `register_published_url`.
  - Implementar envio obrigatório de `target_resource` não-`None` para `SecurityGuard` em `plan_cloudflare_deploy` e allowlist estrita de `step_key` por canal.
  - Gerar arquivos determinísticos JSON e Markdown confinados em `workspaces/<project_slug>/exports/channels/` para Facebook, Threads e WhatsApp.
  - _Requirements: 1.1, 3.4, 5.1, 5.2, 5.3, 6.1, 6.2, 6.3, 6.4, 7.1, 7.2, 7.3_

## 4. Subcomandos CLI, Melhoria de `--help`, Skills e Manifesto de Integridade

- [x] 4.1 Escrever testes da CLI (`--help`, `verify-integrity` e 6 novos subcomandos) e de conformidade de skills
  - Testar via `main([...])` em `tmp_path` todos os 6 subcomandos (`infra-bind-pages`, `pages-build-bundle`, `pages-plan-deploy`, `pages-register-url`, `channels-plan`, `channels-confirm`) e tentativas de burla pela CLI (`--pages-project-name` divergente, URL inválida, `pending -> applied`).
  - Validar que `--help` de `visual-asset-register --relative-path` explicita caminho relativo a `assets/` (`avatar_test.png`) e que todas as novas flags JSON/caminho exibem exemplo literal no `--help`.
  - Verificar conformidade de `pp_infra_channels` (`include_in_prompt: false`, `category: "Work and knowledge"`) e roteamento em `pp_orchestrator/SKILL.md`.
  - _Requirements: 1.2, 1.4, 1.5, 1.6, 8.1, 8.2, 8.3_

- [x] 4.2 Atualizar `automation/core/cli.py`, criar `automation/skills/pp_infra_channels/` e atualizar `pp_orchestrator/SKILL.md`
  - Atualizar `--help` de `--relative-path` em `visual-asset-register` e registrar os 6 subcomandos da Feature 3 atrás do gate `verify-integrity`.
  - Criar `automation/skills/pp_infra_channels/skill.yaml` e `SKILL.md` enxuto com comandos padronizados e aviso explícito de HITL antes de comandos reais em `cloudflare` e `instagram-cli`.
  - Adicionar roteamento para `pp_infra_channels` após `validate-skill-access` em `automation/skills/pp_orchestrator/SKILL.md`.
  - _Requirements: 1.2, 1.3, 1.4, 1.5, 8.1, 8.2, 8.3_

- [x] 4.3 Regenerar `automation/manifest.sha256` e validar portões finais de qualidade e regressão zero
  - Executar `build-manifest` e `verify-integrity` na CLI.
  - Executar toda a suíte `.venv/bin/pytest -v` confirmando 100% de aprovação (62 testes existentes + novos testes da Feature 3), `test_core_uses_only_python_stdlib`, `test_no_placeholders_in_automation`, `test_skills_conformity` e `test_integrity`.
  - _Requirements: 1.1, 1.2, 1.3, 1.6_
