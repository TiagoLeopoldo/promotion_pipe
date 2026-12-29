# Registro de Pesquisa e Decisões — `sqlite-migrations-backup-doctor`

## Resumo
- **Feature:** `sqlite-migrations-backup-doctor`
- **Escopo de Descoberta:** Extensão (*Light Discovery*) sobre núcleo Python 3.12 stdlib-only.
- **Principais Achados:**
  - `conn.executescript()` em Python `sqlite3` emite um `COMMIT` implícito antes de executar o bloco, quebrando a atomicidade de migrações se usado dentro de uma transação; o uso de `isolation_level = None` com `BEGIN IMMEDIATE`, `conn.execute()` por instrução DDL e `COMMIT`/`ROLLBACK` explícitos garante rollback integral.
  - `PRAGMA journal_mode = WAL` gera arquivos laterais `-wal`/`-shm` e exige suporte a memória compartilhada (`shm`), podendo falhar em leitores `URI ?mode=ro` ou em sistemas de arquivos montados no WSL; manter `journal_mode = DELETE` com `PRAGMA busy_timeout = 5000` em todas as conexões elimina esse risco.
  - O schema atual é composto por **17 tabelas e 2 triggers** espalhados por `state_store.py`, `_content_store.py` e `_publishing_store.py`, todos com `IF NOT EXISTS` e `PRAGMA user_version = 0`. Centralizar as declarações DDL baseline em `sqlite_migrations.py` evita duplicação e imports circulares.

## Log de Pesquisa

### Atomicidade de Migrações no `sqlite3` do Python 3.12
- **Contexto:** Necessidade de garantir que uma falha no meio de uma migração (`0 -> 1` ou futuras) não deixe o banco parcialmente migrado.
- **Achados:** Em `sqlite3`, `executescript()` força `COMMIT` antes de rodar o script e não participa da transação controlada pelo chamador. Já com `isolation_level = None`, o controle manual via `BEGIN IMMEDIATE` ... `COMMIT` / `ROLLBACK` permite executar instruções DDL (`CREATE TABLE IF NOT EXISTS`, `CREATE TRIGGER IF NOT EXISTS`) e `PRAGMA user_version = <n>` atomicamente na mesma transação no SQLite.
- **Implicações:** O motor de migrações deve iterar uma lista ordenada de instruções DDL individuais via `conn.execute(stmt)` dentro de `BEGIN IMMEDIATE ... COMMIT`, nunca usando `executescript()`.

### Concorrência: `DELETE` + `busy_timeout = 5000` vs. `WAL`
- **Contexto:** `_dashboard_collector.py` e `doctor.py` abrem `business.db` em `URI ?mode=ro`, enquanto `StateStore` e `PublishingStore` escrevem no mesmo arquivo na VM Meta Muse e em WSL.
- **Achados:** Leituras `URI ?mode=ro` não podem executar `PRAGMA journal_mode = ...` (dispara `sqlite3.OperationalError: attempt to write a readonly database`). Em `DELETE`, `PRAGMA busy_timeout = 5000` funciona normalmente tanto em conexões de escrita quanto em `URI ?mode=ro`.
- **Implicações:** `PRAGMA busy_timeout = 5000` é aplicado em toda conexão (leitura e escrita); `PRAGMA journal_mode = DELETE` é aplicado exclusivamente nas conexões de escrita.

### Redação Compartilhada para `doctor` e `structured_log.py`
- **Contexto:** `_dashboard_collector.py` já possui `redact_secrets` e `redact_string` validados por `test_dashboard_engine.py`.
- **Achados:** `doctor` e logs estruturados também podem manipular campos como `affiliate_url`, URLs com parâmetros de afiliado (`tag=`, `aff_id=`, `ref=`) e IDs numéricos sensíveis (`target_account_id`, `account_id`, sequências numéricas longas em contextos sensíveis).
- **Implicações:** Reutilizar `redact_secrets` sem alterar o contrato do painel e adicionar uma camada complementar de mascaramento em `structured_log.py` / `doctor.py`.

## Avaliação de Padrões Arquiteturais

| Opção | Descrição | Pontos Fortes | Riscos / Limitações | Notas |
| :--- | :--- | :--- | :--- | :--- |
| Opção A | Estender `state_store.py` e `cli.py` | Zero novos arquivos no manifesto | Incha arquivos já grandes (`1495` e `1173` linhas) | Rejeitada |
| Opção B | Apenas módulos novos isolados | Zero risco de regressão nos existentes | Conexões atuais continuariam sem `busy_timeout` | Rejeitada |
| **Opção C (Híbrida)** | 4 módulos coesos (`sqlite_migrations.py`, `workspace_backup.py`, `doctor.py`, `structured_log.py`) + ajustes mínimos em conexões/CLI/versioning | Separação clara, alta testabilidade, fonte única de DDL, manifesto `35 -> 39` | Cuidado na ordem de imports para evitar ciclos | **Aprovada** |

## Riscos e Mitigações
- **Import circular entre `state_store.py` e `sqlite_migrations.py`:** Mitigado mantendo `sqlite_migrations.py` independente de `StateStore` (recebe `db_path: Path` e importa apenas `contracts.py`, `versioning.py` e `structured_log.py`).
- **Regressão nos triggers append-only de `audit_log`:** Mitigado incluindo `trg_audit_log_no_update` e `trg_audit_log_no_delete` no baseline `v1` e testando paridade estrutural entre banco novo e banco legado migrado (`0 -> 1`).
- **Descoberta acidental de backups como workspaces:** Mitigado bloqueando `--root-dir` e `workspaces/` como destino de backup e usando `<root_dir.parent>/.pp_workspace_backups` como padrão.
