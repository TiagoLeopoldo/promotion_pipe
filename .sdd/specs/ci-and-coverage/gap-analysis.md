# Análise de Lacunas (*Gap Analysis*) — `ci-and-coverage`

## 1. Linha de Base Observada no Repositório

Inspeção factual realizada na árvore atual (`HEAD` em `main`):
- **Últimos commits (`git log -n 3 --oneline`):**
  - `d173f96 feat(dashboard): split engine into 4 modules, add plain-language UX, accessibility and minimized HTML view model`
  - `7d38311 feat(dashboard): add read-only offline SPA exporter, pp_orchestrator auto-open rule and README guide`
  - `bb0b5fa feat(publishing): add conditional comment-to-DM contract, post-publish AI label check and confirm alerts`
- **Integridade do Plano 1 (`python3 -m automation.core.cli --root-dir . verify-integrity`):**
  - `{"status": "ok", "verified_files": 33, "manifest_path": "/home/tiagonldev/promotion_pipe/automation/manifest.sha256"}`
- **Suíte atual (`.venv/bin/pytest -v --tb=short`):**
  - **126 testes coletados e 126 passando** em `18.39s` (Python `3.12.16` no `.venv`, `pytest 8.4.2`, `pyyaml 6.0.5`).
  - `automation/core/` soma **19 arquivos** (`10.522` linhas no total).
- **Arquivos de infraestrutura e documentação inspecionados:**
  - `.github/`: **inexistente** (nenhum workflow de CI configurado).
  - `pyproject.toml`: **inexistente**.
  - `requirements-dev.txt`: **existe** (contém apenas `pytest>=8.0,<9.0` e `pyyaml>=6.0,<7.0`; não possui `pytest-cov` nem `coverage`).
  - `.gitignore`: **existe** (ignora `workspaces/`, `.venv/`, `__pycache__/`, `*.py[cod]`, `.pytest_cache/`; ainda não ignora `.coverage`, `coverage.xml`, `htmlcov/`).
  - `.gitattributes`: **existe** (força `eol=lf` em `.py`, `.md`, `.yaml`, `.json`, `.sha256`).
  - `README.md`: **existe** (155 linhas voltadas ao operador/usuário no Meta Muse; ainda não possui seção de testes locais e leitura de cobertura para Linux/WSL).

---

## 2. Delta Exato (`ADDED` / `MODIFIED` / `PRESERVED`)

| Classificação | Alvos | Escopo do Delta |
| :--- | :--- | :--- |
| **ADDED** | `.github/workflows/ci.yml` | Workflow de CI no GitHub Actions (`push`, `pull_request`, Python `3.12`, `permissions: contents: read`, `compileall`, `pytest` + `pytest-cov`, `verify-integrity`, varredura determinística de segredos). |
| **ADDED** | `tests/test_regression_isolation_and_gates.py` (ou adição em `tests/test_security_guard.py` / `tests/test_quality_gates.py`) | Novos testes de regressão para lacunas reais identificadas na matriz (isolamento entre workspaces, `RN-SEC-04` cross-project e varredura determinística de segredos). |
| **MODIFIED** | `requirements-dev.txt` | Inclusão exclusiva de `pytest-cov` (dependência apenas de desenvolvimento). |
| **MODIFIED** | `.gitignore` | Inclusão de artefatos locais de cobertura (`.coverage`, `coverage.xml`, `htmlcov/`). |
| **MODIFIED** | `tests/test_quality_gates.py` | Extensão dos portões de higiene para validar `pytest-cov` em `requirements-dev.txt`, artefatos de cobertura no `.gitignore` e varredura determinística de segredos com allowlist mínima documentada. |
| **MODIFIED** | `README.md` | Nova seção técnica curta para Linux/WSL com comandos de teste, cobertura por módulo, `verify-integrity` e guia de leitura do relatório (sem exigir `pip install` na VM do Muse). |
| **PRESERVED** | `automation/core/`, `automation/skills/`, `automation/muse/`, `automation/manifest.sha256`, `workspaces/`, `AGENTS.md`, `.sdd/specs/*` | **Zero alteração no runtime de `automation/`** — `manifest.sha256` permanece exatamente com **33 arquivos** verificados; specs históricas intactas. |

---

## 3. Organização de Dependências de Desenvolvimento (`requirements-dev.txt` vs `pyproject.toml`)

- **Estado atual:** O projeto já utiliza `requirements-dev.txt` (`pytest`, `pyyaml`) e é validado por `tests/test_quality_gates.py::test_repo_hygiene_files`. Não há `pyproject.toml`, versionamento semântico, `CHANGELOG.md` nem script instalador.
- **Avaliação de trade-off:**
  - **Manter `requirements-dev.txt` nesta spec (Recomendado):** Alinha-se 100% com `.sdd/steering/tech.md`, `test_quality_gates.py` e com a separação de escopo planejada, evitando antecipar decisões de empacotamento/metadados/versão semântica que pertencem à spec `packaging-version-and-updater`.
  - **Introduzir `pyproject.toml` agora:** Criaria sobreposição de escopo com `packaging-version-and-updater` e exigiria definir nome de pacote, versão inicial, `[project.optional-dependencies]` e estratégia de build antes da hora.
- **Conclusão:** Adicionar apenas `pytest-cov>=5.0,<7.0` (ou faixa compatível com `pytest>=8.0,<9.0`) em `requirements-dev.txt`, preservando `automation/core/` 100% na Python 3.12 Standard Library.

---

## 4. Matriz Real de Cobertura de Regressão

| Domínio / Invariante | Cobertura Existente Observada em `tests/` | Status | Lacuna Real Identificada |
| :--- | :--- | :--- | :--- |
| **`RN-SEC-01` (Imutabilidade Plano 1)** | `test_integrity.py` (2 testes: manifesto, CRLF, adulteração, extra, ausente, corrompido); `test_security_guard.py::test_rn_sec_01_blocks_runtime_write_in_automation_and_custom_skills` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **`RN-SEC-02` (Consentimento de Pesquisa)** | `test_security_guard.py::test_rn_sec_02_consent_gate_ttl_and_structured_prompt`; `test_strategy_foundation_extensions.py::test_validate_market_evidence_enforces_rn_sec_02_and_03` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **`RN-SEC-03` (Quarentena & Anti-Injection)** | `test_security_guard.py::test_rn_sec_03_quarantine_detects_injection_and_blocks_promotion`; `test_state_store.py::test_save_quarantine_rejects_traversal_and_persists_untrusted`; `test_cli.py` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **`RN-SEC-04` (Contas Autorizadas)** | `test_security_guard.py::test_rn_sec_04_blocks_cross_connector_and_cross_project_accounts`; `test_infra_foundation_extensions.py::test_security_guard_extended_rn_sec_04_blocks_without_burning_idempotency`; `test_analytics_engine.py::test_social_ingestion_account_scope_and_validation_order` | **Parcial** | Apesar do nome do teste em `test_security_guard.py`, ele instancia apenas **1 projeto** (`loja_tech`) e testa `ig_1` no conector `THREADS` (cross-connector). **Falta teste explícito cross-project** com 2 workspaces (`proj_a` com `ig_a` vs `proj_b` com `ig_b`) bloqueando `ig_a` em `proj_b`. |
| **`RN-SEC-05` (Idempotência, Evidência, HITL)** | `test_security_guard.py::test_rn_sec_05_idempotency_evidence_hitl_readonly_and_audit_on_block`; `test_state_store.py::test_record_external_action_atomic_and_read_nullable_idempotency` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **`RN-SEC-06` (Skills `pp_*` / Legado)** | `test_security_guard.py::test_rn_sec_06_allows_pp_prefix_skills`, `test_rn_sec_06_blocks_legacy_and_traversal_skills`; `test_skills_conformity.py` (2 testes) | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Idempotência** | `test_security_guard.py`, `test_state_store.py`, `test_publishing_store.py`, `test_publishing_engine.py`, `test_analytics_engine.py` (dedup SHA-256) | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Aprovação Humana (HITL)** | `test_security_guard.py`, `test_publishing_engine.py`, `test_infra_channels_plans.py`, `test_cli.py` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Contas Autorizadas** | Vide `RN-SEC-04` | **Parcial** | Mesma lacuna cross-project de `RN-SEC-04`. |
| **Quarentena** | Vide `RN-SEC-03` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Integridade** | `test_integrity.py` + portão de manifesto nos 7 arquivos `test_cli*.py` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Transições de Estado** | `test_strategy_engine.py` (draft→approved), `test_strategy_foundation_extensions.py` (`existing_readonly`→`existing_active`), `test_content_store.py`, `test_infra_foundation_extensions.py`, `test_publishing_engine.py` | **Parcial** | Falta teste de regressão explícito garantindo bloqueio de regressão de modo (`existing_active` não volta para `zero` nem regride silenciosamente) e recusa de argumentos inválidos/comandos inválidos na CLI. |
| **Agendamento e Anticolisão** | `test_publishing_engine.py::test_timezone_compatibility_anticollision_and_cadence`; `test_cli_publishing.py` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Publicação e Confirmação** | `test_publishing_engine.py::test_confirm_substates_alerts_conflict_trava1_trava3_and_export`; `test_cli_publishing.py` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Automação Comentário → DM** | `test_content_engine.py` (2 testes dedicados); `test_publishing_engine.py`; `test_cli_publishing.py` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Rótulo Nativo de IA** | `test_publishing_engine.py::test_confirm_substates_alerts_conflict_trava1_trava3_and_export`; `test_cli_publishing.py::test_cli_post_publish_flags_paid_gate_alerts_and_export` | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Analytics** | `test_analytics_engine.py` (6 testes); `test_cli_analytics.py` (3 testes) | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Página de Links** | `test_infra_bundle_engine.py` (3 testes); `test_infra_channels_plans.py` (3 testes) | **Coberto** | Nenhuma lacuna funcional crítica. |
| **Isolamento entre Workspaces** | `test_dashboard_engine.py::test_export_multiple_workspaces_and_isolates_invalid_and_symlinks` (leitura no dashboard); `test_state_store.py::test_resolve_confined_path_blocks_traversal` | **Parcial** | Falta teste de **isolamento de mutação/estado no `StateStore` e `SecurityGuard`** entre 2 workspaces simultâneos (`proj_a` e `proj_b`): `idempotency_key`, `consent_id` e `quarantine` gravados em `proj_a` não podem validar nem interferir em `proj_b`. |

---

## 5. Portões de Qualidade Existentes vs. Adições Necessárias no CI

### Já existente em `tests/test_quality_gates.py`
1. `test_repo_hygiene_files`: valida `.gitignore` (`workspaces/`, `.venv/`), `.gitattributes` (LF) e `requirements-dev.txt` (`pytest`, `pyyaml`).
2. `test_core_uses_only_python_stdlib`: valida via `ast` que `automation/core/*.py` importa apenas `sys.stdlib_module_names | {"automation"}`.
3. `test_no_placeholders_in_automation`: valida ausência de `TODO`, `TBD`, `FIXME`, `{{...}}` e `<preencher>` sob `automation/`.

### Lacunas para o Workflow do GitHub Actions e Portões Locais
1. **Compilação de bytecode:** `python -m compileall -q automation tests` (não é executada hoje).
2. **Cobertura por módulo:** `pytest -v --cov=automation.core --cov-report=term-missing` com publicação do resumo por módulo no `$GITHUB_STEP_SUMMARY` (ou artefato) para dar visibilidade imediata a áreas críticas com baixa cobertura (sem impor *threshold* artificial que force testes cosméticos antes de medir a linha de base).
3. **Verificação de integridade no CI:** `python -m automation.core.cli --root-dir . verify-integrity` (confirmando `33` arquivos).
4. **Varredura determinística e offline de segredos:**
   - **Achado factual no repo:** `tests/test_dashboard_engine.py` (linhas 337–377, `test_xss_hardening_json_neutralization_and_secret_redaction`) contém tokens sintéticos intencionais para testar redação de segredos (prefixos `sk-...`, `ghp_...`, `AKIA...`, `Bearer ...` e `secret_value_123`).
   - **Requisito:** A varredura determinística por regex sobre arquivos versionados (`git ls-files`) deve possuir uma **allowlist mínima, exata e documentada** restrita a esses tokens sintéticos em `tests/test_dashboard_engine.py`, evitando falsos positivos sem enfraquecer a detecção no restante do repositório.

---

## 6. Avaliação de Abordagens (Opções A / B / C)

- **Opção A — Apenas Workflow YAML no GitHub Actions:**
  - *Vantagens:* Rápido, toca poucos arquivos.
  - *Desvantagens:* Deixa a varredura de segredos e a cobertura fora da suíte local (`pytest`), além de não fechar as lacunas reais de isolamento entre workspaces e `RN-SEC-04` cross-project.
- **Opção B — Apenas Testes Locais sem Workflow:**
  - *Vantagens:* Melhora cobertura local.
  - *Desvantagens:* Não atende ao requisito de CI automático em `push`/`pull_request` em ambiente limpo Python 3.12.
- **Opção C — Abordagem Híbrida (Recomendada):**
  - *Estratégia:* (1) Criar `.github/workflows/ci.yml` enxuto com `permissions: contents: read`; (2) estender `tests/test_quality_gates.py` (varredura determinística de segredos + higiene de `requirements-dev.txt`/`.gitignore`); (3) adicionar testes de regressão focados apenas nas lacunas reais da matriz (`RN-SEC-04` cross-project, isolamento de estado entre workspaces, regressão de modo); (4) atualizar `requirements-dev.txt`, `.gitignore` e `README.md`; (5) **zero alteração** em `automation/`.
  - *Vantagens:* Paridade total entre execução local (Linux/WSL) e CI no GitHub Actions, sem tocar no runtime da VM.
  - *Desvantagens:* Exige validação pós-push para confirmar a execução real do workflow no GitHub Actions.

---

## 7. Esforço, Risco e Recomendações para a Fase de Design

- **Esforço estimado:** **S (1–2 dias)** — Padrões já estabelecidos em `tests/test_quality_gates.py`, sem alterações em `automation/core/`.
- **Risco:** **Low (Baixo)** — Runtime (`automation/`) e `manifest.sha256` (`33` arquivos) permanecem 100% intactos; único ponto de verificação externa é a execução remota do GitHub Actions após `git push` (que deve ser explicitamente marcada como pendente de verificação pós-push até o envio).
- **Itens para decidir/detalhar no `design.md`:**
  1. **Fixação de versões das Actions no CI:** Avaliar uso de ações oficiais (`actions/checkout`, `actions/setup-python`) com **fixação por SHA de commit + comentário da versão semântica** (melhor prática de *supply-chain security*) versus tag major (`@v4`/`@v5`), mantendo `permissions: contents: read`.
  2. **Formato do relatório de cobertura no CI:** Definir saída `term-missing` gravada no `$GITHUB_STEP_SUMMARY` (e opcionalmente `coverage.xml` / resumo como artefato) sem falhar por *threshold* arbitrário nesta primeira entrega.
  3. **Contrato da varredura determinística de segredos:** Especificar os padrões regex (chaves AWS `AKIA...`, tokens GitHub `ghp_/gho_/ghs_`, chaves OpenAI `sk-...`, Bearer/private keys `BEGIN .* PRIVATE KEY`) e a allowlist exata e auditável para `tests/test_dashboard_engine.py`.
