# Visão Geral do Produto

O **promotion_pipe** é uma esteira semiautomática de marketing de afiliados executada sobre o agente **Meta Muse**, projetada do zero para ser modular, auditável e escalável. O sistema coordena especialistas virtuais (Dados, Marketing Digital, Design/Identidade, Roteiro e Produção de Vídeo com IA/Google Flow) com validação determinística em Python e aprovação humana (*Human-in-the-Loop* — HITL) em decisões e escritas sensíveis.

## Capacidades Principais

1. **Estratégia e Definição de Negócio**: Definição de nicho, objetivos, metas e estudo estratégico de mercado.
2. **Identidade da Marca**: Estruturação de nomes, biografia, paleta de cores, logotipo, capa e perfil visual.
3. **Infraestrutura e Canais**: Publicação e manutenção de página de links na **Cloudflare**, além de configuração e operação de canais Meta (**Instagram**, **Facebook**, **Threads**) e estratégia guiada para **WhatsApp**.
4. **Analytics e Observabilidade**: Coleta temporal de métricas (engajamento, cliques, conversão, retenção, desempenho por período), benchmark de perfis similares e previsibilidade para ajuste de tom de voz, pautas e melhores datas/horários.
5. **Fábrica de Conteúdo e Vídeo**: Construção de dossiê real do produto, roteirização, especificação realista para geração de vídeo (Google Flow) baseada em imagens e especificações reais, respeitando física, matemática, português, ciências naturais e tecnologia, com QA rigoroso.
6. **Publicação e Escala Segura**: Agendamento e publicação com contratos validados, idempotência, rastreabilidade por evidências e aprovação HITL obrigatória.

## Usuários e Sistemas

- **Operador / Afiliado (Humano)**: Interage via chat do Meta Muse; aprova pesquisas externas, decisões estratégicas de negócio e ações de escrita sensíveis (HITL).
- **Runtime Meta Muse (VM Linux persistente em `~/`)**: Executa skills customizadas (`pp_*`), scripts Python determinísticos do núcleo e CLIs dos conectores nativos.

## Proposta de Valor e Evolução Incremental

- **Auditabilidade e Blindagem**: Separação estrita entre o plano de automação (imutável em runtime) e o plano de dados de negócio (isolado por projeto), protegendo contas conectadas contra ações não autorizadas e *prompt injection*.
- **Entrega Incremental**: O produto evolui em 6 especificações independentes, executadas uma por vez:
  1. `core-security-foundation` (núcleo determinístico, integridade, guardas de segurança e `pp_orchestrator`)
  2. `strategy-and-brand`
  3. `infra-and-channels`
  4. `analytics-and-observability`
  5. `content-and-flow-factory`
  6. `publishing-and-scale`

