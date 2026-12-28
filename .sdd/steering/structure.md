# Estrutura do Projeto

## Filosofia de Organização

A estrutura reflete a separação rígida entre **Plano de Automação** (código, manual do agente e skills imutáveis em runtime) e **Plano de Negócio** (dados, configurações e quarentena isolados por projeto), além do ciclo de especificações SDD.

## Padrões de Diretórios

### Núcleo de Automação
**Localização**: `automation/core/`  
**Propósito**: Lógica determinística em Python (Standard Library only), contratos, persistência, guardas de segurança, verificação de integridade e interface CLI.  
**Módulos base**: `config`, `contracts`, `state_store`, `security_guard`, `integrity`, `cli`.

### Skills do Meta Muse
**Localização**: `automation/skills/pp_<nome>/`  
**Propósito**: Skills customizadas do agente. Cada skill possui `SKILL.md` e `skill.yaml`.  
**Regra de visibilidade**: Apenas `pp_orchestrator` utiliza `include_in_prompt: true`; as demais skills utilizam `include_in_prompt: false` para descoberta sob demanda via `muse.skill_search`.

### Manual Operacional do Meta Muse
**Localização**: `automation/muse/MUSE_AGENTS.md`  
**Propósito**: Manual operacional versionado especificamente para o agente Meta Muse.  
**Isolamento do `AGENTS.md` raiz**: O arquivo `AGENTS.md` na raiz do repositório pertence exclusivamente ao fluxo AI-SDD (Antigravity) e não deve ser misturado ou reutilizado como instrução operacional do Meta Muse.

### Manifesto de Integridade
**Localização**: `automation/manifest.sha256`  
**Propósito**: Registro criptográfico (SHA-256 com normalização `\n`) para garantir imutabilidade do Plano 1 em runtime.

### Workspaces de Negócio
**Localização**: `workspaces/<project_slug>/`  
**Propósito**: Estado isolado de cada projeto de afiliado, contendo:
- `business.db`: Banco SQLite do projeto (eventos, idempotência, evidências).
- `config.json`: Parâmetros do projeto e trava explícita de `account_id` permitidos.
- `quarantine/`: Armazenamento isolado para dados externos marcados como `untrusted`.

### Testes Automatizados
**Localização**: `tests/`  
**Propósito**: Testes unitários, testes de regressão das 6 invariantes de segurança (`RN-SEC-01` a `RN-SEC-06`) e verificação estática (`ast`) de zero imports externos no core.

### Memória e Especificações SDD
**Localização**: `.sdd/steering/` e `.sdd/specs/`  
**Propósito**: Documentos de steering (core e customizados) e especificações incrementais das 6 features do produto.

## Convenções de Nomenclatura

- **Módulos e arquivos Python**: `snake_case` (ex.: `security_guard.py`, `state_store.py`).
- **Skills**: Prefixo obrigatório `pp_` + `snake_case` (ex.: `pp_orchestrator`).
- **Slugs de projeto**: Padrão único `snake_case` (`^[a-z0-9]+(?:_[a-z0-9]+)*$`), alinhado com módulos Python e skills `pp_*`.

## Princípios de Organização e Fronteiras

- **Dependência unidirecional**: `automation/skills/pp_*` e a CLI consomem `automation/core/`; o núcleo nunca depende de skills ou de bibliotecas externas.
- **Isolamento de legado**: O sistema lê e invoca exclusivamente skills com prefixo `pp_*`, mantendo skills anteriores da VM intactas e fora de escopo.
- **Barreira de quarentena**: Dados em `quarantine/` nunca alteram `automation/` e não podem disparar escrita externa direta sem validação determinística, evidências e aprovação HITL.
- **Controle de versão (`.gitignore`)**: `workspaces/` e `.venv/` devem constar no `.gitignore`; dados operacionais de negócio nunca sobem para o Git.
