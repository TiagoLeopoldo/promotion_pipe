# Documento de Requisitos — `core-security-foundation`

## Introdução

A especificação `core-security-foundation` estabelece o núcleo determinístico em Python (Standard Library only), os contratos tipados, a persistência isolada por projeto, os 6 invariantes de segurança (`RN-SEC-01` a `RN-SEC-06`), a interface CLI e os artefatos base do agente Meta Muse (`pp_orchestrator` e `MUSE_AGENTS.md`). Esta fundação será consumida por todas as features subsequentes do `promotion_pipe`.

### Fora de Escopo
- Chamadas reais aos binários `/opt/hatch/bin/*` ou acesso real à internet/APIs externas.
- Entrevista de nicho e identidade de marca (Feature 2), deploy na Cloudflare (Feature 3), coleta de métricas (Feature 4), produção de vídeo/Google Flow (Feature 5) ou agendamento/publicação real (Feature 6).

---

## Requirements

### Requirement 1: Fundação do Repositório e Qualidade de Código
**Objective:** As a desenvolvedor do `promotion_pipe`, I want garantir higiene de repositório, compatibilidade de quebras de linha e zero dependências externas no núcleo de runtime, so that o sistema rode de forma determinística tanto no Windows quanto na VM Linux do Meta Muse.

#### Acceptance Criteria
1. The Repository Configuration shall incluir `.gitignore` ignorando `workspaces/` e `.venv/`.
2. The Repository Configuration shall incluir `.gitattributes` forçando quebras de linha `lf` em arquivos `.py`, `.md`, `.yaml`, `.json` e `.sha256`.
3. The Development Environment shall declarar `pytest` e `pyyaml` em `requirements-dev.txt` exclusivamente para testes e validação de desenvolvimento.
4. The Core Static Validator shall analisar via `ast` todos os módulos em `automation/core/` e falhar se qualquer import não pertencer à biblioteca padrão do Python 3.12 ou ao próprio pacote `automation.core`.
5. The Quality Gate shall verificar e falhar caso existam marcadores de placeholder (`TODO`, `TBD`, `FIXME`, `{{...}}` ou `<preencher>`) exclusivamente nos arquivos sob `automation/` (código, skills `pp_*` e `MUSE_AGENTS.md`).

### Requirement 2: Contratos Tipados e Configuração de Projeto
**Objective:** As a módulo consumidor do núcleo, I want contratos tipados e validação estrita de configuração e slugs de projeto, so that nenhum dado malformado ou fora de padrão entre no fluxo de automação.

#### Acceptance Criteria
1. When um `project_slug` for fornecido, the Config Module shall validar que ele corresponde estritamente ao padrão `^[a-z0-9]+(?:_[a-z0-9]+)*$` (`snake_case`).
2. If um `project_slug` violar o padrão `snake_case` ou contiver separadores de caminho (`/` ou `\`), `..` ou espaços, then the Config Module shall rejeitar a entrada com erro de validação explícito.
3. The Contracts Module shall definir estruturas tipadas imutáveis/validadas para `ProjectBinding`, `ResearchConsent`, `QuarantineRecord` e `ExternalActionEnvelope`.
4. The Contracts Module shall restringir a classificação de ações em `ExternalActionEnvelope` exclusivamente aos valores `read`, `write` e `sensitive_write`, e restringir `ExternalActionEnvelope.connector` estritamente à *allowlist* `{cloudflare, instagram, facebook_cli, threads}`.
5. The Contracts Module shall estruturar `ProjectBinding` com mapeamento explícito de contas autorizadas por conector (sem lista única misturada entre plataformas).
6. When um workspace for configurado, the Config Module shall aceitar exclusivamente os modos de inicialização `zero` (projeto novo) e `existing_readonly` (diagnóstico inicial sem mutação externa), rejeitando qualquer outro valor.

### Requirement 3: Persistência Isolada por Projeto (`state_store`)
**Objective:** As a operador e núcleo de automação, I want cada projeto isolado em seu próprio workspace com banco SQLite auditável, so that o estado de um projeto nunca contamine outro projeto nem altere o plano de automação.

#### Acceptance Criteria
1. When `init_workspace` for executado com `project_slug` e modo válidos, the State Store shall criar o diretório `workspaces/<project_slug>/`, a subpasta `quarantine/`, o arquivo `config.json` e o banco SQLite `business.db`.
2. If `init_workspace` for chamado para um `project_slug` já existente com configuração conflitante sem flag explícita de reuso idempotente, then the State Store shall falhar sem sobrescrever `config.json` nem apagar dados de `business.db`.
3. The State Store shall manter no `business.db` tabelas estruturadas para metadados do projeto, registros de `ResearchConsent`, registro de ações externas com chave de idempotência única e `audit_log`.
4. The State Store shall registrar eventos no `audit_log` em modo exclusivamente *append-only*, reforçado no nível do SQLite por triggers `BEFORE UPDATE` e `BEFORE DELETE` que abortam qualquer tentativa de modificação ou exclusão de registros históricos.
5. When qualquer operação de escrita no workspace for executada, the State Store shall validar o caminho resolvido (`Path.resolve()`) garantindo confinamento estrito ao diretório alvo e bloqueando qualquer tentativa de *path traversal*.

### Requirement 4: Integridade do Plano 1 e Imutabilidade (`RN-SEC-01`)
**Objective:** As a sistema auditável, I want garantir criptograficamente que nenhum arquivo em `automation/` foi adulterado em runtime, so that instruções, scripts e guardas de segurança permaneçam íntegros.

#### Acceptance Criteria
1. When a geração do manifesto for acionada, the Integrity Module shall calcular o hash SHA-256 de todos os arquivos sob `automation/`, normalizando `\r\n` para `\n`, em ordem determinística de caminhos relativos, ignorando `__pycache__` e o próprio `automation/manifest.sha256`.
2. When qualquer subcomando da CLI for iniciado (exceto exclusivamente `build-manifest`), the Integrity Module shall executar `verify-integrity` sobre `automation/manifest.sha256` antes de executar o subcomando solicitado.
3. If qualquer arquivo em `automation/` for modificado, adicionado sem registro ou removido, or if `automation/manifest.sha256` estiver ausente ou corrompido, then the Integrity Module shall abortar imediatamente com `IntegrityError`.
4. If qualquer componente de runtime tentar gravar, alterar ou excluir arquivos sob `automation/` ou `custom-skills/` fora do comando explícito de build de manifesto em desenvolvimento, then the Security Guard shall bloquear a operação com erro de violação de imutabilidade.

### Requirement 5: Portão de Pesquisa Externa (`RN-SEC-02`)
**Objective:** As a operador humano, I want aprovar explicitamente toda pesquisa ou consulta externa antes da execução, so that o agente nunca realize buscas ou raspagens não autorizadas.

#### Acceptance Criteria
1. When uma consulta ou pesquisa externa for validada, the Security Guard shall exigir um `ResearchConsent` válido contendo `source`, `query_scope`, `purpose`, `approved_by_user=True` e `expires_at` em UTC posterior ao instante atual (validade padrão de 60 minutos e teto máximo rígido de 24 horas), rejeitando prazos no passado ou superiores ao teto.
2. If o consentimento estiver ausente, com `approved_by_user=False`, com campos obrigatórios vazios, com escopo divergente ou expirado, then the Security Guard shall bloquear a operação e retornar um payload estruturado contendo a pergunta obrigatória ao usuário com os campos `onde`, `o_que` e `objetivo`.
3. When um consentimento aprovado for registrado via núcleo, the State Store shall persistir o registro em `business.db` e registrar o evento correspondente no `audit_log`.

### Requirement 6: Quarentena e Anti-Prompt-Injection (`RN-SEC-03`)
**Objective:** As a sistema resiliente a conteúdo externo hostil, I want isolar dados vindos de fora em quarentena como não confiáveis, so that instruções maliciosas em páginas ou comentários nunca alterem a automação nem disparem escritas externas.

#### Acceptance Criteria
1. When um dado externo for ingerido via `quarantine-ingest`, the State Store shall validar o caminho resolvido (`Path.resolve()`) confinado a `workspaces/<project_slug>/quarantine/` e armazenar o registro com `trust_level="untrusted"`, origem e hash de conteúdo, bloqueando qualquer tentativa de *path traversal*.
2. When um conteúdo externo contiver padrões suspeitos de instrução imperativa ou tentativa de sobrescrita de regras (*prompt injection*), the Security Guard shall sanitizar/marcar o registro na quarentena sem executar qualquer comando derivado do texto.
3. If uma ação externa (`write` ou `sensitive_write`) ou alteração de configuração/automação tentar usar diretamente conteúdo marcado como `untrusted` sem validação e evidência estruturada aprovada, then the Security Guard shall bloquear a operação com erro explícito de violação de quarentena.

### Requirement 7: Trava de Contas, Idempotência, Evidências e HITL (`RN-SEC-04` e `RN-SEC-05`)
**Objective:** As a operador com múltiplas contas conectadas, I want que cada projeto opere apenas nas contas autorizadas, sem duplicidade e com aprovação humana em escritas sensíveis, so that nenhuma publicação ou alteração ocorra na conta errada ou sem controle.

#### Acceptance Criteria
1. When `ExternalActionEnvelope` especificar `connector` e `target_account_id`, the Security Guard shall validar que `connector` pertence à *allowlist* `{cloudflare, instagram, facebook_cli, threads}` e que `target_account_id` pertence ao mapeamento específico daquele conector no `ProjectBinding` em `workspaces/<project_slug>/config.json`.
2. If `connector` for inválido or if `target_account_id` não estiver autorizado para aquele conector específico no projeto ativo (incluindo contas de outro conector, de outros projetos ou strings vazias), then the Security Guard shall bloquear a ação com erro de escopo de conta (`AccountScopeError`).
3. When `ExternalActionEnvelope` for do tipo `write` ou `sensitive_write`, the Security Guard shall exigir lista `evidence_ids` não vazia e `idempotency_key` não vazia e inédita em `business.db`.
4. If uma `idempotency_key` já tiver sido registrada para o projeto no `business.db`, then the Security Guard shall bloquear a reexecução com erro de idempotência duplicada.
5. While uma ação for classificada como `sensitive_write`, if `hitl_approved` não for `True`, then the Security Guard shall bloquear a execução exigindo aprovação HITL explícita.
6. Where o projeto estiver inicializado em modo `existing_readonly`, if qualquer ação do tipo `write` ou `sensitive_write` for submetida, then the Security Guard shall bloquear a mutação externa até que o modo operacional seja explicitamente alterado por contrato válido.

### Requirement 8: Isolamento Absoluto de Skills Legadas (`RN-SEC-06`)
**Objective:** As a operador mantendo skills anteriores na VM, I want que o `promotion_pipe` acesse exclusivamente skills com prefixo `pp_`, so that skills legadas da VM permaneçam intactas e nunca interfiram no fluxo.

#### Acceptance Criteria
1. When o núcleo validar leitura, listagem, busca ou invocação de uma skill, the Security Guard shall aceitar exclusivamente nomes que correspondam ao prefixo `pp_` em `snake_case` (`^pp_[a-z0-9]+(?:_[a-z0-9]+)*$`).
2. If uma requisição tentar ler, listar, buscar ou invocar qualquer skill sem o prefixo `pp_` (incluindo tentativas de *path traversal* como `../legacy_skill`), then the Security Guard shall bloquear a operação com erro de acesso a skill legada (`LegacySkillAccessError`) sem modificar ou consultar o diretório da skill legada.

### Requirement 9: Interface CLI Determinística
**Objective:** As a agente Meta Muse e operador técnico, I want uma interface de linha de comando determinística com saída JSON e códigos de saída padronizados, so that toda verificação de segurança e persistência seja executada fora de prompts subjetivos.

#### Acceptance Criteria
1. The CLI Module shall expor os subcomandos `build-manifest`, `verify-integrity`, `init-workspace`, `record-consent`, `check-consent`, `quarantine-ingest`, `validate-action` e `validate-skill-access`.
2. When qualquer subcomando da CLI concluir com sucesso, the CLI Module shall retornar código de saída `0` e imprimir JSON válido em `stdout` contendo status, dados da operação e trilha de auditoria quando aplicável.
3. If qualquer subcomando falhar por validação, integridade ou bloqueio de segurança (`RN-SEC-01` a `RN-SEC-06`), then the CLI Module shall retornar código de saída diferente de `0` e imprimir JSON estruturado identificando o código do erro, o invariante violado e a mensagem acionável.

### Requirement 10: Artefatos Base do Meta Muse e Conformidade
**Objective:** As a runtime Meta Muse, I want ter a skill `pp_orchestrator` e o manual `MUSE_AGENTS.md` em conformidade estrita com os limites da VM e sem colidir com o `AGENTS.md` da raiz, so that o agente opere dentro das fronteiras definidas desde o primeiro dia.

#### Acceptance Criteria
1. The Skill Package shall definir `automation/skills/pp_orchestrator/skill.yaml` com `name: pp_orchestrator`, `title`, `description`, `category` e `include_in_prompt: true`.
2. The Skill Conformity Validator shall verificar todos os arquivos `skill.yaml` em `automation/skills/`, garantindo esquema válido, nome em `snake_case` idêntico ao diretório e `include_in_prompt: true` exclusivamente em `pp_orchestrator`.
3. The Skill Package shall incluir `automation/skills/pp_orchestrator/SKILL.md` instruindo de forma enxuta a aplicação dos 6 invariantes (`RN-SEC-01` a `RN-SEC-06`), evidência obrigatória, isolamento `pp_*` e delegação via CLI do núcleo.
4. The Muse Manual shall existir em `automation/muse/MUSE_AGENTS.md` com instruções operacionais enxutas para o Meta Muse, mantendo o arquivo `AGENTS.md` da raiz do repositório inalterado e exclusivo para o fluxo AI-SDD.
