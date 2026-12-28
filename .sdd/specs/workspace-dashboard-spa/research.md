# Log de Pesquisa e Decisões Arquiteturais — `workspace-dashboard-spa`

## Resumo
- **Feature**: `workspace-dashboard-spa`
- **Escopo de Descoberta**: Extensão (*Light Discovery*) sobre arquitetura existente de Dois Planos (`automation/` + `workspaces/`).
- **Principais Achados**:
  - `.gitignore` já ignora `workspaces/`, tornando `<root_dir>/workspaces/_dashboard` um destino padrão seguro, não rastreado no Git e livre de colisão com `PROJECT_SLUG_PATTERN` (`^[a-z0-9]+(?:_[a-z0-9]+)*$`).
  - Métodos de listagem atuais em `state_store.py`, `_content_store.py` e `_publishing_store.py` executam `CREATE TABLE IF NOT EXISTS` antes do `SELECT`; por isso, `dashboard_engine.py` deve usar conexões SQLite `mode=ro` próprias com checagem prévia em `sqlite_master`.
  - Nenhum teste existente fixa o literal `29` para `automation/manifest.sha256`, permitindo adicionar `automation/core/dashboard_engine.py` (passando de 29 para 30 arquivos) com impacto zero na suíte de 112 testes.

## Registro de Pesquisa

### Padrão de Armazenamento e Modo Somente Leitura
- **Contexto**: Necessidade de garantir que `dashboard-export` nunca modifique `business.db` ou `config.json`, inclusive em workspaces `zero` recém-criados que ainda não possuem tabelas opcionais de conteúdo, canais ou publicação.
- **Fontes Consultadas**: `automation/core/state_store.py`, `automation/core/_content_store.py`, `automation/core/_publishing_store.py`, `.gitignore`.
- **Achados**:
  - `_ensure_content_schema`, `_ensure_infra_schema`, `_ensure_analytics_schema` e `PublishingStore._ensure_schema` executam DDL `CREATE TABLE IF NOT EXISTS` em transação de escrita.
  - `db_path.is_file()` deve ser validado antes de abrir URI `?mode=ro` para evitar falha de arquivo inexistente.
- **Implicações**: `DashboardEngine` abre cada `business.db` existente via `sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)` com `contextlib.closing`, consultando `sqlite_master` antes de ler tabelas opcionais.

### Política de Cópia em Sandbox de Navegador (Meta Muse Space)
- **Contexto**: Spaces do Meta Muse podem restringir `navigator.clipboard.writeText` por política de permissões ou iframe sandbox.
- **Achados**:
  - Exibir feedback *"Copiado"* quando `writeText` é bloqueado gera falsa sensação de sucesso.
- **Implicações**: Cadeia explícita de fallback: `navigator.clipboard.writeText` → `document.execCommand("copy")` em `<textarea>` temporário → seleção visual e exibição do texto para cópia manual com aviso honesto.

## Avaliação de Padrões Arquiteturais

| Opção | Descrição | Pontos Fortes | Riscos / Limitações | Notas |
| :--- | :--- | :--- | :--- | :--- |
| A — Estender `analytics_engine.py` | Acoplar agregação do painel e HTML SPA em `analytics_engine.py` | Mantém 29 arquivos no manifesto | Viola SRP e infla módulo de 688 linhas | Rejeitada |
| B — Novo `dashboard_engine.py` + `state_store.py` | Novo engine + novos métodos de listagem nos stores | Separação de domínio | Exige alterar `state_store.py` e `_content_store.py` | Rejeitada |
| C — Híbrida (`dashboard_engine.py` com SQLite `mode=ro` próprio) | Novo engine isolado + mínimo delta em `cli.py`, `SKILL.md` e `README.md` | Preserva 100% dos stores e engines existentes; leitura `ro` garantida; 30 arquivos no manifesto | Pequena duplicação de `SELECT` simples no engine | **Selecionada** |

## Decisões de Design

### Decisão: Confinamento e Diretório Padrão de Saída (`workspaces/_dashboard`)
- **Contexto**: O comando precisa funcionar com 0, 1 ou N projetos sem sujar o repositório Git nem ser confundido com um projeto inválido.
- **Alternativas Consideradas**: `<root_dir>/dashboard` vs. `<root_dir>/workspaces/_dashboard`.
- **Abordagem Selecionada**: `<root_dir>/workspaces/_dashboard`, pois `workspaces/` já consta no `.gitignore`, e `_dashboard` inicia com `_`, sendo ignorado pelo scanner de `PROJECT_SLUG_PATTERN`.
- **Riscos e Mitigação**: Bloquear explicitamente via `PathTraversalError` / `ValidationError` qualquer `--output-dir` fora de `--root-dir` ou sob `automation/`, `custom-skills/`, `.sdd/`, `.git/` e `tests/`.
