# Limites Reais do Runtime Meta Muse

Este documento registra a verdade factual auditada da VM Linux do **Meta Muse** e de seus conectores nativos, servindo como restrição obrigatória para design e implementação.

## Persistência e Mapeamento de Deploy

- **Persistência na VM**: Apenas `~/` sobrevive a substituições e atualizações da VM. Caminhos em `/tmp` e diretórios externos são efêmeros.
- **Mapeamento de Skills**: `automation/skills/pp_<nome>/` no repositório mapeia para `~/workspace/custom-skills/pp_<nome>/` na VM.
- **Manual Operacional**: `automation/muse/MUSE_AGENTS.md` orienta o agente Meta Muse na VM sem colidir com o `AGENTS.md` do fluxo AI-SDD na raiz do repositório.

## Esquema Obrigatório de `skill.yaml`

Toda skill em `automation/skills/pp_<nome>/` deve declarar em `skill.yaml`:
- `name`: Em `snake_case`, idêntico ao nome do diretório (`pp_<nome>`).
- `title`: Título legível da skill.
- `description`: Descrição objetiva para descoberta semântica.
- `category`: Categoria funcional da skill.
- `include_in_prompt`: `true` **apenas** em `pp_orchestrator`; `false` em todas as demais skills (descoberta sob demanda via `muse.skill_search`).

## Limites de Execução do Runtime

- **Subagentes**: Profundidade máxima `max_depth=2` e **não** operam navegador ao vivo.
- **Crons e Hooks**: Funcionam por *polling*, pausam automaticamente após **2 falhas consecutivas** e não possuem data de início/fim nativa.
- **Navegador**: Janelas ociosas do navegador fecham após aproximadamente **2 horas**.
- **Rate Limits**: Erros `connector_rate_limited` com `terminal_for_attempt: true` encerram a tentativa imediatamente; proibido aplicar *retry* cego.

## Matriz Factual dos Conectores Ativos (`/opt/hatch/bin/`)

### `cloudflare` (`/opt/hatch/bin/cloudflare`)
- **Capacidades**: `status`, `whoami`, `docs`, `search`, `execute` contra a API Cloudflare.

### `instagram` (`/opt/hatch/bin/instagram-cli`)
- **Pré-requisito**: `--account-id` obrigatório (4 contas conectadas na VM).
- **Capacidades**: Editar bio/links/foto, publicar/agendar `post-feed` e `post-story` (`--publish-at`), ler insights (`insights-account`, `insights-media`, `insights-media-list`), ler e responder comentários.
- **Limites**: Não lista, edita ou cancela posts agendados; não envia DM (conector `instagram_messages` separado).

### `facebook_cli` (`/opt/hatch/bin/facebook-cli`)
- **Capacidades**: Publicar, agendar (janela de 10 min a 29 dias), reagendar e cancelar posts/Reels de Página, ler insights e moderar comentários.
- **Limites**: Não edita perfil/bio/foto; não agenda post em perfil pessoal.

### `threads` (`/opt/hatch/bin/threads-cli`)
- **Pré-requisito**: `--account-id` obrigatório (2 contas conectadas na VM).
- **Capacidades**: Publicar texto/imagem/vídeo/carrossel (até 20 mídias), ler `insights-overview`, `top-posts`, `post-insights`, `trends`, `search` e moderar replies.
- **Limites**: Não edita bio/perfil; não possui agendamento nativo.

## Ausências Confirmadas no Catálogo

Não existem conectores nativos no catálogo da VM para:
- **WhatsApp** (operação apenas por estratégia guiada / manual pelo operador).
- **Google Flow / Veo** (especificação gerada pelo sistema; geração/execução externa ao catálogo).
- **Encurtadores e Analytics web** (Bitly, GA4, Plausible).
