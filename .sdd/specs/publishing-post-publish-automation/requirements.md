# Documento de Requisitos — `publishing-post-publish-automation`

## Introdução

Esta especificação incremental (*delta spec*) define o comportamento de automação pós-publicação de comentários para DM, a política de verificação do rótulo nativo de IA do Instagram e o registro de sub-estados pós-publicação com alertas estruturados no `promotion_pipe`. As especificações históricas já homologadas (`content-production-pipeline`, `scheduling-and-publishing` e `content-video-default-spec`) permanecem intactas.

---

## Requisitos

### Requirement 1: Contrato Condicional de Automação de Comentário → DM
**Objective:** Como operador de marketing de afiliados, quero que o sistema exija um contrato de automação validado apenas quando um `reels_short` prometer envio de link por comentário com palavra-chave, para evitar promessas quebradas sem burocratizar peças que direcionam direto para a bio ou página de links.

#### Acceptance Criteria
1. When uma peça `reels_short` utilizar CTA de comentário por palavra-chave prometendo envio de link ou DM ao comentar (avaliado sobre o conjunto `narrative_blocks`, `caption.text` e `overlays`, sem bloquear CTAs genéricos de engajamento como `"comente o que achou"`), the Sistema de Produção de Conteúdo shall exigir a presença de um contrato de automação válido (`comment_automation`) antes de permitir a criação, a aprovação e o agendamento da peça.
2. When uma peça `reels_short` direcionar o público diretamente para a bio ou página de links sem prometer envio de link por comentário, and `comment_automation` não for fornecido explicitamente, the Sistema de Produção de Conteúdo shall dispensar o contrato de automação e tratá-lo como não aplicável (`not_applicable`).
3. Where o contrato de automação é aplicável (seja por detecção de CTA por palavra-chave ou por fornecimento explícito de `comment_automation`), the Sistema de Produção de Conteúdo shall validar que o contrato contenha, no mínimo, palavra-chave não vazia, URL de destino `https://` válida (`urllib.parse.urlparse` com esquema `https` e `netloc` válido), mensagem de DM não vazia contendo identificação de publicidade/afiliado (`#publi`, `publicidade`, `link de afiliado`, `afiliado` ou `parceria paga`), provedor (com padrão `manychat_free`) e modo de ativação (com padrão `post_publish_specific_reel`).
4. If o contrato de automação for aplicável e estiver ausente ou contiver campos obrigatórios inválidos, then the Sistema de Produção de Conteúdo shall rejeitar a operação com erro de validação determinístico antes de aprovar ou agendar a peça.

### Requirement 2: Política de Plano Gratuito vs. Modo `pre_publish` Pago
**Objective:** Como operador consciente de custos e limites operacionais, quero que o fluxo gratuito pós-publicação seja o padrão obrigatório e que qualquer modo pré-publicação pago seja bloqueado sem autorização explícita dupla, para impedir cobranças inesperadas ou sugestões automáticas de planos pagos.

#### Acceptance Criteria
1. The Sistema de Publicação e Conteúdo shall adotar `manychat_free` combinado com `post_publish_specific_reel` como padrão obrigatório para contratos de automação de comentário para DM.
2. When o modo `pre_publish` pago for solicitado em um contrato ou plano, the Sistema de Publicação e Conteúdo shall exigir um provedor diferente de `manychat_free` e, simultaneamente, flag explícita e confirmação explícita do operador.
3. If `manychat_free` for combinado com `activation_mode="pre_publish"`, or if `pre_publish` pago for solicitado sem provedor pago ou sem a flag explícita e a confirmação explícita do operador, then the Sistema de Publicação e Conteúdo shall bloquear a operação com erro de validação determinístico.
4. The Sistema de Publicação e Conteúdo shall nunca assinar planos, nunca efetuar pagamentos e nunca sugerir cobrança ou upgrade automático para planos pagos.

### Requirement 3: Instruções Pós-Publicação no `publish-plan` para Instagram (`reels_short`)
**Objective:** Como operador que publica Reels no Instagram, quero que todo plano de publicação inclua instruções determinísticas pós-publicação para conferência do rótulo nativo de IA e ativação da automação no Reel publicado, para garantir conformidade e funcionamento da entrega de links sem republicar vídeos.

#### Acceptance Criteria
1. When um `publish-plan` for gerado para `reels_short` no canal `instagram`, the Motor de Publicação shall incluir instruções pós-publicação determinísticas no plano gerado.
2. The Motor de Publicação shall instruir o operador/agente a conferir imediatamente após a publicação se o rótulo nativo de IA do Instagram apareceu, tentar adicioná-lo pela edição do post se a opção estiver disponível e, caso não esteja disponível, alertar imediatamente o operador com o caminho no aplicativo, sem republicar o vídeo.
3. Where o contrato de automação de comentário para DM é aplicável à peça, the Motor de Publicação shall incluir no `publish-plan` instruções para vincular a automação gratuita ao Reel específico recém-publicado, testar o gatilho da palavra-chave e reportar o estado com evidência.

### Requirement 4: Sub-estados Independentes e Alertas no `publish-confirm` e Exportações
**Objective:** Como operador auditando publicações concluídas, quero que pendências pós-publicação sejam registradas em sub-estados independentes com alertas claros sem perder o registro de `published`, para manter rastreabilidade real do que foi ao ar e do que exige ação manual.

#### Acceptance Criteria
1. When `publish-confirm` confirmar um item publicado com status `published`, the Motor de Publicação shall preservar o status principal como `published` e registrar de forma independente os sub-estados `automation_status` e `native_ai_label_status`; quando omitidos em `instagram` + `reels_short`, `native_ai_label_status` assume `"pending_manual_app"` (gerando alerta sem falhar `published`) e `automation_status` assume `"pending_manual_action"` se houver contrato `comment_automation` (ou `"not_applicable"` se não houver), enquanto para outros canais/formatos ambos assumem `"not_applicable"`.
2. The Motor de Publicação shall aceitar exclusivamente os valores `active_verified`, `pending_manual_action` ou `not_applicable` para `automation_status`, e exclusivamente os valores `present`, `added_via_edit`, `pending_manual_app` ou `not_applicable` para `native_ai_label_status`, rejeitando com `ValidationError` qualquer conflito entre flag CLI e valor informado dentro de `evidence_json`.
3. When `automation_status` for `pending_manual_action` ou `native_ai_label_status` for `pending_manual_app`, the Motor de Publicação shall gerar um alerta estruturado no retorno da CLI, no `audit_log` e nas exportações `calendar.json` e `calendar.md`.
4. If houver qualquer pendência nos sub-estados pós-publicação de um item já publicado, then the Motor de Publicação shall nunca falhar a confirmação, nunca reverter o status principal `published` e nunca apagar o registro publicado.

### Requirement 5: Alinhamento Genérico de Skills e Documentação (`README.md`)
**Objective:** Como usuário não técnico operando o Meta Muse, quero que as skills e o `README.md` expliquem claramente o fluxo gratuito pós-publicação, a conferência do rótulo de IA e a ressincronização da VM sem termos específicos de uma única conta, para operar qualquer projeto com segurança.

#### Acceptance Criteria
1. The Documentação e Skills (`pp_content_production`, `pp_publishing` e `README.md`) shall utilizar conteúdo 100% genérico para qualquer projeto, sem fixar nomes de contas, marcas, produtos específicos ou preços fixos de terceiros.
2. The Skill `pp_content_production` shall documentar a regra condicional do contrato de automação (CTA por palavra-chave vs. bio/link direto) e o padrão `manychat_free` com `post_publish_specific_reel`.
3. The Skill `pp_publishing` shall documentar o checklist pós-publicação do Instagram (ativação no Reel publicado e verificação/adição do rótulo nativo de IA sem republicar), os sub-estados independentes do `publish-confirm` e a trava contra plano pago automático.
4. The `README.md` shall apresentar explicação acessível para usuários não técnicos cobrindo o funcionamento da resposta automática no plano gratuito após o Reel sair, a verificação do rótulo nativo de IA no app, o alerta de pendência sem perda do registro `published` e o lembrete de ressincronizar `pp_content_production` e `pp_publishing` na VM e executar `verify-integrity`.

### Requirement 6: Preservação Arquitetural, Segurança e Compatibilidade
**Objective:** Como mantenedor do `promotion_pipe`, quero que a evolução incremental preserve integralmente o núcleo stdlib, o manifesto de integridade, as fronteiras de segurança e os testes existentes, para garantir zero regressão em desenvolvimento e na VM.

#### Acceptance Criteria
1. The Núcleo de Automação (`automation/core/`) shall permanecer 100% compatível com Python 3.12 Standard Library, sem imports externos e sem tokens de placeholder sob `automation/`.
2. The Estrutura de Automação (`automation/`) shall manter exatamente 29 arquivos registrados no `automation/manifest.sha256` e preservar intactas as especificações históricas já homologadas e os módulos fora do escopo delta.
3. The Suíte de Testes Automatizados shall manter 100% de compatibilidade offline/determinística com zero regressão nos testes existentes.
