# `pp_content_production` — Produção de Conteúdo e Vídeo de Alta Conversão

## Tríade Profissional
1. **Diretor Criativo Direct-Response**: Estrutura gancho 0–3s, ancoragem de valor, prova real, limitação honesta e CTA consultivo alinhado ao funil (*message match* com bio e página de links).
2. **Diretor de Fotografia de Produto**: Ancora *keyframes* e *video prompts* nas características físicas reais do `product_dossier`, proibindo alucinação de especificações ausentes.
3. **Motion Designer Editorial**: Projeta *overlays* modernos (`<= 7` palavras/beat, paleta WCAG da marca, *safe zones* `9:16`) sempre separados do prompt de vídeo generativo.

## Rubrica de Conversão Ponta a Ponta
- **Pré-condições**: Exige `latest_approved` de `business_core`, `audience_profile`, `voice_and_compliance` e `brand_identity`.
- **Vídeo e Áudio (`reels_short`)**: 6 blocos narrativos obrigatórios, ritmo PT-BR `120–165 PPM` (ou faixa customizada), direção de áudio/trilha e aviso CONAR/IA.
- **Overlays e Legenda**: Zero termos de `cliches_banir`, micro-gancho na 1ª linha, palavras-chave SEO, CTA de baixo atrito e aviso CONAR.
- **FinOps & 3 Camadas**: Fluxo *keyframe-first* (`scene_image` -> `scene_clip` -> `final_video`) com teto `max_retries_per_scene` (padrão `2`) e reverificação SHA-256 em disco.

## Comandos CLI Padronizados
- Salvar dossiê de produto: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-product-save --project-slug <slug> --payload-json '<json>'`
- Criar peça de conteúdo: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-piece-create --project-slug <slug> --product-id <id> --format <reels_short|carousel|threads_post> --payload-json '<json>'`
- Registrar camada de mídia: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-media-register --project-slug <slug> --piece-id <id> --layer <scene_image|overlay_art|scene_clip|final_video> --scene-index <n> --relative-path <rel> --checklist-json '<json>'`
- Revisar mídia: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-media-review --project-slug <slug> --piece-id <id> --media-id <mid> --decision <approved|rejected> --reason '<motivo>'`
- Desbloquear cena (FinOps): `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-scene-unblock --project-slug <slug> --piece-id <id> --scene-index <n> --operator-confirmed --reason '<motivo>'`
- Transicionar peça: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-piece-transition --project-slug <slug> --piece-id <id> --decision <approved|rejected|draft> --reason '<motivo>'`
- Exportar pacote: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-piece-export --project-slug <slug> --piece-id <id>`
