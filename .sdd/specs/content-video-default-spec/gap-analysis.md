# Gap Analysis — `content-video-default-spec`

## 1. Resumo da Investigação Atual

- **Suíte base atual**: `101 passed` (100% offline e determinística via `.venv/bin/pytest -q`).
- **Manifesto de integridade (`automation/manifest.sha256`)**: exatamente **29** arquivos rastreados.
- **Verificação de `R$` nos testes existentes**: todas as 6 ocorrências em `tests/` estão exclusivamente em `approx_price_range` de `product_dossier` (`test_content_engine.py`, `test_cli_content.py`, `test_content_store.py`, `test_publishing_engine.py`). **Nenhum teste legado coloca `R$` em texto de overlay de `reels_short`.**
- **Persistência em `_content_store.py`**: a tabela `content_pieces` persiste `payload_json` integralmente; portanto, `production_mode` e `video_spec` adicionados a `enriched_payload` em `ContentProductionEngine.create_content_piece` são persistidos no SQLite (`business.db`) sem necessidade de alterar `_content_store.py`.

---

## 2. Mapa Exato do Delta (`ADDED / MODIFIED / PRESERVED`)

| Arquivo | Classificação | O que muda / permanece |
|---|---|---|
| `automation/core/content_engine.py` | **MODIFIED** | **ADDED**: constantes `VALID_PRODUCTION_MODES`, `DEFAULT_VIDEO_PRODUCTION_MODE = "image_local_edit"`, `DEFAULT_VIDEO_SPEC` (genérico, sem nomes de marca/perfil), padrão regex de preço em vídeo (`R$` / moeda), helper de merge + validação estrita de `video_spec` (sem mutar `DEFAULT_VIDEO_SPEC`) e validação de `production_mode`.<br>**MODIFIED**: `create_content_piece` e `_validate_reels_payload` passam a resolver/persistir `production_mode` e `video_spec` em `reels_short` e bloquear preço/`R$` em overlays/roteiro de vídeo; `register_media_layer` (`final_video`) exige `scene_image` aprovada em `image_local_edit` (dispensando `scene_clip` obrigatório, mas verificando SHA-256 se houver) e mantém exigência de `scene_clip` aprovado em `flow_clips_local_edit`; `export_piece` expõe `production_mode` e `video_spec` no JSON e no Markdown.<br>**PRESERVED**: `save_product_dossier`, `carousel`, `threads_post`, máquina de estados `draft -> approved \| rejected`, FinOps (`max_retries_per_scene`, `unblock_scene`), verificação SHA-256 em disco e contratos públicos existentes. |
| `automation/skills/pp_content_production/SKILL.md` | **MODIFIED** | **ADDED**: documentação dos 2 modos (`image_local_edit` padrão com custo zero de Flow vs. `flow_clips_local_edit` opcional), resumo estruturado de `DEFAULT_VIDEO_SPEC` e nota explícita de que todo parâmetro é genérico e editável por peça/projeto.<br>**PRESERVED**: tríade profissional, rubrica de conversão e lista de comandos CLI padronizados. |
| `README.md` | **MODIFIED** | **ADDED**: seção acessível para operadores não técnicos explicando o fluxo de vídeo (`image_local_edit` vs. `flow_clips_local_edit`), parâmetros padronizados, exemplos curtos de pedidos/ajustes no chat e lembrete de ressincronizar `pp_content_production` em `~/workspace/custom-skills/` e rodar `verify-integrity` na VM.<br>**PRESERVED**: todas as seções existentes de instalação, modos de início e rotina ideal. |
| `tests/test_content_engine.py` | **MODIFIED** | **ADDED**: novos testes unitários cobrindo `DEFAULT_VIDEO_SPEC` (imutabilidade do padrão global), os 2 modos de `production_mode`, rejeição de modo inválido, sobrescrita parcial válida e rejeição de violações das travas obrigatórias (preço/`R$` no vídeo, `lateral_slide`, ausência de `#publi` na primeira tela, ausência do selo IA/publicidade, fundo na legenda de acessibilidade, `lofi_volume_ratio` fora da faixa) e exportação JSON/MD.<br>**PRESERVED**: todos os testes existentes (inclusive `test_finops_retries_unblock_3_layers_sha256_and_export`). |
| `tests/test_cli_content.py` | **MODIFIED** | **ADDED**: teste CLI de `reels_short` validando persistência/exportação de `production_mode` e `video_spec` (opcional ou integrado ao fluxo E2E).<br>**PRESERVED**: testes existentes de `--help` e gate `verify-integrity`. |
| `tests/test_quality_gates.py` | **PRESERVED** | Já valida `ast` (zero imports externos em `automation/core/`) e zero placeholders sob `automation/`. Nenhuma edição necessária. |
| `tests/test_skills_conformity.py` | **PRESERVED** | Já valida `skill.yaml`, `SKILL.md` e exclusividade de `include_in_prompt: true` em `pp_orchestrator`. Nenhuma edição necessária. |
| `automation/manifest.sha256` | **MODIFIED** (na implementação) | Regenerado via `build-manifest` mantendo exatamente **29** arquivos rastreados (nenhum arquivo novo sob `automation/`). |
| Demais módulos (`contracts.py`, `config.py`, `security_guard.py`, `state_store.py`, `_content_store.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, `analytics_engine.py`, `_publishing_store.py`, `publishing_engine.py`, `pp_orchestrator/SKILL.md`, `AGENTS.md`) | **PRESERVED** | Intactos conforme restrições obrigatórias. |

---

## 3. Mapeamento Requisito -> Ativo e Lacunas

| Requisito | Ativo Alvo | Status / Lacuna |
|---|---|---|
| **Req 1**: Modos `image_local_edit` (default) e `flow_clips_local_edit` | `content_engine.py` | **Missing**: hoje `reels_short` não possui campo `production_mode` nem distinção de exigência entre `image_local_edit` e `flow_clips_local_edit` na Camada 3. |
| **Req 2**: `DEFAULT_VIDEO_SPEC` + sobrescrita parcial validada + JSON/MD | `content_engine.py` | **Missing**: não existe `DEFAULT_VIDEO_SPEC`, merge sem mutação, validação de travas nem exposição explícita no Markdown de `export_piece`. |
| **Req 3**: Fidelidade do produto e proibição de preço (`R$`) no vídeo | `content_engine.py` | **Missing**: `approx_price_range` já é validado no dossiê, mas overlays/roteiro de `reels_short` ainda não bloqueiam preço/`R$` nem `allow_price_in_video`. |
| **Req 4**: Roteiro herói leve e narração frase a frase medida | `content_engine.py` | **Missing**: há validação dos 6 blocos e PPM, mas faltam os parâmetros padrão de estrutura/narração frase a frase em `DEFAULT_VIDEO_SPEC`. |
| **Req 5**: Zoom estratégico, sem deslize lateral e duração > fala | `content_engine.py` | **Missing**: falta trava explícita proibindo `lateral_slide` e especificando zoom moderado em alta resolução + folga pós-narração. |
| **Req 6**: Overlays minimalistas, `#publi` na 1ª tela e selo IA | `content_engine.py` | **Missing**: hoje exige-se `conar_ai_disclosure` em texto livre, mas faltam travas estruturadas para `#publi` na primeira tela e selo discreto de IA/publicidade. |
| **Req 7**: Legenda de acessibilidade sem fundo e lo-fi `0.5` | `content_engine.py` | **Missing**: falta validação de legenda sem cor de fundo e faixa válida de `lofi_volume_ratio` (`0.0 < ratio <= 1.0`, padrão `0.5`). |
| **Req 8**: Alinhamento de `pp_content_production/SKILL.md` e `README.md` | `SKILL.md`, `README.md` | **Missing**: ambos ainda descrevem apenas o fluxo antigo de 3 camadas sem os 2 modos e sem os padrões de vídeo editáveis. |
| **Req 9**: Stdlib-only, 29 arquivos no manifesto, 101 testes verdes | `test_quality_gates.py`, `manifest.sha256` | **Constraint**: exige atenção especial em `register_media_layer` (`final_video`) para não quebrar `test_finops_retries_unblock_3_layers_sha256_and_export`. |

---

## 4. Análise de Compatibilidade com os 101 Testes Existentes

1. **Risco identificado em `test_finops_retries_unblock_3_layers_sha256_and_export` (`tests/test_content_engine.py`)**:
   - Esse teste cria um `reels_short` **sem** passar `production_mode` (logo assumirá o default `image_local_edit`), aprova `scene_image` (Camada 1), depois registra e aprova `scene_clip` (Camada 2) e por fim registra `final_video` (Camada 3).
   - **Mitigação**: em `image_local_edit`, a Camada 3 (`final_video`) deve exigir `scene_image` aprovada (e intacta em SHA-256) para cada cena, e verificar o SHA-256 de `scene_clip` aprovados **caso existam**, sem exigir `scene_clip` obrigatório. Já em `flow_clips_local_edit`, mantém-se a exigência obrigatória de `scene_clip` aprovado por cena. Assim, o teste legado continua 100% verde e o novo modo padrão funciona sem clipes do Flow.
2. **Risco identificado em overlays/roteiros legados**:
   - Confirmado via `grep`: nenhum teste legado usa `R$` ou termos de preço em overlays/roteiro de `reels_short`.
   - Os testes legados usam `_valid_reels_payload()` sem `video_spec`; portanto, aplicar `DEFAULT_VIDEO_SPEC` automaticamente com valores padrão válidos garante zero quebra nos testes existentes.

---

## 5. Opções de Implementação e Trade-offs

- **Opção A — Estender `content_engine.py` diretamente (Recomendada)**
  - *Descrição*: Adicionar `DEFAULT_VIDEO_SPEC`, constantes de modo e funções puras de merge/validação dentro de `automation/core/content_engine.py`, mantendo `_content_store.py` e `contracts.py` intactos.
  - *Prós*: Mantém `manifest.sha256` em exatamente **29 arquivos** (restrição obrigatória), zero risco de quebra de interface e coesão total com `ContentProductionEngine`.
  - *Contras*: Aumenta ligeiramente o tamanho de `content_engine.py` (mitigável com helpers pequenos e claros).
- **Opção B — Criar novo módulo `automation/core/_video_spec.py`**
  - *Trade-off*: **Inviável** pelas regras estruturais obrigatórias (proibido criar novos arquivos sob `automation/`, devendo manter 29 arquivos no manifesto).
- **Opção C — Abordagem Híbrida**
  - *Trade-off*: Mesma restrição da Opção B quanto a novos arquivos sob `automation/`.

---

## 6. Esforço, Risco e Recomendações para o Design

- **Esforço estimado**: **S** (1–2 dias; extensão direta de módulo existente com lógica determinística em Python Standard Library).
- **Risco**: **Low** (padrões já estabelecidos, zero dependências externas, nenhum conflito de `R$` nos 101 testes e estratégia clara de compatibilidade para a Camada 3).
- **Recomendações para `design.md`**:
  1. Adotar a **Opção A** definindo estrutura exata de `DEFAULT_VIDEO_SPEC` (usando `copy.deepcopy` a cada criação de peça para evitar mutação do padrão global).
  2. Definir explicitamente as travas não sobrescrevíveis (`allow_price_in_video=False`, `lateral_slide_enabled=False`, `require_publi_first_screen=True`, `require_ai_disclosure_badge=True`, `subtitle_bg_enabled=False`, `0.0 < lofi_volume_ratio <= 1.0`).
  3. Detalhar o comportamento da Camada 3 (`final_video`) para `image_local_edit` vs. `flow_clips_local_edit` preservando a retrocompatibilidade com `test_finops_retries_unblock_3_layers_sha256_and_export`.
  4. Definir o formato da seção de `video_spec` e `production_mode` na exportação JSON e Markdown (`export_piece`).
