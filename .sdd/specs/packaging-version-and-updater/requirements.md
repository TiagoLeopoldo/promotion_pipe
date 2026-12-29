# Documento de Requisitos

## Introdução
Esta especificação incremental (*delta spec*) define os requisitos de empacotamento, versionamento semântico, política de compatibilidade, licença proprietária, documentação de release/rollback e instalador/atualizador seguro das 6 skills `pp_*` do **promotion_pipe** (`packaging-version-and-updater`). O objetivo é substituir a cópia manual de pastas na VM do Meta Muse por um fluxo determinístico, idempotente, auditável e com rollback automático, mantendo o núcleo 100% em Python 3.12 Standard Library, sem exigir `pip install` na VM e preservando integralmente as especificações históricas homologadas e os invariantes de segurança `RN-SEC-01` a `RN-SEC-06`.

## Requisitos

### Requirement 1: Licença Proprietária e Empacotamento Python
**Objective:** Como titular e mantenedor do `promotion_pipe`, quero formalizar a licença proprietária e os metadados padrão de empacotamento Python, para garantir proteção jurídica do código e padronização do ambiente de desenvolvimento sem adicionar dependências de runtime na VM do Meta Muse.

#### Acceptance Criteria
1. The Sistema de Empacotamento shall incluir um arquivo `LICENSE` na raiz do repositório declarando licença proprietária (`All Rights Reserved`) com titularidade `Copyright 2026 Tiago de Noronha Leopoldo`.
2. The Sistema de Empacotamento shall incluir um arquivo `pyproject.toml` na raiz do repositório compatível com Python `>=3.12`, referenciando o arquivo `LICENSE` e declarando o classifier proprietário (`License :: Other/Proprietary License`).
3. The `pyproject.toml` shall declarar zero dependências de runtime (`dependencies = []`) e definir o grupo opcional `[project.optional-dependencies] dev` alinhado com as dependências de `requirements-dev.txt`.
4. The Repositório shall operar sem arquivo `CONTRIBUTING.md` e sem exigir `pip install` na VM de produção do Meta Muse.

### Requirement 2: Fonte Única da Verdade para Versão Semântica e Compatibilidade
**Objective:** Como operador e desenvolvedor, quero uma fonte única da verdade para a versão semântica do núcleo, das 6 skills `pp_*` e do schema de workspace, para evitar divergências entre empacotamento e runtime na VM do Meta Muse.

#### Acceptance Criteria
1. The Núcleo do Sistema shall expor de forma determinística, usando apenas Python 3.12 Standard Library, a versão semântica oficial do núcleo, a versão/compatibilidade esperada para as 6 skills `pp_*` e a versão de compatibilidade do schema de workspace.
2. When a suíte de validação é executada, the Sistema de Testes shall verificar a paridade exata entre a versão declarada no `pyproject.toml` e a versão oficial exposta pelo módulo de versão do núcleo.
3. When o usuário ou agente consulta a versão pela CLI, the CLI do Sistema shall retornar um objeto JSON estruturado contendo a versão do núcleo, a compatibilidade das skills `pp_*` e a versão do schema de workspace.
4. If existir incompatibilidade de versão entre o núcleo e uma ou mais skills `pp_*`, then the Verificador de Compatibilidade shall bloquear a operação e retornar erro determinístico estruturado em JSON.

### Requirement 3: Histórico de Mudanças (`CHANGELOG.md`) e Documentação Operacional
**Objective:** Como operador e mantenedor, quero um histórico de versões rastreável e instruções claras de versionamento, atualização e rollback, para conduzir releases e atualizações na VM com previsibilidade e segurança.

#### Acceptance Criteria
1. The Repositório shall conter um arquivo `CHANGELOG.md` no padrão *Keep a Changelog* com histórico inicial rastreável das entregas até a versão oficial atual.
2. The Documentação do Projeto (`README.md` ou documento operacional dedicado) shall descrever objetivamente a política de versionamento semântico, o processo de release manual, a atualização segura das skills `pp_*` e o procedimento de rollback.
3. While o fluxo de release é documentado ou executado, the Sistema shall abster-se de criar tags Git, publicar releases no GitHub ou executar escritas externas automaticamente sem decisão humana explícita.

### Requirement 4: Instalador e Atualizador Seguro das 6 Skills `pp_*`
**Objective:** Como operador do Meta Muse, quero um comando único e idempotente para instalar ou atualizar as 6 skills `pp_*` na VM, para eliminar erros de cópia manual e garantir integridade antes e depois da sincronização.

#### Acceptance Criteria
1. When o comando de sincronização de skills é acionado com um diretório de destino (`--target-skills-dir`), the Atualizador de Skills shall executar `verify-integrity` (`RN-SEC-01`) sobre o Plano 1 antes de copiar qualquer arquivo.
2. When a integridade do Plano 1 e a compatibilidade de versão são confirmadas, the Atualizador de Skills shall criar um backup com timestamp das pastas `pp_*` já existentes no destino dentro de um diretório de backup seguro e confinado antes de substituí-las.
3. The Atualizador de Skills shall sincronizar exclusivamente as 6 pastas autorizadas (`pp_orchestrator`, `pp_strategy_brand`, `pp_infra_channels`, `pp_analytics`, `pp_content_production` e `pp_publishing`) a partir de `automation/skills/` para o diretório de destino.
4. When a cópia das 6 skills é concluída, the Atualizador de Skills shall executar `verify-integrity` novamente para confirmar a integridade do Plano 1 pós-atualização.
5. When a mesma atualização é executada repetidamente sem alterações na origem, the Atualizador de Skills shall comportar-se de forma idempotente, mantendo os arquivos inalterados e reportando isso no resultado.
6. Where a opção `--dry-run` é informada, the Atualizador de Skills shall simular todas as verificações e classificar o que seria criado, atualizado ou mantido sem modificar o diretório de destino nem criar alterações persistentes.
7. The Atualizador de Skills shall retornar um relatório JSON estruturado informando exatamente quais skills foram criadas, atualizadas ou mantidas sem alteração, além do caminho do backup gerado (quando aplicável).
8. Where o usuário aciona rollback explícito a partir de um backup válido, the Atualizador de Skills shall restaurar as pastas `pp_*` do destino para o estado exato registrado naquele backup.

### Requirement 5: Isolamento Estrito, Proteção de Caminhos e Rollback Automático
**Objective:** Como responsável pela segurança do ambiente Meta Muse, quero garantia determinística de que skills legadas não sejam tocadas, caminhos maliciosos sejam bloqueados e falhas sejam revertidas automaticamente, para preservar a estabilidade da VM.

#### Acceptance Criteria
1. The Atualizador de Skills shall preservar intactas todas as skills legadas ou de terceiros (sem prefixo autorizado `pp_*` ou fora da lista das 6 skills oficiais) presentes no diretório de destino (`RN-SEC-06`), nunca as lendo como alvo, alterando ou removendo.
2. If o `--target-skills-dir` ou `--backup-dir` (ainda que legitimamente externos ao `--root-dir`, como `~/workspace/custom-skills` na VM do Meta Muse) tentar escrever em zonas protegidas (`automation/`, `.git/`, `.sdd/`, `tests/`, `workspaces/`), posicionar o backup dentro do próprio `--target-skills-dir`, ou se qualquer caminho de origem, destino, backup ou subitem das 6 pastas `pp_*` contiver *path traversal* (`..`) ou *symlink* escapando dos respectivos limites, then the Atualizador de Skills shall bloquear a operação imediatamente antes de qualquer escrita.
3. If ocorrer qualquer falha durante a cópia, substituição ou validação pós-atualização (incluindo falha simulada em ambiente de teste), then the Atualizador de Skills shall executar rollback automático restaurando integralmente o estado anterior das pastas `pp_*` no destino.
4. The Núcleo de Segurança (`RN-SEC-01` a `RN-SEC-06`) shall permanecer intacto em runtime, mantendo o bloqueio de escrita em `automation/` e `custom-skills/` para fluxos de agentes em execução normal.

### Requirement 6: Portões de Qualidade, Conformidade e Limites de Escopo
**Objective:** Como mantenedor do repositório, quero que todas as adições desta especificação passem pelos portões estáticos, testes de conformidade e regras de privacidade do projeto, para manter o CI verde e sem regressões.

#### Acceptance Criteria
1. The Núcleo em `automation/core/` shall utilizar exclusivamente a Python 3.12 Standard Library, mantendo o teste estático via AST sem violações.
2. The Diretório `automation/` shall conter zero placeholders (`TODO`, `TBD`, `FIXME`, `{{...}}`, `<preencher>`) e o repositório rastreado deverá conter zero segredos fora da allowlist de testes.
3. The Lista de arquivos protegidos em `automation/manifest.sha256` shall incluir todos os novos ou modificados arquivos sob `automation/`, mantendo paridade com `verify-integrity` e sem travar contagens literais no workflow de CI.
4. The Especificação e implementação shall manter intactos `workspaces/`, `business.db`, `config.json`, `AGENTS.md` e todas as especificações históricas homologadas, além de não incluir nomes reais de contas, marcas ou produtos.
