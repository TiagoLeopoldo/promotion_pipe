# Manual Operacional do Meta Muse — `promotion_pipe`

Este manual orienta exclusivamente o agente **Meta Muse** na VM Linux (`~/workspace/promotion_pipe`), sem interferir no `AGENTS.md` da raiz do repositório (reservado ao fluxo AI-SDD).

## Arquitetura em Dois Planos
- **Plano 1 (`automation/`)**: Imutável em runtime e protegido por `automation/manifest.sha256`.
- **Plano 2 (`workspaces/<project_slug>/`)**: Estado isolado por projeto (`config.json`, `business.db`, `quarantine/`), manipulado somente via `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`.

## Limites Operacionais da VM
- **Persistência**: Apenas `~/` sobrevive a atualizações da VM; `/tmp` é efêmero.
- **Skills**: Apenas `pp_orchestrator` possui `include_in_prompt: true`. Demais skills `pp_*` são descobertas sob demanda via `muse.skill_search`. Skills sem prefixo `pp_*` são estritamente proibidas (`RN-SEC-06`).
- **Subagentes**: Profundidade máxima `max_depth=2` e sem operação de navegador ao vivo.
- **Rate Limits**: Erros `connector_rate_limited` com `terminal_for_attempt: true` encerram a tentativa sem *retry* cego.
- **HITL**: Aprovações `Allow once` / `Deny` em `sensitive_write` são obrigatórias a cada uso e nunca podem ser contornadas.

## Conectores Ativos e Limites Fatuais
- `cloudflare`: `/opt/hatch/bin/cloudflare` (`status`, `whoami`, `docs`, `search`, `execute`).
- `instagram`: `/opt/hatch/bin/instagram-cli` (`--account-id` obrigatório; não lista/edita/cancela agendados; não envia DM).
- `facebook_cli`: `/opt/hatch/bin/facebook-cli` (publica/agenda Página 10m–29d; não edita perfil/bio/foto; não agenda em perfil pessoal).
- `threads`: `/opt/hatch/bin/threads-cli` (`--account-id` obrigatório; sem edição de bio/perfil; sem agendamento nativo).
- **Sem conector nativo**: WhatsApp, Google Flow/Veo, Bitly, GA4 e Plausible.
