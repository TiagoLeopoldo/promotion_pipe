# Análise de Lacunas (*Gap Analysis*) — `sqlite-migrations-backup-doctor`

## 1. Investigação do Estado Atual (*Current State*)

A inspeção direta do repositório base (`v0.1.0`, `142` testes passando, `90%` de cobertura em `automation/core/`, `35` arquivos em `automation/manifest.sha256`) revelou os seguintes fatos:

### 1.1 Estado Real do Schema SQLite (`business.db`)
Atualmente existem **17 tabelas**, **2 triggers** e **0 índices explícitos** (`CREATE INDEX`) distribuídos em três módulos, **sem uso de `PRAGMA user_version`** (todos os bancos existentes possuem `user_version = 0`):

1. **`automation/core/state_store.py` (`1495` linhas)**:
   - **`_init_schema`** (criado na inicialização do workspace):
     - `project_metadata` (PK: `project_slug`)
     - `research_consents` (PK: `consent_id`)
     - `external_actions` (PK: `action_id`, UNIQUE: `idempotency_key`)
     - `audit_log` (PK: `id AUTOINCREMENT`) + **2 triggers**: `trg_audit_log_no_update` (`BEFORE UPDATE`) e `trg_audit_log_no_delete` (`BEFORE DELETE`)
     - `strategy_dimensions` (PK: `id AUTOINCREMENT`, UNIQUE `(project_slug, dimension, version)`) — também garantida via `_ensure_strategy_schema`
     - `visual_assets` (PK: `(project_slug, asset_type)`)
     - `social_metric_snapshots` (PK: `id AUTOINCREMENT`) — também garantida via `_ensure_analytics_schema`
     - `marketplace_imports` (PK: `import_id`, UNIQUE `(project_slug, file_sha256)`)
     - `marketplace_metrics` (PK: `id AUTOINCREMENT`)
   - **`_ensure_infra_schema`** (migração *lazy* em runtime):
     - `channel_states` (PK: `(project_slug, channel, step_key)`)
     - `published_endpoints` (PK: `(project_slug, endpoint_type)`)
2. **`automation/core/_content_store.py` (`635` linhas)**:
   - **`_ensure_content_schema`** (migração *lazy* em runtime):
     - `product_dossiers` (PK: `id AUTOINCREMENT`, UNIQUE `(project_slug, product_id)`)
     - `content_pieces` (PK: `id AUTOINCREMENT`, UNIQUE `(project_slug, piece_id)`)
     - `content_scenes` (PK: `id AUTOINCREMENT`, UNIQUE `(project_slug, piece_id, scene_index)`)
     - `content_media_layers` (PK: `id AUTOINCREMENT`, UNIQUE `(project_slug, piece_id, media_id)`)
3. **`automation/core/_publishing_store.py` (`349` linhas)**:
   - **`_ensure_schema`** (migração *lazy* em runtime):
     - `publishing_queue` (PK: `id AUTOINCREMENT`, UNIQUE `(project_slug, queue_id)`)
     - `publishing_idempotency_keys` (PK: `id AUTOINCREMENT`, UNIQUE `(project_slug, idempotency_key)`)

#### Promoção Segura e Idempotente de Workspaces Legados (`user_version = 0` → `v1`)
Como todos os `CREATE TABLE` e `CREATE TRIGGER` atuais já usam `IF NOT EXISTS`, um workspace legado (`user_version = 0`) pode ser promovido para o baseline `v1` executando:
- Validação prévia: se `PRAGMA user_version > MAX_SUPPORTED_USER_VERSION`, recusar imediatamente antes de qualquer escrita.
- Se `user_version == 0`: dentro de transação explícita (`BEGIN IMMEDIATE`), executar o conjunto consolidado e idempotente de `CREATE TABLE IF NOT EXISTS` / `CREATE TRIGGER IF NOT EXISTS` das **17 tabelas e 2 triggers** (garantindo que tabelas opcionais criadas de forma *lazy* também existam), sem `DROP`/`ALTER` destrutivo, preservando 100% dos registros existentes (`content_pieces`, `product_dossiers`, `publishing_queue`, `audit_log`, `research_consents`, `strategy_dimensions`, métricas e relatórios) e atualizando `PRAGMA user_version = 1` dentro da mesma transação (ou imediatamente após `COMMIT` caso `executescript` seja evitado em favor de `execute` individuais — ponto importante de implementação para atomicidade em Python `sqlite3`, pois `conn.executescript()` emite `COMMIT` implícito).

### 1.2 Conexões SQLite, `busy_timeout` e Avaliação Técnica: `DELETE` vs. `WAL`
Atualmente, nenhuma conexão em `state_store.py`, `_publishing_store.py` ou `_dashboard_collector.py` configura `busy_timeout` ou `journal_mode`.

| Critério | Rollback Journal (`DELETE`, padrão SQLite) | Write-Ahead Logging (`WAL`) |
| :--- | :--- | :--- |
| **VM Meta Muse (ext4 em `~/`)** | Estável, sem arquivos laterais persistentes. | Funciona, mas gera `-wal` e `-shm` enquanto houver conexões abertas. |
| **WSL / Sistemas montados (`/mnt/c/` / 9P)** | Totalmente compatível e seguro. | Risco conhecido de falha/corrupção em `mmap`/`shm` fora do ext4 nativo. |
| **Leitor `URI ?mode=ro` (`_dashboard_collector.py`)** | Lê diretamente `business.db` sem precisar criar/acessar `-shm`. | Se houver processo aberto ou encerramento abrupto sem checkpoint, leitor `?mode=ro` pode falhar ao tentar criar/mapear `-shm` ou não ver dados não checkpointados. |
| **Backup (`sqlite3.Connection.backup`)** | Arquivo único autocontido em repouso (`business.db`). | `Connection.backup` funciona, mas arquivos `-wal`/`-shm` residuais confundem inspeções e cópias auxiliares. |

**Recomendação técnica:**
- Configurar explicitamente **`PRAGMA busy_timeout = 5000`** (5.000 ms) em **todas** as conexões SQLite (`StateStore._connect`, `PublishingStore._connect`, `DashboardCollector._open_readonly_db` e novos módulos).
- Manter **`journal_mode = DELETE`** (padrão seguro) nas conexões de escrita, evitando `WAL` neste perfil de carga (baixo paralelismo de escrita com leitores `?mode=ro` frequentes e suporte contínuo a VM Meta Muse + WSL).

### 1.3 Padrões Existentes Reutilizáveis
- **Confinamento e proteção de symlinks**: `resolve_confined_path` em `state_store.py` e os helpers `_assert_no_parent_segments`, `_assert_no_symlinks_in_ancestors`, `_assert_tree_has_no_symlinks` e `_assert_outside_protected_zones` em `skills_updater.py` (`411` linhas).
- **Redação de segredos**: `redact_string` e `redact_secrets` em `_dashboard_collector.py` (`517` linhas), que já mascaram chaves sensíveis (`token`, `secret`, `password`, `api_key`, etc.) e padrões (`Bearer ...`, `sk-...`, `ghp_...`, `AKIA...`). Para `doctor` e logs, será necessário estender/complementar redação para **links de afiliado crus** e **IDs numéricos sensíveis** quando aplicável.
- **Integridade e versão**: `verify_integrity` em `integrity.py` (`88` linhas) e `get_version_info` / `check_compatibility` em `versioning.py` (`231` linhas).

### 1.4 Relação entre `PRAGMA user_version` e `WORKSPACE_SCHEMA_VERSION = "1.0.0"`
- `WORKSPACE_SCHEMA_VERSION = "1.0.0"` (`automation/core/versioning.py`, re-exportado por `state_store.py` e verificado literalmente em `tests/test_versioning_and_packaging.py:70`) define o **contrato lógico SemVer** da estrutura do workspace (`config.json` + `business.db` + `quarantine/`).
- `PRAGMA user_version` (inteiro `>= 0`) define a **revisão física do schema SQLite** dentro de `business.db`.
- **Integração sem quebra:** `WORKSPACE_SCHEMA_VERSION` permanece `"1.0.0"`. `versioning.py` pode expor a constante complementar `SQLITE_SCHEMA_VERSION: int = 1` (e opcionalmente informar `sqlite_user_version` no resultado de `check_compatibility` quando `--project-slug` for informado), mantendo 100% de retrocompatibilidade com `user_version = 0` e com os testes existentes.

---

## 2. Mapa de Requisitos para Ativos (*Requirement-to-Asset Map*) e Delta Previsto

| Requisito | Ativos Existentes Relacionados | Lacunas Identificadas (*Gaps*) | Classificação do Delta |
| :--- | :--- | :--- | :--- |
| **Req. 1 (Migrações SQLite)** | `state_store.py`, `_content_store.py`, `_publishing_store.py`, `versioning.py`, `contracts.py` | **[Missing]** Registro ordenado de migrações por `PRAGMA user_version`, execução transacional sem `executescript`, recusa de `user_version` futura, erro estruturado específico em `contracts.py`. | **ADDED** (`sqlite_migrations.py`) + **MODIFIED** (`state_store.py`, `contracts.py`, `versioning.py`, `cli.py`) |
| **Req. 2 (Concorrência / `busy_timeout`)** | `state_store.py`, `_publishing_store.py`, `_dashboard_collector.py` | **[Missing]** `PRAGMA busy_timeout` ausente em todas as conexões; política de journal implícita. **[Constraint]** `_dashboard_collector.py` usa `URI ?mode=ro`. | **MODIFIED** (`state_store.py`, `_publishing_store.py`, `_dashboard_collector.py`) |
| **Req. 3 & 4 (Backup & Restauração)** | `skills_updater.py` (padrões de confinamento/manifesto), `state_store.py`, `cli.py` | **[Missing]** Backup online via `sqlite3.Connection.backup`, manifesto SHA-256 de workspace, restauração com `--dry-run`, `PRAGMA integrity_check`, pré-backup automático e rollback em falha. | **ADDED** (`workspace_backup.py`) + **MODIFIED** (`cli.py`) |
| **Req. 5 (`doctor` somente leitura)** | `integrity.py`, `versioning.py`, `_dashboard_collector.py`, `cli.py` | **[Missing]** Subcomando `doctor` consolidando Python/core, `verify-integrity`, `check-compatibility`, inspeção RO de workspaces (`user_version`, `integrity_check`, `config.json`, tabelas), checagem informativa de `ffmpeg`/`ffprobe` (`shutil.which`) e status de redação. | **ADDED** (`doctor.py`) + **MODIFIED** (`cli.py`) |
| **Req. 6 (Log JSON + Redação)** | `_dashboard_collector.py` (`redact_secrets`) | **[Missing]** Helper minimalista de log estruturado JSON com `correlation_id`; redação complementar de links de afiliado crus e IDs numéricos sensíveis. | **ADDED** (`structured_log.py`) |
| **Req. 7 (Qualidade, Manifest, Docs)** | `automation/manifest.sha256`, `tests/`, `README.md`, `CHANGELOG.md` | **[Constraint]** Manter 100% Python 3.12 stdlib (AST), zero placeholders, `RN-SEC-01..06` intactos, zero alteração em `workspaces/` real e specs históricas. | **MODIFIED** (`automation/manifest.sha256`, `README.md`, `CHANGELOG.md`) + **ADDED** (novos testes em `tests/`) |
| **Preservados** | `security_guard.py`, `analytics_engine.py`, `content_engine.py`, `publishing_engine.py`, `dashboard_engine.py`, `skills_updater.py`, `automation/skills/pp_*`, `.github/workflows/ci.yml`, `pyproject.toml`, `LICENSE`, `AGENTS.md` | Nenhuma alteração funcional necessária nos motores de negócio ou skills `pp_*`. | **PRESERVED** |

### Impacto Previsto em `automation/manifest.sha256`
- Base atual: **`35` arquivos** verificados.
- Com a modularização recomendada (4 novos módulos em `automation/core/`: `sqlite_migrations.py`, `workspace_backup.py`, `doctor.py`, `structured_log.py`), o manifesto passará de **`35` para `39` arquivos** (ou **`38`** caso `structured_log` seja incorporado, mantendo preferência pelos 4 módulos coesos). O workflow `.github/workflows/ci.yml` já não trava contagem literal.

---

## 3. Opções de Abordagem e Trade-offs

### Opção A: Estender Componentes Existentes (`state_store.py` e `cli.py`)
- **Descrição:** Adicionar migrações, backup/restauração, `doctor` e logging diretamente em `state_store.py` e `cli.py`.
- **Prós:** Nenhum arquivo novo no `manifest.sha256`.
- **Contras:** `state_store.py` (`1495` linhas) e `cli.py` (`1173` linhas) já são os maiores arquivos do núcleo; mistura responsabilidades distintas (persistência de domínio vs. ciclo de vida de backup/diagnóstico) e dificulta testes unitários isolados.

### Opção B: Criar Apenas Novos Módulos Isolados
- **Descrição:** Criar `sqlite_migrations.py`, `workspace_backup.py`, `doctor.py` e `structured_log.py` sem tocar em `state_store.py`, `_publishing_store.py` ou `_dashboard_collector.py`.
- **Prós:** Zero risco de regressão imediata nos arquivos existentes.
- **Contras:** Conexões existentes continuariam sem `busy_timeout` e sem verificação de `PRAGMA user_version` futuro ao abrir `business.db`.

### Opção C: Abordagem Híbrida (Recomendada)
- **Descrição:** Concentrar as novas capacidades em **4 módulos coesos** sob `automation/core/` (`sqlite_migrations.py`, `workspace_backup.py`, `doctor.py`, `structured_log.py`), integrando apenas os pontos mínimos necessários nos existentes:
  - `contracts.py`: exceções determinísticas para erro de versão futura/migração e backup/restauração.
  - `state_store.py`, `_publishing_store.py`, `_dashboard_collector.py`: aplicar `PRAGMA busy_timeout = 5000` (e em `state_store.py` garantir verificação/migração segura ao inicializar/abrir).
  - `versioning.py`: expor `SQLITE_SCHEMA_VERSION = 1` mantendo `WORKSPACE_SCHEMA_VERSION = "1.0.0"`.
  - `cli.py`: registrar subcomandos finos delegando aos novos módulos.
- **Prós:** Mantém `state_store.py` e `cli.py` enxutos, facilita cobertura de testes unitários >90%, reutiliza `redact_secrets` e regras de confinamento sem duplicação.
- **Contras:** Adiciona 4 arquivos ao `automation/manifest.sha256` (`35` → `39`) e exige cuidado na ordem de dependências entre `state_store.py` e `sqlite_migrations.py` para evitar imports circulares.

---

## 4. Estimativa de Esforço, Risco e Pontos para a Fase de Design

- **Esforço estimado:** **M (3–5 dias)** — padrões de confinamento, manifestos SHA-256, `sqlite3` e CLI JSON já estão consolidados no projeto; a complexidade concentra-se em atomicidade de migrações, rollback de restauração e casos de borda de redação/symlinks.
- **Risco:** **Médio** — principal risco é regressão em conexões SQLite (`executescript` vs. transações explícitas em Python 3.12) ou colisão com testes existentes de `WORKSPACE_SCHEMA_VERSION` e `audit_log` triggers.

### Decisões e Itens para Pesquisar/Detalhar no `design.md`
1. **Atomicidade de `PRAGMA user_version` + DDL:** Evitar `conn.executescript()` durante migrações (pois faz *commit* implícito) e executar comandos DDL individuais dentro de `BEGIN IMMEDIATE` ... `COMMIT` com `PRAGMA user_version = <v>` na mesma transação.
2. **Reutilização sem duplicação de confinamento e redação:** Avaliar extrair/compartilhar helpers de validação de path/symlink entre `skills_updater.py` e `workspace_backup.py` (ou reutilizá-los diretamente) e estender a redação para URLs de afiliado/IDs numéricos no `doctor` e `structured_log.py` sem quebrar os testes existentes de `test_dashboard_engine.py`.
3. **Contrato exato dos subcomandos CLI:** Definir nomes e flags determinísticos (ex.: `migrate-workspace`, `backup-workspace`, `restore-workspace`, `doctor`) mantendo 100% de compatibilidade com os subcomandos já existentes.
4. **Cobertura de testes:** Planejar testes TDD dedicados para promoção de banco legado (`user_version = 0` com dados reais em todas as tabelas principais), recusa de `user_version = 99`, rollback de migração com falha simulada, backup online sob conexão ativa, restauração com `--dry-run` e rollback em falha simulada, e `doctor` estritamente somente leitura.
