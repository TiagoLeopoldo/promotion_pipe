# Changelog

Todas as mudanças notáveis neste projeto serão documentadas neste arquivo.

O formato segue o padrão [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/)
e este projeto adota [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Adicionado
- Migrações SQLite versionadas e transacionais (`automation/core/sqlite_migrations.py`) via `PRAGMA user_version`, com fonte única de DDL baseline `v1` (17 tabelas e 2 triggers), promoção segura e idempotente de workspaces legados (`user_version = 0 -> 1`) sem perda de dados, recusa explícita de versões futuras (`SchemaVersionError`) e configuração uniforme de concorrência (`PRAGMA busy_timeout = 5000` em todas as conexões e `journal_mode = DELETE` em escrita).
- Constante `SQLITE_SCHEMA_VERSION = 1` em `automation/core/versioning.py` (preservando `WORKSPACE_SCHEMA_VERSION = "1.0.0"` intacto) e exceções `SchemaVersionError`, `MigrationError` e `BackupError` em `automation/core/contracts.py`.
- Backup online consistente e restauração segura de workspaces (`automation/core/workspace_backup.py`, escopo v1: `business.db` via `sqlite3.Connection.backup` + `config.json` + `backup_manifest.json` SHA-256), com bloqueio de zonas protegidas (`--root-dir`, `workspaces/`, `automation/`, `.git/`, `.sdd/`, `tests/`), `--dry-run`, pré-backup automático e rollback integral em falha.
- Diagnóstico estritamente somente leitura (`automation/core/doctor.py`) com saída JSON estruturada, inspeção de workspaces (`user_version`, `PRAGMA integrity_check`, `config.json`), verificação informativa de `ffmpeg`/`ffprobe` e códigos de saída determinísticos (`0`, `1`, `2`).
- Helper de log estruturado JSON com `correlation_id` e redação estendida de segredos, links de afiliado e IDs sensíveis (`automation/core/structured_log.py`) e subcomandos CLI `migrate-workspace`, `backup-workspace`, `restore-workspace` e `doctor`.
- Suítes 100% offline e determinísticas de contratos de conectores (`tests/test_connector_contracts.py`), testes adversariais das invariantes `RN-SEC-01` a `RN-SEC-06` (`tests/test_security_adversarial.py`) e cobertura de ramos críticos (`tests/test_coverage_critical_branches.py`), além de hardening cirúrgico em `automation/core/security_guard.py` (`sanitize_untrusted_text`) contra ofuscação Unicode `NFKC`, caracteres invisíveis `Cf`, multilinhas e markup inline.

## [0.1.0] - 2026-12-28

### Adicionado
- Licença proprietária (`All Rights Reserved`, Copyright 2026 Tiago de Noronha Leopoldo) em `LICENSE` e empacotamento PEP 621 em `pyproject.toml` (Python `>=3.12`, zero dependências de runtime).
- Fonte única de versão semântica e compatibilidade em `automation/core/versioning.py` (`CORE_VERSION = "0.1.0"`, `SKILLS_COMPATIBILITY_RANGE = ">=0.1.0,<0.2.0"`, `WORKSPACE_SCHEMA_VERSION = "1.0.0"`), reexportada em `automation/core/__init__.py` e `automation/core/state_store.py`.
- Instalador e atualizador seguro das 6 skills `pp_*` em `automation/core/skills_updater.py` com `verify-integrity` antes e depois, backup timestamped confinado, `--dry-run`, idempotência por SHA-256 normalizado, rollback automático em falha, rollback explícito e isolamento estrito contra skills legadas (`RN-SEC-06`).
- Subcomandos CLI `version`, `check-compatibility`, `sync-skills` e `rollback-skills` em `automation/core/cli.py`.
- Núcleo determinístico em Python 3.12 Standard Library (`core-security-foundation`, `strategy-and-brand`, `infra-and-channels`, `analytics-and-observability`, `content-production-pipeline`, `content-video-default-spec`, `scheduling-and-publishing`, `publishing-post-publish-automation`).
- Painel SPA offline somente leitura (`workspace-dashboard-spa`, `dashboard-ux-plain-language`) e pipeline de CI com cobertura e portões estáticos (`ci-and-coverage`).
