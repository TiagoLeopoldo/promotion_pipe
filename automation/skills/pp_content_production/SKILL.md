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

## Modos de Produção de Vídeo (`reels_short`)
Todo vídeo curto suporta exatamente dois modos em `production_mode` (qualquer outro valor é rejeitado):
1. **`image_local_edit` (padrão — custo zero de Google Flow)**: múltiplos ângulos em imagem gerados/obtidos a partir da ficha e das fotos reais do anúncio reconferido no dia, montados localmente em código (zoom estratégico, textos animados, legenda sincronizada, narração frase por frase e lo-fi). Na Camada 3 (`final_video`), exige `scene_image` aprovada por cena (dispensando `scene_clip` obrigatório).
2. **`flow_clips_local_edit` (opcional)**: Google Flow usado apenas quando o movimento real do produto for essencial para vender (gerando somente os clipes em movimento a partir dos *keyframes*), seguido da mesma montagem local em código. Na Camada 3 (`final_video`), exige `scene_clip` aprovado por cena.

## Especificação Padrão de Vídeo (`DEFAULT_VIDEO_SPEC` — Genérica e Editável)
Aplicada automaticamente em `reels_short` para qualquer projeto (sem nomes de marcas ou perfis fixos). Pode ser ajustada por peça via `payload["video_spec"]` ou por projeto, respeitando as travas obrigatórias:
- **Produto e fidelidade**: produto idêntico ao vendido em detalhes e dimensões; consultar imagens/ficha reais do anúncio e fabricante antes de gerar; reconferir anúncio no dia (medidas com orientação, capacidade, material, cor); **preço fora do vídeo** (`allow_price_in_video=False` e bloqueio de valores monetários explícitos em overlays e roteiro falado, mantendo `approx_price_range` restrito ao `product_dossier`); produto como foco principal, inteiro e visível em vários ângulos distintos (sem loop da mesma imagem), respeitando física básica e sem funcionalidades inventadas.
- **Roteiro e narração**: review com jornada do herói leve (problema, descoberta, tamanho e capacidade, limite honesto, veredito com nota e CTA de palavra-chave); áudio explica o que o produto faz e o tamanho sem precisar mostrar tudo; linguagem coerente para o público real sem argumento forçado; medidas por extenso na fala; CTA com pronúncia correta; narração frase por frase com duração real medida de cada frase.
- **Movimentação**: zoom estratégico moderado acompanhando a narração para mostrar detalhes no momento citado; **sem deslize lateral** (`lateral_slide_enabled=False`); renderização em alta resolução antes do zoom para evitar tremor; vídeo estendido um pouco além da narração.
- **Textos visuais (overlays)**: minimalistas (uma informação por vez); subida suave + fade-in no tempo exato da narração e saída com fade-out; fonte limpa, fundo semitransparente com respiro nas bordas; **`#publi` desde a primeira tela** (`require_publi_first_screen=True`) e **selo discreto de IA e publicidade** (`require_ai_disclosure_badge=True`).
- **Legenda de acessibilidade e áudio**: texto exato da narração frase por frase sincronizado pelos tempos medidos; **sem cor de fundo** (`subtitle_bg_enabled=False`), fonte branca com contorno escuro fino e sombra leve, sem sobrepor overlays nem selos; beat lo-fi gratuito e original em `50%` (`lofi_volume_ratio=0.5`, faixa válida `> 0.0` e `<= 1.0`) e narração `pt-BR` em primeiro plano.

> **Nota de editabilidade:** todos os parâmetros não travados (ex.: `lofi_volume_ratio`, estilo de fonte/animação, ritmo e modo de produção) permanecem 100% editáveis por peça ou por projeto.

## Contrato Condicional de Automação de Comentário → DM (`reels_short`)
- **Regra condicional por CTA**: o contrato `comment_automation` é **obrigatório** antes de criar, aprovar e agendar um `reels_short` **apenas** quando o roteiro, a legenda ou os *overlays* prometerem envio de link ou DM mediante comentário com palavra-chave. Se o Reel direcionar diretamente para a bio ou página de links (ou usar CTA genérico de engajamento sem prometer link por comentário), o contrato é dispensado (`not_applicable`).
- **Campos mínimos obrigatórios (quando aplicável ou fornecido)**: `keyword` (palavra-chave não vazia), `target_url` (`https://` válida), `dm_message` (identificando publicidade de afiliado com `#publi`, `publicidade`, `link de afiliado`, `afiliado` ou `parceria paga`), `provider` (padrão `manychat_free`) e `activation_mode` (padrão `post_publish_specific_reel`).
- **Política gratuita vs. paga**: o padrão obrigatório é `manychat_free` + `post_publish_specific_reel`. `manychat_free` com `pre_publish` é bloqueado; o modo `pre_publish` pago só é permitido com provedor pago, flag explícita e confirmação explícita do operador. O agente **nunca** assina planos, **nunca** efetua pagamentos e **nunca** sugere cobrança ou upgrade automático.

## Comandos CLI Padronizados
- Salvar dossiê de produto: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-product-save --project-slug <slug> --payload-json '<json>'`
- Criar peça de conteúdo: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-piece-create --project-slug <slug> --product-id <id> --format <reels_short|carousel|threads_post> --payload-json '<json>'`
- Registrar camada de mídia: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-media-register --project-slug <slug> --piece-id <id> --layer <scene_image|overlay_art|scene_clip|final_video> --scene-index <n> --relative-path <rel> --checklist-json '<json>'`
- Revisar mídia: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-media-review --project-slug <slug> --piece-id <id> --media-id <mid> --decision <approved|rejected> --reason '<motivo>'`
- Desbloquear cena (FinOps): `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-scene-unblock --project-slug <slug> --piece-id <id> --scene-index <n> --operator-confirmed --reason '<motivo>'`
- Transicionar peça: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-piece-transition --project-slug <slug> --piece-id <id> --decision <approved|rejected|draft> --reason '<motivo>'`
- Exportar pacote: `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe content-piece-export --project-slug <slug> --piece-id <id>`
