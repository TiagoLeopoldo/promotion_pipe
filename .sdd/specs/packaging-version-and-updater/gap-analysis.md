# Análise de Lacunas (*Gap Analysis*) — `packaging-version-and-updater`

## 1. Investigação do Estado Atual (*Baseline* `2f777ef`)

- **Base verificada**: `132` testes passando (`90%` de cobertura em `automation/core/`), `33` arquivos protegidos em `automation/manifest.sha256`, CI ativo em `.github/workflows/ci.yml`.
- **Núcleo (`automation/core/`)**:
  - `automation/core/__init__.py` contém apenas a docstring do pacote (sem `__version__` ou metadados de versão).
  - `automation/core/cli.py` expõe `build-manifest`, `verify-integrity`, `init-workspace`, `validate-skill-access` e subcomandos dos 6 pilares + dashboard, mas **não** possui subcomandos de versão, compatibilidade ou sincronização/rollback de skills.
  - `automation/core/integrity.py` implementa `build_manifest` e `verify_integrity` com normalização `\n` e SHA-256 (`RN-SEC-01`).
  - `automation/core/security_guard.py` implementa `assert_runtime_immutability` (bloqueando escrita em runtime sob `automation/` e `custom-skills/`) e `validate_skill_access` (allowlist `pp_*`, `RN-SEC-06`).
  - `automation/core/state_store.py` gerencia SQLite (`business.db`) por projeto e fornece `resolve_confined_path`, porém **não** declara constante explícita de versão do schema (`SCHEMA_VERSION`) nem `PRAGMA user_version`.
- **Skills (`automation/skills/`)**:
  - Existem exatamente **6 pastas `pp_*`**:
    1. `pp_analytics` (`include_in_prompt: false`)
    2. `pp_content_production` (`include_in_prompt: false`)
    3. `pp_infra_channels` (`include_in_prompt: false`)
    4. `pp_orchestrator` (`include_in_prompt: true`)
    5. `pp_publishing` (`include_in_prompt: false`)
    6. `pp_strategy_brand` (`include_in_prompt: false`)
  - Todas possuem `SKILL.md` e `skill.yaml` com as chaves obrigatórias (`name`, `title`, `description`, `category`, `include_in_prompt`).
- **Empacotamento e Documentação**:
  - `LICENSE`, `pyproject.toml` e `CHANGELOG.md` **não existem** na raiz do repositório.
  - `requirements-dev.txt` define `pytest>=8.0,<9.0`, `pytest-cov>=5.0,<7.0` e `pyyaml>=6.0,<7.0`.
  - `README.md` documenta instalação manual na VM via cópia das 6 pastas para `~/workspace/custom-skills/` e cita explicitamente `33` arquivos validados em dois trechos.
- **Testes e Portões de Qualidade**:
  - `tests/test_quality_gates.py` valida `.gitignore`, `.gitattributes`, `requirements-dev.txt`, `ast` stdlib-only em `automation/core/`, ausência de placeholders em `automation/`, conformidade do `.github/workflows/ci.yml` (inclusive proibindo o literal `"33"` no workflow) e scanner de segredos.
  - `tests/test_skills_conformity.py` valida `skill.yaml` das 6 skills `pp_*`, exclusividade de `include_in_prompt: true` para `pp_orchestrator` e integridade de `MUSE_AGENTS.md` / `AGENTS.md`.
  - `.github/workflows/ci.yml` executa `compileall`, `pytest --cov=automation.core` e `verify-integrity` dinâmico (`verified_files > 0`).

---

## 2. Mapa de Delta Exato (**ADDED / MODIFIED / PRESERVED**) e Impacto em `manifest.sha256`

| Alvo | Classificação | Impacto / Observação |
| --- | --- | --- |
| `LICENSE` | **ADDED** | Licença proprietária (`All Rights Reserved`, Copyright 2026 Tiago de Noronha Leopoldo). |
| `pyproject.toml` | **ADDED** | Empacotamento Python `>=3.12`, classifier proprietário, `dependencies = []`, extras `dev` alinhados a `requirements-dev.txt`. |
| `CHANGELOG.md` | **ADDED** | Histórico no padrão *Keep a Changelog* até a versão inicial oficial. |
| `automation/core/versioning.py` | **ADDED** | Fonte única da verdade de versão semântica do núcleo, compatibilidade das 6 skills `pp_*` e schema de workspace (stdlib-only). |
| `automation/core/skills_updater.py` | **ADDED** | Instalador/atualizador seguro das 6 skills `pp_*` com `verify-integrity`, backup, dry-run, rollback automático/explícito e isolamento estrito. |
| `tests/test_versioning_and_packaging.py` | **ADDED** | Testes de paridade `pyproject.toml` ↔ `versioning.py`, `requirements-dev.txt` ↔ `pyproject.toml`, `LICENSE`, `CHANGELOG.md` e CLI `version`/`check-compatibility`. |
| `tests/test_skills_updater.py` | **ADDED** | Testes de instalação, idempotência, `--dry-run`, isolamento de skills legadas (`RN-SEC-06`), bloqueio de path traversal/symlinks, falha simulada com rollback automático e rollback explícito. |
| `automation/core/__init__.py` | **MODIFIED** | Reexportação opcional de `__version__` a partir de `versioning.py` (sem lógica pesada). |
| `automation/core/cli.py` | **MODIFIED** | Inclusão dos subcomandos `version`, `check-compatibility`, `sync-skills` e `rollback-skills`. |
| `automation/core/state_store.py` | **MODIFIED** (mínimo) | Exposição de constante `WORKSPACE_SCHEMA_VERSION` (ex.: `"1.0.0"`) sem alterar tabelas ou `business.db` existentes. |
| `automation/manifest.sha256` | **MODIFIED** | Passará de **33** para **35** entradas (+2 módulos em `automation/core/`: `versioning.py` e `skills_updater.py`), regenerado via `build-manifest`. |
| `tests/test_quality_gates.py` | **MODIFIED** | Inclusão de validação de paridade `requirements-dev.txt` ↔ `pyproject.toml` e `pyproject.toml` ↔ `versioning.py` (ou mantido em `test_versioning_and_packaging.py`). |
| `README.md` | **MODIFIED** | Atualização da seção de instalação/atualização na VM para usar `sync-skills`, documentação de versionamento semântico, release manual e rollback, e remoção da menção rígida a `33` arquivos. |
| `automation/skills/pp_*/` (6 pastas) | **PRESERVED** | `SKILL.md` e `skill.yaml` das 6 skills permanecem intactos, preservando `tests/test_skills_conformity.py`. |
| `automation/core/integrity.py`, `security_guard.py`, `contracts.py` | **PRESERVED** | Reutilizados diretamente sem quebrar assinaturas ou invariantes `RN-SEC-01` a `RN-SEC-06`. |
| `requirements-dev.txt`, `.github/workflows/ci.yml` | **PRESERVED** | `requirements-dev.txt` preservado como referência; `.github/workflows/ci.yml` já executa `pytest` e `verify-integrity` dinâmico (opcionalmente pode ganhar smoke check de `version`, sem obrigação). |
| `workspaces/`, `AGENTS.md`, `.sdd/specs/*` históricas | **PRESERVED** | Intocados conforme regras obrigatórias. |

---

## 3. Fonte Única da Verdade para Versão Semântica e Compatibilidade

### Proposta de Versão Inicial
- **Versão recomendada**: **`0.1.0`** (alternativa: `0.2.0` se `core-security-foundation` fosse tratada retroativamente como `0.1.0`).
- **Justificativa para `0.1.0`**: É a primeira versão formalmente empacotada e versionada do produto completo (6 pilares + dashboard SPA + CI + atualizador seguro), seguindo SemVer `0.y.z` onde `0.1.0` marca o primeiro marco público/operacional rastreável antes da estabilização `1.0.0`.

### Estratégia na VM (sem `pip install`) + Paridade com `pyproject.toml`
- **`automation/core/versioning.py`** (100% Python 3.12 stdlib) define as constantes canônicas:
  - `CORE_VERSION = "0.1.0"`
  - `SKILLS_COMPATIBILITY_VERSION = "0.1.0"` (ou faixa compatível SemVer `>=0.1.0,<0.2.0`)
  - `AUTHORIZED_PP_SKILLS = ("pp_analytics", "pp_content_production", "pp_infra_channels", "pp_orchestrator", "pp_publishing", "pp_strategy_brand")`
  - `WORKSPACE_SCHEMA_VERSION = "1.0.0"`
- **Na VM do Meta Muse**: Como o código roda diretamente do `git pull` sem `pip install`, `versioning.py` **não** depende de `importlib.metadata` (que falharia sem pacote instalado). Ele lê apenas constantes locais em stdlib e inspeciona `automation/skills/` via `pathlib` + parser simples ou validação estrutural sem `PyYAML`.
- **Garantia de paridade**: Um teste automatizado em `tests/` utiliza `tomllib` (nativo da stdlib do Python 3.12) para ler `pyproject.toml` (`[project].version`) e afirmar igualdade estrita com `CORE_VERSION` (e `automation.core.__version__`), além de verificar que `[project.optional-dependencies].dev` bate com `requirements-dev.txt`. Qualquer divergência quebra o `pytest` e o CI imediatamente.

---

## 4. Arquitetura do Instalador / Atualizador Seguro das Skills `pp_*`

### Avaliação Modular: Novo Módulo Dedicado vs. Extensão de `integrity.py`/`cli.py`
- **Opção A (Estender `integrity.py` + `cli.py`)**: Acoplaria manipulação de diretório de destino, backups, rollback e isolamento de `custom-skills/` dentro do módulo de hash do Plano 1, violando responsabilidade única.
- **Opção B (Módulo dedicado `automation/core/skills_updater.py` + `automation/core/versioning.py`) — Recomendada**:
  - Mantém `integrity.py` focado exclusivamente em `manifest.sha256` (`RN-SEC-01`).
  - Isola a lógica transacional de cópia, backup e rollback em `skills_updater.py`, facilitando testes com falhas simuladas (ex.: `on_before_replace` / erro de E/S injetado em teste).
  - Expõe subcomandos na `cli.py`: `version`, `check-compatibility`, `sync-skills`, `rollback-skills`.
- **Opção C (Híbrida — script externo em `scripts/`)**: Quebraria a proteção de `manifest.sha256` (pois `scripts/` não é coberto pelo Plano 1) e dispersaria a CLI. Descartada.

### Fluxo Seguro e Invariantes (`RN-SEC-01` e `RN-SEC-06`)
1. **Pré-condições (`RN-SEC-01` e Compatibilidade)**:
   - Executa `verify_integrity(automation_dir, manifest_path)` antes de qualquer leitura/cópia de skills.
   - Valida compatibilidade de versão e presença exata das 6 pastas `pp_*` autorizadas em `automation/skills/`.
2. **Confinamento e Proteção contra Path Traversal / Symlinks**:
   - Valida que `--target-skills-dir` e `--backup-dir` não possuem symlinks escapando dos limites esperados e que nenhuma entrada interna das pastas `pp_*` é symlink apontando para fora da origem/destino (reaproveitando `PathTraversalError`).
3. **Isolamento Estrito (`RN-SEC-06`)**:
   - Opera **exclusivamente** sobre os 6 nomes em `AUTHORIZED_PP_SKILLS`. Qualquer outra pasta no destino (skills legadas ou de terceiros) nunca é listada como alvo, lida, alterada ou removida.
4. **Backup Timestamped + Substituição Atômica com Rollback Automático**:
   - Antes de alterar qualquer pasta `pp_*` existente no destino, copia o estado anterior dessas pastas `pp_*` para `<backup_dir>/pp_skills_backup_<UTC_TIMESTAMP>/` (junto com um `backup_manifest.json` registrando quais existiam vs. não existiam).
   - Se ocorrer qualquer exceção durante a cópia/substituição ou na chamada final de `verify_integrity`, executa rollback automático: remove pastas `pp_*` recém-criadas que não existiam antes e restaura exatamente as pastas `pp_*` salvas no backup, preservando intactas as skills legadas.
5. **Idempotência, `--dry-run` e Relatório JSON**:
   - Compara conteúdo normalizado (SHA-256) entre origem e destino para classificar cada uma das 6 skills em `created`, `updated` ou `unchanged`. Se todas forem `unchanged`, não altera o destino nem cria backup desnecessário.
   - Em `--dry-run`, executa todas as validações e retorna a classificação sem escrever no destino.
   - Retorna JSON estruturado com `status`, `dry_run`, `core_version`, `created`, `updated`, `unchanged`, `backup_path` e `integrity_verified`.
6. **Compatibilidade com `assert_runtime_immutability`**:
   - `SecurityGuard.assert_runtime_immutability` continua bloqueando agentes/fluxos de runtime de escrever em `automation/` ou `custom-skills/`. O comando `sync-skills` atua exclusivamente como operação explícita de deploy/instalação do operador (análoga a `build-manifest`), sem enfraquecer `RN-SEC-01`.

---

## 5. Impacto em Testes e CI

- **`tests/test_quality_gates.py`**:
  - `test_core_uses_only_python_stdlib`: continuará verde desde que `versioning.py` e `skills_updater.py` usem apenas stdlib (`tomllib` se necessário, `shutil`, `hashlib`, `pathlib`, `json`, `datetime`).
  - `test_no_placeholders_in_automation` e `test_no_unallowlisted_secrets_in_tracked_files`: exigem atenção para não incluir tokens sintéticos nem `TODO`/`TBD` nos novos módulos ou docs.
  - `test_ci_workflow_conformity`: proíbe literal `"33"` no `ci.yml`; o workflow atual já usa `verified_files > 0`, portanto absorverá o aumento de `33` para `35` arquivos em `manifest.sha256` sem quebrar.
  - **Adição recomendada**: validar paridade `pyproject.toml` (`[project.optional-dependencies].dev`) ↔ `requirements-dev.txt`.
- **`tests/test_skills_conformity.py`**:
  - Como as 6 pastas `automation/skills/pp_*/` permanecem `PRESERVED`, os testes atuais de `skill.yaml` e `include_in_prompt` permanecem 100% verdes sem alterações.
- **`.github/workflows/ci.yml`**:
  - Já executa `compileall`, `pytest --cov=automation.core` e `verify-integrity`. Nenhuma alteração estrutural obrigatória; opcionalmente pode-se adicionar um passo leve `python -m automation.core.cli --root-dir . version` como *smoke test* de empacotamento.

---

## 6. Avaliação de Esforço, Risco e Recomendações para o Design

- **Esforço estimado**: **S (1–3 dias)** — Padrões estabelecidos (`integrity.py`, `cli.py`, `contracts.py`), zero dependências externas novas, escopo bem delimitado.
- **Risco**: **Low (Baixo)** — Principal ponto de atenção é garantir limpeza/rollback seguro em falhas parciais no meio de uma atualização (tratado com testes de falha simulada) e evitar links simbólicos inseguros em Windows/Linux.
- **Itens para detalhar na fase de Design (`design.md`)**:
  - Contrato exato do JSON de saída de `version`, `check-compatibility`, `sync-skills` e `rollback-skills`.
  - Local padrão de `--backup-dir` quando omitido (ex.: diretório confinado fora de `automation/` e fora de `custom-skills/`, como `<target_skills_dir>/../.pp_skills_backups` ou caminho explícito configurável, validado contra symlinks/traversal).
  - Estratégia de comparação SHA-256 arquivo-a-arquivo nas 6 skills para idempotência determinística.
