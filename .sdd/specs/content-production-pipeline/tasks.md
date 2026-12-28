# Implementation Plan — `content-production-pipeline`

- [x] 1. Persistência SQLite confinada e inspeção binária de mídia vertical e vídeo (TDD)
- [x] 1.1 (P) Escrever testes unitários e implementar persistência de conteúdo no banco SQLite do projeto
  - Criar testes isolados em `tmp_path` validando criação de tabelas de dossiês de produto, peças de conteúdo, cenas e camadas de mídia no `business.db`, com fechamento explícito de conexões SQLite e registro em `audit_log`.
  - Implementar o mixin de persistência de conteúdo (`_content_store.py`) herdado por `StateStore`, preservando `resolve_confined_path` e zero regressão nos testes existentes de `state_store.py`.
  - _Requirements: 2.1, 4.2, 5.1, 5.2, 5.3, 6.1, 7.3, 7.4_

- [x] 1.2 (P) Escrever testes binários offline e implementar validação `9:16` e duração de vídeo em stdlib pura
  - Gerar em memória via `struct` (sem `ffprobe`) arquivos mínimos válidos `MP4` (`mvhd` versão `0` e `1`), `MOV` e `WEBM` (EBML `TimestampScale` + `Duration`) em `tmp_path`, além de casos negativos com cabeçalhos corrompidos ou inválidos.
  - Implementar inspeção de proporção vertical `9:16` e parser binário stdlib de duração de vídeo em `media_inspect.py`.
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 7.3, 7.4_

- [x] 2. Portão de pré-condições, coerência de funil e dossiê factual de produto (TDD)
- [x] 2.1 Escrever testes e implementar o portão de `latest_approved` e *message match*
  - Testar bloqueio explícito quando qualquer uma das 4 dimensões (`business_core`, `audience_profile`, `voice_and_compliance`, `brand_identity`) não possuir versão `approved` (garantindo que `draft` e `rejected` nunca sejam consumidos).
  - Testar validação de coerência de funil (*message match*) entre CTA da peça, bio aprovada (`brand_identity`) e URL publicada da Feature 3 via `get_published_endpoint(slug, "cloudflare_pages")`.
  - Implementar o carregamento e validação de pré-condições e coerência de funil no motor de produção de conteúdo.
  - _Requirements: 1.1, 1.2, 1.3, 1.4_

- [x] 2.2 Escrever testes e implementar o cadastro e validação do dossiê factual de produto
  - Testar obrigatoriedade de modelo exato, especificações técnicas verificáveis, características físicas reais, pelo menos 1 limitação honesta + dica prática, bloqueio de promessa de preço fixo e hardening estrito de URL `https://` (`scheme == "https"`, `netloc` não vazio, sem `@`, sem espaços ou `\r`, `\n`, `\t`).
  - Testar bloqueio de criação de roteiro de produto quando não houver `product_dossier` válido cadastrado.
  - Implementar `save_product_dossier` no motor de produção de conteúdo.
  - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [x] 3. Motor de roteiro, legenda, artes modernas, anti-alucinação e FinOps (TDD)
- [x] 3.1 Escrever testes e implementar validação de roteiros, ritmo PT-BR, overlays, legenda e anti-alucinação
  - Testar suporte aos formatos `reels_short` (exigindo os 6 blocos narrativos obrigatórios), `carousel` e `threads_post`.
  - Testar cálculo de PPM com proteção `target_duration_sec > 0`, validação na faixa customizada ou padrão `120–165 PPM`, direção de áudio/trilha, aviso obrigatório CONAR/IA e bloqueio de termos de `audience_profile.cliches_banir`.
  - Testar regras de artes/overlays (`<= 7` palavras por *beat*, paleta WCAG aprovada da Feature 2, *safe zones* `9:16` e separação estrita do prompt de vídeo generativo), validação de legenda por canal (micro-gancho na 1ª linha, SEO, CTA, zero clichês e CONAR) e trava determinística anti-alucinação (`referenced_specs` estritamente contidas no dossiê e âncora física obrigatória por cena).
  - Implementar `create_content_piece` no motor de produção de conteúdo.
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 4.1_

- [x] 3.2 Escrever testes e implementar controle FinOps de retentativas e desbloqueio humano auditado
  - Testar incremento de `retry_count` a cada rejeição de mídia de cena, bloqueio automático ao atingir `max_retries_per_scene` (padrão `2`) e impedimento de novas tentativas enquanto bloqueada.
  - Testar `unblock_scene` exigindo confirmação do operador e motivo obrigatório, definindo `is_blocked = 0` e reiniciando `retry_count = 0` com registro completo no `audit_log`.
  - Implementar controle de retentativas e desbloqueio auditado no motor de produção de conteúdo.
  - _Requirements: 4.2, 4.3_

- [x] 4. Portão de integridade em 3 camadas, máquina de estados e exportação determinística (TDD)
- [x] 4.1 Escrever testes e implementar o portão de integridade em 3 camadas com reverificação de SHA-256
  - Testar Camada 1 (`scene_image`/`overlay_art`) com confinamento de caminho, inspeção `9:16`, SHA-256 em disco e checklist de fidelidade ao produto.
  - Testar Camada 2 (`scene_clip`) exigindo `scene_image` da cena `approved` **e** recomputando seu SHA-256 em disco, além de validar duração do clipe e checklist sem artefatos.
  - Testar Camada 3 (`final_video`) exigindo todas as mídias referenciadas em `approved` com recomputação de SHA-256 em disco, duração total vs. PPM, *safe zones* e aviso CONAR/IA, bloqueando se houver qualquer arquivo adulterado pós-aprovação ou fora do workspace.
  - Implementar `register_media_layer` e `review_media_layer` no motor de produção de conteúdo.
  - _Requirements: 5.1, 5.2, 5.3, 5.4_

- [x] 4.2 Escrever testes e implementar máquina de estados, trava da Feature 6 e exportação determinística
  - Testar transições `draft -> approved | rejected` e `rejected -> draft` (`--reason` obrigatório na rejeição), bloqueio de aprovação de `reels_short` sem Camada 3 íntegra (recomputando SHA-256 em disco) e garantia de que `list_consumable_pieces` exponha exclusivamente peças `approved`.
  - Testar exportação determinística (JSON + Markdown) confinada em `workspaces/<project_slug>/exports/content/`.
  - Implementar `transition_piece`, `list_consumable_pieces` e `export_piece`.
  - _Requirements: 6.1, 6.2, 6.3, 6.4_

- [x] 5. Subcomandos CLI, skill especialista, roteamento e portões finais de qualidade (TDD)
- [x] 5.1 Escrever testes de CLI ponta a ponta e integrar os 7 subcomandos atrás de `verify-integrity`
  - Testar todos os 7 subcomandos (`content-product-save`, `content-piece-create`, `content-media-register`, `content-media-review`, `content-scene-unblock`, `content-piece-transition`, `content-piece-export`) em `tmp_path` com `--root-dir`, validando falha sob `verify-integrity` adulterado e presença de exemplos literais no `--help` para todas as flags JSON e de caminho.
  - Registrar os 7 subcomandos e seus exemplos no parser e `_dispatch` da CLI.
  - _Requirements: 7.1, 7.2, 7.4_

- [x] 5.2 Criar skill `pp_content_production`, atualizar roteamento e validar integridade e suíte completa
  - Criar `automation/skills/pp_content_production/skill.yaml` (`name: pp_content_production`, `category: "Work and knowledge"`, `include_in_prompt: false`) e `SKILL.md` com a tríade profissional, rubrica de conversão ponta a ponta e comandos padronizados da CLI.
  - Atualizar minimamente `automation/skills/pp_orchestrator/SKILL.md` adicionando o roteamento para `pp_content_production` após `validate-skill-access`.
  - Regenerar `automation/manifest.sha256` (`build-manifest` com 25 entradas esperadas), validar `verify-integrity` e executar `pytest` completo garantindo regressão zero nos 84 testes existentes, teste `ast` stdlib verde e zero placeholders em `automation/`.
  - _Requirements: 7.3, 7.4, 8.1, 8.2, 8.3_
