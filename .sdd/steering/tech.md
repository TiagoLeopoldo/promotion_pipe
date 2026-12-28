# Stack Tecnológica

## Arquitetura

O sistema adota uma **Arquitetura em Dois Planos** para garantir previsibilidade, auditabilidade e segurança em runtime:

- **Plano 1 — Automação (`automation/`)**: Imutável em runtime. Contém o núcleo determinístico (`automation/core/`), as skills customizadas (`automation/skills/pp_*/`), o manual operacional do Meta Muse (`automation/muse/MUSE_AGENTS.md`) e o manifesto de integridade (`automation/manifest.sha256`). Alterações ocorrem apenas via deploy do desenvolvedor.
- **Plano 2 — Negócio (`workspaces/<project_slug>/`)**: Estado isolado por projeto. Mutável exclusivamente por meio das APIs e CLIs do `automation/core/` sob contratos validados.

## Tecnologias Core

- **Linguagem**: Python 3.12 (compatibilidade contínua entre desenvolvimento Windows/Antigravity e execução na VM Linux do Meta Muse).
- **Núcleo de Runtime (`automation/core/`)**: **Exclusivamente Python Standard Library** (`dataclasses`, `sqlite3`, `json`, `hashlib`, `pathlib`, `re`, `datetime`, `enum`, `argparse`, `uuid`). Zero dependências de terceiros no runtime para sobreviver intacto a atualizações da VM (que preservam apenas `~/`).
- **Persistência e Estado**:
  - Banco relacional **SQLite** local por projeto (`workspaces/<project_slug>/business.db`).
  - Configuração declarativa por projeto (`config.json`).
  - Diretório de quarentena (`quarantine/`) para dados externos não confiáveis.

## Dependências de Desenvolvimento e Testes

Definidas em `requirements-dev.txt` (não exigidas no runtime da VM):
- **`pytest`**: Suíte de testes unitários, TDD e testes de invariantes de segurança.
- **`pyyaml`**: Validação estrutural dos arquivos `skill.yaml`.

## Ambiente de Execução (VM Meta Muse)

- **Binários disponíveis na VM**: `python3` (3.12.3), `pip`, `venv`, `sqlite3`, `ffmpeg`, `ffprobe`, `node`, `git`, `jq`.
- **Conectores nativos (`/opt/hatch/bin/`)**: `cloudflare`, `instagram-cli`, `facebook-cli`, `threads-cli`. Os limites operacionais e regras de uso do runtime são detalhados em `muse-runtime.md`.

## Padrões de Desenvolvimento e Qualidade

- **Metodologia**: TDD obrigatório, KISS e DRY.
- **Código Limpo e Completo**: Proibido deixar placeholders (`TODO`, `TBD`, `{{...}}`).
- **Isolamento de Dependências**: Teste estático via `ast` garantindo zero imports externos em `automation/core/`.
- **Compatibilidade Cross-Platform**: Normalização de quebras de linha (`\n`) no cálculo de hashes (`manifest.sha256`) para consistência entre Windows e Linux, apoiada por `.gitattributes` forçando `lf` em arquivos de texto (`.py`, `.md`, `.yaml`, `.json`, `.sha256`).
- **Segurança por Padrão**: Aplicação determinística das invariantes `RN-SEC-01` a `RN-SEC-06` (detalhadas em `security-boundaries.md`).
