# Research & Design Decisions — `connector-contract-tests-and-hardening`

## Summary
- **Feature**: `connector-contract-tests-and-hardening`
- **Discovery Scope**: Extension (descoberta leve focada em pontos de integração e lacunas de cobertura/segurança)
- **Key Findings**:
  - `automation/core/security_guard.py` (`sanitize_untrusted_text`) aplica `INJECTION_PATTERNS` sobre `raw_text` sem normalização Unicode (`NFKC`), sem remoção de caracteres invisíveis de categoria `Cf` (*zero-width* e controles *bidi*) e sem remoção de comentários/tags HTML ou separadores de markup inline, permitindo bypass de `injection_detected` em `validate_market_evidence`.
  - O núcleo `automation/core/` não invoca os binários `/opt/hatch/bin/*` diretamente via `subprocess`; a chamada e o parsing bruto ficam na camada de agente/skill, enquanto o núcleo valida contratos por meio de `PublishingEngine`, `InfraChannelsEngine`, `AnalyticsEngine`, `SecurityGuard`, `StateStore` e subcomandos CLI.
  - A linha de base atual (`160 passed`, `90%` em `automation/core/`) possui ramos descobertos concretos e mensuráveis em `media_inspect.py` (`82%`), `versioning.py` (`82%`), `_dashboard_i18n.py` (`81%`), `dashboard_engine.py` (`83%`), `publishing_engine.py` (`86%`) e `doctor.py` (`88%`).

## Research Log

### 1. Sanitização e Detecção de Prompt Injection em `security_guard.py`
- **Context**: Análise adversarial da invariante `RN-SEC-03` sobre `sanitize_untrusted_text` e `validate_market_evidence`.
- **Sources Consulted**: `automation/core/security_guard.py`, `tests/test_security_guard.py`.
- **Findings**:
  - `sanitize_untrusted_text` remove apenas caracteres com `ord(ch) < 32` (exceto `\n` e `\t`). Caracteres invisíveis Unicode de categoria `Cf` (ex.: `\u200b`, `\u200c`, `\u200d`, `\ufeff`, `\u202e`) possuem `ord >= 32`, permanecem no texto e quebram regexes literais.
  - Caracteres de largura total (*fullwidth*, ex.: `ｉｇｎｏｒｅ`) não são normalizados antes da correspondência com `INJECTION_PATTERNS`.
  - Comentários HTML (`<!--...-->`), tags inline (`<b>...</b>`) e quebras de linha no meio de frases impedem o match quando `INJECTION_PATTERNS` espera espaço simples ou palavra contígua.
- **Implications**: Normalizar uma cópia de inspeção com `unicodedata.normalize("NFKC", ...)`, remover caracteres `category == "Cf"`, remover comentários/tags HTML inline e colapsar múltiplos espaços/quebras de linha antes de testar `INJECTION_PATTERNS`, mantendo o texto limpo sem falsos positivos em conteúdo legível.

### 2. Superfície Real de Contrato dos Conectores
- **Context**: Definição da fronteira entre camada de agente/skill e núcleo Python determinístico (`automation/core/`).
- **Sources Consulted**: `.sdd/steering/muse-runtime.md`, `automation/core/publishing_engine.py`, `automation/core/infra_channels_engine.py`, `automation/core/analytics_engine.py`.
- **Findings**:
  - `PublishingEngine.confirm_publication` já exige `evidence` não vazio para `published`/`manual_confirmed`, exige `reason` para `failed` e controla subestados `automation_status` (`pending_manual_action`) e `native_ai_label_status` (`pending_manual_app`).
  - `InfraChannelsEngine` governa Cloudflare Pages (`plan_cloudflare_deploy`, `register_published_url`), Instagram (`plan_channel_setup`, `confirm_channel_step`) e estratégia guiada para Facebook, Threads e WhatsApp (sem conector nativo).
  - `AnalyticsEngine.import_marketplace_report` valida confinamento de caminho, extensão `.csv`/`.json`, encoding UTF-8, cabeçalhos obrigatórios, valores não negativos e deduplicação por `file_sha256`.
- **Implications**: Os testes de contrato offline devem exercitar diretamente essas interfaces reais e entradas JSON da CLI, sem introduzir parser de transporte bruto desconectado do runtime.

### 3. Mapeamento de Linhas Descobertas nos Módulos Prioritários
- **Context**: Levantamento via `pytest --cov=automation.core --cov-report=term-missing`.
- **Sources Consulted**: `media_inspect.py`, `versioning.py`, `_dashboard_i18n.py`, `dashboard_engine.py`, `publishing_engine.py`, `doctor.py`.
- **Findings**:
  - `_dashboard_i18n.py` (`81%`): ramos de `_parse_utc` sem timezone/Z/inválido, `_format_hour_pt` com minuto != 0, `format_human_datetime` (amanhã/ontem/data absoluta), `format_collection_age` e `format_dossier_age` (None/0/1/N), `resolve_project_display_name` fallback.
  - `versioning.py` (`82%`): comparadores SemVer (`<=`, `>`, `<`, `==`), faixa vazia/inválida, `skill.yaml` ausente/malformado/chaves ausentes/nome divergente/`include_in_prompt` inválido/`min_core_version`/`core_version_range`, `check_compatibility` com workspace incompleto.
  - `media_inspect.py` (`82%`): cabeçalhos inválidos/truncados em PNG, JPEG (sem SOF, segmento malformado/truncado, EOI/SOS), WEBP (`VP8 `, `VP8L`, `VP8X`, chunk não suportado), MP4/MOV (`ftyp` ausente, `moov`/`mvhd` ausente/truncado/v1/versão inválida) e `validate_vertical_9_16` fora da tolerância.
  - `dashboard_engine.py` (`83%`): `comment_automation`, `native_ai_label`, `alerts`, `upcoming_summary` e `thermometer` com status `warning`/`critical`/vazio.
  - `publishing_engine.py` (`86%`): erros de timezone/passado em `_parse_sao_paulo_iso`, mídia ausente/sha256 divergente em `_verify_piece_media_on_disk`, cadência semanal, `_build_native_command_hint` e transições inválidas em `confirm`/`cancel`/`reschedule`.
  - `doctor.py` (`88%`): `config.json` ausente/corrompido, `business.db` ausente/corrompido, `check_compatibility` falhando, `needs_migration` e `optional_tools` ausentes.
- **Implications**: Todos os alvos podem ser cobertos de forma determinística e 100% offline sem alterar o código de produção desses módulos.

## Architecture Pattern Evaluation

| Option | Description | Strengths | Risks / Limitations | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Opção A (Apenas Testes) | Nenhuma alteração em `automation/`; documentar bypass Unicode como limitação | Zero diff em `automation/core/` | Mantém brecha real de `RN-SEC-03` aberta | Rejeitada |
| **Opção B (Testes + Hardening Cirúrgico em `security_guard.py`)** | Suítes offline + ajuste mínimo stdlib-only em `sanitize_untrusted_text` + regeneração de `manifest.sha256` (`39` arquivos) | Fecha brecha real de `RN-SEC-03`; preserva demais módulos intactos | Requer atualizar `manifest.sha256` | **Selecionada** |
| Opção C (Testes + Hardening + Classificador Bruto) | Adiciona parser de saída bruta de CLIs no núcleo | Contrato explícito para saída de subprocesso | Desconectado do runtime atual (núcleo não chama `/opt/hatch/bin/*`) | Rejeitada |

## Design Decisions

### Decision: Hardening Cirúrgico em `sanitize_untrusted_text` (Opção B)
- **Context**: Necessidade de fechar bypass por ofuscação Unicode (`NFKC`), caracteres `Cf` (*zero-width* / *bidi*) e markup inline sem quebrar assinaturas nem introduzir falsos positivos.
- **Alternatives Considered**: (A) Apenas documentar; (B) Normalizar cópia de inspeção em `sanitize_untrusted_text` usando stdlib (`unicodedata`, `re`); (C) Reescrever quarentena com parser externo.
- **Selected Approach**: Opção B — normalizar cópia de inspeção antes de checar `INJECTION_PATTERNS`, mantendo `cleaned` legível e assinaturas públicas inalteradas.
- **Rationale**: Alinha-se ao princípio KISS, Python 3.12 Stdlib pura e preferência por alteração mínima em `automation/`.
- **Trade-offs**: Homógrafos *cross-script* (ex.: cirílico semelhante ao latino) e *prompt injection* puramente semântico continuam fora do alcance de regex, permanecendo mitigados estruturalmente por quarentena `untrusted`, imutabilidade do Plano 1 e HITL.

## Risks & Mitigations
- **Falso positivo no scanner de segredos (`tests/test_quality_gates.py`)**: Construir tokens sintéticos dinamicamente por concatenação em memória nos testes.
- **Divergência no manifesto de integridade (`RN-SEC-01`)**: Regenerar `automation/manifest.sha256` via CLI oficial `build-manifest` após editar `security_guard.py`, mantendo exatamente `39` arquivos.
- **Testes frágeis dependentes de ambiente**: Fixar relógios via `monkeypatch`/timestamps explícitos e isolar diretórios temporários via `tmp_path`.

## References
- [security-boundaries.md](file:///home/tiagonldev/promotion_pipe/.sdd/steering/security-boundaries.md)
- [muse-runtime.md](file:///home/tiagonldev/promotion_pipe/.sdd/steering/muse-runtime.md)
- [gap-analysis.md](file:///home/tiagonldev/promotion_pipe/.sdd/specs/connector-contract-tests-and-hardening/gap-analysis.md)
