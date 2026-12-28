# Análise de Gap — `strategy-and-brand`

## 1. Investigação do Estado Atual

O repositório possui a fundação da Feature 1 (`core-security-foundation`) com **50 testes passando** em `tests/` e **11 arquivos** registrados em `automation/manifest.sha256`.

- **Módulos existentes em `automation/core/`**: `contracts.py`, `config.py`, `state_store.py`, `integrity.py`, `security_guard.py`, `cli.py` (100% Python 3.12 Standard Library, validado via `ast`).
- **Persistência atual (`business.db`)**: tabelas `project_metadata`, `research_consents`, `external_actions` e `audit_log` (com triggers `BEFORE UPDATE`/`BEFORE DELETE`).
- **Skills atuais**: apenas `automation/skills/pp_orchestrator/` (`include_in_prompt: true`), validada por `tests/test_skills_conformity.py`.
- **Modos atuais de workspace**: `WorkspaceMode` contém apenas `zero` e `existing_readonly`.

## 2. Análise de Viabilidade e Mapeamento Requisitos → Ativos

| Requisito | Ativo Existente Impactado | Gap / Lacuna Identificada | Tipo |
|-----------|---------------------------|---------------------------|------|
| 1.1–1.3 | `tests/test_quality_gates.py`, `cli.py` | Novos módulos devem manter stdlib-only (`ast`), zero placeholders e `verify-integrity` prévio | Restrição |
| 1.4 | `cli.py` (`init-workspace`) | Atualizar `--help` de `--connector-accounts` e adicionar exemplos literais JSON em todas as novas flags JSON | Extensão |
| 2.1–2.4 | `state_store.py` | Faltam tabelas versionadas de estratégia, transição `draft -> approved` e exportação confinada em `exports/` | Ausente |
| 3–7 | Nenhum (novo domínio) | Faltam modelos, validadores de 7 dimensões, soma 100% de pilares e vínculo `RN-SEC-02`/`03` para `evidencia_pesquisada` | Ausente |
| 8.1–8.4 | Nenhum (novo domínio) | Faltam validador de bio `<= 150` chars, regex HEX e cálculo de contraste WCAG em stdlib pura | Ausente |
| 9.1–9.4 | `state_store.py` | Faltam máquina de estados de `visual_assets`, pasta `assets/`, SHA-256 e parser de cabeçalhos PNG/JPEG/WEBP em stdlib pura | Ausente |
| 10.1–10.4 | `contracts.py`, `config.py`, `security_guard.py`, `state_store.py` | `WorkspaceMode` não possui `existing_active`; `parse_workspace_mode` e `init-workspace` devem continuar bloqueando `existing_active` na criação | Extensão Crítica |
| 11.1–11.3 | `pp_orchestrator/SKILL.md`, `test_skills_conformity.py` | Falta `pp_strategy_brand/` (`include_in_prompt: false`), roteamento no orquestrador e atualização do `manifest.sha256` | Extensão |

## 3. Opções de Abordagem de Implementação

### Opção A: Estender Arquivos Existentes
- **Como**: Adicionar todas as dataclasses de estratégia, cálculos WCAG e parser PNG/JPEG/WEBP dentro de `contracts.py`, `state_store.py` e `security_guard.py`.
- **Prós**: Menos arquivos novos.
- **Contras**: Incha `contracts.py` e `state_store.py`, dificulta testes isolados e aumenta risco de regressão nos 50 testes da Feature 1.

### Opção B: Criar Novos Módulos Isolados sem Estender o Core
- **Como**: Criar um pacote paralelo fora de `automation/core/` com banco próprio.
- **Prós**: Zero toque nos arquivos existentes.
- **Contras**: Quebra a fonte única de verdade (`business.db`, `audit_log`, `config.json`) e duplica validação de `WorkspaceMode` e `verify-integrity`.

### Opção C: Abordagem Híbrida (Recomendada)
- **Como**:
  - **Novos módulos coesos em `automation/core/`**: `strategy_engine.py` (contratos/validadores das 7 dimensões, WCAG, exportação JSON/MD) e `media_inspect.py` (leitura determinística de cabeçalhos PNG/JPEG/WEBP + `visual_assets` em stdlib pura).
  - **Extensões cirúrgicas e retrocompatíveis na Feature 1**:
    - `contracts.py` / `config.py`: adicionar `WorkspaceMode.EXISTING_ACTIVE`, mantendo `parse_workspace_mode(..., allow_active=False)` restrito a `{zero, existing_readonly}` para `init-workspace`.
    - `state_store.py`: adicionar tabelas `strategy_dimensions` e `visual_assets` (com `CREATE TABLE IF NOT EXISTS` compatível com DBs existentes) e método atômico `transition_workspace_mode`.
    - `security_guard.py`: adicionar validação de `evidencia_pesquisada` (`RN-SEC-02`/`03`) e portão `existing_readonly -> existing_active`.
    - `cli.py`: atualizar `--help` de `--connector-accounts` e registrar novos subcomandos atrás do gate `verify_integrity`.
    - `pp_orchestrator/SKILL.md` + `pp_strategy_brand/` + regeneração de `manifest.sha256`.
- **Prós**: Mantém os 50 testes da Feature 1 intactos, preserva responsabilidade única (KISS/DRY) e centraliza auditoria no mesmo `business.db`.
- **Contras**: Requer atenção à compatibilidade de `init-workspace` vs `load_project_config` ao introduzir `existing_active`.

## 4. Esforço, Risco e Recomendações para o Design

- **Esforço**: **M (3–5 dias)** — padrões bem estabelecidos na Feature 1, lógica algorítmica determinística (WCAG, cabeçalhos PNG/JPEG/WEBP) em Python stdlib pura, sem chamadas externas de rede.
- **Risco**: **Médio** — principal ponto de atenção é garantir que `existing_active` nunca seja aceito em `init-workspace`, apenas via transição auditada após `existing_account_audit` aprovado.
- **Recomendações para o Design**:
  1. Adotar a **Opção C (Híbrida)** separando `strategy_engine.py` e `media_inspect.py` das extensões mínimas em `contracts.py`, `config.py`, `state_store.py`, `security_guard.py` e `cli.py`.
  2. Especificar na fase de design os formatos binários exatos de cabeçalho PNG (`IHDR`), JPEG (`SOF0`/`SOF2`) e WEBP (`VP8`/`VP8L`/`VP8X`) em Python stdlib pura, bem como a fórmula WCAG 2.1 de luminância relativa.
