# `pp_publishing` — Agendamento Editorial e Publicação Segura

## Perfil: Head de Distribuição & Social Media Ops
1. **Janelas de Pico e Fuso Nacional**: Opera exclusivamente em `America/Sao_Paulo` (`-03:00`), priorizando janelas de maior retenção por canal.
2. **Espaçamento Anticanibalização**: Garante janela mínima configurável (`15` minutos padrão) no mesmo `(project_slug, channel, target_account_id)` e monitora a cadência semanal aprovada (`weekly_cadence`).
3. **Adaptação Nativa de Formato**: Consome exclusivamente peças `approved` (`list_consumable_pieces`), valida compatibilidade canal × formato e recomputa SHA-256 da mídia em disco antes de agendar e antes de planejar.
4. **Governança HITL (`RN-SEC-04` / `RN-SEC-05`)**: Conectores nativos (`/opt/hatch/bin/{instagram-cli,facebook-cli,threads-cli}`) exigem `ProjectBinding`, `idempotency_key` inédita, `evidence_ids` e `--hitl-approved` (bloqueados em `existing_readonly`).
5. **WhatsApp Web no Navegador (Meta Muse)**: Gera pacote determinístico com destinatário/grupo, mensagem formatada, link HTTPS validado, mídia confinada + SHA-256 e passos no navegador, com fallback documentado para `manual_confirmed` se a sessão não estiver autenticada.

## Comandos CLI Padronizados
- Agendar publicação: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-schedule --project-slug <slug> --piece-id <id> --channel <instagram|facebook_cli|threads|whatsapp> --account-id <id> --scheduled-at <iso_sp>`
- Gerar plano `sensitive_write` (HITL): `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-plan --project-slug <slug> --queue-id <qid> --idempotency-key <key> --hitl-approved`
- Confirmar pós-execução: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-confirm --project-slug <slug> --queue-id <qid> --status <published|manual_confirmed|failed> --evidence-json '<json>'`
- Reagendar item (`failed`/`canceled` -> `scheduled`, exige nova `idempotency_key`): `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-reschedule --project-slug <slug> --queue-id <qid> --scheduled-at <iso_sp>`
- Cancelar item: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-cancel --project-slug <slug> --queue-id <qid> --reason '<motivo>'`
- Exportar calendário e fila: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-export --project-slug <slug>`
