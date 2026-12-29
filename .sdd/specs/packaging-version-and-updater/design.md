# Documento de Design Técnico — `packaging-version-and-updater`

## Visão Geral
**Propósito**: Esta especificação entrega empacotamento padrão Python (`LICENSE` proprietário e `pyproject.toml`), fonte única da verdade para versionamento semântico e compatibilidade (`automation/core/versioning.py`), histórico rastreável (`CHANGELOG.md`), documentação operacional (`README.md`) e um instalador/atualizador seguro e transacional para as 6 skills `pp_*` (`automation/core/skills_updater.py`) exposto via `automation/core/cli.py`.
**Usuários**: O operador do Meta Muse (para instalar, verificar compatibilidade, atualizar e reverter skills na VM sem `pip install`) e o mantenedor do repositório (para controle de versão, release manual e portões de CI).
**Impacto**: Eleva `automation/manifest.sha256` de `33` para `35` arquivos protegidos, elimina a cópia manual de pastas na VM e garante paridade estrita entre `pyproject.toml` e o núcleo em runtime.

### Objetivos
- Estabelecer `CORE_VERSION = "0.1.0"`, `SKILLS_COMPATIBILITY_RANGE = ">=0.1.0,<0.2.0"` e `WORKSPACE_SCHEMA_VERSION = "1.0.0"` em fonte única stdlib-only.
- Formalizar licença proprietária (`All Rights Reserved`, Copyright 2026 Tiago de Noronha Leopoldo) e `pyproject.toml` PEP 621 alinhado com `requirements-dev.txt`.
- Prover fluxo determinístico, idempotente e auditável (`sync-skills` e `rollback-skills`) com `verify-integrity` antes e depois, backup timestamped, `--dry-run`, rollback automático em falha e isolamento estrito (`RN-SEC-06`).

### Não-Objetivos
- Não criar tags Git nem publicar releases no GitHub automaticamente.
- Não criar `CONTRIBUTING.md`.
- Não alterar as 6 pastas `automation/skills/pp_*/`, `workspaces/`, `AGENTS.md` ou especificações históricas homologadas.
- Não adicionar dependências externas ao núcleo (`automation/core/`).

---

## Arquitetura

### Análise da Arquitetura Existente
- O Plano 1 (`automation/`) é protegido por `automation/manifest.sha256` (`integrity.py`, `RN-SEC-01`).
- `SecurityGuard.assert_runtime_immutability` bloqueia escritas em `automation/` e `custom-skills/` durante fluxos normais de agentes; comandos explícitos de manutenção/deploy na CLI (`build-manifest`, e agora `sync-skills` / `rollback-skills`) operam sob autorização direta do operador fora do fluxo de agente.
- `StateStore` gerencia `workspaces/<project_slug>/business.db` e `config.json`, ainda sem constante centralizada de versão de schema.

### Mapa de Arquitetura e Fronteiras
```mermaid
graph TB
    CLI[cli_py] --> Versioning[versioning_py]
    CLI --> Updater[skills_updater_py]
    CLI --> Integrity[integrity_py]
    InitPkg[core_init_py] --> Versioning
    StateStore[state_store_py] --> Versioning
    Updater --> Integrity
    Updater --> Versioning
    Updater --> Contracts[contracts_py]
    Versioning --> SkillsDir[automation_skills_pp]
    Updater --> TargetDir[target_skills_dir]
    Updater --> BackupDir[backup_dir]
```

**Integração Arquitetural**:
- **Padrão escolhido**: Módulos dedicados (`versioning.py` + `skills_updater.py`) acoplados à `cli.py` (Opção B aprovada).
- **Fronteiras de domínio**: `versioning.py` detém constantes de versão, parser stdlib de `skill.yaml` e checagem de compatibilidade; `skills_updater.py` detém validação de fronteiras de caminho, diff SHA-256, backup timestamped, sincronização e rollback; `integrity.py` permanece exclusivo para `manifest.sha256`.
- **Conformidade com Steering**: 100% Python 3.12 Standard Library, zero placeholders em `automation/`, invariantes `RN-SEC-01` a `RN-SEC-06` preservados.

### Stack Tecnológica

| Camada | Escolha / Versão | Papel na Feature | Notas |
| --- | --- | --- | --- |
| Runtime / Núcleo | Python 3.12 Stdlib (`pathlib`, `hashlib`, `shutil`, `json`, `re`, `dataclasses`, `datetime`) | Versionamento, parser YAML mínimo, cópia/backup/rollback | Zero deps externas na VM |
| Empacotamento | PEP 621 (`pyproject.toml`) + `LICENSE` | Metadados, Python `>=3.12`, extras `dev` | `dependencies = []` |
| Testes / CI | `pytest`, `pytest-cov`, `pyyaml`, `tomllib` (stdlib) | Paridade `pyproject.toml`, testes de falha simulada e portões | Alinhado a `requirements-dev.txt` |

---

## Fluxos do Sistema

### Fluxo Transacional de `sync-skills`

```mermaid
sequenceDiagram
    participant Op as Operador_CLI
    participant Up as skills_updater
    participant Int as integrity_py
    participant Ver as versioning_py
    participant Dst as target_skills_dir
    participant Bkp as backup_dir

    Op->>Up: sync_skills(root, target, backup, dry_run)
    Up->>Int: verify_integrity(automation_dir, manifest)
    Up->>Ver: check_compatibility(root_dir)
    Up->>Up: validate_paths_and_symlinks(root, target, backup)
    Up->>Up: diff_authorized_pp_skills_sha256()
    alt dry_run ou todas unchanged
        Up-->>Op: Relatorio JSON sem escrita e sem backup
    else ha created ou updated
        Up->>Bkp: create_timestamped_backup_with_manifest()
        Up->>Dst: copy_authorized_6_pp_skills()
        alt sucesso
            Up->>Int: verify_integrity(automation_dir, manifest)
            Up-->>Op: Relatorio JSON status ok
        else erro na copia ou pos_validacao
            Up->>Dst: restore_from_backup_and_remove_newly_created()
            Up-->>Op: Erro deterministico com rollback_executed true
        end
    end
```

---

## Rastreabilidade de Requisitos

| Requisito | Resumo | Componentes | Interfaces / Arquivos | Fluxos |
| --- | --- | --- | --- | --- |
| 1.1, 1.2, 1.3, 1.4 | Licença proprietária, `pyproject.toml` PEP 621, sem `CONTRIBUTING.md`, sem `pip install` na VM | Empacotamento | `LICENSE`, `pyproject.toml`, `requirements-dev.txt` | — |
| 2.1, 2.2, 2.3, 2.4 | Fonte única de versão, paridade `pyproject.toml`, CLI `version` e `check-compatibility` | `versioning.py`, `cli.py`, `__init__.py`, `state_store.py` | `get_version_info`, `check_compatibility` | — |
| 3.1, 3.2, 3.3 | `CHANGELOG.md`, docs de SemVer/release manual/rollback no `README.md`, sem tags automáticas | Documentação | `CHANGELOG.md`, `README.md` | — |
| 4.1–4.8 | `sync-skills`, `verify-integrity` antes/depois, backup timestamped, `--dry-run`, idempotência, JSON, `rollback-skills` | `skills_updater.py`, `cli.py`, `integrity.py` | `sync_skills`, `rollback_skills` | Fluxo `sync-skills` |
| 5.1, 5.2, 5.3, 5.4 | Isolamento de skills legadas (`RN-SEC-06`), bloqueio de zonas protegidas/traversal/symlinks, rollback automático | `skills_updater.py`, `contracts.py`, `security_guard.py` | `validate_target_and_backup_paths`, `PathTraversalError`, `LegacySkillAccessError` | Fluxo `sync-skills` |
| 6.1, 6.2, 6.3, 6.4 | AST stdlib-only, zero placeholders/segredos, `manifest.sha256` (35 arquivos), preservação histórica | Portões e Testes | `tests/test_quality_gates.py`, `tests/test_versioning_and_packaging.py`, `tests/test_skills_updater.py` | — |

---

## Componentes e Interfaces

| Componente | Camada | Intenção | Cobertura Req | Dependências | Contratos |
| --- | --- | --- | --- | --- | --- |
| `automation/core/versioning.py` | Core / Domínio | Fonte única de versão SemVer, parser stdlib de `skill.yaml` e compatibilidade | 2.1–2.4, 6.1 | `contracts.py` (P0) | Service |
| `automation/core/skills_updater.py` | Core / Deploy | Sincronização idempotente, backup, rollback automático/explícito e isolamento `pp_*` | 4.1–4.8, 5.1–5.4, 6.1 | `integrity.py` (P0), `versioning.py` (P0), `contracts.py` (P0) | Service, State |
| `automation/core/cli.py` | Core / Interface | Subcomandos `version`, `check-compatibility`, `sync-skills`, `rollback-skills` | 2.3, 4.1–4.8 | `versioning.py` (P0), `skills_updater.py` (P0) | API/CLI JSON |
| `automation/core/__init__.py` & `state_store.py` | Core / Reexport | Reexportar `__version__` e `WORKSPACE_SCHEMA_VERSION` sem duplicação | 2.1 | `versioning.py` (P0) | State |
| Empacotamento & Docs | Raiz do Repo | `LICENSE`, `pyproject.toml`, `CHANGELOG.md`, `README.md` | 1.1–1.4, 3.1–3.3 | — | Artefatos |

### Core / Domínio: `automation/core/versioning.py`

| Campo | Detalhe |
| --- | --- |
| Intenção | Centralizar versões oficiais do núcleo, skills e schema, e validar compatibilidade sem dependências externas |
| Requisitos | 2.1, 2.2, 2.3, 2.4, 6.1 |

**Constantes Canônicas**:
- `CORE_VERSION: str = "0.1.0"`
- `SKILLS_COMPATIBILITY_RANGE: str = ">=0.1.0,<0.2.0"`
- `WORKSPACE_SCHEMA_VERSION: str = "1.0.0"`
- `AUTHORIZED_PP_SKILLS: tuple[str, ...] = ("pp_analytics", "pp_content_production", "pp_infra_channels", "pp_orchestrator", "pp_publishing", "pp_strategy_brand")`

**Contratos de Serviço**:
- `parse_semver(version_str: str) -> tuple[int, int, int]`: valida formato `MAJOR.MINOR.PATCH` estrito; levanta `ValidationError` caso inválido.
- `satisfies_semver_range(version_str: str, range_expr: str) -> bool`: avalia comparadores separados por vírgula (`>=`, `<=`, `>`, `<`, `==`).
- `parse_skill_yaml_minimal(yaml_path: Path) -> dict[str, Any]`: parser 100% stdlib que extrai `name`, `title`, `description`, `category`, `include_in_prompt` e campos opcionais `min_core_version` e `core_version_range` (sem `PyYAML`).
- `get_version_info(root_dir: Path) -> dict[str, Any]`: retorna `core_version`, `skills_compatibility_range`, `workspace_schema_version` e lista `authorized_skills`.
- `check_compatibility(root_dir: Path, project_slug: str | None = None) -> dict[str, Any]`:
  1. Valida `CORE_VERSION` contra `SKILLS_COMPATIBILITY_RANGE`.
  2. Verifica existência das 6 pastas exatas em `AUTHORIZED_PP_SKILLS` sob `root_dir / "automation" / "skills"`, presença de `SKILL.md` e `skill.yaml`, igualdade `name == folder.name` e `include_in_prompt is True` exclusivo de `pp_orchestrator`.
  3. Se `skill.yaml` declarar `min_core_version` ou `core_version_range`, valida compatibilidade com `CORE_VERSION`; em caso de incompatibilidade, levanta `ValidationError` com `code="VERSION_INCOMPATIBLE"` e detalhes da skill divergente.
  4. Quando `project_slug` é informado (ou `workspaces/` existe com projetos), valida compatibilidade básica de `config.json` / `business.db` contra `WORKSPACE_SCHEMA_VERSION`.

### Core / Deploy: `automation/core/skills_updater.py`

| Campo | Detalhe |
| --- | --- |
| Intenção | Instalar, atualizar e reverter exclusivamente as 6 skills `pp_*` com integridade, backup e rollback automático |
| Requisitos | 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 5.1, 5.2, 5.3, 5.4 |

**Política de Confinamento e Isolamento (`5.1`, `5.2`)**:
- `--target-skills-dir` e `--backup-dir` **podem** apontar para diretórios explícitos fora de `--root-dir` (ex.: `~/workspace/custom-skills` na VM do Meta Muse).
- Quando `--backup-dir` for omitido, assume `<target_skills_dir.parent>/.pp_skills_backups`.
- Bloqueia com `PathTraversalError` se:
  - Qualquer caminho contiver segmentos `..` não resolvidos de forma segura ou for symlink apontando para fora do respectivo limite (origem `automation/skills/<pp_*>`, destino `target_skills_dir`, ou `backup_dir`).
  - `target_skills_dir` ou `backup_dir` coincidir com ou estiver dentro de zonas protegidas de `root_dir`: `automation/`, `.git/`, `.sdd/`, `tests/`, `workspaces/`.
  - `backup_dir` coincidir com ou estiver dentro de `target_skills_dir` (ou vice-versa).
- Qualquer diretório no destino cujo nome **não** pertença a `AUTHORIZED_PP_SKILLS` é estritamente ignorado (`RN-SEC-06`), nunca lido como alvo, alterado ou removido em `sync-skills` ou `rollback-skills`.

**Idempotência e Backup (`4.2`, `4.5`, `4.6`)**:
- Calcula mapa `{posix_rel_path: sha256_normalizado_lf}` para cada uma das 6 skills na origem e no destino.
- Classifica cada skill em:
  - `created`: pasta ausente no destino.
  - `updated`: pasta presente no destino com diferença de arquivos ou hashes.
  - `unchanged`: mapa SHA-256 idêntico entre origem e destino.
- Se `dry_run=True` ou todas as 6 skills estiverem `unchanged`, não altera o destino e não cria backup (`backup_path: null`).
- Caso contrário, cria `<backup_dir>/pp_skills_backup_<YYYYMMDDTHHMMSSffffffZ>/` contendo:
  - Cópia das pastas `pp_*` que já existiam no destino.
  - `backup_manifest.json` com `core_version`, `created_at_utc`, `target_skills_dir` e `skills: {skill_name: {"existed": bool}}`.

**Rollback Automático e Gancho Testável (`4.8`, `5.3`)**:
- Assinatura interna: `sync_skills(root_dir: Path, target_skills_dir: Path, backup_dir: Path | None = None, dry_run: bool = False, on_before_replace: Callable[[str], None] | None = None) -> dict[str, Any]`.
- Fluxo protegido por `try/except`:
  1. `verify_integrity(automation_dir, manifest_path)` antes de copiar.
  2. `check_compatibility(root_dir)`.
  3. Validação de caminhos, symlinks e zonas protegidas.
  4. Classificação SHA-256; se `dry_run` ou tudo `unchanged`, retorna relatório.
  5. Criação do backup timestamped com `backup_manifest.json`.
  6. Para cada skill em `created` ou `updated`: invoca `on_before_replace(skill_name)` (se fornecido), substitui a pasta no destino com cópia limpa sem symlinks.
  7. `verify_integrity(automation_dir, manifest_path)` após a cópia.
  8. Em qualquer exceção nos passos 6–7, executa `_restore_from_backup(backup_path, target_skills_dir)` — restaurando pastas com `existed=True` e removendo pastas recém-criadas com `existed=False` — e propaga erro estruturado (`PromotionPipeError` com `details.rollback_executed = True` e `details.backup_path`).
- `rollback_skills(root_dir: Path, target_skills_dir: Path, backup_path: Path) -> dict[str, Any]`:
  - Executa `verify_integrity` antes, valida `backup_manifest.json` e confinamento, restaura apenas as 6 skills `AUTHORIZED_PP_SKILLS` preservando skills legadas e retorna relatório JSON.

### Core / Interface: `automation/core/cli.py`

Todos os 4 novos subcomandos possuem `--help` com exemplos literais e saída JSON determinística:

1. **`version`**
   - Flags: nenhuma específica além de `--root-dir`.
   - Saída JSON: `{"status": "ok", "core_version": "0.1.0", "skills_compatibility_range": ">=0.1.0,<0.2.0", "workspace_schema_version": "1.0.0", "authorized_skills": [...]}`.
2. **`check-compatibility`**
   - Flags: `--project-slug` (opcional).
   - Gate: `verify_integrity` antes da checagem.
   - Saída JSON: `{"status": "ok", "compatible": true, "core_version": "0.1.0", "skills_checked": [...], "workspace_schema_version": "1.0.0"}`.
3. **`sync-skills`**
   - Flags: `--target-skills-dir` (obrigatório), `--backup-dir` (opcional), `--dry-run` (flag booleana).
   - Saída JSON: `{"status": "ok", "dry_run": false, "core_version": "0.1.0", "target_skills_dir": "...", "backup_path": "...|null", "created": [...], "updated": [...], "unchanged": [...], "integrity_verified": true}`.
4. **`rollback-skills`**
   - Flags: `--target-skills-dir` (obrigatório), `--backup-path` (obrigatório).
   - Saída JSON: `{"status": "ok", "target_skills_dir": "...", "backup_path": "...", "restored": [...], "removed": [...], "integrity_verified": true}`.

### Empacotamento, Licença, Changelog e Documentação
- **`LICENSE`**: texto proprietário padrão *All Rights Reserved* (`Copyright (c) 2026 Tiago de Noronha Leopoldo. All Rights Reserved.`).
- **`pyproject.toml`**:
  - `[build-system]`: `setuptools` padrão PEP 517/518.
  - `[project]`: `name = "promotion-pipe"`, `version = "0.1.0"`, `requires-python = ">=3.12"`, `license = { file = "LICENSE" }`, `dependencies = []`, classifier `"License :: Other/Proprietary License"`, `[project.optional-dependencies] dev` espelhando exatamente `requirements-dev.txt`.
- **`CHANGELOG.md`**: formato *Keep a Changelog* documentando `[0.1.0]` com marcos consolidados desde a fundação até empacotamento/atualizador.
- **`README.md`**: substituir instruções de cópia manual por `python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe sync-skills --target-skills-dir ~/workspace/custom-skills`, documentar SemVer, release manual (sem tags/releases automáticas), rollback com `rollback-skills`, e remover qualquer contagem literal fixa de `33` arquivos.

---

## Tratamento de Erros

- **`IntegrityError` (`exit_code=2`, `RN-SEC-01`)**: disparado se `verify-integrity` falhar antes ou depois de `sync-skills` (neste último caso, após rollback automático).
- **`PathTraversalError` (`exit_code=3`, `RN-SEC-03`)**: disparado em `..`, symlink escapando dos limites, zona protegida (`automation/`, `.git/`, `.sdd/`, `tests/`, `workspaces/`) ou sobreposição destino/backup.
- **`ValidationError` (`exit_code=1`)**: disparado em `VERSION_INCOMPATIBLE`, `skill.yaml` inválido, `backup_manifest.json` ausente/corrompido ou falha de sincronização com `details.rollback_executed = True`.

---

## Estratégia de Testes

- **Testes de Empacotamento e Versão (`tests/test_versioning_and_packaging.py`)**:
  - Paridade estrita via `tomllib`: `pyproject.toml [project].version == CORE_VERSION == automation.core.__version__`.
  - Paridade `[project.optional-dependencies].dev` ↔ `requirements-dev.txt`.
  - Presença e conteúdo de `LICENSE` (`All Rights Reserved`, `2026 Tiago de Noronha Leopoldo`), `CHANGELOG.md` (`[0.1.0]`) e ausência de `CONTRIBUTING.md`.
  - CLI `version` e `check-compatibility` (caso positivo no repo real e caso negativo com `min_core_version` incompatível em `tmp_path`).
- **Testes do Atualizador Seguro (`tests/test_skills_updater.py`)**:
  - Instalação limpa (`created` com as 6 skills), atualização incremental (`updated`), execução repetida idempotente (`unchanged`, sem backup redundante) e `--dry-run` sem efeitos colaterais.
  - Isolamento estrito (`RN-SEC-06`): skills legadas/terceiros no destino permanecem 100% intactas em `sync-skills` e `rollback-skills`.
  - Segurança de caminhos: bloqueio de `automation/`, `workspaces/`, `.git/`, backup dentro do destino, `..` e symlinks escapando dos limites.
  - Falha simulada via `on_before_replace` em instalação limpa e em atualização sobre estado prévio, validando rollback automático completo.
  - Rollback explícito via `rollback-skills` a partir de backup timestamped.
- **Portões de Qualidade (`tests/test_quality_gates.py`)**:
  - AST stdlib-only em `automation/core/`, zero placeholders em `automation/`, zero segredos fora da allowlist, `verify-integrity` verde com `35` arquivos em `automation/manifest.sha256`.
