# Documento de Requisitos — `analytics-and-observability`

## Introdução

A especificação `analytics-and-observability` (Feature 4) implementa sobre a fundação de segurança (`core-security-foundation`), as dimensões aprovadas de estratégia (`strategy-and-brand`) e os canais configurados (`infra-and-channels`) a camada determinística de ingestão de métricas sociais, importação de relatórios de fundo de funil de marketplaces de afiliação, cálculo de KPIs, termômetro de metas `30/60/90` dias e recomendações consultivas estruturadas, além da skill especialista `pp_analytics`, roteamento no `pp_orchestrator` e atualização documental herdada do Smoke Test 3 em `pp_infra_channels`.

### Fora de Escopo
- Coleta automática via cron em background ou chamadas reais de rede dentro da suíte automatizada `pytest`.
- Alteração automática de pesos editoriais ou de qualquer dimensão estratégica aprovada (`strategy_dimensions`) — decisões permanecem exclusivamente humanas.
- Dossiê de produtos, roteiros, Google Flow ou edição de vídeo (Feature 5).
- Agendamento ou publicação real de conteúdo nas redes sociais (Feature 6).

---

## Requirements

### Requirement 1: Padrões Estruturais, Segurança, Integridade e CLI Autodescritiva
**Objective:** As a operador e desenvolvedor, I want que todos os módulos e subcomandos da Feature 4 preservem integralmente as invariantes de segurança, isolamento de dependências e qualidade das Features 1, 2 e 3, so that o runtime do Meta Muse opere com previsibilidade determinística e zero regressão.

#### Acceptance Criteria
1. The Core Static Validator shall continuar aprovando que 100% dos módulos sob `automation/core/` utilizam exclusivamente a Python 3.12 Standard Library (incluindo `csv`, `json`, `statistics`, `datetime`), sem dependências externas.
2. When qualquer novo subcomando da CLI da Feature 4 for executado, the CLI Module shall executar `verify-integrity` (`RN-SEC-01`) antes de processar a operação e aplicar todas as invariantes `RN-SEC-01` a `RN-SEC-06`.
3. The Quality Gate shall continuar aprovando ausência total de placeholders (`TODO`, `TBD`, `{{...}}`) sob `automation/` e regressão zero nos 75 testes automatizados existentes das Features 1, 2 e 3.
4. The CLI Module shall incluir exemplo literal claro do formato esperado no `--help` de todas as novas flags JSON e de caminho de arquivo introduzidas na Feature 4.
5. The Automated Test Suite shall executar 100% offline e de forma determinística no `pytest`, sem nenhuma chamada real de rede ou invocação aos binários `/opt/hatch/bin/*`.

### Requirement 2: Portão de Pré-Condições Estratégicas (`latest_approved`)
**Objective:** As a operador responsável pela estratégia do negócio, I want que o cálculo de metas, termômetro e análise financeira consuma exclusivamente dimensões estratégicas aprovadas, so that rascunhos não revisados ou rejeitados nunca distorçam o diagnóstico de performance.

#### Acceptance Criteria
1. When uma consolidação de KPIs, avaliação de termômetro ou geração de relatório analítico for solicitada, the Analytics Engine shall consumir exclusivamente o registro `latest_approved` de `editorial_and_goals` (metas de `30_days`, `60_days`, `90_days` e `alert_thresholds`), ignorando versões em estado `draft` ou `rejected`.
2. While `latest_approved` de `business_core` estiver disponível no `business.db` e for aplicável à análise financeira (comissão mínima aceitável, faixa de ticket e programas), the Analytics Engine shall consumir exclusivamente `latest_approved` de `business_core`, ignorando quaisquer rascunhos não aprovados; caso `business_core` não possua versão `approved` mas `editorial_and_goals` esteja `approved`, the Analytics Engine shall executar normalmente usando `editorial_and_goals`, omitir os comparativos financeiros de `business_core` e registrar `business_core_available: false` no relatório.
3. If `editorial_and_goals` não possuir versão `approved` no `business.db`, then the Analytics Engine shall bloquear a avaliação de KPIs e termômetro com erro explícito de pré-condição.

### Requirement 3: Ingestão Determinística de Métricas Sociais (`instagram`, `facebook_cli`, `threads`)
**Objective:** As a operador que acompanha múltiplos canais, I want registrar snapshots normalizados de métricas sociais com validação de escopo de conta e integridade numérica, so that o histórico de topo e meio de funil seja confiável, isolado por projeto e auditável.

#### Acceptance Criteria
1. When um snapshot de métricas sociais for submetido para os canais `instagram`, `facebook_cli` ou `threads`, the Analytics Engine shall validar e normalizar os campos de alcance (`reach`), impressões (`impressions`), visualizações (`views`), retenção (`retention_pct`), cliques na bio/link (`bio_link_clicks`), engajamento (`engagement`), canal e janela de datas (`period_start`, `period_end` no formato estrito ISO-8601 `YYYY-MM-DD`, validado via `datetime.date.fromisoformat`).
2. When a ingestão de snapshot social receber `--account-id`, the Security Guard shall validar o identificador em modo `ActionClass.READ` (`RN-SEC-04`) sem consumir `idempotency_key`, garantindo funcionamento consistente nos modos de binding `zero`, `existing_readonly` e `existing_active`.
3. If `--account-id` não pertencer ao escopo autorizado do projeto em `ProjectBinding` (quando aplicável pelo modo de binding), then the Security Guard shall bloquear a ingestão com `AccountScopeError`.
4. If qualquer métrica numérica for negativa, não finita (`NaN`, `Inf`, `-Inf`, validado via `math.isfinite`), se percentuais (como retenção) estiverem fora do intervalo `[0, 100]`, se o canal for inválido ou se `period_start`/`period_end` violarem o formato estrito `YYYY-MM-DD` ou `period_start > period_end`, then the Analytics Engine shall rejeitar a ingestão com erro explícito de validação sem persistir dados parciais.
5. When um snapshot social válido for ingerido, the State Store shall persistir o snapshot em `business.db` e registrar o evento correspondente em `audit_log` (*append-only*).

### Requirement 4: Importação de Fundo de Funil dos Marketplaces de Afiliação (CSV e JSON)
**Objective:** As a operador afiliado, I want importar relatórios de cliques, pedidos, receita bruta e comissão líquida de marketplaces (ex.: Amazon, Mercado Livre, Shopee) a partir de arquivos CSV ou JSON confinados ao workspace, so that os resultados financeiros reais sejam consolidados sem duplicação silenciosa ou risco de travessia de caminho.

#### Acceptance Criteria
1. When um arquivo CSV ou JSON de marketplace for informado para importação, the Analytics Engine shall validar o caminho via `resolve_confined_path` garantindo confinamento estrito dentro do workspace do projeto.
2. If o caminho informado escapar do workspace do projeto ou apontar para arquivo inexistente ou formato não suportado (diferente de `.csv` ou `.json`), then the Analytics Engine shall rejeitar a operação com erro explícito.
3. When o arquivo confinado for processado, the Analytics Engine shall utilizar exclusivamente parser em Python 3.12 Standard Library (`csv`, `json`) com normalização numérica segura, validação das colunas obrigatórias (cliques, pedidos, receita bruta e comissão líquida) e rejeição de registros com valores negativos, não finitos (`NaN`, `Inf`, `-Inf`, validado via `math.isfinite`), não numéricos ou estrutura malformada.
4. When um arquivo válido for importado, the Analytics Engine shall calcular o hash SHA-256 do conteúdo do arquivo e verificar se o mesmo hash já foi importado anteriormente para o projeto.
5. If o hash SHA-256 do arquivo já constar como importado no `business.db`, then the Analytics Engine shall rejeitar a reimportação silenciosa com erro explícito de duplicidade (ou sinalização explícita de importação duplicada), preservando a integridade dos totais.
6. When a importação for concluída com sucesso, the State Store shall persistir os registros financeiros e o hash SHA-256 do arquivo em `business.db` e registrar a operação em `audit_log`.

### Requirement 5: Motor de KPIs, Termômetro 30/60/90 Dias e Recomendações Consultivas
**Objective:** As a operador tomando decisões baseadas em dados, I want consolidar métricas de topo, meio e fundo de funil, avaliar o desempenho contra as metas aprovadas de 30/60/90 dias e receber recomendações acionáveis em JSON e Markdown, so that eu possa ajustar a estratégia manualmente com clareza e sem mutações automáticas indevidas.

#### Acceptance Criteria
1. When a consolidação de KPIs for executada para um período e horizonte (`30_days`, `60_days` ou `90_days`), the Analytics Engine shall calcular métricas consolidadas de topo de funil (alcance, impressões, visualizações), meio de funil (cliques, CTR, retenção média) e fundo de funil (pedidos, taxa de conversão, comissão líquida total, EPC — ganho por clique — e ticket médio real), retornando deterministicamente `0.0` (sem `ZeroDivisionError`, `NaN` ou `Inf`) para qualquer KPI derivado (`ctr_pct`, `conversion_rate_pct`, `epc`, `avg_ticket`) cujo denominador (`impressions`, `clicks` ou `orders`) seja `0`.
2. When os KPIs consolidados forem comparados com as metas do horizonte selecionado (`30_days`, `60_days` ou `90_days`) e os `alert_thresholds` de `editorial_and_goals` (além de referência de `business_core` quando disponível, ou omitindo-a com `business_core_available: false` quando ausente), the Analytics Engine shall classificar deterministicamente cada indicador avaliado e o status geral do termômetro em `on_track`, `warning` ou `critical`.
3. When indicadores apresentarem desvios ou alertas no termômetro, the Analytics Engine shall gerar recomendações estruturadas e acionáveis contendo categoria, severidade, indicador gatilho, valor medido versus limiar esperado e ação sugerida para revisão humana.
4. The Analytics Engine shall operar em modo estritamente consultivo e somente leitura sobre a estratégia, garantindo que nenhuma execução altere automaticamente `strategy_dimensions` ou registros aprovados.
5. When a exportação do relatório analítico for executada, the Analytics Engine shall gerar saídas determinísticas em formato JSON e Markdown confinadas sob `workspaces/<project_slug>/exports/analytics/`.

### Requirement 6: Skill Especialista `pp_analytics`, Roteamento no `pp_orchestrator` e Melhoria Herdada em `pp_infra_channels`
**Objective:** As a agente Meta Muse e operador, I want dispor da skill especialista `pp_analytics` corretamente configurada e roteada pelo `pp_orchestrator`, bem como do fallback oficial de Direct Upload documentado em `pp_infra_channels`, so that fluxos de analytics e deploy na Cloudflare operem de forma padronizada e resiliente na VM.

#### Acceptance Criteria
1. The Automation Layer shall fornecer `automation/skills/pp_analytics/skill.yaml` com `name: pp_analytics`, `category: "Work and knowledge"` e `include_in_prompt: false`, acompanhado de `automation/skills/pp_analytics/SKILL.md` enxuto com comandos padronizados (`cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`).
2. The Orchestrator Skill (`automation/skills/pp_orchestrator/SKILL.md`) shall incluir regra de roteamento direcionando demandas de métricas sociais, importação de relatórios de vendas/afiliação e diagnóstico de performance para `pp_analytics` após validação via `validate-skill-access` (`RN-SEC-06`).
3. The Infra and Channels Skill (`automation/skills/pp_infra_channels/SKILL.md`) shall documentar minimamente o fallback oficial de Direct Upload pelo painel da Cloudflare Pages quando `/opt/hatch/bin/cloudflare` não possuir os escopos `page.read`/`page.write`, mantendo o registro obrigatório da URL via `pages-register-url` e confirmação via `channels-confirm`.
4. When todas as skills e módulos forem finalizados, the Integrity Manifest (`automation/manifest.sha256`) shall refletir todos os arquivos protegidos do Plano 1 para aprovação integral de `verify-integrity` (`RN-SEC-01`).
