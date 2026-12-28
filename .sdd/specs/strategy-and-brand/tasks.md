# Plano de Implementação — `strategy-and-brand`

> Sequência estruturada em **TDD estrito**, adotando a **Opção C (Híbrida)**, com isolamento total de testes em `tmp_path` (`--root-dir`), fechamento explícito de conexões SQLite e execução final de `build-manifest`, `verify-integrity` e `pytest` completo (regressão zero nos 50 testes da Feature 1).

- [x] 1. Extensões Retrocompatíveis do Núcleo e Persistência
- [x] 1.1 Escrever testes e estender modos de workspace e schema SQLite retrocompatível
  - Adicionar suporte a `existing_active` mantendo `init-workspace` restrito exclusivamente a `zero` e `existing_readonly`
  - Criar tabelas versionadas de dimensões estratégicas e artefatos visuais com `CREATE TABLE IF NOT EXISTS` compatível com bancos da Feature 1 e fechamento explícito de conexões SQLite
  - _Requirements: 2.3, 9.2, 10.2_

- [x] 1.2 Escrever testes e implementar portão de transição atômica e guarda de evidências pesquisadas
  - Implementar transição controlada `existing_readonly -> existing_active` exigindo auditoria aprovada e confirmação explícita do operador, com rollback de `config.json` em falha do SQLite e bloqueio de transições inválidas
  - Validar itens `evidencia_pesquisada` contra `ResearchConsent` ativo (`RN-SEC-02`), existência real de `quarantine_record_ids` via caminho confinado sem `injection_detected` (`RN-SEC-03`) e `evidence_ids` não vazio
  - _Requirements: 6.2, 6.3, 10.3, 10.4_

- [x] 2. Motor Estratégico e Cálculo WCAG 2.1 (`strategy_engine`)
- [x] 2.1 Escrever testes e implementar ciclo de vida progressivo, versionamento e exportação
  - Implementar salvamento em `draft` (validação leve) e transição rigorosa para `approved`, criando nova versão `v+1` em `draft` quando uma versão aprovada for editada
  - Separar explicitamente `latest_approved` de `active_draft` nas consultas e na exportação confinada (JSON e Markdown) em `workspaces/<project_slug>/exports/`
  - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [x] 2.2 Escrever testes e implementar validadores de negócio, audiência, voz, mercado e auditoria
  - Validar `business_core` (limites de comissão e ticket), `audience_profile` (personas e dicionário PT-BR), `voice_and_compliance` (formalidade `1..5`, PPM, regras CONAR/IA) e `existing_account_audit`
  - Garantir bloqueio determinístico de `evidencia_pesquisada` inválido em `market_intelligence` tanto em `draft` quanto em `approve`
  - _Requirements: 3.1, 3.2, 3.3, 4.1, 4.2, 4.3, 5.1, 5.2, 6.1, 6.2, 6.3, 6.4, 10.1_

- [x] 2.3 Escrever testes e implementar validadores editoriais, de marca e contraste WCAG 2.1
  - Validar `editorial_and_goals` (pilares únicos com peso `> 0` e soma exata `100%`, cadência, metas `30/60/90` dias e *thresholds*)
  - Validar `brand_identity` (3–5 candidatos, bio Instagram `<= 150` caracteres, paleta HEX e razão de contraste WCAG `>= 4.5` em stdlib pura para os três pares obrigatórios)
  - _Requirements: 7.1, 7.2, 7.3, 8.1, 8.2, 8.3, 8.4_

- [x] 3. Inspeção de Mídia Binária e Ciclo de Artefatos Visuais (`media_inspect`)
- [x] 3.1 Escrever testes e implementar parser binário PNG, JPEG e WEBP em stdlib pura
  - Cobrir cabeçalhos reais PNG (`IHDR`), JPEG (`SOF0`/`SOF1`/`SOF2` com tratamento de `0xFF`, marcadores sem comprimento e parada em `SOS`) e WEBP (`VP8 `/`VP8L`/`VP8X` com assinaturas internas)
  - Validar confinamento em `assets/`, SHA-256, dimensões mínimas e faixas de proporção por tipo de ativo com retorno de valores medidos e limites esperados em rejeições
  - _Requirements: 9.2, 9.3_

- [x] 3.2 Escrever testes e implementar máquina de estados completa de artefatos visuais
  - Implementar transições `briefing_ready -> generated -> approved | rejected` e reiteração `rejected -> generated`, bloqueando saltos inválidos e exigindo motivo na rejeição
  - Impedir sobrescrita silenciosa de ativo `approved` (exigindo novo briefing) e registrar todas as transições no log de auditoria
  - _Requirements: 9.1, 9.4_

- [x] 4. Interface CLI Estendida e `--help` Autodescritivo
- [x] 4.1 Escrever testes isolados em `tmp_path` e implementar novos subcomandos da CLI
  - Atualizar `--help` de `--connector-accounts` em `init-workspace` e adicionar exemplos literais JSON no `--help` de todas as novas flags JSON
  - Implementar `strategy-save-draft` e `visual-asset-brief` com `--payload-json` ou `--payload-file` confinado, além de `strategy-approve`, `strategy-export`, `visual-asset-register`, `visual-asset-review` e `transition-active`, todos atrás do gate `verify-integrity`
  - _Requirements: 1.2, 1.4_

- [x] 5. Skill Especialista, Roteamento, Manifesto e Verificação Final
- [x] 5.1 (P) Criar skill especialista `pp_strategy_brand` e roteamento no orquestrador
  - Criar `automation/skills/pp_strategy_brand/skill.yaml` (`include_in_prompt: false`, categoria `"Work and knowledge"`) e `SKILL.md` enxuto
  - Atualizar minimamente `automation/skills/pp_orchestrator/SKILL.md` para rotear demandas de estratégia e marca após `validate-skill-access`
  - _Requirements: 11.1, 11.2, 11.3_

- [x] 5.2 Regenerar manifesto e executar suíte completa de testes e portões estáticos
  - Executar `build-manifest` e `verify-integrity` sobre o plano de automação atualizado
  - Rodar `pytest` completo confirmando zero imports externos via AST, zero placeholders, conformidade YAML e regressão zero nos 50 testes da Feature 1
  - _Requirements: 1.1, 1.2, 1.3_
