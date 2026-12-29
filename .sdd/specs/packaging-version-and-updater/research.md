# Pesquisa e Decisões de Design — `packaging-version-and-updater`

## Resumo
- **Feature**: `packaging-version-and-updater`
- **Escopo de Descoberta**: Extensão do núcleo existente (`automation/core/`) e empacotamento na raiz do repositório.
- **Principais Achados**:
  - O núcleo atual (`automation/core/`) é 100% Python 3.12 Standard Library, portanto o parser de `skill.yaml` em runtime (`versioning.py`) e o parser de paridade `pyproject.toml` nos testes (`tomllib`) não exigem nenhuma nova dependência de runtime.
  - `automation/core/integrity.py` já normaliza `\r\n` para `\n` no SHA-256; reutilizar a mesma normalização na comparação das skills garante idempotência entre Windows/WSL e Linux.
  - `SecurityGuard.assert_runtime_immutability` bloqueia escrita em `automation/` e `custom-skills/` durante o runtime dos agentes; o atualizador (`skills_updater.py`) atua exclusivamente como subcomando explícito de deploy/sincronização do operador (análogo a `build-manifest`), mantendo `RN-SEC-01` intacto.

## Registro de Investigação

### Fonte Única de Versão sem `pip install` na VM
- **Contexto**: Na VM do Meta Muse, o repositório roda via `git pull` diretamente com `python3 -m automation.core.cli`, sem `pip install`.
- **Descobertas**: `importlib.metadata.version()` falharia quando o pacote não está instalado no site-packages. Definir as constantes canônicas em `automation/core/versioning.py` e validar paridade estrita com `pyproject.toml` via `tomllib` nos testes elimina qualquer divergência sem exigir instalação.
- **Implicações**: `automation/core/__init__.py` e `automation/core/state_store.py` importam suas constantes de versão diretamente de `versioning.py`.

### Parser Stdlib-Only para `skill.yaml`
- **Contexto**: `PyYAML` é dependência apenas de `requirements-dev.txt` (usado nos testes), não podendo ser importado em `automation/core/`.
- **Descobertas**: Os 6 arquivos `skill.yaml` utilizam pares chave-valor simples (`name`, `title`, `description`, `category`, `include_in_prompt`), com aspas opcionais e booleanos YAML padrão (`true`/`false`). Um parser linear em stdlib suportando comentários `#`, aspas simples/duplas e chaves opcionais (`min_core_version`, `core_version_range`) atende 100% do contrato sem risco de AST externo.

### Isolamento, Confinamento e Rollback em Instalação Limpa
- **Contexto**: `--target-skills-dir` na VM aponta para `~/workspace/custom-skills`, que fica fora de `--root-dir` (`~/workspace/promotion_pipe`) e pode conter skills legadas ou de terceiros (`RN-SEC-06`).
- **Descobertas**: `resolve_confined_path` exige caminhos relativos a uma base; para `--target-skills-dir` e `--backup-dir` externos ao `--root-dir`, é necessário validar explicitamente ausência de `..`, ausência de symlinks escapando dos limites e proibição de sobreposição com zonas protegidas (`automation/`, `.git/`, `.sdd/`, `tests/`, `workspaces/`) ou backup dentro do próprio `--target-skills-dir`.

## Avaliação de Padrões Arquiteturais

| Opção | Descrição | Pontos Fortes | Riscos / Limitações | Notas |
| --- | --- | --- | --- | --- |
| A — Estender `integrity.py` | Adicionar cópia, backup e rollback em `integrity.py` | Menos arquivos | Mistura hash do Plano 1 com manipulação do destino | Descartada |
| B — Módulos dedicados (`versioning.py` + `skills_updater.py`) | Separar versionamento/compatibilidade e sincronização transacional | Responsabilidade única, testável com gancho `on_before_replace`, mantém `integrity.py` limpo | +2 arquivos em `automation/manifest.sha256` (33 → 35) | **Aprovada** |

## Decisões de Design

### Decisão: Versão Inicial `0.1.0` e Licença Proprietária
- **Alternativas**: `0.1.0` vs `0.2.0`.
- **Escolha**: `0.1.0` com `LICENSE` (`All Rights Reserved`, Copyright 2026 Tiago de Noronha Leopoldo) e `pyproject.toml` PEP 621.
- **Justificativa**: Primeira versão formalmente empacotada cobrindo toda a esteira completa, sem exigir `pip install` na VM.

### Decisão: Gancho `on_before_replace` para Teste Determinístico de Rollback
- **Contexto**: Testar rollback automático no meio da substituição das 6 skills sem mocks frágeis de `shutil`.
- **Escolha**: Parâmetro opcional `on_before_replace: Callable[[str], None] | None = None` em `sync_skills`, invocado antes de aplicar a substituição de cada skill alterada/criada.

## Riscos e Mitigações
- **Falha parcial deixando destino inconsistente**: Mitigado com `backup_manifest.json` (`existed: true/false`) e bloco `try/except` executando `_restore_backup` automaticamente, inclusive removendo pastas recém-criadas em instalação limpa.
- **Symlink malicioso dentro de skill ou destino**: Mitigado com varredura prévia de `is_symlink()` e verificação `resolve().is_relative_to(...)` antes de qualquer cópia.
