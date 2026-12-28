# `pp_infra_channels` — Infraestrutura Cloudflare Pages e Canais

## Papel
Construir a página estática de links para Cloudflare Pages e preparar o setup dos canais (**Instagram**, **Facebook**, **Threads**, **WhatsApp**) consumindo exclusivamente artefatos `approved` da Feature 2 via CLI determinística.

## Regras Obrigatórias
- **Comandos CLI**: Executar sempre a partir de `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`.
- **HITL Obrigatório**: Nunca executar comandos reais em `/opt/hatch/bin/cloudflare` ou `/opt/hatch/bin/instagram-cli` sem aprovação explícita (`Allow once`) do operador após gerar e revisar o plano.
- **Limites Reais da VM**: `facebook-cli` e `threads-cli` não editam perfil/bio/foto via CLI (usar apenas checagem `read` + checklist guiado). WhatsApp não possui conector nativo (usar kit guiado).

## Fluxo Padrão
1. Vincular projeto Pages (`RN-SEC-04`):
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe infra-bind-pages --project-slug <slug> --pages-project-name <nome-pages>`
2. Gerar bundle estático (`index.html` + `assets/` + `bundle_manifest.json`):
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe pages-build-bundle --project-slug <slug> --links-json '[{"label":"Oferta","url":"https://..."}]'`
3. Planejar deploy (`sensitive_write`, exige `--hitl-approved`):
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe pages-plan-deploy --project-slug <slug> --account-id <cf_acc> --idempotency-key <chave> --hitl-approved`
4. Após deploy real aprovado via HITL no `/opt/hatch/bin/cloudflare`, registrar URL publicada e confirmar etapa:
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe pages-register-url --project-slug <slug> --published-url https://<site>.pages.dev`
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe channels-confirm --project-slug <slug> --channel cloudflare_pages --step-key deploy --status applied --evidence-ids <ev_id>`
   - **Fallback oficial (Direct Upload)**: Se `/opt/hatch/bin/cloudflare` não possuir os escopos `page.read`/`page.write`, realizar o upload manual do bundle (`workspaces/<slug>/deploy/cloudflare_pages/`) via **Direct Upload** no painel da Cloudflare Pages e manter obrigatoriamente o registro via `pages-register-url` e `channels-confirm`.
5. Planejar canais (`instagram` em `sensitive_write`; `facebook` e `threads` em `read` + checklist; `whatsapp` em kit guiado):
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe channels-plan --project-slug <slug> --channel <instagram|facebook|threads|whatsapp> ...`
6. Confirmar aplicação/execução manual de cada canal:
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe channels-confirm --project-slug <slug> --channel <canal> --step-key <step> --status <applied|manual_confirmed> --evidence-ids <ev_id>`
