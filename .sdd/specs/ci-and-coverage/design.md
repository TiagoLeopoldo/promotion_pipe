# Documento de Design Técnico — `ci-and-coverage`

## Visão Geral

**Propósito:** A especificação **`ci-and-coverage`** entrega uma esteira de integração contínua (CI) determinística no GitHub Actions, medição de cobertura de testes por módulo em `automation/core/`, varredura offline de segredos e reforço de testes de regressão nas 3 lacunas reais identificadas na matriz do `gap-analysis.md`.
**Usuários:** Desenvolvedores e mantenedores do `promotion_pipe` que operam em Linux/WSL ou enviam alterações via `push`/`pull_request` no GitHub.
**Impacto:** Adiciona governança automatizada e visibilidade de cobertura sem alterar nenhuma linha de runtime em `automation/`, preservando integralmente o manifesto `automation/manifest.sha256` (`33` arquivos), `workspaces/`, `AGENTS.md` e as especificações históricas homologadas.

### Objetivos
- Executar validação automatizada em ambiente limpo Linux com Python `3.12` em todo `push` e `pull_request` via `.github/workflows/ci.yml` com `permissions: contents: read`.
- Medir e publicar a cobertura real por módulo (`automation/core/`) utilizando `pytest-cov` apenas como dependência de desenvolvimento (`requirements-dev.txt`).
- Garantir portões estáticos determinísticos e offline em `tests/test_quality_gates.py` (AST stdlib-only, ausência de placeholders, conformidade estrutural do YAML do CI via `pyyaml` e varredura de segredos com allowlist mínima e auditável).
- Cobrir as 3 lacunas reais da matriz de regressão em `tests/test_regression_isolation_and_gates.py` e documentar o fluxo local de testes/cobertura no `README.md`.

### Não-Objetivos
- Alterar `automation/core/`, `automation/skills/`, `automation/muse/` ou `automation/manifest.sha256`.
- Introduzir `pyproject.toml`, versionamento semântico, `CHANGELOG.md`, licença ou instalador (escopo reservado para `packaging-version-and-updater`).
- Impor *threshold* mínimo artificial de falha de cobertura antes de medir a linha de base real por módulo.
- Exigir instalação de pacotes de teste (`pip install`) na VM de produção do Meta Muse.

---

## Arquitetura

### Análise da Arquitetura Existente
- **Separação em Dois Planos:** O Plano 1 (`automation/`) é imutável em runtime e depende exclusivamente da Python 3.12 Standard Library; o Plano 2 (`workspaces/<project_slug>/`) armazena estado isolado por projeto.
- **Portões Existentes:** `tests/test_quality_gates.py` já valida higiene básica (`.gitignore`, `.gitattributes`, `requirements-dev.txt`), isolamento de imports externos via `ast` em `automation/core/` e ausência de tokens de placeholder em `automation/`.
- **Ponto de Atenção Factual:** `tests/test_dashboard_engine.py` (linhas 337–377) usa tokens sintéticos de teste (prefixos `sk-...`, `ghp_...`, `AKIA...`, `Bearer ...`) para validar a redação de segredos no painel. O scanner determinístico deve tratá-los via allowlist exata por `(caminho_relativo, sha256)`.

### Padrão Arquitetural e Mapa de Fronteiras

```mermaid
flowchart LR
    G["GitHub Event (push / pull_request)"] --> CI[".github/workflows/ci.yml (Python 3.12, contents: read)"]
    CI --> DEV["pip install -r requirements-dev.txt"]
    DEV --> COMP["python -m compileall -q automation tests"]
    COMP --> PYTEST["pytest -v --cov=automation.core"]
    PYTEST --> QG["tests/test_quality_gates.py (AST, Placeholders, CI YAML, Secret Scan)"]
    PYTEST --> REG["tests/test_regression_isolation_and_gates.py (3 Lacunas Reais)"]
    PYTEST --> COV["Resumo por Modulo ($GITHUB_STEP_SUMMARY + coverage.xml)"]
    COV --> INT["python -m automation.core.cli --root-dir . verify-integrity"]
    INT --> CORE["automation/ (PRESERVADO / Somente Leitura)"]
```

- **Padrão Selecionado:** Abordagem Híbrida (Opção C) — paridade entre execução local (`pytest` + `compileall` + `verify-integrity`) e pipeline remoto no GitHub Actions.
- **Fronteiras de Domínio:** Toda lógica nova reside exclusivamente em `.github/workflows/`, `tests/`, `requirements-dev.txt`, `.gitignore` e `README.md`. O núcleo `automation/` é consumido apenas em modo leitura/validação.

### Stack Tecnológica

| Camada | Escolha / Versão | Papel na Feature | Observações |
| :--- | :--- | :--- | :--- |
| CI Runner | GitHub Actions (`ubuntu-latest`, Python `3.12`) | Ambiente limpo de validação | `permissions: contents: read`; sem segredos/escrita externa |
| Actions Oficiais | `actions/checkout@v4`, `actions/setup-python@v5` | Checkout e provisionamento do Python 3.12 | Tags estáveis oficiais; cache pip via `requirements-dev.txt` |
| Dependências Dev | `pytest>=8.0,<9.0`, `pytest-cov>=5.0,<7.0`, `pyyaml>=6.0,<7.0` | Execução de testes, cobertura e parsing YAML | Exclusivo de `requirements-dev.txt` (nunca na VM do Muse) |
| Runtime Core | Python 3.12 Standard Library | Alvo de validação (`compileall`, `verify-integrity`, cobertura) | Zero alteração em `automation/` |

---

## Rastreabilidade de Requisitos

| Requisito | Resumo | Componentes | Contratos / Fluxos |
| :--- | :--- | :--- | :--- |
| **1.1, 1.2, 1.3** | `pytest-cov` só em dev; runtime stdlib pura; sem `pyproject.toml` | `requirements-dev.txt`, `tests/test_quality_gates.py` | `test_repo_hygiene_files` |
| **2.1, 2.2, 2.3, 2.4, 2.5** | Workflow CI (`push`/`PR`, Python 3.12, `compileall`, `pytest-cov`, `verify-integrity`, permissões mínimas) | `.github/workflows/ci.yml` | Pipeline CI + `$GITHUB_STEP_SUMMARY` |
| **3.1, 3.2, 3.3, 3.4** | AST stdlib, placeholders, validação YAML do CI e varredura determinística de segredos | `tests/test_quality_gates.py` | `scan_secrets_in_texts`, `SECRET_ALLOWLIST` |
| **4.1, 4.2, 4.3** | Regressões nas 3 lacunas reais com dados sintéticos e 126 testes preservados | `tests/test_regression_isolation_and_gates.py` | `RN-SEC-04` cross-project, isolamento, modo/CLI |
| **5.1, 5.2, 5.3** | `automation/` intacto (`33` arquivos), `.gitignore` e guia Linux/WSL no `README.md` | `.gitignore`, `README.md` | Documentação + nota pós-push |

---

## Componentes e Interfaces

| Componente | Camada | Intenção | Cobertura | Dependências | Contratos |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `.github/workflows/ci.yml` | CI/CD | Orquestrar validação limpa em Python 3.12 | 2.1–2.5, 3.4 | `requirements-dev.txt` (P0) | Job YAML |
| `tests/test_quality_gates.py` | Qualidade Estática | Portões AST, placeholders, YAML CI e secret scan | 1.1, 3.1–3.4 | `pyyaml` (P0), `git` CLI (P1) | Funções de gate |
| `tests/test_regression_isolation_and_gates.py` | Regressão | Cobrir as 3 lacunas reais da matriz | 4.1–4.3 | `StateStore`, `SecurityGuard`, `cli` (P0) | Testes `pytest` |
| `requirements-dev.txt`, `.gitignore`, `README.md` | Config / Docs | Dependências dev, ignore de cobertura e guia | 1.1, 1.3, 5.1, 5.2 | — | Texto / Config |

### 1. Workflow `.github/workflows/ci.yml`
- **Gatilhos:** `push` e `pull_request` (sem filtro restritivo que impeça validação em branches de feature).
- **Segurança:** `permissions: contents: read` no nível do workflow; nenhum segredo embutido; nenhuma ação de terceiros não oficial.
- **Passos do Job (`ci` em `ubuntu-latest`):**
  1. `actions/checkout@v4`
  2. `actions/setup-python@v5` com `python-version: "3.12"` e `cache: "pip"` (`cache-dependency-path: requirements-dev.txt`).
  3. `python -m pip install --upgrade pip && pip install -r requirements-dev.txt`
  4. `python -m compileall -q automation tests`
  5. `pytest -v --cov=automation.core --cov-report=term-missing --cov-report=xml:coverage.xml` — redirecionando/gravando a tabela de cobertura por módulo no `$GITHUB_STEP_SUMMARY` em bloco formatado (sem falhar por *threshold* nesta entrega) e preservando o código de saída do `pytest`.
  6. Upload opcional de `coverage.xml` via `actions/upload-artifact@v4` (com `if: always()`) ou resumo direto no `$GITHUB_STEP_SUMMARY`.
  7. Verificação de integridade: executar `python -m automation.core.cli --root-dir . verify-integrity` e validar em Python inline que o JSON retornado possui `status == "ok"` e `verified_files > 0` (falhando com código `!= 0` caso contrário).

### 2. Portões em `tests/test_quality_gates.py`
- **Extensão de `test_repo_hygiene_files`:** validar presença de `pytest-cov` em `requirements-dev.txt` e de `.coverage`, `coverage.xml` e `htmlcov/` em `.gitignore`.
- **Validação estrutural do CI YAML (`test_ci_workflow_conformity`):** carregar `.github/workflows/ci.yml` com `yaml.safe_load` e verificar:
  - `permissions == {"contents": "read"}`;
  - gatilhos `push` e `pull_request` presentes (atenção ao comportamento do `yaml.safe_load` com a chave `on` que pode ser interpretada como booleano `True` em YAML 1.1; tratar `"on"` ou `True`);
  - `python-version == "3.12"`;
  - presença dos comandos `compileall`, `pytest` com `--cov=automation.core`, e `verify-integrity` nos `run` steps.
- **Scanner Determinístico de Segredos (`_scan_secrets_in_files` + `test_no_unallowlisted_secrets_in_tracked_files` + `test_secret_scanner_detects_synthetic_leak`):**
  - **Descoberta de arquivos:** executar `git ls-files -z` (fallback determinístico percorrendo `REPO_ROOT` ignorando `.git`, `.venv`, `workspaces`, `__pycache__`, `.pytest_cache`, `htmlcov` quando `.git` não estiver disponível); ignorar binários (`UnicodeDecodeError` ou bytes nulos `\x00`).
  - **Padrões Regex (`SECRET_PATTERNS`):**
    - `aws_access_key`: `AKIA[0-9A-Z]{16}`
    - `github_token`: `gh[pous]_[A-Za-z0-9]{20,}`
    - `openai_like_key`: `sk-[A-Za-z0-9]{16,}`
    - `bearer_token`: `Bearer\s+[A-Za-z0-9._-]{12,}`
    - `private_key_block`: `-----BEGIN [A-Z ]*PRIVATE KEY-----`
  - **Allowlist mínima e auditável (`SECRET_ALLOWLIST`):** conjunto exato de tuplas `(rel_path, sha256_hex)` restrito exclusivamente aos 4 tokens sintéticos de redação já existentes em `tests/test_dashboard_engine.py` (prefixos `Bearer ...`, `sk-...`, `ghp_...`, `AKIA...`), sem expor tokens literais no arquivo do scanner.
  - **Teste negativo obrigatório:** `test_secret_scanner_detects_synthetic_leak` instancia texto sintético contendo um token fora da allowlist (construído dinamicamente em memória/arquivo `tmp_path` para não acionar o próprio scanner no arquivo fonte) e comprova que o helper retorna a violação esperada.

### 3. Testes de Regressão (`tests/test_regression_isolation_and_gates.py`)
1. **`test_rn_sec_04_cross_project_account_isolation`:** inicializa `proj_a` (com `ig_a`, `th_a`) e `proj_b` (com `ig_b`, `th_b`). Tenta executar `validate_external_action` em `proj_b` usando `target_account_id="ig_a"` com `idempotency_key="idem_cross_1"`. Verifica:
   - levanta `AccountScopeError`;
   - `store.has_idempotency_key("proj_b", "idem_cross_1")` permanece `False`;
   - `read_audit_log("proj_b")` registra `SECURITY_BLOCKED`.
2. **`test_workspace_state_isolation_between_concurrent_projects`:** grava `ResearchConsent`, `QuarantineRecord` e `ExternalActionEnvelope` (`idempotency_key="idem_shared"`) em `proj_a`. Verifica em `proj_b`:
   - `check_research_consent` em `proj_b` continua exigindo consentimento (`ConsentRequiredError`);
   - `has_idempotency_key("proj_b", "idem_shared")` é `False` e a mesma chave pode ser usada legitimamente em `proj_b`;
   - registros de `quarantine` e `audit_log` de `proj_a` não vazam para `proj_b`.
3. **`test_mode_regression_blocked_and_invalid_cli_fails_nonzero`:**
   - após transição de `existing_readonly` para `existing_active`, valida que `init_workspace` não permite reinicializar/regredir o mesmo slug para `zero` nem `existing_readonly`, e que `parse_workspace_mode("zero")` / `transition_to_existing_active` repetida não regridem o modo persistido;
   - invoca `automation.core.cli.main` com subcomando inexistente e com JSON malformado, validando retorno com código de saída diferente de zero (`SystemExit` ou `int != 0`).

### 4. Documentação (`README.md`) e `.gitignore`
- **`.gitignore`:** adicionar `.coverage`, `coverage.xml` e `htmlcov/`.
- **`README.md`:** adicionar seção técnica enxuta (*Testes Locais e Cobertura (Linux/WSL)*) contendo:
  - criação/ativação de `.venv` e `pip install -r requirements-dev.txt`;
  - comando `pytest -v --cov=automation.core --cov-report=term-missing`;
  - comando `python3 -m automation.core.cli --root-dir . verify-integrity`;
  - guia rápido de leitura das colunas `Stmts`, `Miss`, `Cover` e `Missing`;
  - aviso explícito de que pacotes de desenvolvimento não devem ser instalados na VM do Meta Muse.

---

## Tratamento de Erros e Estratégia de Testes

- **Falhas no CI:** Qualquer erro em `compileall`, `pytest` (incluindo `test_quality_gates.py`), varredura de segredos ou `verify-integrity` encerra o workflow com código diferente de zero sem silenciar falhas.
- **Execução Remota Pós-Push:** A validação real do workflow `.github/workflows/ci.yml` nos servidores do GitHub Actions depende de `git push` e deve ser explicitamente marcada como **pendente de verificação pós-push** no relatório final da implementação.
- **Preservação da Suíte:** Todos os 126 testes existentes permanecem ativos e inalterados; novos testes usam exclusivamente identificadores genéricos (`proj_a`, `proj_b`, `ig_a`, `ig_b`) e `tmp_path`.
