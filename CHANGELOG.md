# Changelog

Todas as mudanças notáveis neste projeto serão documentadas neste arquivo.

O formato segue o padrão [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e este projeto adota [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [0.1.0] - 2026-12-28

### Adicionado
- Licença proprietária (`All Rights Reserved`, Copyright 2026 Tiago de Noronha Leopoldo) em `LICENSE` e empacotamento PEP 621 em `pyproject.toml` (Python `>=3.12`, zero dependências de runtime).
- Fonte única de versão semântica e compatibilidade em `automation/core/versioning.py` (`CORE_VERSION = "0.1.0"`, `SKILLS_COMPATIBILITY_RANGE = ">=0.1.0,<0.2.0"`, `WORKSPACE_SCHEMA_VERSION = "1.0.0"`), reexportada em `automation/core/__init__.py` e `automation/core/state_store.py`.
- Instalador e atualizador seguro das 6 skills `pp_*` em `automation/core/skills_updater.py` com `verify-integrity` antes e depois, backup timestamped confinado, `--dry-run`, idempotência por SHA-256 normalizado, rollback automático em falha, rollback explícito e isolamento estrito contra skills legadas (`RN-SEC-06`).
- Subcomandos CLI `version`, `check-compatibility`, `sync-skills` e `rollback-skills` em `automation/core/cli.py`.
- Núcleo determinístico em Python 3.12 Standard Library (`core-security-foundation`, `strategy-and-brand`, `infra-and-channels`, `analytics-and-observability`, `content-production-pipeline`, `content-video-default-spec`, `scheduling-and-publishing`, `publishing-post-publish-automation`).
- Painel SPA offline somente leitura (`workspace-dashboard-spa`, `dashboard-ux-plain-language`) e pipeline de CI com cobertura e portões estáticos (`ci-and-coverage`).
