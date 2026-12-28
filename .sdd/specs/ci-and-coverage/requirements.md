# Documento de Requisitos — `ci-and-coverage`

## Introdução

A especificação incremental (*delta spec*) **`ci-and-coverage`** estabelece a esteira de integração contínua (CI), medição de cobertura de testes e reforço de testes de regressão críticos para o `promotion_pipe`, sem alterar o runtime de produção (`automation/core/`, `automation/skills/`, `automation/manifest.sha256`), mantendo compatibilidade estrita com Python 3.12 Standard Library pura na VM do Meta Muse e preservando intactas todas as especificações históricas homologadas.

## Requisitos

### Requirement 1: Dependências de Desenvolvimento Isoladas do Runtime
**Objective:** As a desenvolvedor e mantenedor do `promotion_pipe`, I want isolar `pytest` e a ferramenta de cobertura (`pytest-cov`) exclusivamente como dependências de desenvolvimento, so that a suíte e a medição de cobertura funcionem localmente e no CI sem exigir `pip install` na VM de produção do Meta Muse.

#### Acceptance Criteria
1. The Ambiente de Desenvolvimento shall declarar `pytest`, `pytest-cov` e `pyyaml` exclusivamente em `requirements-dev.txt`, sem introduzir dependências externas em `automation/core/`.
2. While `automation/core/` é executado na VM do Meta Muse com Python 3.12 Standard Library pura, the Sistema shall operar integralmente sem depender de nenhum pacote listado em `requirements-dev.txt`.
3. The Ferramenta de Empacotamento e Versão (`pyproject.toml`, versão semântica, `CHANGELOG.md` e instalador) shall permanecer fora do escopo desta especificação, sendo diferida para a especificação futura `packaging-version-and-updater`.

### Requirement 2: Pipeline de Integração Contínua no GitHub Actions
**Objective:** As a mantenedor do repositório, I want um workflow automatizado no GitHub Actions executado em cada `push` e `pull_request`, so that regressões de sintaxe, segurança, integridade, cobertura e qualidade sejam detectadas automaticamente em ambiente limpo com Python 3.12.

#### Acceptance Criteria
1. When um evento de `push` ou `pull_request` ocorrer no repositório, the Workflow de CI shall iniciar em ambiente Linux limpo com Python `3.12` e permissões mínimas restritas a `permissions: contents: read`.
2. When o ambiente de CI for preparado, the Workflow de CI shall instalar apenas as dependências de `requirements-dev.txt` e validar a compilação de todo o código Python (`python -m compileall -q automation tests`).
3. When a etapa de testes for executada, the Workflow de CI shall rodar a suíte completa via `pytest` com medição de cobertura (`pytest-cov`) por módulo em `automation/core/` e publicar o resumo por módulo no *step summary* ou como artefato do workflow.
4. When a etapa de integridade for executada, the Workflow de CI shall executar `python -m automation.core.cli --root-dir . verify-integrity` e falhar o job caso o comando retorne código de saída diferente de zero, `status` diferente de `"ok"` ou `verified_files <= 0`.
5. The Workflow de CI shall executar apenas ações oficiais com versões explícitas, sem segredos embutidos, sem escrita externa e sem dependência de serviços pagos ou externos.

### Requirement 3: Portões de Qualidade Estática e Varredura Determinística de Segredos
**Objective:** As a mantenedor de segurança do `promotion_pipe`, I want garantir portões determinísticos e offline para imports proibidos, placeholders e vazamento acidental de segredos em arquivos versionados, so that nenhum código não conforme ou credencial real entre no repositório.

#### Acceptance Criteria
1. The Suíte de Portões de Qualidade shall verificar via AST que `automation/core/` utiliza exclusivamente módulos da Python Standard Library e imports internos de `automation`.
2. The Suíte de Portões de Qualidade shall verificar que nenhum arquivo sob `automation/` contém tokens de placeholder proibidos (`TODO`, `TBD`, `FIXME`, `{{...}}`, `<preencher>`).
3. When a varredura de segredos for executada localmente ou no CI, the Scanner de Segredos shall inspecionar arquivos versionados de forma determinística e offline por padrões de credenciais/tokens reais, falhando se encontrar ocorrências fora de uma allowlist mínima e explicitamente documentada para tokens sintéticos de teste de redação.
4. If qualquer teste de portão de qualidade ou varredura de segredos falhar, then the Workflow de CI shall interromper o pipeline com código de saída diferente de zero sem mascarar ou desativar o teste.

### Requirement 4: Cobertura de Regressão nas Invariantes Críticas e Lacunas Mapeadas
**Objective:** As a mantenedor de confiabilidade, I want cobrir as lacunas reais identificadas na matriz de regressão sem duplicar testes já existentes, so that todos os fluxos críticos de segurança, isolamento e ciclo de vida tenham proteção automatizada.

#### Acceptance Criteria
1. The Suíte de Testes shall cobrir com testes de regressão explícitos todas as lacunas reais identificadas no `gap-analysis.md` entre os domínios críticos (`RN-SEC-01` a `RN-SEC-06`, isolamento entre workspaces, idempotência, HITL, contas autorizadas, quarentena, integridade, transições de estado, agendamento/anticolisão, publicação/confirmação, comentário → DM, rótulo nativo de IA, analytics e página de links).
2. The Suíte de Testes shall manter 100% dos 126 testes existentes ativos e passando, sem remover, pular ou relaxar asserções existentes.
3. The Suíte de Testes e o código de apoio shall utilizar exclusivamente dados genéricos e sintéticos, sem nomes reais fixos, IDs reais ou preços de terceiros.

### Requirement 5: Preservação do Runtime e Documentação de Testes/Cobertura
**Objective:** As a operador e desenvolvedor do `promotion_pipe`, I want manter o Plano 1 (`automation/`) intacto e ter instruções claras no `README.md` para rodar testes e ler relatórios de cobertura localmente, so that a VM do Meta Muse não seja afetada e qualquer colaborador execute a verificação em Linux/WSL.

#### Acceptance Criteria
1. The Implementação de `ci-and-coverage` shall preservar intactos `automation/core/`, `automation/skills/`, `automation/manifest.sha256` (`33` arquivos), `workspaces/`, `AGENTS.md` e todas as especificações históricas homologadas.
2. The Documentação (`README.md`) shall incluir uma seção clara para Linux/WSL com os comandos de instalação de `requirements-dev.txt`, execução da suíte `pytest` com cobertura por módulo, verificação de integridade (`verify-integrity`) e guia objetivo de leitura do relatório de cobertura, deixando explícito que pacotes de teste não devem ser instalados na VM do Meta Muse.
3. Where verificações dependam de execução remota no GitHub Actions após `git push`, the Relatório de Implementação shall registrar explicitamente tais itens como pendentes de verificação pós-push sem alegar execução remota antes de ocorrer.
