# Registro de Pesquisa e Decisões de Design — `core-security-foundation`

## Resumo
- **Feature**: `core-security-foundation`
- **Escopo de Descoberta**: Nova Feature (*greenfield*), alinhada integralmente ao conjunto de steering em `.sdd/steering/`.
- **Principais Descobertas**:
  - A restrição de **Python 3.12 Standard Library only** em `automation/core/` elimina quebras após atualizações da VM do Meta Muse (onde apenas `~/` persiste).
  - A normalização de `\r\n` para `\n` combinada com `.gitattributes` (`eol=lf`) garante estabilidade determinística do `automation/manifest.sha256` entre Windows e Linux.
  - Triggers `BEFORE UPDATE` e `BEFORE DELETE` no SQLite elevam a imutabilidade do `audit_log` da camada de aplicação para a camada de banco de dados.

## Registro de Pesquisa

### Compatibilidade Cross-Platform Windows ↔ VM Linux Meta Muse
- **Contexto**: Desenvolvimento local em ambiente Windows/Antigravity com deploy em VM Linux persistente em `~/`.
- **Fontes Consultadas**: `.sdd/steering/tech.md`, `.sdd/steering/muse-runtime.md`.
- **Descobertas**:
  - Atualizações da VM preservam apenas `~/`; pacotes instalados globalmente via `pip` fora do workspace podem ser perdidos.
  - Diferenças de fim de linha (`CRLF` vs `LF`) invalidariam assinaturas SHA-256 se o hash fosse calculado sobre bytes brutos.
- **Implicações**: Uso estrito de Standard Library em `automation/core/` validado via `ast`, `.gitattributes` forçando `lf` e normalização `\r\n -> \n` no módulo `integrity`.

### Contenção de Riscos em Runtime do Meta Muse
- **Contexto**: Subagentes operam com `max_depth=2`, múltiplas contas conectadas (`instagram` com 4, `threads` com 2) e risco de *prompt injection* em dados externos.
- **Fontes Consultadas**: `.sdd/steering/muse-runtime.md`, `.sdd/steering/security-boundaries.md`.
- **Descobertas**:
  - Apenas `pp_orchestrator` deve estar presente no prompt inicial (`include_in_prompt: true`) para economizar contexto.
  - Uma lista única de `account_id` permitiria colisão entre plataformas; o vínculo deve ser mapeado por conector (`{cloudflare, instagram, facebook_cli, threads}`).
- **Implicações**: `ProjectBinding` estruturado por conector e portões determinísticos na CLI antes de qualquer ação.

## Avaliação de Padrões Arquiteturais

| Opção | Descrição | Pontos Fortes | Riscos / Limitações | Notas |
|-------|-----------|---------------|---------------------|-------|
| Arquitetura em Camadas com Dois Planos | Separação física entre `automation/` (imutável) e `workspaces/` (mutável via core), com CLI como fronteira única | Simples (KISS), zero acoplamento externo, auditável e fácil de testar em TDD | Exige disciplina para todas as skills delegarem à CLI | Escolhida por alinhamento total ao steering |
| Arquitetura Hexagonal Completa | Portas e adaptadores abstratos para conectores externos nesta fase | Alta extensibilidade futura | *Overengineering* para Feature 1 (conectores reais estão fora de escopo) | Adiada para Features 3–6 |

## Decisões de Design

### Decisão: Gate Único de Integridade na CLI
- **Contexto**: Garantir `RN-SEC-01` sem depender da memória ou boa vontade do agente LLM.
- **Alternativas Consideradas**:
  1. Verificação opcional apenas em comandos de escrita.
  2. Verificação obrigatória no *entrypoint* da CLI para todos os subcomandos, exceto `build-manifest`.
- **Abordagem Selecionada**: Opção 2 — todo subcomando (exceto `build-manifest`) executa `verify-integrity` antes de qualquer lógica.
- **Justificativa**: Impede leitura ou escrita com código/skills adulterados e elimina ambiguidade sobre o que é "operação crítica".
- **Trade-offs**: Pequeno custo de I/O (leitura de arquivos em `automation/`), desprezível para o tamanho do pacote.

### Decisão: `ProjectBinding` Segmentado por Conector
- **Contexto**: Evitar que um `account_id` válido no Instagram seja aceito acidentalmente em uma chamada para Threads ou vice-versa.
- **Alternativas Consideradas**:
  1. Lista plana `allowed_account_ids`.
  2. Mapeamento `connector_accounts: dict[str, tuple[str, ...]]` restrito à *allowlist* `{cloudflare, instagram, facebook_cli, threads}`.
- **Abordagem Selecionada**: Opção 2.
- **Justificativa**: Garante isolamento estrito por plataforma e projeto (`RN-SEC-04`).

## Riscos e Mitigações
- **Risco**: *Path traversal* em `project_slug`, `quarantine-ingest` ou acesso a skills legadas (`../`).
  - **Mitigação**: Regex estrito em `project_slug` e `pp_*`, somado à verificação de `Path.resolve().is_relative_to(base_dir)`.
- **Risco**: Alteração manual ou acidental do `audit_log` no SQLite.
  - **Mitigação**: Triggers `BEFORE UPDATE` e `BEFORE DELETE` com `RAISE(ABORT, ...)` diretamente no schema SQLite.
- **Risco**: Falsos positivos na varredura de placeholders sobre documentação `.sdd/`.
  - **Mitigação**: Escopo da varredura restrito exclusivamente a `automation/`.
