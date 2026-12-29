# Documento de Design Técnico — `sqlite-migrations-backup-doctor`

## Visão Geral
**Propósito**: Esta especificação entrega migrações SQLite versionadas e transacionais (`PRAGMA user_version`), configuração uniforme de concorrência (`PRAGMA busy_timeout = 5000` e `journal_mode = DELETE`), backup e restauração consistentes de workspace (`sqlite3.Connection.backup`, manifesto SHA-256, `--dry-run`, pré-backup e rollback automático), diagnóstico estritamente somente leitura (`doctor`) e helper minimalista de log estruturado JSON com `correlation_id` e redação de segredos.
**Usuários**: O operador do Meta Muse (para diagnosticar o ambiente, migrar workspaces legados `user_version = 0` e executar backups/restaurações seguras na VM) e o mantenedor do repositório (para evolução controlada de schema sem perda de dados).
**Impacto**: Adiciona 4 módulos coesos em `automation/core/` (`sqlite_migrations.py`, `workspace_backup.py`, `doctor.py`, `structured_log.py`), elevando `automation/manifest.sha256` de `35` para **`39`** arquivos protegidos, mantendo o núcleo 100% em Python 3.12 Standard Library.

### Objetivos
- Centralizar o DDL baseline `v1` (17 tabelas e 2 triggers) em fonte única sem imports circulares e promover bancos legados (`user_version = 0`) de forma transacional e idempotente.
- Recusar deterministicamente bancos com `PRAGMA user_version > SQLITE_SCHEMA_VERSION` antes de qualquer escrita.
- Garantir backups consistentes via `sqlite3.Connection.backup` (`URI ?mode=ro`) fora de zonas protegidas (incluindo `--root-dir` e `workspaces/`), com restauração validada por SHA-256, `PRAGMA integrity_check`, `--dry-run` e rollback automático.
- Fornecer subcomando `doctor` 100% somente leitura em JSON estruturado e helper de log JSON com `correlation_id` e redação estendida.

### Não-Objetivos
- Não habilitar `WAL` (*Write-Ahead Logging*) por padrão.
- Não incluir `quarantine/` ou `exports/` no escopo de backup v1 (escopo fechado em `business.db` + `config.json` + `backup_manifest.json`).
- Não executar migrações silenciosas em leituras simples de `StateStore`, `_dashboard_collector.py` ou `doctor`.
- Não alterar `security_guard.py`, `skills_updater.py` (sem alteração de interface pública), motores de negócio, `automation/skills/pp_*`, `workspaces/` real, `AGENTS.md`, `LICENSE`, `pyproject.toml`, `requirements-dev.txt`, `.github/workflows/ci.yml` nem specs históricas.

---

## Arquitetura

### Análise da Arquitetura Existente
- **Schemas distribuídos**: `state_store.py` (`1495` linhas), `_content_store.py` (`635` linhas) e `_publishing_store.py` (`349` linhas) criam tabelas com `IF NOT EXISTS` sem `PRAGMA user_version`.
- **Conexões sem timeout**: `StateStore._connect`, `PublishingStore._connect` e `DashboardCollector._open_readonly_db` não configuram `busy_timeout`.
- **Versionamento lógico**: `versioning.py` expõe `WORKSPACE_SCHEMA_VERSION = "1.0.0"`, re-exportado por `state_store.py` e validado por `tests/test_versioning_and_packaging.py`.

### Mapa de Arquitetura e Fronteiras
```mermaid
graph TB
    CLI[cli_py] --> Migrations[sqlite_migrations_py]
    CLI --> Backup[workspace_backup_py]
    CLI --> Doctor[doctor_py]
    StateStore[state_store_py] --> Migrations
    ContentStore[_content_store_py] --> Migrations
    PublishingStore[_publishing_store_py] --> Migrations
    Migrations --> Contracts[contracts_py]
    Migrations --> Versioning[versioning_py]
    Migrations --> SLog[structured_log_py]
    Backup --> Contracts
    Backup --> Versioning
    Backup --> SLog
    Doctor --> Integrity[integrity_py]
    Doctor --> Versioning
    Doctor --> Collector[_dashboard_collector_py]
    Doctor --> SLog
    SLog --> Collector
```

**Integração Arquitetural**:
- **Padrão escolhido**: Opção C (Híbrida) — 4 novos módulos coesos sob `automation/core/` com alterações mínimas e cirúrgicas nas conexões existentes, `versioning.py`, `contracts.py` e `cli.py`.
- **Fronteira de dependências**: `sqlite_migrations.py` não importa `StateStore` (opera sobre `db_path: Path`), eliminando qualquer ciclo de importação. `StateStore`, `ContentStoreMixin` e `PublishingStore` consomem as definições DDL e helpers de conexão de `sqlite_migrations.py`.
- **Conformidade com Steering**: 100% Python 3.12 Standard Library (`sqlite3`, `hashlib`, `json`, `pathlib`, `shutil`, `re`, `uuid`, `os`, `sys`), zero placeholders, `RN-SEC-01` a `RN-SEC-06` intactos.

### Stack Tecnológica

| Camada | Escolha / Versão | Papel na Feature | Notas |
| :--- | :--- | :--- | :--- |
| Runtime / Núcleo | Python 3.12 Stdlib | Migrações, backup online, diagnóstico, logging | Zero deps externas na VM |
| Persistência | SQLite 3 (`sqlite3` stdlib) | `PRAGMA user_version`, `busy_timeout=5000`, `DELETE`, `Connection.backup` | `isolation_level=None` em migrações |
| Integridade / Segurança | `hashlib`, `pathlib`, `re` | Manifesto SHA-256, bloqueio `..`/symlinks, redação | Reaproveita `redact_secrets` |
| CLI | `argparse` + `json` | Subcomandos `migrate-workspace`, `backup-workspace`, `restore-workspace`, `doctor` | Saída JSON determinística |

---

## Fluxos do Sistema

### Fluxo 1: Migração Transacional de Schema (`0 -> 1` e Recusa Futura)
```mermaid
sequenceDiagram
    participant Op as Operador / CLI
    participant Mig as sqlite_migrations
    participant DB as business.db

    Op->>Mig: migrate_database(db_path, correlation_id)
    Mig->>DB: connect(isolation_level=None) + PRAGMA busy_timeout=5000
    Mig->>DB: PRAGMA user_version
    alt user_version > SQLITE_SCHEMA_VERSION
        Mig-->>Op: raise SchemaVersionError (exit_code=1)
    else user_version == SQLITE_SCHEMA_VERSION
        Mig-->>Op: status=ok, migrated=false (idempotente)
    else user_version < SQLITE_SCHEMA_VERSION
        Mig->>DB: PRAGMA journal_mode=DELETE
        Mig->>DB: BEGIN IMMEDIATE
        loop Cada instrução DDL individual da versão alvo
            Mig->>DB: execute(ddl_stmt)
        end
        Mig->>DB: PRAGMA user_version = 1
        alt Sucesso
            Mig->>DB: COMMIT
            Mig-->>Op: status=ok, migrated=true
        else Erro em qualquer etapa
            Mig->>DB: ROLLBACK
            Mig-->>Op: raise MigrationError (exit_code=1)
        end
    end
```

### Fluxo 2: Backup Online e Restauração com Rollback Automático
```mermaid
flowchart TD
    BStart[backup-workspace] --> BPath[Validar root_dir, workspace e backup_dir sem .. / symlinks / zonas proibidas]
    BPath --> BOnline[Abrir business.db em URI ?mode=ro + busy_timeout=5000]
    BOnline --> BCopy[sqlite3.Connection.backup para staging e mover para destino]
    BCopy --> BMeta[Copiar config.json se existir + gerar backup_manifest.json com SHA-256]

    RStart[restore-workspace] --> RPath[Validar backup_path e workspace destino sem .. / symlinks / zonas proibidas]
    RPath --> RCheck[Validar allowlist do manifesto, SHA-256, PRAGMA integrity_check e user_version <= 1]
    RCheck --> RDry{--dry-run?}
    RDry -- Sim --> RPlan[Retornar plano JSON sem alterar destino]
    RDry -- Não --> RPre[Criar pré-backup automático do estado atual]
    RPre --> RSwap[Substituir business.db e config.json + hook on_before_replace]
    RSwap --> RPost[Executar PRAGMA integrity_check no destino]
    RPost -- OK --> RDone[Retornar JSON status=ok]
    RPost -- Falha --> RBack[Rollback automático a partir do pré-backup]
```

---

## Rastreabilidade de Requisitos

| Requisito | Resumo | Componentes | Interfaces / CLI |
| :--- | :--- | :--- | :--- |
| `1.1, 1.2, 1.3, 1.4` | Migrações versionadas, baseline `v1` para `user_version=0`, transacionalidade e recusa de versão futura | `sqlite_migrations.py`, `contracts.py`, `state_store.py` | `migrate_database()`, `migrate-workspace` |
| `1.5` | Paridade com `WORKSPACE_SCHEMA_VERSION = "1.0.0"` | `versioning.py`, `state_store.py` | `SQLITE_SCHEMA_VERSION = 1`, `check-compatibility` |
| `2.1, 2.2, 2.3` | `PRAGMA busy_timeout = 5000` em todas as conexões e `journal_mode = DELETE` apenas em escrita | `sqlite_migrations.py`, `state_store.py`, `_publishing_store.py`, `_dashboard_collector.py` | `configure_sqlite_connection()` |
| `3.1, 3.2, 3.3, 3.4` | Backup online (`Connection.backup`), `config.json`, manifesto SHA-256 e bloqueio de zonas proibidas (`--root-dir`, `workspaces/`, etc.) | `workspace_backup.py`, `contracts.py` | `backup_workspace()`, `backup-workspace` |
| `4.1, 4.2, 4.3, 4.4, 4.5` | Restauração validada, `--dry-run`, pré-backup automático, `integrity_check` pós-cópia e rollback automático | `workspace_backup.py`, `contracts.py` | `restore_workspace()`, `restore-workspace` |
| `5.1, 5.2, 5.3, 5.4` | Diagnóstico `doctor` 100% somente leitura, inspeção de workspaces e status informativo de `ffmpeg`/`ffprobe` | `doctor.py`, `integrity.py`, `versioning.py` | `run_doctor()`, `doctor` |
| `6.1, 6.2` | Log estruturado JSON com `correlation_id` e redação complementar (tokens, links de afiliado, IDs numéricos sensíveis) | `structured_log.py`, `_dashboard_collector.py` | `emit_structured_log()`, `redact_for_observability()` |
| `7.1, 7.2, 7.3, 7.4` | Stdlib pura, zero placeholders, `RN-SEC-01..06`, `manifest.sha256` (`39`), `CHANGELOG.md` (`[Unreleased]`) | Todos os módulos e suíte de testes | `test_quality_gates.py`, `verify-integrity` |

---

## Componentes e Interfaces

| Componente | Domínio / Camada | Intenção | Cobertura Req. | Dependências Chave | Contratos |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `sqlite_migrations.py` | Persistência Core | DDL único `v1`, conexões seguras e migrações transacionais | `1.1–1.4, 2.1–2.3` | `contracts.py` (P0), `versioning.py` (P0), `structured_log.py` (P2) | Service, State |
| `workspace_backup.py` | Persistência / Ops | Backup online e restauração com pré-backup e rollback | `3.1–3.4, 4.1–4.5` | `contracts.py` (P0), `versioning.py` (P0), `sqlite_migrations.py` (P0), `structured_log.py` (P2) | Service, Batch |
| `doctor.py` | Observabilidade | Diagnóstico 100% somente leitura do runtime e workspaces | `5.1–5.4, 6.2` | `integrity.py` (P0), `versioning.py` (P0), `_dashboard_collector.py` (P1), `sqlite_migrations.py` (P0) | Service |
| `structured_log.py` | Observabilidade | Emissão de logs JSON com `correlation_id` e redação estendida | `6.1, 6.2` | `_dashboard_collector.py` (P0) | Service |
| `contracts.py`, `versioning.py`, `cli.py` | Contratos / CLI | Novas exceções, `SQLITE_SCHEMA_VERSION = 1` e 4 subcomandos | `1.4, 1.5, 3–6` | Novos módulos acima | API / CLI |

### Persistência e Migrações

#### `automation/core/sqlite_migrations.py`

| Campo | Detalhe |
| :--- | :--- |
| Intenção | Centralizar DDL baseline `v1`, configuração de conexão SQLite e motor transacional de migrações via `PRAGMA user_version` |
| Requisitos | `1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3` |

**Responsabilidades & Restrições**
- Definir constante `DEFAULT_BUSY_TIMEOUT_MS: int = 5000` e `DEFAULT_JOURNAL_MODE: str = "DELETE"`.
- Expor `configure_sqlite_connection(conn: sqlite3.Connection, *, readonly: bool = False, busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS) -> sqlite3.Connection`:
  - Sempre executa `PRAGMA busy_timeout = <busy_timeout_ms>`.
  - Somente quando `readonly=False`, executa `PRAGMA journal_mode = DELETE`.
- Manter a fonte única das declarações DDL (`BASELINE_CORE_STATEMENTS`, `BASELINE_INFRA_STATEMENTS`, `BASELINE_CONTENT_STATEMENTS`, `BASELINE_PUBLISHING_STATEMENTS`) para evitar duplicação com `state_store.py`, `_content_store.py` e `_publishing_store.py`.
- Proibir `conn.executescript()` nas migrações: usar `sqlite3.connect(db_path, isolation_level=None)` com `BEGIN IMMEDIATE`, executar cada instrução DDL individualmente, definir `PRAGMA user_version = <target_version>` e encerrar com `COMMIT` (ou `ROLLBACK` em qualquer exceção).
- Bloquear explicitamente `user_version > SQLITE_SCHEMA_VERSION` lançando `SchemaVersionError` antes de qualquer alteração.

##### Interface de Serviço
```python
def read_user_version(db_path: Path) -> int: ...
def check_sqlite_schema_compatible(db_path: Path) -> int: ...
def ensure_baseline_schema(conn: sqlite3.Connection, *, set_user_version: bool = False) -> None: ...
def migrate_database(
    db_path: Path,
    *,
    target_version: int | None = None,
    correlation_id: str | None = None,
    on_before_commit: Callable[[int], None] | None = None,
) -> dict[str, Any]: ...
```
- **Pré-condições**: `db_path` é um arquivo SQLite existente (ou recém-criado em `init_workspace`).
- **Pós-condições**: Em sucesso, `PRAGMA user_version == target_version` e todas as 17 tabelas + 2 triggers existem com dados intactos; em falha, `ROLLBACK` restaura o estado anterior sem incremento de `user_version`.

**Notas de Integração**
- `StateStore.init_workspace` cria o banco novo já em `v1` (`PRAGMA user_version = 1`).
- Leituras normais do `StateStore`, `_dashboard_collector.py` e `doctor.py` **não** executam migrações silenciosas; apenas validam compatibilidade (`<= SQLITE_SCHEMA_VERSION` quando aplicável).

---

### Backup e Restauração de Workspace

#### `automation/core/workspace_backup.py`

| Campo | Detalhe |
| :--- | :--- |
| Intenção | Executar backup online consistente e restauração segura com manifesto SHA-256, `--dry-run`, pré-backup e rollback automático |
| Requisitos | `3.1, 3.2, 3.3, 3.4, 4.1, 4.2, 4.3, 4.4, 4.5` |

**Responsabilidades & Restrições**
- **Escopo v1 explícito**: inclui `business.db` e `config.json` (quando presente) + `backup_manifest.json`. Pastas auxiliares (`quarantine/`, `exports/`, `assets/`) ficam documentadas fora do escopo v1.
- **Destino padrão**: quando `--backup-dir` for omitido, usar `root_dir.resolve().parent / ".pp_workspace_backups"`.
- **Validação estrita de caminhos (antes de qualquer I/O)**:
  - Rejeitar `".." in path.parts` antes de `.resolve()`.
  - Rejeitar symlinks nos ancestrais e na árvore (`is_symlink()` / `os.walk(..., followlinks=False)`).
  - Bloquear destino coincidente com `--root-dir` ou dentro das zonas protegidas: `automation`, `.git`, `.sdd`, `tests`, `workspaces` (garantindo que backups não sejam descobertos como workspaces inválidos).
  - Bloquear backup dentro do próprio workspace de origem.
- **Backup online**: abrir `business.db` de origem em `URI ?mode=ro` com `PRAGMA busy_timeout = 5000` e copiar via `source_conn.backup(dest_conn)` para arquivo temporário/staging antes de finalizar o diretório timestamped `<project_slug>_backup_<UTC_TIMESTAMP>`.
- **Restauração**:
  - Validar `backup_manifest.json` com allowlist estrita de artefatos (`{"business.db", "config.json"}` apenas), conferindo `sha256` de cada arquivo, `PRAGMA integrity_check == "ok"` e `PRAGMA user_version <= SQLITE_SCHEMA_VERSION` no banco de backup.
  - Em `--dry-run`: executar todas as validações e retornar o plano JSON sem modificar o workspace de destino.
  - Em execução efetiva: criar pré-backup automático do workspace atual (se já existir), copiar para staging/destino, executar `on_before_replace` (gancho opcional testável) e validar `PRAGMA integrity_check` pós-cópia; qualquer falha aciona rollback automático a partir do pré-backup.

##### Interface de Serviço
```python
def backup_workspace(
    root_dir: Path,
    project_slug: str,
    backup_dir: Path | None = None,
    *,
    correlation_id: str | None = None,
) -> dict[str, Any]: ...

def restore_workspace(
    root_dir: Path,
    project_slug: str,
    backup_path: Path,
    *,
    dry_run: bool = False,
    safety_backup_dir: Path | None = None,
    correlation_id: str | None = None,
    on_before_replace: Callable[[Path], None] | None = None,
) -> dict[str, Any]: ...
```

---

### Diagnóstico e Observabilidade

#### `automation/core/doctor.py`

| Campo | Detalhe |
| :--- | :--- |
| Intenção | Executar diagnóstico completo e estritamente somente leitura do runtime, integridade, compatibilidade e workspaces |
| Requisitos | `5.1, 5.2, 5.3, 5.4, 6.2` |

**Responsabilidades & Restrições**
- Operar 100% em modo somente leitura: nunca criar pastas, arquivos ou alterar `business.db` (abrir SQLite exclusivamente via `URI ?mode=ro` + `PRAGMA busy_timeout = 5000`).
- Capturar exceções esperadas de `verify_integrity` (`IntegrityError`) e `check_compatibility` (`ValidationError`) convertendo-as em status estruturado no relatório JSON sem stacktrace cru.
- Inspecionar `workspaces/` (ignorando `_dashboard` e diretórios ocultos `.`), reportando para cada slug válido:
  - `user_version` (`PRAGMA user_version`), indicando `needs_migration: true` quando `user_version == 0` (informativo, não falha `doctor`) e erro quando `user_version > SQLITE_SCHEMA_VERSION`.
  - `integrity_check` (`PRAGMA integrity_check`).
  - `config_valid` (consistência básica de `config.json` via `load_project_config`).
  - `tables_present` / `missing_core_tables` / `optional_tables_present`.
- Checar ferramentas opcionais (`ffmpeg`, `ffprobe`) via `shutil.which` em campo informativo (`optional_tools`), sem falhar quando ausentes.
- Aplicar redação de segredos em todo o relatório antes do retorno e informar `redaction: {"enabled": True, ...}`.

**Política de Códigos de Saída (`doctor`)**
- **`0` (`status: "ok"` ou `"warning"`)**: `verify_integrity` ok, `check_compatibility` ok, todos os workspaces íntegros com `user_version <= SQLITE_SCHEMA_VERSION` e `config.json` válido (inclui avisos informativos como `ffmpeg`/`ffprobe` ausentes, ausência de workspaces ou workspace legado `user_version = 0` apto para migração).
- **`1` (`status: "error"`, ou `exit_code` específico de integridade se aplicável — padronizado em `1` no comando `doctor` com `overall_ok: false` ou `2` quando `verify_integrity` falhar)**: falha em `verify-integrity`, `check-compatibility`, `PRAGMA integrity_check != "ok"`, `config.json` corrompido ou `PRAGMA user_version > SQLITE_SCHEMA_VERSION`.

#### `automation/core/structured_log.py`

| Campo | Detalhe |
| :--- | :--- |
| Intenção | Fornecer helper minimalista de log estruturado JSON com `correlation_id` e redação de segredos estendida |
| Requisitos | `6.1, 6.2` |

**Responsabilidades & Restrições**
- Gerar `correlation_id` determinístico/UUID (`uuid4().hex[:12]`) quando não fornecido.
- Reutilizar `redact_secrets` de `_dashboard_collector.py` e aplicar camada complementar `redact_for_observability(value)` para:
  - Mascarar chaves/valores sensíveis adicionais: `affiliate_url`, `affiliate_link`, `target_account_id`, `account_id` (preservando metadados não sensíveis como `project_slug` e `correlation_id`).
  - Mascarar URLs com parâmetros de afiliado/rastreamento (`?tag=`, `aff_id=`, `ref=`, etc.) ou URLs em campos de afiliado.
  - Mascarar IDs numéricos longos sensíveis e evitar caminhos internos absolutos desnecessários em mensagens de log.
- Emitir registro JSON estruturado (`timestamp_utc`, `level`, `event`, `correlation_id`, `details`) opcionalmente para `stream` configurável (ex.: `sys.stderr` ou buffer em memória/lista para testes) sem alterar a saída JSON pura de `stdout` da CLI.

---

## Modelos de Dados e Contratos

### Novas Exceções em `automation/core/contracts.py`
- `SchemaVersionError(ValidationError)`: `code="SCHEMA_VERSION_UNSUPPORTED"`, `exit_code=1` — disparada quando `PRAGMA user_version > SQLITE_SCHEMA_VERSION` ou versão de schema incompatível.
- `MigrationError(PromotionPipeError)`: `code="MIGRATION_FAILED"`, `exit_code=1` — disparada quando uma migração falha e sofre rollback.
- `BackupError(PromotionPipeError)`: `code="BACKUP_FAILED"`, `exit_code=1` — disparada em falha de criação ou validação de backup/restauração.

### Formato de `backup_manifest.json`
```json
{
  "manifest_version": "1.0",
  "project_slug": "loja_tech",
  "created_at_utc": "2026-12-29T13:30:00+00:00",
  "core_version": "0.1.0",
  "workspace_schema_version": "1.0.0",
  "sqlite_user_version": 1,
  "scope": ["business.db", "config.json"],
  "excluded_dirs": ["quarantine", "exports", "assets"],
  "artifacts": {
    "business.db": {"sha256": "...", "size_bytes": 12288},
    "config.json": {"sha256": "...", "size_bytes": 256}
  }
}
```

### Contrato CLI (`automation/core/cli.py`)
1. `migrate-workspace --project-slug <slug> [--correlation-id <id>]`
   - Retorna: `{"status": "ok", "project_slug": "...", "correlation_id": "...", "previous_version": 0, "current_version": 1, "migrated": true}`
2. `backup-workspace --project-slug <slug> [--backup-dir <path>] [--correlation-id <id>]`
   - Retorna: `{"status": "ok", "project_slug": "...", "correlation_id": "...", "backup_path": "...", "artifacts": {...}}`
3. `restore-workspace --project-slug <slug> --backup-path <path> [--dry-run] [--safety-backup-dir <path>] [--correlation-id <id>]`
   - Retorna: `{"status": "ok", "project_slug": "...", "correlation_id": "...", "dry_run": false, "restored_from": "...", "safety_backup_path": "..."}`
4. `doctor [--correlation-id <id>]`
   - Retorna: `{"status": "ok"|"warning"|"error", "overall_ok": true|false, "correlation_id": "...", "python_version": "...", "core_version": "0.1.0", "workspace_schema_version": "1.0.0", "sqlite_schema_version": 1, "integrity": {...}, "compatibility": {...}, "optional_tools": {...}, "workspaces": [...], "redaction": {...}}`

---

## Estratégia de Testes
- **Paridade e Migrações (`tests/test_sqlite_migrations.py`)**:
  - Paridade estrutural (tabelas, colunas e triggers) entre banco recém-criado (`init_workspace`) e banco legado (`user_version = 0`) migrado para `v1`.
  - Preservação integral de dados em todas as tabelas (`content_pieces`, `product_dossiers`, `publishing_queue`, `audit_log`, `research_consents`, `strategy_dimensions`, métricas).
  - Idempotência ao rodar `migrate-workspace` duas vezes; rollback integral quando `on_before_commit` injeta falha; recusa determinística para `user_version = 99`; verificação de `PRAGMA busy_timeout = 5000` e `journal_mode = DELETE`.
- **Backup e Restauração (`tests/test_workspace_backup.py`)**:
  - Backup online consistente com conexão ativa, inclusão de `config.json` e `backup_manifest.json` com SHA-256.
  - Bloqueio de `--root-dir`, `workspaces/`, `automation/`, `.git/`, `.sdd/`, `tests/`, `..` e symlinks.
  - Restauração com `--dry-run`, rejeição de manifesto com arquivo fora da allowlist ou hash adulterado, pré-backup automático e rollback automático em falha simulada (`on_before_replace`).
- **Diagnóstico e Log (`tests/test_doctor_and_logging.py`)**:
  - `doctor` 100% somente leitura (verificando que `user_version = 0` não é alterado e nenhum arquivo é criado), detecção de `integrity_check` corrompido, `user_version = 99`, `ffmpeg`/`ffprobe` ausente sem falhar, e redação de tokens/links de afiliado/IDs numéricos sensíveis.
  - Subcomandos via `cli.main(...)` e atualização de `CHANGELOG.md` (`## [Unreleased]`), `README.md` e `automation/manifest.sha256` (`39` arquivos) na fase de implementação.
