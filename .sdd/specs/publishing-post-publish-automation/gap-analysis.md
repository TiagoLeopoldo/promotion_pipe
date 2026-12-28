# Análise de Gap — `publishing-post-publish-automation`

## 1. Resumo da Investigação do Estado Atual

A inspeção direta do código-fonte e da suíte de testes (`107 passed in 13.40s` via `.venv/bin/pytest -q`) confirma que a arquitetura em dois planos (`automation/` imutável com 29 arquivos em `automation/manifest.sha256` e `workspaces/<project_slug>/`) está madura e pronta para receber a evolução incremental (*delta spec*) sem alterações estruturais ou migrações de banco.

### Inventário de Ativos Inspecionados
- **`automation/core/content_engine.py`** (831 linhas): valida `reels_short` em `_validate_reels_payload` e `create_content_piece`, e exige `final_video` aprovado + SHA-256 em `transition_piece(..., "approved")`. Atualmente não inspeciona CTAs de comentário por palavra-chave nem valida contrato de automação DM.
- **`automation/core/publishing_engine.py`** (670 linhas): orquestra `schedule_publication`, `generate_publish_plan`, `confirm_publication` e `export_publishing_calendar`. Atualmente `generate_publish_plan` gera `command_hint` para `instagram` sem instruções pós-publicação (rótulo nativo de IA e ativação de automação no Reel), `confirm_publication` aceita `evidence` genérico sem sub-estados pós-publicação nem alertas, e `export_publishing_calendar` exporta `calendar.json` e `calendar.md` sem colunas/campos de sub-estados e alertas.
- **`automation/core/_publishing_store.py`** (349 linhas): persiste `publishing_queue` em `business.db` com colunas `plan_json TEXT` e `evidence_json TEXT`, serializando e desserializando dicionários JSON arbitrários via `json.dumps`/`json.loads`.
- **`automation/core/cli.py`** (977 linhas): expõe `publish-schedule`, `publish-plan`, `publish-confirm`, `publish-reschedule`, `publish-cancel` e `publish-export`.
- **`automation/skills/pp_content_production/SKILL.md`** (36 linhas) e **`automation/skills/pp_publishing/SKILL.md`** (16 linhas): documentam os fluxos atuais sem o contrato condicional de automação, sem o checklist pós-publicação do Instagram e sem os sub-estados do `publish-confirm`.
- **`README.md`** (119 linhas): já possui linguagem acessível para usuários não técnicos e lembrete de ressincronização de `pp_content_production`, mas ainda não cobre automação gratuita pós-publicação, verificação do rótulo nativo de IA no app, alertas sem perda do `published` nem ressincronização explícita de `pp_publishing`.

---

## 2. Mapa Delta Exato (`ADDED` / `MODIFIED` / `PRESERVED`)

### ADDED (Novas Capacidades)
1. **Validador condicional de contrato de automação comentário → DM (`reels_short`)**:
   - Detecção determinística de CTA de comentário por palavra-chave (promessa de envio de link via DM ao comentar uma palavra) vs. CTA direto para bio/página de links (`not_applicable`).
   - Validação de campos obrigatórios quando aplicável: palavra-chave não vazia, link de destino `https://` válido, mensagem de DM identificando publicidade de afiliado, provedor (`manychat_free` padrão) e modo de ativação (`post_publish_specific_reel` padrão).
2. **Trava determinística para modo `pre_publish` pago**:
   - Exigência simultânea de flag explícita e confirmação explícita do operador para permitir `pre_publish`; bloqueio determinístico na ausência de qualquer uma das duas travas. Proibição de assinatura, pagamento ou sugestão automática de upgrade.
3. **Checklist/Instruções pós-publicação determinísticas no `publish-plan` (`instagram` + `reels_short`)**:
   - Passos obrigatórios para verificação do rótulo nativo de IA do Instagram logo após publicar (conferir -> tentar adicionar via edição -> alertar operador com caminho no app se indisponível, **sem republicar o vídeo**).
   - Passos de vinculação da automação gratuita ao Reel específico recém-publicado e teste de gatilho quando aplicável.
4. **Sub-estados independentes pós-publicação e alertas estruturados**:
   - `automation_status` (`active_verified`, `pending_manual_action`, `not_applicable`) e `native_ai_label_status` (`present`, `added_via_edit`, `pending_manual_app`, `not_applicable`) independentes do status principal `published`.
   - Emissão de alertas estruturados no retorno da CLI, no `audit_log` e nas exportações `calendar.json` / `calendar.md` sempre que houver pendência (`pending_manual_action` ou `pending_manual_app`), sem nunca falhar, reverter ou apagar o registro `published`.

### MODIFIED (Arquivos Alterados no Escopo)
- `automation/core/content_engine.py`: validação condicional do contrato de automação na criação/aprovação de `reels_short` e trava de `pre_publish`.
- `automation/core/publishing_engine.py`: verificação de contrato no agendamento (`schedule_publication`), instruções pós-publicação no `generate_publish_plan`, sub-estados + alertas no `confirm_publication`, e exposição de sub-estados/alertas em `export_publishing_calendar`.
- `automation/core/cli.py`: suporte opcional aos sub-estados/flags no `publish-confirm` (retrocompatível com chamadas existentes que passam apenas `--evidence-json`).
- `automation/skills/pp_content_production/SKILL.md`: documentação da regra condicional de contrato de automação e padrão `manychat_free` + `post_publish_specific_reel`.
- `automation/skills/pp_publishing/SKILL.md`: documentação do checklist pós-publicação do Instagram, sub-estados independentes do `publish-confirm` e trava contra plano pago automático.
- `README.md`: explicação acessível para não técnicos (plano gratuito pós-publicação, rótulo nativo de IA sem republicar, alertas sem perda do `published` e ressincronização de `pp_content_production` + `pp_publishing` na VM com `verify-integrity`).
- `automation/manifest.sha256`: regenerado na implementação mantendo exatamente **29** arquivos.
- Suíte de testes (`tests/test_content_engine.py`, `tests/test_cli_content.py`, `tests/test_publishing_engine.py`, `tests/test_cli_publishing.py`): novos testes do delta e ajuste de compatibilidade do caso existente identificado abaixo.

### PRESERVED (Intactos)
- Specs históricas homologadas: `.sdd/specs/content-production-pipeline/`, `.sdd/specs/scheduling-and-publishing/`, `.sdd/specs/content-video-default-spec/`.
- Módulos core fora do escopo: `contracts.py`, `config.py`, `security_guard.py`, `state_store.py`, `_content_store.py`, `_publishing_store.py`, `strategy_engine.py`, `media_inspect.py`, `infra_channels_engine.py`, `analytics_engine.py`.
- Documentação e conformidade: `automation/skills/pp_orchestrator/SKILL.md`, `AGENTS.md`, `tests/test_quality_gates.py`, `tests/test_skills_conformity.py`.

---

## 3. Análise de Compatibilidade de `_publishing_store.py` e `business.db`

- **Verificação realizada**: Em `automation/core/_publishing_store.py`, a tabela `publishing_queue` armazena `plan_json TEXT` e `evidence_json TEXT`. Os métodos `mark_planned` e `confirm_queue_item` gravam dicionários JSON arbitrários, e `_row_to_dict` reconstrói `item["plan"]` e `item["evidence"]` diretamente via `json.loads`.
- **Conclusão**: `plan_json` e `evidence_json` **já comportam integralmente** as instruções pós-publicação (em `plan`), os sub-estados `automation_status` e `native_ai_label_status` e os metadados de alerta (em `evidence`), **sem necessidade de alterar `_publishing_store.py` nem migrar o schema do `business.db`**.

---

## 4. Auditoria de Risco de Regressão nos 107 Testes Existentes

A busca em `tests/` por todos os testes que criam ou aprovam `reels_short` mostrou:
- **`tests/test_content_engine.py`** (`_valid_reels_payload`, linha 204): usa `"verdict_cta": "Vale pelo equilíbrio; veja os links na bio."` (CTA de bio -> `not_applicable`, **zero impacto**).
- **`tests/test_publishing_engine.py`** (`_create_approved_reels`, linha 252): usa `"verdict_cta": "Vale pelo equilíbrio; veja os links na bio."` (CTA de bio -> `not_applicable`, **zero impacto**).
- **`tests/test_cli_content.py`** (`test_cli_reels_short_video_spec_and_export`, linhas 343 e 355):
  - `narrative_blocks.verdict_cta`: `"Nota nove; comente cadeira para receber o link."`
  - `caption.text`: `"Review real da Ergo X1.\nComente cadeira.\n#publi"`
  - **Risco identificado**: Este único teste existente cria e aprova um `reels_short` com CTA de comentário por palavra-chave **sem** contrato de automação. Ao ativar a validação condicional obrigatória, esse teste falhará se não for tratado.
- **Estratégia de compatibilidade**:
  - Na fase de design/implementação, definir explicitamente se `test_cli_reels_short_video_spec_and_export` será atualizado para incluir o contrato de automação válido (ou usar CTA de bio para manter o foco em `video_spec`), acompanhado de novos testes dedicados que validem: (a) bloqueio sem contrato quando há CTA de palavra-chave, (b) aprovação sem contrato quando o CTA é apenas bio/link direto, e (c) retrocompatibilidade de `publish-confirm` quando sub-estados não são informados.

---

## 5. Mapa Requisito → Ativo e Lacunas

| Requisito | Ativo Alvo | Estado Atual | Lacuna / Restrição |
| :--- | :--- | :--- | :--- |
| Req 1 (Contrato condicional DM) | `content_engine.py`, `publishing_engine.py` | Inexistente | **Missing**: detector determinístico de CTA por palavra-chave e validador de contrato (`keyword`, `target_url`, `dm_message`, `provider`, `activation_mode`). |
| Req 2 (`manychat_free` vs `pre_publish`) | `content_engine.py`, `publishing_engine.py`, `cli.py` | Inexistente | **Missing**: trava dupla (`flag` + confirmação explícita do operador) bloqueando `pre_publish` pago. |
| Req 3 (Instruções pós-publicação `publish-plan`) | `publishing_engine.py` | Parcial (`command_hint` apenas) | **Missing**: bloco `post_publish_instructions` no `plan` de `reels_short` + `instagram` (rótulo IA sem republicar + automação no Reel publicado). |
| Req 4 (Sub-estados + alertas `publish-confirm`) | `publishing_engine.py`, `cli.py` | Parcial (`evidence` livre) | **Missing**: validação/normalização de `automation_status` e `native_ai_label_status`, emissão de alertas no retorno CLI, `audit_log` e `calendar.json`/`calendar.md`. **Preserved**: `_publishing_store.py` já suporta via `evidence_json`. |
| Req 5 (Skills e `README.md` genéricos) | `pp_content_production/SKILL.md`, `pp_publishing/SKILL.md`, `README.md` | Desatualizado | **Missing**: documentação genérica do fluxo pós-publicação gratuito, rótulo de IA, sub-estados e ressincronização na VM. |
| Req 6 (Stdlib, 29 arquivos, 0 regressão) | `automation/manifest.sha256`, `tests/` | Verde (`107 passed`) | **Constraint**: zero novos arquivos em `automation/`; ajustar `test_cli_reels_short_video_spec_and_export` e regenerar manifesto. |

---

## 6. Opções de Implementação e Trade-offs

### Opção A: Estender os motores existentes (`content_engine.py`, `publishing_engine.py`, `cli.py`) sem novos arquivos
- **Descrição**: Adicionar funções auxiliares puras e validações diretamente em `content_engine.py` e `publishing_engine.py`, mantendo `_publishing_store.py` e todos os outros módulos intactos.
- **Prós**: Respeita a restrição obrigatória de **não criar novos arquivos sob `automation/`** (mantendo `manifest.sha256` em 29 arquivos), zero alteração de schema SQLite, mínimo impacto em imports.
- **Contras**: Aumenta levemente o tamanho de `content_engine.py` (831 linhas) e `publishing_engine.py` (670 linhas), exigindo funções auxiliares bem isoladas.

### Opção B: Criar novo módulo dedicado (ex.: `_automation_contract.py`)
- **Descrição**: Isolar a validação do contrato de automação e pós-publicação em um novo arquivo em `automation/core/`.
- **Prós**: Separação física de módulo.
- **Contras**: **Viola a restrição obrigatória** do escopo de não criar novos arquivos sob `automation/` (alteraria o manifesto de 29 para 30 arquivos). **Descartada**.

### Opção C: Híbrida com novo arquivo apenas de testes e extensão dos motores existentes
- **Descrição**: Igual à Opção A no Plano 1 (`automation/`), mantendo 29 arquivos no manifesto, e concentrando novos testes nos arquivos já existentes (`test_content_engine.py`, `test_publishing_engine.py`, `test_cli_publishing.py`, `test_cli_content.py`).
- **Prós**: Mantém 100% de aderência às regras estruturais e mantém a suíte de testes organizada por módulo.
- **Contras**: Nenhum relevante.

---

## 7. Esforço, Risco e Recomendações para a Fase de Design

- **Esforço estimado**: **S (1–2 dias)** — extensão direta de padrões já estabelecidos em `content_engine.py` e `publishing_engine.py`, sem migração de banco ou dependências externas.
- **Risco técnico**: **Baixo** — único ponto de atenção é calibrar a heurística determinística de detecção de CTA por palavra-chave para evitar falsos positivos em CTAs de bio e tratar o caso existente em `tests/test_cli_content.py`.
- **Recomendações para `design.md`**:
  1. Adotar a **Opção A / C** (extensão dos motores existentes, zero novos arquivos em `automation/`, `_publishing_store.py` intacto).
  2. Definir na fase de design o esquema exato do objeto `comment_automation` no `payload` de `reels_short` e a regra determinística de detecção de CTA de palavra-chave.
  3. Definir como `publish-confirm` aceita `automation_status` e `native_ai_label_status` (tanto via flags CLI opcionais quanto dentro de `evidence_json`, com `not_applicable` como fallback seguro quando omitidos em chamadas legadas ou outros canais).
  4. Definir o formato exato dos alertas estruturados (`alerts` / `post_publish_alerts`) no retorno da CLI, no `audit_log` e nos artefatos `calendar.json` e `calendar.md`.
