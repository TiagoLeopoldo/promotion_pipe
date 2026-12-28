# Plano de Implementação (TDD) — `ci-and-coverage`

## Regras de Execução
- **Ordem estrita de TDD:** escrever/estender primeiro os testes e portões que falham (*Red*), depois implementar/configurar os artefatos até todos passarem (*Green*), mantendo `automation/` 100% intacto.
- **Preservação obrigatória:** zero alteração em `automation/core/`, `automation/skills/`, `automation/muse/`, `automation/manifest.sha256` (`33` arquivos), `workspaces/`, `AGENTS.md` e nas specs históricas homologadas.

---

- [x] 1. Preparar dependências de desenvolvimento, `.gitignore` e higienizar tokens literais na documentação da spec
- [x] 1.1 Atualizar `requirements-dev.txt` e `.gitignore` para suporte local e CI de cobertura
  - Adicionar exclusivamente `pytest-cov>=5.0,<7.0` em `requirements-dev.txt` (sem criar `pyproject.toml`, versão semântica, `CHANGELOG.md` ou instalador).
  - Adicionar `.coverage`, `coverage.xml` e `htmlcov/` ao `.gitignore`.
  - Instalar as dependências de desenvolvimento no ambiente virtual local (`.venv/bin/pip install -r requirements-dev.txt`).
  - _Requirements: 1.1, 1.2, 1.3, 5.1_
- [x] 1.2 Mascarar exemplos literais de tokens em `gap-analysis.md` e `design.md` (Trava 1)
  - Substituir os 4 exemplos literais de tokens sintéticos em `.sdd/specs/ci-and-coverage/gap-analysis.md` e `.sdd/specs/ci-and-coverage/design.md` por formas mascaradas (ex.: `AKIA...`, `ghp_...`, `sk-...`, `Bearer ...`) para que os próprios documentos da spec não disparem o scanner de segredos quando versionados.
  - _Requirements: 3.3, 4.3_

- [x] 2. Implementar portões estáticos, validação do CI YAML e scanner determinístico de segredos (TDD)
- [x] 2.1 Escrever os testes de portões em `tests/test_quality_gates.py` antes de criar o workflow (Red)
  - Estender `test_repo_hygiene_files` para exigir `pytest-cov` em `requirements-dev.txt` e `.coverage`, `coverage.xml`, `htmlcov/` em `.gitignore`.
  - Criar `test_ci_workflow_conformity` usando `yaml.safe_load` sobre `.github/workflows/ci.yml` validando `permissions == {"contents": "read"}`, eventos `push` e `pull_request` (tratando chave `"on"` ou booleano `True` do YAML 1.1), Python `"3.12"`, `compileall`, `pytest` com `--cov=automation.core` e `verify-integrity`.
  - Implementar descoberta determinística de arquivos via `git ls-files --cached --others --exclude-standard -z` (com fallback determinístico percorrendo o repositório ignorando `.git`, `.venv`, `workspaces`, `__pycache__`, `.pytest_cache`, `htmlcov`), pulando binários (`\x00` ou `UnicodeDecodeError`).
  - Implementar `SECRET_ALLOWLIST` usando exclusivamente `(rel_path, sha256(exact_match.encode("utf-8")).hexdigest())` restrita aos tokens sintéticos de `tests/test_dashboard_engine.py`, sem escrever tokens literais em aberto em `tests/test_quality_gates.py`.
  - Criar `test_no_unallowlisted_secrets_in_tracked_files` e o teste negativo `test_secret_scanner_detects_synthetic_leak` montando um segredo sintético por concatenação em memória/arquivo temporário `tmp_path`.
  - _Requirements: 1.1, 2.1, 2.2, 2.3, 2.4, 2.5, 3.1, 3.2, 3.3, 3.4_
- [x] 2.2 Criar `.github/workflows/ci.yml` e validar os portões locais (Green)
  - Criar `.github/workflows/ci.yml` com `permissions: contents: read`, gatilhos `push` e `pull_request`, `actions/checkout@v4`, `actions/setup-python@v5` (`python-version: "3.12"`, cache pip com `requirements-dev.txt`), `python -m compileall -q automation tests`.
  - Executar `pytest -v --cov=automation.core --cov-report=term-missing --cov-report=xml:coverage.xml` como passo direto (sem pipe que mascare código de saída), seguido de passo separado `if: always()` publicando `python -m coverage report -m` no `$GITHUB_STEP_SUMMARY` se `.coverage` existir.
  - Executar `python -m automation.core.cli --root-dir . verify-integrity` validando via Python inline que `status == "ok"` e `verified_files > 0` (sem hardcodar `33`).
  - Rodar `.venv/bin/python -m pytest tests/test_quality_gates.py -v` confirmando que todos os portões passam.
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 3.4_

- [x] 3. Cobrir as 3 lacunas reais de regressão em `tests/test_regression_isolation_and_gates.py` (TDD)
- [x] 3.1 Inspecionar assinaturas reais de `StateStore`, `SecurityGuard` e `cli.main` (Trava 4)
  - Ler apenas as assinaturas e contratos em `automation/core/state_store.py`, `automation/core/security_guard.py` e `automation/core/cli.py` (sem modificar nenhum arquivo em `automation/`).
  - _Requirements: 4.1, 5.1_
- [x] 3.2 Escrever e validar os 3 testes de regressão isolados em `tmp_path`
  - Testar `RN-SEC-04` *cross-project*: dois workspaces (`proj_a` com `ig_a` e `proj_b` com `ig_b`) bloqueando `ig_a` em `proj_b` com `AccountScopeError`, sem consumir `idempotency_key` e registrando `SECURITY_BLOCKED` em auditoria.
  - Testar isolamento de estado entre workspaces simultâneos: `consent_id`, `idempotency_key`, `quarantine` e `audit_log` gravados em `proj_a` não validam nem vazam para `proj_b`.
  - Testar bloqueio de regressão de modo (`existing_active` não regride para `zero` ou `existing_readonly`) e falha com código de saída diferente de zero para subcomando ou JSON inválido em `cli.main`.
  - _Requirements: 4.1, 4.2, 4.3_

- [x] 4. Documentar execução local e verificar suíte completa, cobertura e integridade
- [x] 4.1 Atualizar `README.md` com guia técnico Linux/WSL
  - Adicionar seção objetiva com criação de `.venv`, `pip install -r requirements-dev.txt`, execução de `pytest -v --cov=automation.core --cov-report=term-missing`, `verify-integrity`, guia de leitura de `Stmts`, `Miss`, `Cover` e `Missing`, e aviso explícito para não instalar dependências de dev na VM do Meta Muse.
  - _Requirements: 1.2, 5.2_
- [x] 4.2 Executar bateria final de validação local e registrar pendência pós-push
  - Executar `python -m compileall -q automation tests`, `.venv/bin/python -m pytest -v --cov=automation.core --cov-report=term-missing` e `python3 -m automation.core.cli --root-dir . verify-integrity` (confirmando `status: ok` e `33` arquivos intactos).
  - Registrar explicitamente no relatório final que a execução remota do GitHub Actions permanece pendente de verificação após `git push`.
  - _Requirements: 2.2, 2.3, 2.4, 4.2, 5.1, 5.3_
