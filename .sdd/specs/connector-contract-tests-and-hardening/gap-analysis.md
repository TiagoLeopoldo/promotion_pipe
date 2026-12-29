# Gap Analysis — `connector-contract-tests-and-hardening`

## 1. Estado Atual e Linha de Base Verificada

Execução de referência em `.venv/bin/pytest --cov=automation.core --cov-report=term-missing -q`:
- **Testes**: `160 passed` em `31.64s`
- **Cobertura global (`automation/core/`)**: `4762` statements, `457` missed, **`90%`**
- **Núcleo**: 100% Python 3.12 Standard Library (verificado por AST em `tests/test_quality_gates.py`)

### Linhas descobertas nos módulos-alvo
- `automation/core/_dashboard_i18n.py` (`81%`, 14 miss): `80, 90, 93, 96-97, 99, 106, 113, 127, 135, 137, 147-149`
- `automation/core/media_inspect.py` (`82%`, 52 miss): ramos de erro/truncamento em PNG/JPEG/WEBP/MP4 (`_inspect_png`, `_inspect_jpeg`, `_inspect_webp`, `_iter_bmff_boxes`, `_inspect_mp4_mov`, `validate_vertical_9_16`, etc.)
- `automation/core/versioning.py` (`82%`, 20 miss): `42, 54, 61, 68, 70, 72, 74, 76, 89, 101, 131, 137, 146, 152, 159, 176-177, 197, 204, 216` (comparadores SemVer `<=`, `>`, `<`, `==`, erros de `skill.yaml`, `min_core_version`, `core_version_range`, workspace ausente)
- `automation/core/dashboard_engine.py` (`83%`, 27 miss): `82, 102-134, 181, 299, 314` (itens agendados/publicados com `comment_automation`, `native_ai_label`, `alerts`, `upcoming_summary`, `thermometer` vazio/warning/critical)
- `automation/core/publishing_engine.py` (`86%`, 46 miss): ramos de `_parse_sao_paulo_iso`, `_verify_piece_media_on_disk`, `_evaluate_weekly_cadence`, `_build_native_command_hint`, `confirm_publication`, `cancel_publication`, `reschedule_publication`
- `automation/core/doctor.py` (`88%`, 12 miss): `48-51, 76, 108, 144-145, 162, 164, 188-190` (`config.json` inválido/ausente, `business.db` ausente/corrompido, falha de compatibilidade, `needs_migration`, ferramentas opcionais ausentes)
- `automation/core/infra_channels_engine.py` (`91%`, 26 miss)
- `automation/core/analytics_engine.py` (`91%`, 24 miss)
- `automation/core/state_store.py` (`92%`, 29 miss)
- `automation/core/security_guard.py` (`93%`, 11 miss): `111, 116, 313-315, 337-342, 356-361`

---

## 2. Delta Exato (ADDED / MODIFIED / PRESERVED)

### ADDED
- **Testes de contrato 100% offline para conectores/integrações**:
  - Instagram, Facebook, Threads: respostas válidas, payload malformado/incompleto, confirmação ambígua, auth/token expirado, permissão negada, timeout, `connector_rate_limited` com `terminal_for_attempt: true`, duplicidade por idempotência, automação comentário → DM não ativada (`pending_manual_action`) e rótulo nativo de IA ausente (`pending_manual_app`).
  - Cloudflare Pages, WhatsApp (estratégia guiada/manual sem conector nativo) e Marketplaces (CSV/JSON válido e inválido: cabeçalhos ausentes, colunas malformadas, encoding inválido, valores negativos/não numéricos, duplicata SHA-256).
- **Testes adversariais de segurança (`RN-SEC-01` a `RN-SEC-06`) e quarentena além de regex simples**:
  - Variações de *prompt injection* (ofuscação de espaços, alternância de casing, caracteres Unicode *zero-width* e NFKC, payload multilinha, markup em texto externo).
  - Tentativas de escape de caminho (`..`, caminhos absolutos, symlinks apontando para fora do workspace/root).
  - Cross-project / cross-connector (`RN-SEC-04`), reuso indevido de `idempotency_key` (`RN-SEC-05`), adulteração de evidência / consentimento expirado (`RN-SEC-02`, `RN-SEC-05`), skills legadas e traversal no nome da skill (`RN-SEC-06`).
- **Cobertura efetiva de ramos descobertos** em `media_inspect.py`, `versioning.py`, `_dashboard_i18n.py`, `dashboard_engine.py`, `publishing_engine.py` e `doctor.py`.

### MODIFIED
- **Preferência declarada**: **zero alteração funcional desnecessária** em `automation/`.
- **Lacunas reais identificadas na inspeção** (decisão explícita no `design.md`):
  1. **Brecha real de bypass em `security_guard.py` (`RN-SEC-03`)**: `sanitize_untrusted_text()` aplica `INJECTION_PATTERNS` diretamente sobre `raw_text` sem normalização Unicode (`unicodedata.normalize("NFKC", ...)`) e sem remover caracteres invisíveis (*zero-width* `\u200b`, `\u200c`, `\u200d`, `\ufeff`, etc.) ou separadores de markup inline. Como caracteres `\u200b` têm `ord >= 32`, eles não são removidos por `ch >= " "` e quebram os regexes. Consequentemente, `injection_detected` retorna `False` e `validate_market_evidence()` aceita o registro `untrusted` sem bloquear.
  2. **Superfície de contrato de resposta de conectores**: O núcleo `automation/core/` não executa `/opt/hatch/bin/*` diretamente; ele gera planos/`command_hint` e recebe confirmações (`confirm_publication`, `register_published_url`, `confirm_channel_step`) e importações (`import_marketplace_report`). Contratos de resposta de CLI (ex.: classificação de erro `connector_rate_limited` + `terminal_for_attempt: true`, `auth_expired`, `permission_denied`, `timeout`, JSON malformado, confirmação ambígua) não possuem hoje um validador dedicado em `automation/core/` — podem ser testados sobre os contratos existentes de `PublishingEngine` / `InfraChannelsEngine` / `AnalyticsEngine` ou receber um helper puro mínimo caso desejado no `design.md`.

### PRESERVED
- Todas as specs históricas homologadas em `.sdd/specs/`.
- `workspaces/` real, `AGENTS.md`, `LICENSE`, `pyproject.toml`, `requirements-dev.txt`, `.github/workflows/ci.yml`.
- Núcleo `automation/core/` 100% Python 3.12 Standard Library pura (AST verde), zero placeholders, sem tags Git ou releases.

---

## 3. Mapeamento Requisito → Ativo (Requirement-to-Asset Map)

| Requisito | Ativos Existentes | Status / Lacuna |
| :--- | :--- | :--- |
| **Req 1**: Contratos offline sociais (IG, FB, Threads) | `publishing_engine.py`, `infra_channels_engine.py`, `contracts.py`, `test_publishing_engine.py` | **[Partial]** `confirm_publication` já trata `failed` + `reason`, `pending_manual_action` e `pending_manual_app`, mas faltam testes de contrato explícitos para payload malformado/ambíguo, rate limit `terminal_for_attempt`, auth/timeout/permissão e validação estruturada de resposta de conector. |
| **Req 2**: Contratos offline Cloudflare, WhatsApp, Marketplaces | `infra_channels_engine.py`, `analytics_engine.py`, `test_infra_channels_plans.py`, `test_analytics_engine.py` | **[Partial]** CSV/JSON de marketplace e WhatsApp guiado existem, mas faltam cenários adversariais/malformados de encoding, colunas faltantes, valores inválidos e contratos de falha de deploy Cloudflare. |
| **Req 3**: Testes adversariais `RN-SEC-01`..`06` e quarentena | `security_guard.py`, `state_store.py`, `integrity.py`, `test_security_guard.py`, `test_regression_isolation_and_gates.py` | **[Missing / Gap Real]** `sanitize_untrusted_text` vulnerável a ofuscação Unicode/*zero-width*/markup; faltam testes de symlink escape em `resolve_confined_path`, traversal em `validate_skill_access` e reuso de `idempotency_key` com payload divergente. |
| **Req 4**: Cobertura real de ramos descobertos | `media_inspect.py`, `versioning.py`, `_dashboard_i18n.py`, `dashboard_engine.py`, `publishing_engine.py`, `doctor.py` | **[Missing]** Linhas específicas de erro, fallback e formatação listadas na Seção 1 ainda não exercitadas. |
| **Req 5**: Offline, determinismo, stdlib, preservação | `tests/test_quality_gates.py` | **[Covered]** Scanner de segredos, AST stdlib-only e higiene já ativos; novos testes devem gerar tokens sintéticos dinamicamente. |

---

## 4. Opções de Implementação e Trade-offs

### Opção A — Apenas Testes (Zero alteração em `automation/`)
- **Descrição**: Criar os novos arquivos de teste offline, adversariais e de cobertura sem modificar nenhum arquivo em `automation/core/`. Documentar a ofuscação Unicode/*zero-width* em `sanitize_untrusted_text` apenas como limitação conhecida (via `pytest.xfail` ou asserção documentada).
- **Prós**: Zero risco de regressão funcional; `automation/manifest.sha256` permanece intacto.
- **Contras**: Mantém aberta a brecha real de bypass da quarentena (`RN-SEC-03`) por caracteres *zero-width*/NFKC/markup.

### Opção B — Testes + Hardening Cirúrgico Mínimo em `security_guard.py` (Recomendada)
- **Descrição**: Adicionar todas as suítes de contrato offline, testes adversariais e cobertura real de ramos descobertos, **e** aplicar uma correção cirúrgica exclusivamente em `automation/core/security_guard.py` (`sanitize_untrusted_text`) para normalizar Unicode (NFKC) e remover caracteres invisíveis/*zero-width* e separadores de markup antes da checagem de `INJECTION_PATTERNS`, atualizando `automation/manifest.sha256` via CLI oficial.
- **Prós**: Fecha a brecha real de `RN-SEC-03` sem alterar nenhuma assinatura pública ou contrato de outros módulos; mantém 100% Python stdlib (`unicodedata`, `re`).
- **Contras**: Exige atualizar `automation/manifest.sha256` (1 arquivo alterado em `automation/core/`).

### Opção C — Testes + Hardening + Validador Puro de Resposta de Conector
- **Descrição**: Além da Opção B, adicionar um pequeno helper puro (ex.: em `contracts.py` ou `publishing_engine.py`) para classificar payloads brutos de resposta dos conectores (`ok`, `malformed`, `auth_expired`, `permission_denied`, `rate_limited_terminal`, `timeout`, `ambiguous`).
- **Prós**: Cria contrato explícito de parsing de resposta de conector no núcleo.
- **Contras**: Introduz código novo em `automation/core/` não exigido pelos fluxos atuais da CLI.

---

## 5. Esforço, Risco e Recomendações para o `design.md`

- **Esforço estimado**: **S (1–2 dias)** — Padrões de teste, `StateStore`, `SecurityGuard` e fixtures já consolidados no repositório.
- **Risco**: **Low** — Alterações concentradas em `tests/` e, no máximo, 1 ajuste cirúrgico stdlib-only em `security_guard.py`.
- **Decisões para revisão antes do `design.md`**:
  1. Confirmar **Opção B** (corrigir cirurgicamente `sanitize_untrusted_text` em `security_guard.py` contra *zero-width*/NFKC/markup e atualizar `manifest.sha256`) vs. **Opção A** (apenas documentar como limitação conhecida).
  2. Confirmar se os testes de contrato de conectores devem validar exclusivamente as interfaces já existentes (`PublishingEngine`, `InfraChannelsEngine`, `AnalyticsEngine`, `SecurityGuard`) ou incluir também um classificador de resposta bruta de conector (**Opção C**).
