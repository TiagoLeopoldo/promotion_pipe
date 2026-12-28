# Documento de Requisitos — `strategy-and-brand`

## Introdução

A especificação `strategy-and-brand` (Feature 2) implementa sobre a fundação da Feature 1 (`core-security-foundation`) o motor determinístico, persistência versionada, validações e a skill especialista `pp_strategy_brand` para estruturar estratégia de negócio, audiência, voz/compliance, inteligência de mercado, arquitetura editorial, identidade de marca, ciclo de artefatos visuais e auditoria de contas existentes.

### Fora de Escopo
- Chamadas reais aos conectores `/opt/hatch/bin/*`, edição real de bio/foto no Instagram/Facebook ou deploy na Cloudflare (Feature 3).
- Coleta automática de métricas ou crons de analytics (Feature 4).
- Roteiros de produtos, Google Flow ou edição de vídeo (Feature 5).
- Agendamento ou publicação real nas redes (Feature 6).

---

## Requirements

### Requirement 1: Padrões Estruturais, Integridade e CLI Autodescritiva
**Objective:** As a operador e desenvolvedor, I want que todos os novos módulos e comandos da Feature 2 mantenham os invariantes da Feature 1 e ofereçam ajuda clara na CLI, so that o agente Meta Muse opere com segurança determinística e sem erros de sintaxe de flags JSON.

#### Acceptance Criteria
1. The Core Static Validator shall continuar aprovando que 100% dos módulos em `automation/core/` utilizam exclusivamente Python 3.12 Standard Library.
2. When qualquer novo subcomando da CLI da Feature 2 for executado, the CLI Module shall executar `verify-integrity` (`RN-SEC-01`) antes de processar a operação e respeitar todos os invariantes `RN-SEC-01` a `RN-SEC-06`.
3. The Quality Gate shall continuar aprovando ausência total de placeholders sob `automation/`.
4. The CLI Module shall atualizar o `--help` de `--connector-accounts` em `init-workspace` e incluir exemplo literal do formato JSON esperado no `--help` de todas as novas flags JSON da Feature 2.

### Requirement 2: Ciclo de Vida Progressivo, Versionamento e Exportação
**Objective:** As a operador, I want salvar rascunhos parciais durante a entrevista consultiva e aprovar versões completas com exportação legível, so that o planejamento evolua em rodadas sem perder rastreabilidade.

#### Acceptance Criteria
1. When uma dimensão estratégica for salva em estado `draft`, the Strategy Engine shall aplicar validação estrutural leve permitindo campos ainda incompletos durante a entrevista progressiva.
2. When uma dimensão estratégica ou pacote completo for submetido ao portão `approve`, the Strategy Engine shall exigir validação rigorosa completa de todos os campos obrigatórios e regras determinísticas antes de transicionar para `approved`.
3. The State Store shall manter versionamento explícito incremental (`version: 1, 2, 3...`) por dimensão/estratégia em `business.db`, criando uma nova versão (`version + 1`) em estado `draft` quando uma dimensão já `approved` for editada (preservando intactas as versões aprovadas anteriores) e registrando cada transição (`draft`, `approved`, nova versão) no `audit_log` (*append-only*).
4. When a exportação do dossiê estratégico for solicitada, the Strategy Engine shall gerar arquivos determinísticos em JSON e Markdown confinados em `workspaces/<project_slug>/exports/` via `Path.resolve()`, incluindo explicitamente o estado (`draft` ou `approved`) e a versão de cada dimensão.

### Requirement 3: Dimensão 1 — Núcleo de Negócio e Economia de Afiliação (`business_core`)
**Objective:** As a afiliado, I want definir formalmente nicho, posicionamento, programas de afiliação e economia unitária, so that todas as decisões posteriores de canal e conteúdo sigam metas comerciais claras.

#### Acceptance Criteria
1. The Strategy Engine shall modelar e validar `business_core` contendo nicho, subnicho, micro-posicionamento e proposta única de valor.
2. The Strategy Engine shall exigir em `business_core` a lista de programas de afiliação escolhidos, comissão média estimada (%), janela de atribuição, regras de divulgação de preço, faixa de ticket médio alvo, comissão mínima aceitável e arquitetura de funil principal.
3. If comissão média estimada não estiver no intervalo `(0, 100]`, or if faixa de ticket não satisfizer `0 < ticket_min <= ticket_max`, or if comissão mínima aceitável for `<= 0` no portão `approve`, then the Strategy Engine shall rejeitar a aprovação com erro de validação explícito.

### Requirement 4: Dimensão 2 — Audiência, Psicografia e Vocabulário (`audience_profile`)
**Objective:** As a estrategista de conteúdo, I want estruturar personas, objeções e vocabulário PT-BR, so that a comunicação fale diretamente com a dor real do comprador sem clichês.

#### Acceptance Criteria
1. The Strategy Engine shall validar `audience_profile` contendo persona primária e persona secundária com contexto real de uso e nível de consciência.
2. The Strategy Engine shall exigir em `audience_profile` matriz de dores concretas, desejos, objeções de compra e provas que convencem.
3. The Strategy Engine shall exigir dicionário de linguagem em PT-BR com listas não vazias de `termos_usar` e `cliches_banir` no portão `approve`.

### Requirement 5: Dimensão 3 — Posicionamento, Voz e Guardrails de Compliance (`voice_and_compliance`)
**Objective:** As a operador responsável pela marca, I want travar o tom de voz e regras obrigatórias de transparência comercial e IA, so that nenhum conteúdo viole normas do CONAR ou faça promessas enganosas.

#### Acceptance Criteria
1. The Strategy Engine shall validar `voice_and_compliance` contendo arquétipo de voz, grau de formalidade inteiro entre `1` e `5`, ritmo alvo de narração (PPM > 0) e listas verificáveis de regras `do` e `dont`.
2. The Strategy Engine shall exigir no portão `approve` flags/regras explícitas de transparência comercial (CONAR/afiliado), proibição de alegações não comprovadas, rotulagem obrigatória de mídia gerada/assistida por IA e fidelidade física e técnica ao produto real.

### Requirement 6: Dimensão 4 — Inteligência de Mercado e Benchmark (`market_intelligence`)
**Objective:** As a analista de mercado, I want separar claramente hipóteses internas de evidências pesquisadas externamente, so that nenhuma informação de mercado seja inventada ou usada sem consentimento e quarentena.

#### Acceptance Criteria
1. When um item de `market_intelligence` for registrado, the Strategy Engine shall exigir classificação explícita como `hipotese_interna` ou `evidencia_pesquisada`.
2. While um item for classificado como `evidencia_pesquisada`, the Security Guard shall exigir rastreabilidade vinculada a `ResearchConsent` válido (`RN-SEC-02`), verificação determinística da existência real dos `quarantine_record_ids` em `workspaces/<project_slug>/quarantine/` (`RN-SEC-03`), ausência de `injection_detected=True` nesses registros e lista `evidence_ids` não vazia.
3. If um item `evidencia_pesquisada` não possuir consentimento válido, referenciar `quarantine_record_ids` inexistentes, referenciar registro com `injection_detected=True` ou não possuir `evidence_ids`, then the Strategy Engine shall bloquear o salvamento/aprovação com erro de segurança ou validação.
4. The Strategy Engine shall suportar registro de perfis benchmark por plataforma (`instagram`, `facebook_cli`, `threads`), sazonalidade/calendário comercial e hipóteses iniciais de formatos e horários.

### Requirement 7: Dimensão 5 — Arquitetura Editorial e Metas Quantitativas (`editorial_and_goals`)
**Objective:** As a gestor da esteira, I want pilares editoriais balanceados, cadência compatível com a VM e metas de 30/60/90 dias, so that o crescimento seja mensurável e auditável.

#### Acceptance Criteria
1. When `editorial_and_goals` for submetido ao portão `approve`, the Strategy Engine shall validar que cada pilar editorial possui nome não vazio sem duplicados, peso estritamente `> 0` e que a soma exata dos pesos percentuais dos pilares é igual a `100`.
2. If houver pilar com nome vazio/duplicado, peso `<= 0` or if a soma dos pesos percentuais dos pilares editoriais diferir de `100`, then the Strategy Engine shall bloquear a aprovação informando o motivo e a soma calculada.
3. The Strategy Engine shall validar cadência semanal por canal respeitando as capacidades reais dos conectores da VM, metas mensuráveis para `30`, `60` e `90` dias (topo, meio e fundo de funil) e *thresholds* numéricos de alerta para ajuste tático futuro.

### Requirement 8: Dimensão 6 — Identidade de Marca (`brand_identity`)
**Objective:** As a criador da marca, I want avaliar candidatos de nome, validar limites reais de bio por rede e garantir contraste acessível de cores, so that a identidade esteja pronta para configuração de canais sem retrabalho.

#### Acceptance Criteria
1. The Strategy Engine shall validar `brand_identity` contendo shortlist de `3` a `5` candidatos de nome/handle com racional e seleção final aprovada no portão `approve`.
2. The Strategy Engine shall validar deterministicamente limites de texto por rede: bio Instagram `<= 150` caracteres, além de campos obrigatórios de bio Threads, descrição de Página Facebook e textos guiados de WhatsApp.
3. When a paleta de cores for validada, the Brand Validator shall exigir códigos HEX no formato `^#[0-9A-Fa-f]{6}$` para os papéis explícitos (`primary`, `secondary`, `bg_light`, `bg_dark`, `text_primary`, `text_on_dark`, `cta_bg`, `cta_text`) e calcular deterministicamente em Python Standard Library pura a razão de contraste WCAG entre os pares `(text_primary, bg_light)`, `(text_on_dark, bg_dark)` e `(cta_text, cta_bg)`, bloqueando no portão `approve` qualquer par abaixo de `4.5`.
4. The Strategy Engine shall exigir diretrizes tipográficas e direção fotográfica/cenográfica realista para embasar a geração de vídeos na Feature 5.

### Requirement 9: Ciclo de Artefatos Visuais (`visual_assets`)
**Objective:** As a operador e agente criativo, I want controlar briefings, arquivos locais e aprovação humana dos ativos visuais da marca, so that apenas imagens válidas, íntegras e aprovadas fiquem elegíveis para deploy futuro.

#### Acceptance Criteria
1. The Visual Asset Manager shall suportar os tipos de artefatos `logo`, `profile_picture`, `facebook_cover` e `link_page_banner` com máquina de estados `briefing_ready -> generated -> approved | rejected` e permissão explícita de reiteração `rejected -> generated` (proibindo salto direto `briefing_ready -> approved`).
2. When um artefato visual for registrado como `generated` (inicial ou após `rejected`), the Visual Asset Manager shall validar caminho confinado em `workspaces/<project_slug>/assets/` (`Path.resolve()`), existência do arquivo, cálculo de hash SHA-256 e leitura determinística de dimensões (largura e altura) a partir de cabeçalhos PNG, JPEG ou WEBP em Python Standard Library pura, registrando cada tentativa no `audit_log`.
3. If um arquivo de artefato visual não existir, escapar de `assets/` ou não possuir cabeçalho PNG/JPEG/WEBP válido, then the Visual Asset Manager shall rejeitar o registro com erro explícito.
4. When um artefato visual transicionar para `rejected`, the Visual Asset Manager shall exigir motivo não vazio obrigatório, e nenhum artefato sem status `approved` poderá ser marcado como elegível para deploy.

### Requirement 10: Dimensão 7 — Auditoria de Projeto Existente e Transição Controlada (`existing_account_audit`)
**Objective:** As a operador com contas já existentes, I want auditar o estado atual em modo somente leitura antes de liberar mutações, so that nenhuma conta existente seja alterada sem diagnóstico aprovado e confirmação explícita.

#### Acceptance Criteria
1. Where o projeto estiver em modo `existing_readonly`, the Strategy Engine shall permitir registrar `existing_account_audit` contendo posicionamento atual, lacunas de bio/identidade e plano de transição gradual.
2. The Config Module shall manter `init-workspace` restrito exclusivamente aos modos `zero` e `existing_readonly`, permitindo `existing_active` apenas via transição controlada.
3. When a transição `existing_readonly -> existing_active` for solicitada, the Security Guard shall exigir `existing_account_audit` em status `approved` e confirmação explícita do operador, atualizando de forma consistente `config.json` e `business.db` (`project_metadata`) e gravando evento no `audit_log`.
4. If `existing_account_audit` não estiver `approved` ou faltar confirmação explícita do operador, then the Security Guard shall bloquear a transição para `existing_active`.

### Requirement 11: Skill Especialista `pp_strategy_brand` e Roteamento
**Objective:** As a runtime Meta Muse, I want uma skill especialista dedicada à entrevista estratégica e de marca descoberta sob demanda, so that o prompt base permaneça enxuto e todas as regras de segurança sejam respeitadas.

#### Acceptance Criteria
1. The Skill Package shall definir `automation/skills/pp_strategy_brand/skill.yaml` com `name: pp_strategy_brand`, `category: "Work and knowledge"` e `include_in_prompt: false`.
2. The Skill Package shall incluir `automation/skills/pp_strategy_brand/SKILL.md` orientando entrevista consultiva progressiva em rodadas, uso exclusivo da CLI determinística e proibição de inventar dados de mercado sem `RN-SEC-02`/`RN-SEC-03`.
3. The Orchestrator Skill shall atualizar minimamente `automation/skills/pp_orchestrator/SKILL.md` para rotear demandas de estratégia e identidade para `pp_strategy_brand` após `validate-skill-access`.
