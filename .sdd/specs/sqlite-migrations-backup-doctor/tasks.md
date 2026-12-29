# Plano de Implementação (TDD) — `sqlite-migrations-backup-doctor`

- [x] 1. Inspecionar os módulos existentes antes de escrever testes ou código (Trava 1)
  - Ler `_connect`, `_init_schema`, `_ensure_strategy_schema`, `_ensure_analytics_schema`, `_ensure_infra_schema` e `init_workspace` em `automation/core/state_store.py`.
  - Ler `_ensure_content_schema` em `automation/core/_content_store.py` e `_connect`/`_ensure_schema` em `automation/core/_publishing_store.py`.
  - Ler `_open_readonly_db`/`redact_secrets` em `automation/core/_dashboard_collector.py`, além de `_dispatch` em `automation/core/cli.py` e a hierarquia de erros em `automation/core/contracts.py`.
  - Confirmar a lista exata das 17 tabelas e 2 triggers do baseline `v1` para garantir fonte única sem imports circulares.
  - _Requirements: 1.1, 1.2, 2.1, 6.2_

- [x] 2. Contratos, versionamento e helper de log estruturado com redação estendida
- [x] 2.1 (P) Escrever testes TDD de redação e log estruturado em `tests/test_doctor_and_logging.py`
  - Construir tokens sintéticos dinamicamente por concatenação para evitar falsos positivos no scanner de segredos de `tests/test_quality_gates.py`.
  - Cobrir emissão JSON com `correlation_id` em stream injetável (`stderr`/buffer) sem poluir `stdout`, além de mascaramento de tokens, links/parâmetros de afiliado (`affiliate_url`, `affiliate_link`, `tag=`, `aff_id=`, `ref=`), IDs numéricos sensíveis (`target_account_id`, `account_id`) e caminhos absolutos desnecessários.
  - _Requirements: 6.1, 6.2, 7.2_

- [x] 2.2 (P) Implementar contratos de erro, `SQLITE_SCHEMA_VERSION` e `automation/core/structured_log.py`
  - Adicionar `SchemaVersionError`, `MigrationError` e `BackupError` em `automation/core/contracts.py` com códigos determinísticos e `exit_code = 1`.
  - Expor `SQLITE_SCHEMA_VERSION: int = 1` em `automation/core/versioning.py` preservando `WORKSPACE_SCHEMA_VERSION = "1.0.0"` intacto (reexportado por `state_store.py`).
  - Implementar `automation/core/structured_log.py` usando exclusivamente Python 3.12 stdlib, reutilizando `redact_secrets` de `_dashboard_collector.py` e adicionando `redact_for_observability`.
  - _Requirements: 1.4, 1.5, 6.1, 6.2, 7.1, 7.2_

- [x] 3. Migrações SQLite versionadas e configuração segura de conexão (Trava 2)
- [x] 3.1 Escrever testes TDD de migrações, paridade de schema e concorrência em `tests/test_sqlite_migrations.py`
  - Testar paridade estrutural (tabelas, colunas e triggers) entre banco recém-criado (`init_workspace` em `user_version = 1`) e banco legado (`user_version = 0`) migrado para `v1`.
  - Testar preservação integral de registros legados em `content_pieces`, `product_dossiers`, `publishing_queue`, `audit_log`, `research_consents`, `strategy_dimensions`, métricas e relatórios após promoção `0 -> 1`.
  - Testar idempotência da migração repetida, rollback integral quando `on_before_commit` injeta falha no meio da transação, recusa com `SchemaVersionError` quando `user_version = 99` sem modificar dados, e ausência de migração silenciosa em leituras simples.
  - Testar aplicação de `PRAGMA busy_timeout = 5000` em conexões de escrita/leitura e `journal_mode = DELETE` apenas em escrita (sem erro em `URI ?mode=ro`).
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.1, 2.2, 2.3_

- [x] 3.2 Implementar `automation/core/sqlite_migrations.py` e integrar conexões existentes
  - Centralizar o DDL baseline `v1` (17 tabelas e 2 triggers) como fonte única reutilizada por `state_store.py`, `_content_store.py` e `_publishing_store.py`, sem imports circulares.
  - Implementar `configure_sqlite_connection` (`DEFAULT_BUSY_TIMEOUT_MS = 5000`, `DEFAULT_JOURNAL_MODE = "DELETE"` somente quando `readonly=False`) chamado imediatamente após `sqlite3.connect(...)`.
  - Implementar `migrate_database` com `isolation_level = None`, `BEGIN IMMEDIATE`, instruções DDL individuais (sem `executescript()`), `PRAGMA user_version = <target_version>`, `COMMIT` / `ROLLBACK` e gancho `on_before_commit`.
  - Integrar `configure_sqlite_connection` em `StateStore._connect`, `PublishingStore._connect` e `DashboardCollector._open_readonly_db`, garantindo que `init_workspace` crie bancos novos em `user_version = 1` e que leituras normais não migrem bancos silenciosamente.
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 2.1, 2.2, 2.3, 7.1, 7.2_

- [x] 4. Backup online e restauração segura de workspace (Trava 3)
- [x] 4.1 Escrever testes TDD de backup e restauração em `tests/test_workspace_backup.py`
  - Testar backup online consistente via `sqlite3.Connection.backup` mesmo com conexão de leitura/escrita ativa, incluindo `config.json` (quando presente) e `backup_manifest.json` com hashes SHA-256.
  - Testar validação estrita de `project_slug` (rejeitando `_dashboard`, `/`, `\`, `..`) e bloqueio de `".." in path.parts`, symlinks e destinos em `--root-dir`, `automation/`, `.git/`, `.sdd/`, `tests/`, `workspaces/` e no workspace de origem (tanto para `--backup-dir` quanto para `--safety-backup-dir`).
  - Testar restauração validando `backup_manifest["project_slug"] == project_slug`, allowlist estrita (`business.db` obrigatório, `config.json` opcional, sem chaves extras/separadores/`..`), hashes SHA-256, `PRAGMA integrity_check` e `user_version <= 1`.
  - Testar `--dry-run` sem alterar o destino, criação de pré-backup automático, verificação `PRAGMA integrity_check` pós-cópia e rollback automático conjunto de `business.db` e `config.json` (incluindo remoção de `config.json` se ausente antes) via `on_before_replace`.
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 4.1, 4.2, 4.3, 4.4, 4.5_

- [x] 4.2 Implementar `automation/core/workspace_backup.py`
  - Implementar `backup_workspace` abrindo `business.db` de origem em `URI ?mode=ro` com `busy_timeout = 5000`, usando `sqlite3.Connection.backup` para staging, copiando `config.json` (opcional), gravando `backup_manifest.json` e usando `<root_dir.parent>/.pp_workspace_backups` como destino padrão.
  - Implementar `restore_workspace` com validações pré-cópia, `--dry-run`, pré-backup automático, substituição via staging + `os.replace`, `on_before_replace`, `PRAGMA integrity_check` pós-cópia e rollback automático integral.
  - Reaproveitar padrões de validação de caminho/symlink de `skills_updater.py` sem alterar sua interface pública e registrar eventos via `structured_log.py`.
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 4.1, 4.2, 4.3, 4.4, 4.5, 6.1, 7.1, 7.2_

- [x] 5. Diagnóstico estritamente somente leitura `doctor` (Trava 4)
- [x] 5.1 Escrever testes TDD do módulo `doctor` em `tests/test_doctor_and_logging.py`
  - Verificar que `doctor` não cria nem modifica arquivos em `automation/` ou `workspaces/` e não altera `PRAGMA user_version = 0`.
  - Testar retorno JSON completo e redigido mesmo em cenários de falha, cobrindo códigos de saída `0` (`ok`/`warning`, incluindo `ffmpeg`/`ffprobe` ausentes, `workspaces/` ausente e workspace legado `user_version = 0` com `needs_migration: true`), `2` (falha em `verify-integrity` / `RN-SEC-01`) e `1` (falha de compatibilidade, `PRAGMA integrity_check != "ok"`, `config.json` inválido ou `user_version > SQLITE_SCHEMA_VERSION`).
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 6.2_

- [x] 5.2 Implementar `automation/core/doctor.py`
  - Implementar `run_doctor(root_dir, *, correlation_id=None)` 100% somente leitura (`URI ?mode=ro` + `busy_timeout = 5000`), capturando falhas de `verify_integrity` e `check_compatibility` sem stacktrace cru.
  - Inspecionar workspaces válidos reportando `user_version`, `needs_migration`, `integrity_check`, `config_valid` e tabelas core/opcionais presentes, além de disponibilidade informativa de `ffmpeg`/`ffprobe` via `shutil.which` e status de redação.
  - Aplicar `redact_for_observability` em todo o relatório antes do retorno e definir `exit_code` determinístico (`0`, `1` ou `2`).
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 6.1, 6.2, 7.1, 7.2_

- [x] 6. Integração CLI, documentação operacional, manifesto e portões finais (Trava 5)
- [x] 6.1 Registrar os 4 subcomandos em `automation/core/cli.py` e testar via `cli.main`
  - Adicionar `migrate-workspace`, `backup-workspace`, `restore-workspace` e `doctor` em `_build_parser` e `_dispatch` com flags, `--correlation-id` opcional, exemplos literais em `--help` e retorno JSON determinístico (incluindo saída JSON e código `1`/`2` corretos no `doctor`).
  - Adicionar testes de integração CLI nos arquivos de teste criados nas etapas anteriores.
  - _Requirements: 1.4, 3.4, 4.2, 5.1, 5.2, 6.1, 7.1, 7.2_

- [x] 6.2 Atualizar `CHANGELOG.md`, `README.md`, `automation/manifest.sha256` e executar portões finais
  - Atualizar `CHANGELOG.md` adicionando nova seção `## [Unreleased]` no topo (mantendo `[0.1.0]` inalterado) e atualizar `README.md` com os novos comandos operacionais e escopo v1 explícito do backup.
  - Regenerar `automation/manifest.sha256` via `build-manifest` e validar `verify-integrity` confirmando exatamente `39` arquivos protegidos sob `automation/`.
  - Executar `python -m compileall -q automation tests`, `.venv/bin/python -m pytest -v --cov=automation.core --cov-report=term-missing` e `tests/test_quality_gates.py`, confirmando preservação integral de `security_guard.py`, `skills_updater.py`, motores de negócio, `automation/skills/pp_*`, `workspaces/` real, `AGENTS.md`, `LICENSE`, `pyproject.toml`, `requirements-dev.txt`, `.github/workflows/ci.yml` e specs históricas.
  - _Requirements: 7.1, 7.2, 7.3, 7.4_
