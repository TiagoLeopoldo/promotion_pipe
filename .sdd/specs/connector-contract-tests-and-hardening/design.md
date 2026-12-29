# Design Document — `connector-contract-tests-and-hardening`

## Overview
**Purpose**: Esta especificação incremental entrega o fechamento do ciclo P1 do `promotion_pipe`, adicionando suítes de testes de contrato 100% offline para conectores/integrações, testes adversariais das 6 invariantes de segurança (`RN-SEC-01` a `RN-SEC-06`), cobertura efetiva de ramos críticos atualmente descobertos e um hardening cirúrgico em `automation/core/security_guard.py` (`sanitize_untrusted_text`).

**Users**: Operadores e mantenedores do `promotion_pipe` que dependem de garantias determinísticas de contrato, isolamento de quarentena e pipeline de CI confiável antes da evolução para o próximo ciclo.

**Impact**: Adiciona três suítes de teste em `tests/` (`test_connector_contracts.py`, `test_security_adversarial.py`, `test_coverage_critical_branches.py`) e aplica uma correção mínima e retrocompatível exclusivamente em `automation/core/security_guard.py` (com regeneração de `automation/manifest.sha256` mantendo `39` arquivos protegidos). Todos os demais módulos de `automation/` permanecem inalterados.

### Goals
- Validar de forma 100% offline e determinística os contratos de entrada, erro e evidência das interfaces reais do núcleo para Instagram, Facebook, Threads, Cloudflare Pages, WhatsApp (modo guiado) e marketplaces (CSV/JSON).
- Fechar a brecha real de bypass em `sanitize_untrusted_text()` contra ofuscação Unicode (`NFKC`), caracteres invisíveis de categoria `Cf` (*zero-width* e controles *bidi*), variação de espaços/quebras de linha e separadores de markup inline.
- Validar adversarialmente `RN-SEC-01` a `RN-SEC-06` (quarentena, traversal/symlink, cross-project/cross-connector, reuso indevido de `idempotency_key`, evidência adulterada, `ResearchConsent` expirado e isolamento de skills `pp_*`).
- Elevar a cobertura efetiva exercitando apenas ramos e caminhos de erro realmente descobertos em `media_inspect.py`, `versioning.py`, `_dashboard_i18n.py`, `dashboard_engine.py`, `publishing_engine.py` e `doctor.py` (e ramos complementares mapeados).

### Non-Goals
- Não criar classificador ou parser de saída bruta de transporte para `/opt/hatch/bin/*` em `automation/core/` (a invocação e o parsing bruto permanecem na camada de agente/skill).
- Não alterar funcionalmente outros módulos de `automation/core/` além de `security_guard.py`.
- Não alterar `workspaces/` real, `AGENTS.md`, `LICENSE`, `pyproject.toml`, `requirements-dev.txt`, `.github/workflows/ci.yml` nem specs históricas; não criar tags Git ou publicar releases.

---

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
| :--- | :--- | :--- | :--- | :--- |
| 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7 | Contratos offline sociais (IG, FB, Threads), falhas via `status`/`reason`, idempotência, comentário→DM e rótulo de IA | `ConnectorContractSuite` | `PublishingEngine`, `InfraChannelsEngine`, `SecurityGuard`, CLI | Fluxo de Contrato de Publicação e Falha |
| 2.1, 2.2, 2.3, 2.4, 2.5 | Contratos offline Cloudflare Pages, WhatsApp guiado e CSV/JSON de marketplaces | `ConnectorContractSuite` | `InfraChannelsEngine`, `AnalyticsEngine`, CLI | Fluxo de Contrato de Infra e Ingestão |
| 3.1, 3.2, 3.3, 3.4, 3.5, 3.6 | Hardening Unicode/Cf/markup em quarentena + suíte adversarial `RN-SEC-01`..`06` | `SecurityGuardHardening`, `SecurityAdversarialSuite` | `SecurityGuard`, `StateStore`, `resolve_confined_path` | Fluxo de Sanitização e Bloqueio Adversarial |
| 4.1, 4.2, 4.3 | Correção cirúrgica mínima em `security_guard.py` e cobertura real de ramos descobertos | `SecurityGuardHardening`, `CriticalBranchCoverageSuite` | `media_inspect`, `versioning`, `_dashboard_i18n`, `dashboard_engine`, `publishing_engine`, `doctor` | — |
| 5.1, 5.2, 5.3 | Execução offline/determinística, zero segredos literais, stdlib pura e preservação | `ConnectorContractSuite`, `SecurityAdversarialSuite`, `CriticalBranchCoverageSuite` | `tests/test_quality_gates.py`, `build-manifest` | — |

---

## Architecture

### Existing Architecture Analysis
O sistema segue a **Arquitetura em Dois Planos**: Plano 1 (`automation/`, imutável em runtime e protegido por `automation/manifest.sha256`) e Plano 2 (`workspaces/<project_slug>/`, isolado por projeto). O núcleo `automation/core/` não executa subprocessos de rede ou binários `/opt/hatch/bin/*` diretamente: ele gera planos/comandos e valida deterministicamente confirmações, evidências, estado SQLite e importações recebidas pela camada de agente/skill ou CLI.

### Architecture Pattern & Boundary Map

```mermaid
flowchart TB
    subgraph TestsOffline
        TCC[test_connector_contracts]
        TSA[test_security_adversarial]
        TCB[test_coverage_critical_branches]
    end

    subgraph Plano1Core
        SG[security_guard_sanitize_untrusted_text]
        PE[publishing_engine]
        ICE[infra_channels_engine]
        AE[analytics_engine]
        SS[state_store_and_confined_path]
        MODS[media_inspect_versioning_i18n_dashboard_doctor]
    end

    TCC --> PE
    TCC --> ICE
    TCC --> AE
    TSA --> SG
    TSA --> SS
    TCB --> MODS
    TCB --> PE
    SG --> SS
```

**Architecture Integration**:
- **Selected pattern**: Extensão de testes offline em camada de verificação externa (`tests/`) combinada a hardening cirúrgico pontual no ponto de entrada de quarentena (`SecurityGuard.sanitize_untrusted_text`).
- **Domain/feature boundaries**: Nenhuma nova dependência entre módulos do núcleo; `security_guard.py` permanece isolado em stdlib (`unicodedata`, `re`).
- **Existing patterns preserved**: Assinaturas públicas, códigos de erro (`PromotionPipeError` e subclasses), normalização `\n` do manifesto e confinamento de workspace.

---

## Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
| :--- | :--- | :--- | :--- |
| Core Runtime | Python 3.12 Standard Library (`unicodedata`, `re`) | Normalização `NFKC` e remoção de categoria `Cf` em `security_guard.py` | Zero imports externos (AST verde) |
| Test Runner | `pytest` + `pytest-cov` (`requirements-dev.txt`) | Execução offline das 3 novas suítes e medição de cobertura | Sem rede, sem tokens literais |
| Integrity | `automation/manifest.sha256` (`build-manifest`) | Proteção SHA-256 dos `39` arquivos sob `automation/` | Atualizado após ajuste em `security_guard.py` |

---

## System Flows

### Fluxo de Sanitização e Bloqueio Adversarial (`RN-SEC-03`)

```mermaid
sequenceDiagram
    participant Caller as EntradaExterna
    participant Guard as SecurityGuard
    participant Norm as InspectionCopy_NFKC_Cf_Markup
    participant Store as StateStore_Quarantine

    Caller->>Guard: ingest_quarantine(raw_text)
    Guard->>Norm: normalize_NFKC + strip_Cf + strip_markup + collapse_ws
    Norm-->>Guard: inspection_text
    Guard->>Guard: match INJECTION_PATTERNS(inspection_text)
    Guard->>Store: save_quarantine(trust_level=untrusted, injection_detected)
    alt injection_detected == true
        Caller->>Guard: validate_market_evidence(q_id)
        Guard-->>Caller: QuarantineViolationError
    end
```

---

## Components and Interfaces

| Component | Domain/Layer | Intent | Req Coverage | Key Dependencies | Contracts |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `SecurityGuardHardening` | Core Security (`automation/core/security_guard.py`) | Normalizar cópia de inspeção contra `NFKC`/`Cf`/markup antes de `INJECTION_PATTERNS` | 3.1, 4.1, 5.2 | `unicodedata`, `re` (P0) | Service |
| `ConnectorContractSuite` | Tests (`tests/test_connector_contracts.py`) | Validar contratos offline de IG/FB/Threads, Cloudflare, WhatsApp e Marketplaces | 1.1–1.7, 2.1–2.5, 5.1 | `PublishingEngine`, `InfraChannelsEngine`, `AnalyticsEngine`, `cli` (P0) | Service |
| `SecurityAdversarialSuite` | Tests (`tests/test_security_adversarial.py`) | Exercitar ataques `RN-SEC-01`..`06`, traversal/symlink e quarentena | 3.1–3.6, 5.1 | `SecurityGuard`, `StateStore`, `resolve_confined_path` (P0) | Service |
| `CriticalBranchCoverageSuite` | Tests (`tests/test_coverage_critical_branches.py`) | Cobrir linhas/ramos descobertos nos módulos prioritários | 4.2, 4.3, 5.1 | `media_inspect`, `versioning`, `_dashboard_i18n`, `dashboard_engine`, `publishing_engine`, `doctor` (P0) | Service |

### Core Security

#### `SecurityGuardHardening` (`automation/core/security_guard.py`)

| Field | Detail |
| :--- | :--- |
| Intent | Fechar bypass de regex em `sanitize_untrusted_text` preservando assinatura e compatibilidade |
| Requirements | 3.1, 4.1, 5.2 |

**Responsibilities & Constraints**
- Preservar integralmente a assinatura `sanitize_untrusted_text(self, raw_text: str) -> tuple[str, bool]`.
- Construir uma cópia auxiliar de inspeção (`inspection_text`) aplicando, nesta ordem:
  1. `unicodedata.normalize("NFKC", raw_text)` para dobrar caracteres de largura total e equivalentes de compatibilidade.
  2. Remoção de caracteres invisíveis cuja categoria Unicode seja `"Cf"` (incluindo *zero-width* `\u200b`..`\u200d`, `\ufeff` e controles *bidi*).
  3. Remoção de comentários HTML (`<!--.*?-->`, `re.DOTALL`), tags HTML inline (`<[^>]+>`) e separadores leves de markup inline quando quebram palavras.
  4. Colapso de sequências de whitespace (`\s+` incluindo `\n`, `\r`, `\t`) para espaço simples antes de avaliar `INJECTION_PATTERNS`.
- Manter `cleaned` (primeiro elemento da tupla retornada) legível e prefixado com `"[SANITIZED_UNTRUSTED] "` apenas quando `injection_detected` for `True`, preservando todos os testes existentes de `quarantine` e `validate_market_evidence`.
- **Limitação conhecida documentada**: homógrafos *cross-script* (ex.: caracteres cirílicos visualmente semelhantes aos latinos) e *prompt injection* puramente semântico não são detectáveis por regex determinística; permanecem mitigados estruturalmente pelo isolamento `trust_level="untrusted"`, imutabilidade do Plano 1 (`RN-SEC-01`) e aprovação HITL obrigatória (`RN-SEC-05`).

**Contracts**: Service [x]

##### Service Interface
```python
def sanitize_untrusted_text(self, raw_text: str) -> tuple[str, bool]:
    ...
```
- Preconditions: `raw_text` é `str`.
- Postconditions: Retorna `(cleaned, injection_detected)` onde `injection_detected` detecta variações ofuscadas por `NFKC`, caracteres `Cf`, casing, multilinhas e markup inline sem gerar falsos positivos em texto comum.
- Invariants: `RN-SEC-03` — registros ingeridos via `ingest_quarantine` permanecem `trust_level="untrusted"` e bloqueados em `validate_external_action` e (quando `injection_detected=True`) em `validate_market_evidence`.

### Test Suites

#### `ConnectorContractSuite` (`tests/test_connector_contracts.py`)
- **Requirements**: 1.1–1.7, 2.1–2.5, 5.1
- **Escopo**:
  - **Instagram, Facebook, Threads**: confirmação `published`/`manual_confirmed` com `evidence` válida; rejeição de confirmação sem `evidence`, payload malformado/incompleto, JSON inválido via CLI ou status inválido; registro determinístico de falhas via `status="failed"` + `reason` estruturado (`auth_expired`, `permission_denied`, `timeout`, `connector_rate_limited` com `terminal_for_attempt: true`); bloqueio de duplicidade/transição inválida após `published`; detecção de automação comentário → DM não ativada (`pending_manual_action` + alerta `POST_PUBLISH_AUTOMATION_PENDING`) e rótulo nativo de IA ausente (`pending_manual_app` + alerta `POST_PUBLISH_NATIVE_AI_LABEL_PENDING`).
  - **Cloudflare Pages**: `plan_cloudflare_deploy` + `register_published_url` com URL `https://` válida; rejeição de URL não-HTTPS/malformada, deploy sem pré-condição, falha registrada via `confirm_channel_step` com `status="failed"` (`auth_expired`, `permission_denied`, `connector_rate_limited` + `terminal_for_attempt: true`, `timeout`).
  - **WhatsApp**: validação do modo guiado (`setup_kit`) e bloqueio determinístico de tentativas de envio direto / passo não suportado.
  - **Marketplaces**: ingestão válida `.csv`/`.json` e rejeição determinística de CSV sem cabeçalho, colunas obrigatórias ausentes, encoding não-UTF-8, valores negativos ou não numéricos, JSON não-lista/malformado, extensão não suportada e duplicata por `file_sha256`.

#### `SecurityAdversarialSuite` (`tests/test_security_adversarial.py`)
- **Requirements**: 3.1–3.6, 5.1
- **Escopo**:
  - `RN-SEC-01`: tentativa de escrita em `automation/` e `custom-skills/` via `assert_runtime_immutability` e adulteração de manifesto detectada por `verify_integrity`.
  - `RN-SEC-02`: `ResearchConsent` ausente, `approved_by_user=False`, `expires_at` no passado e TTL acima de `24h`.
  - `RN-SEC-03`: ofuscação Unicode `NFKC` (fullwidth), caracteres `Cf` (`\u200b`, `\u200c`, `\u200d`, `\ufeff`, `\u202e`), alternância de casing, payloads multilinhas e markup HTML/Markdown em `sanitize_untrusted_text` + bloqueio em `validate_market_evidence`; escape por `..`, caminho absoluto e *symlink* apontando para fora do diretório base em `resolve_confined_path`.
  - `RN-SEC-04`: `target_account_id` de outro projeto ou de outro conector no mesmo projeto, e `target_resource` divergente no Cloudflare Pages.
  - `RN-SEC-05`: reuso de `idempotency_key` com payload divergente, `evidence_ids` vazio/em branco, `hitl_approved=False` em `sensitive_write` e mutação em modo `existing_readonly`.
  - `RN-SEC-06`: acesso a skills legadas sem prefixo `pp_`, maiúsculas, caracteres especiais e tentativas de *path traversal* no nome da skill (`../pp_orchestrator`, `pp_orchestrator/../../x`).

#### `CriticalBranchCoverageSuite` (`tests/test_coverage_critical_branches.py`)
- **Requirements**: 4.2, 4.3, 5.1
- **Escopo**: Exercitar diretamente as linhas e ramos descobertos listados no `gap-analysis.md` para `media_inspect.py`, `versioning.py`, `_dashboard_i18n.py`, `dashboard_engine.py`, `publishing_engine.py` e `doctor.py` (além de ramos de erro complementares em `infra_channels_engine.py`, `analytics_engine.py`, `state_store.py` e `security_guard.py`), sem duplicar casos já cobertos.

---

## Error Handling
- Todos os erros de contrato e segurança devem levantar as exceções tipadas existentes em `automation/core/contracts.py` (`ValidationError`, `MissingEvidenceError`, `QuarantineViolationError`, `PathTraversalError`, `AccountScopeError`, `DuplicateIdempotencyKeyError`, `HitlApprovalRequiredError`, `ConsentRequiredError`, `ConsentExpiredError`, `ImmutabilityViolationError`, `LegacySkillAccessError`, `IntegrityError`).
- Nenhuma exceção silenciosa ou retorno de sucesso ambíguo é permitido.

---

## Testing Strategy
- **Unit & Contract Tests**: `tests/test_connector_contracts.py` e `tests/test_coverage_critical_branches.py` usando `tmp_path`, relógios explícitos e dados sintéticos 100% offline.
- **Security Adversarial Tests**: `tests/test_security_adversarial.py` cobrindo bypasses e violações das 6 invariantes.
- **Quality & Integrity Gates**: Reexecução completa de `pytest --cov=automation.core --cov-report=term-missing`, `tests/test_quality_gates.py` (AST stdlib-only, zero placeholders, zero segredos literais) e `verify-integrity` contra `automation/manifest.sha256` (`39` arquivos).

---

## Security Considerations
- Tokens ou chaves sintéticas usadas em testes de redação ou erro devem ser montadas dinamicamente em memória (ex.: concatenação de prefixo + sufixo) para não disparar o scanner estático de `tests/test_quality_gates.py`.
- Nenhum teste deve criar arquivos em `workspaces/` real; todos os workspaces de teste devem usar `tmp_path`.
