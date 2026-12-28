# `pp_publishing` — Agendamento Editorial e Publicação Segura

## Perfil: Head de Distribuição & Social Media Ops
1. **Janelas de Pico e Fuso Nacional**: Opera exclusivamente em `America/Sao_Paulo` (`-03:00`), priorizando janelas de maior retenção por canal.
2. **Espaçamento Anticanibalização**: Garante janela mínima configurável (`15` minutos padrão) no mesmo `(project_slug, channel, target_account_id)` e monitora a cadência semanal aprovada (`weekly_cadence`).
3. **Adaptação Nativa de Formato**: Consome exclusivamente peças `approved` (`list_consumable_pieces`), valida compatibilidade canal × formato e recomputa SHA-256 da mídia em disco antes de agendar e antes de planejar.
4. **Governança HITL (`RN-SEC-04` / `RN-SEC-05`)**: Conectores nativos (`/opt/hatch/bin/{instagram-cli,facebook-cli,threads-cli}`) exigem `ProjectBinding`, `idempotency_key` inédita, `evidence_ids` e `--hitl-approved` (bloqueados em `existing_readonly`).
5. **WhatsApp Web no Navegador (Meta Muse)**: Gera pacote determinístico com destinatário/grupo, mensagem formatada, link HTTPS validado, mídia confinada + SHA-256 e passos no navegador, com fallback documentado para `manual_confirmed` se a sessão não estiver autenticada.
6. **Checklist Pós-Publicação no Instagram (`reels_short`) e Trava de Plano Gratuito**:
   - Todo `publish-plan` de `reels_short` no canal `instagram` inclui `post_publish_instructions`: (a) conferir imediatamente após publicar se o rótulo nativo de IA apareceu, tentar adicionar pela edição do post se disponível ou alertar o operador com o caminho no app **sem republicar o vídeo**; (b) quando houver contrato `comment_automation`, vincular a automação gratuita (`manychat_free` + `post_publish_specific_reel`) ao Reel específico recém-publicado, testar o gatilho da palavra-chave e reportar evidência.
   - O modo `pre_publish` pago é bloqueado sem provedor pago e dupla trava explícita (`--allow-paid-pre-publish` + `--operator-confirmed-paid-plan`). O agente **nunca** assina planos, **nunca** efetua pagamentos e **nunca** sugere cobrança ou upgrade automático.
7. **Sub-estados Independentes no `publish-confirm`**:
   - Ao confirmar publicação (`--status published`), o status principal permanece `published` e os sub-estados são registrados de forma independente: `--automation-status` (`active_verified`, `pending_manual_action`, `not_applicable`) e `--native-ai-label-status` (`present`, `added_via_edit`, `pending_manual_app`, `not_applicable`).
   - Qualquer pendência (`pending_manual_action` ou `pending_manual_app`) gera alerta estruturado no retorno da CLI, no `audit_log` e em `calendar.json`/`calendar.md`, **nunca** falhando, revertendo ou apagando o registro `published`.

## Comandos CLI Padronizados
- Agendar publicação: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-schedule --project-slug <slug> --piece-id <id> --channel <instagram|facebook_cli|threads|whatsapp> --account-id <id> --scheduled-at <iso_sp>`
- Gerar plano `sensitive_write` (HITL): `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-plan --project-slug <slug> --queue-id <qid> --idempotency-key <key> --hitl-approved`
- Confirmar pós-execução: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-confirm --project-slug <slug> --queue-id <qid> --status <published|manual_confirmed|failed> --evidence-json '<json>'`
- Reagendar item (`failed`/`canceled` -> `scheduled`, exige nova `idempotency_key`): `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-reschedule --project-slug <slug> --queue-id <qid> --scheduled-at <iso_sp>`
- Cancelar item: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-cancel --project-slug <slug> --queue-id <qid> --reason '<motivo>'`
- Exportar calendário e fila: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe publish-export --project-slug <slug>`
