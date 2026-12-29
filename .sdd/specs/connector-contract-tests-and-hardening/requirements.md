# Requirements Document

## Introduction
Esta especificação incremental (*delta spec*) define o fechamento do ciclo P1 com foco em **testes de contrato 100% offline para conectores/integrações**, **testes adversariais das invariantes de segurança (`RN-SEC-01` a `RN-SEC-06`) e quarentena**, e **hardening cirúrgico com ganho real de cobertura** sobre ramos críticos atualmente descobertos no núcleo `automation/core/`.

Todas as especificações históricas homologadas, o núcleo em Python 3.12 Standard Library pura, a arquitetura em dois planos e os gates de qualidade existentes são preservados integralmente. Nenhuma alteração funcional em `automation/` deve ser realizada sem necessidade real comprovada por falha de contrato ou brecha adversarial.

## Requirements

### Requirement 1: Testes de Contrato Offline para Conectores Sociais (Instagram, Facebook e Threads)
**Objective:** As an operador e mantenedor do `promotion_pipe`, I want testes de contrato 100% offline cobrindo respostas válidas, malformadas e de falha dos conectores Instagram, Facebook e Threads, so that o sistema trate com segurança e previsibilidade qualquer resposta ou erro das CLIs externas sem depender de rede ou contas reais.

#### Acceptance Criteria
1. When um conector social (Instagram, Facebook ou Threads) retorna uma resposta válida em formato esperado, the Sistema de Contratos e Publicação shall registrar o resultado com evidência rastreável e estado consistente.
2. If um conector social retorna payload malformado, incompleto, com JSON inválido ou confirmação ambígua nas interfaces e entradas reais do núcleo (`confirm_publication`, `confirm_channel_step` e entradas JSON da CLI), then the Sistema de Contratos e Publicação shall rejeitar a confirmação silenciosa de sucesso e preservar o estado seguro sem duplicar escrita, mantendo a chamada e o parsing bruto de `/opt/hatch/bin/*` na camada de agente/skill.
3. If um conector social reporta erro de autenticação ou token expirado (`auth_expired`), permissão negada (`permission_denied`), `timeout` ou falha de transporte via `status`/`reason` nas interfaces reais do núcleo (`confirm_publication`, `confirm_channel_step` e CLI), then the Sistema de Contratos e Publicação shall classificar e registrar a falha de forma determinística e bloquear a conclusão da operação.
4. If um conector social reporta erro de rate limit (`connector_rate_limited` com `terminal_for_attempt: true`) via `status`/`reason` nas interfaces reais do núcleo, then the Sistema de Contratos e Publicação shall encerrar a tentativa imediatamente e registrar a falha sem aplicar *retry* cego, mantendo o parsing bruto de `/opt/hatch/bin/*` na camada de agente/skill.
5. When uma tentativa de publicação ou agendamento repete uma operação já registrada ou tenta duplicar entrega, the Sistema de Contratos e Publicação shall bloquear a duplicidade por idempotência.
6. If uma publicação elegível ou configurada para pós-publicação apresenta automação comentário → DM não ativada ou ausente, then the Sistema de Pós-Publicação shall detectar e bloquear/sinalizar a inconsistência conforme o contrato de validação.
7. If um conteúdo publicado ou validado exige rótulo nativo de IA e o rótulo nativo de IA está ausente, then the Sistema de Publicação shall bloquear ou reprovar a validação contratual conforme as regras do canal.

### Requirement 2: Testes de Contrato Offline para Cloudflare Pages, WhatsApp e Marketplaces
**Objective:** As an operador e mantenedor do `promotion_pipe`, I want testes de contrato 100% offline para Cloudflare Pages, estratégia guiada de WhatsApp e ingestão de CSV/export de marketplaces, so that integrações auxiliares e importações de métricas/produtos mantenham integridade determinística diante de entradas válidas e malformadas.

#### Acceptance Criteria
1. When o conector Cloudflare Pages retorna resposta válida de status, preview ou publicação, the Módulo de Infraestrutura e Canais shall validar o contrato e registrar a evidência correspondente.
2. If o conector Cloudflare Pages retorna erro de autenticação (`auth_expired`), permissão negada (`permission_denied`), rate limit (`connector_rate_limited` com `terminal_for_attempt: true`), `timeout` ou resposta malformada/ambígua nas interfaces e entradas reais do núcleo (`register_published_url`, `confirm_channel_step` e entradas JSON da CLI), then the Módulo de Infraestrutura e Canais shall falhar de forma explícita e segura sem promover estado inconsistente, mantendo a chamada e o parsing bruto de `/opt/hatch/bin/*` na camada de agente/skill.
3. When uma operação envolve WhatsApp (sem conector nativo no catálogo), the Módulo de Infraestrutura e Canais shall manter o modo de estratégia guiada/manual e bloquear qualquer tentativa de automação de envio direto não suportada.
4. When um arquivo CSV ou export de marketplace válido é submetido para ingestão de analytics ou produtos, the Módulo de Analytics e Conteúdo shall processar e normalizar os registros de forma determinística.
5. If um CSV ou export de marketplace apresenta cabeçalhos ausentes, colunas malformadas, encoding inválido, valores não numéricos/corrompidos ou payload suspeito, then the Módulo de Analytics e Conteúdo shall rejeitar ou isolar o arquivo inválido sem corromper o `business.db`.

### Requirement 3: Testes Adversariais de Segurança (`RN-SEC-01` a `RN-SEC-06`) e Quarentena
**Objective:** As an responsável pela segurança e auditoria do `promotion_pipe`, I want uma suíte adversarial testando tentativas de contorno além de regex simples para todas as 6 invariantes (`RN-SEC-01` a `RN-SEC-06`), so that brechas reais de quarentena, isolamento, idempotência, consentimento e integridade sejam detectadas e bloqueadas.

#### Acceptance Criteria
1. If um texto externo submetido à quarentena (`RN-SEC-03`) contém tentativas de *prompt injection* com ofuscação de espaços/quebras de linha, alternância de casing, ofuscação Unicode (`NFKC`), caracteres invisíveis de categoria `Cf` (*zero-width* e controles *bidi*), payloads multilinhas ou separadores de markup inline, then the Guarda de Segurança shall detectar, sanitizar e isolar o conteúdo como `untrusted` e impedir alteração do Plano 1 ou `sensitive_write` direta (registrando que homógrafos *cross-script* e *prompt injection* semântico estão fora do alcance de filtros determinísticos de regex e permanecem mitigados estruturalmente por quarentena `untrusted`, bloqueio de escrita no Plano 1 e HITL).
2. If uma entrada tenta escapar do diretório autorizado via path traversal (`..`), caminhos absolutos indevidos ou symlinks apontando para fora do escopo permitido (`RN-SEC-01` / `RN-SEC-03`), then the Guarda de Segurança e os módulos de I/O shall bloquear o acesso antes de ler ou gravar arquivos.
3. If uma operação tenta cruzar dados, configurações ou `target_account_id` entre projetos distintos ou entre conectores não vinculados ao projeto (`RN-SEC-04`), then the Guarda de Segurança shall bloquear a execução com erro de escopo de conta/projeto.
4. If uma escrita externa tenta reutilizar indevidamente uma `idempotency_key` existente para payload distinto ou com evidências adulteradas/inexistentes ou sem aprovação HITL (`RN-SEC-05`), then the Estado e Guarda de Segurança shall rejeitar a operação.
5. If uma pesquisa externa utiliza `ResearchConsent` ausente, não aprovado ou expirado em UTC (`RN-SEC-02`), then the Guarda de Segurança shall bloquear a execução imediatamente.
6. If uma solicitação tenta acessar, listar ou invocar skill fora da allowlist `pp_*`, incluindo tentativas de traversal no nome da skill (`RN-SEC-06`), then the Guarda de Segurança shall bloquear o acesso e preservar as skills legadas intactas.

### Requirement 4: Hardening Cirúrgico e Cobertura Efetiva de Ramos Críticos
**Objective:** As an mantenedor da qualidade do núcleo `automation/core/`, I want cobrir as linhas e ramos realmente descobertos nos módulos críticos e corrigir apenas brechas reais reveladas pelos testes, so that a cobertura e a robustez aumentem sem testes cosméticos nem alterações funcionais desnecessárias.

#### Acceptance Criteria
1. Where um teste adversarial ou de contrato revelar uma lacuna real de segurança ou validação em `automation/core/`, the Núcleo de Automação shall receber apenas a correção mínima e cirúrgica necessária para fechar a brecha sem quebrar contratos existentes.
2. While nenhum desvio real for identificado nos módulos existentes, the Núcleo de Automação shall permanecer sem alterações funcionais desnecessárias.
3. The Suíte de Testes shall exercitar ramos e caminhos de erro atualmente descobertos nos módulos prioritários (`media_inspect.py`, `versioning.py`, `_dashboard_i18n.py`, `dashboard_engine.py`, `publishing_engine.py` e `doctor.py`, além de ramos complementares em `infra_channels_engine.py`, `analytics_engine.py`, `security_guard.py` e `state_store.py`), evitando testes redundantes sobre caminhos já cobertos.

### Requirement 5: Conformidade Offline, Determinismo, Qualidade e Preservação
**Objective:** As an mantenedor do repositório `promotion_pipe`, I want garantir que toda a suíte incremental respeite execução offline, pureza de Python 3.12 Stdlib e preservação integral do ambiente e histórico, so that o pipeline de CI permaneça verde e auditável.

#### Acceptance Criteria
1. The Suíte de Testes Incremental shall executar 100% offline e de forma determinística, sem chamadas de rede reais e sem credenciais ou tokens em texto aberto (utilizando construção dinâmica de strings sintéticas quando testar redação).
2. The Núcleo de Automação (`automation/core/`) shall permanecer exclusivamente em Python 3.12 Standard Library pura (AST verde), com zero placeholders e zero nomes reais de contas, marcas ou produtos.
3. The Repositório shall preservar intactos `workspaces/` real, `AGENTS.md`, `LICENSE`, `pyproject.toml`, `requirements-dev.txt`, `.github/workflows/ci.yml` e todas as especificações históricas homologadas em `.sdd/specs/`, sem criar tags Git ou publicar releases.
