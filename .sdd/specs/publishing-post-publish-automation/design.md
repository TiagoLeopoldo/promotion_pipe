# Documento de Design — `publishing-post-publish-automation`

## Visão Geral
**Propósito**: Esta especificação incremental (*delta spec*) adiciona validação condicional de contrato de automação comentário → DM para `reels_short`, trava determinística contra modo `pre_publish` pago sem autorização dupla, instruções pós-publicação determinísticas no `publish-plan` do Instagram (incluindo verificação do rótulo nativo de IA sem republicar) e registro de sub-estados independentes com alertas estruturados no `publish-confirm` e nas exportações.
**Usuários**: Operadores de qualquer projeto no `promotion_pipe` via CLI ou via skills `pp_content_production` e `pp_publishing` no Meta Muse, além de usuários não técnicos que consultam o `README.md`.
**Impacto**: Estende exclusivamente `automation/core/content_engine.py`, `automation/core/publishing_engine.py`, `automation/core/cli.py`, `automation/skills/pp_content_production/SKILL.md`, `automation/skills/pp_publishing/SKILL.md`, `README.md` e a suíte de testes (`tests/`), mantendo intactos `_publishing_store.py`, `_content_store.py`, `business.db`, as specs históricas homologadas e o total de **29** arquivos em `automation/manifest.sha256`.

### Objetivos
- Exigir contrato `comment_automation` válido apenas quando `reels_short` prometer envio de link/DM por comentário com palavra-chave (ou quando fornecido explicitamente), tratando CTAs diretos para bio/página de links como `not_applicable`.
- Garantir `manychat_free` + `post_publish_specific_reel` como padrão obrigatório e bloquear `pre_publish` pago sem provedor pago + flag explícita + confirmação explícita do operador.
- Incluir `post_publish_instructions` determinísticas em todo `publish-plan` de `reels_short` no canal `instagram`.
- Registrar `automation_status`, `native_ai_label_status` e `alerts` estruturados no `publish-confirm`, `audit_log`, `calendar.json` e `calendar.md`, preservando sempre o status principal `published`.

### Não Objetivos
- Criar novos arquivos sob `automation/` ou alterar `_publishing_store.py`, `_content_store.py`, `contracts.py`, `state_store.py` ou o schema de `business.db`.
- Adicionar dependências externas fora da Python 3.12 Standard Library.
- Integrar diretamente APIs pagas do ManyChat ou efetuar qualquer assinatura/pagamento.

---

## Requisitos Rastreáveis

| Requisito | Resumo | Componentes | Interfaces | Fluxos |
|---|---|---|---|---|
| 1.1–1.4 | Detecção condicional de CTA por palavra-chave e validação de `comment_automation` | `ContentProductionEngine`, `PublishingEngine` | `_detect_keyword_dm_cta`, `_validate_comment_automation_contract` | Criação, Aprovação e Agendamento |
| 2.1–2.4 | Padrão `manychat_free` + `post_publish_specific_reel` e trava dupla para `pre_publish` pago | `ContentProductionEngine`, `PublishingEngine`, `CLI` | `_validate_comment_automation_contract`, `generate_publish_plan` | Criação e Planejamento |
| 3.1–3.3 | `post_publish_instructions` no `publish-plan` para `instagram` + `reels_short` | `PublishingEngine` | `_build_post_publish_instructions`, `generate_publish_plan` | Planejamento Pós-Publicação |
| 4.1–4.4 | Sub-estados independentes, fallback seguro, conflito CLI/JSON e `alerts` | `PublishingEngine`, `CLI` | `confirm_publication`, `export_publishing_calendar` | Confirmação e Exportação |
| 5.1–5.4 | Alinhamento genérico de `pp_content_production`, `pp_publishing` e `README.md` | `SKILL.md`, `README.md` | Documentação operacional | — |
| 6.1–6.3 | Stdlib-only, 29 arquivos no manifesto, módulos intactos e zero regressão | `tests/`, `manifest.sha256` | `test_quality_gates.py`, `build-manifest` | — |

---

## Arquitetura

### Análise da Arquitetura Existente
`ContentProductionEngine` (`automation/core/content_engine.py`) valida `reels_short` e persiste `payload_json` via `ContentStoreMixin` (`_content_store.py`). `PublishingEngine` (`automation/core/publishing_engine.py`) consome peças `approved`, gera planos `sensitive_write` e confirma publicações via `PublishingStore` (`_publishing_store.py`), que já armazena `plan_json` e `evidence_json` como texto JSON livre em `business.db`.

### Padrão Arquitetural e Mapa de Fronteiras

```mermaid
flowchart LR
    CLI[CLI publish_confirm e publish_plan] --> Content[ContentProductionEngine]
    CLI --> Pub[PublishingEngine]
    Content --> ContractGate[Validador comment_automation e trava pre_publish]
    ContractGate --> ContentStore[ContentStoreMixin intacto]
    Pub --> Revalidate[Revalidacao de contrato no agendamento]
    Pub --> PlanInstr[Gerador post_publish_instructions]
    Pub --> ConfirmAlerts[Subestados e alerts no confirm]
    Pub --> PubStore[PublishingStore intacto]
    Pub --> Calendar[Exportacao calendar json e md]
```

**Integração Arquitetural**:
- **Padrão selecionado**: Opção A / C — extensão direta de `content_engine.py`, `publishing_engine.py` e `cli.py`, mantendo `_publishing_store.py` e `_content_store.py` intactos.
- **Fronteiras de domínio**: Validação do contrato `comment_automation` pertence a `content_engine.py` com helper compartilhado/reutilizado em `publishing_engine.py` para revalidação no `schedule_publication`; orquestração pós-publicação (`post_publish_instructions`, sub-estados e `alerts`) pertence a `publishing_engine.py`; exposição de flags pertence a `cli.py`.
- **Conformidade com Steering**: 100% Python 3.12 Standard Library (`re`, `urllib.parse`), zero placeholders, 29 arquivos em `automation/manifest.sha256`, conteúdo genérico sem nomes de contas ou preços fixos.

### Stack Tecnológica

| Camada | Escolha / Versão | Papel na Feature | Notas |
|---|---|---|---|
| Core Engine | Python 3.12 Stdlib (`re`, `urllib.parse`) | Detecção de CTA, validação de URL `https://` e regras de sub-estados | Zero imports externos |
| Persistência | SQLite via `_content_store.py` e `_publishing_store.py` (intactos) | Persiste `comment_automation` em `payload_json`, `post_publish_instructions` em `plan_json` e sub-estados/`alerts` em `evidence_json` | Zero migração de schema |
| CLI | `argparse` em `automation/core/cli.py` | Flags opcionais em `publish-plan` e `publish-confirm` | Retrocompatível |
| Skills e Docs | Markdown (`SKILL.md`, `README.md`) | Documentação genérica para operador e usuário não técnico | Sem marcas/contas fixas |

---

## Fluxos do Sistema

```mermaid
flowchart TD
    A[create_content_piece reels_short] --> B[Avaliar narrative_blocks caption overlays]
    B --> C{CTA promete link via comentario ou comment_automation presente}
    C -- Nao --> D[Contrato not_applicable]
    C -- Sim --> E[Validar keyword target_url https dm_message provider activation_mode]
    E --> F{pre_publish pago sem provedor pago ou sem trava dupla}
    F -- Sim --> ERR1[ValidationError deterministico]
    F -- Nao --> G[Persistir em payload_json]

    H[publish_plan instagram reels_short] --> I{activation_mode pre_publish}
    I -- Sim sem trava dupla CLI --> ERR2[ValidationError deterministico]
    I -- Nao --> J[Gerar plan com post_publish_instructions]

    K[publish_confirm] --> L{Conflito flag CLI vs evidence_json}
    L -- Sim --> ERR3[ValidationError]
    L -- Nao --> M[Resolver subestados com fallback seguro]
    M --> N[Gerar alerts se houver pendencia]
    N --> O[Manter status published e gravar evidence_json e audit_log]
```

---

## Componentes e Interfaces

### Core / `ContentProductionEngine` (`automation/core/content_engine.py`)

| Campo | Detalhe |
|---|---|
| Intenção | Validar condicionalmente o contrato `comment_automation` em `reels_short` na criação e transição para `approved` |
| Requisitos | 1.1, 1.2, 1.3, 1.4, 2.1, 2.2, 2.3, 2.4 |

**Contratos**: Service [x] / State [x]

##### Interfaces e Funções Auxiliares
- `DEFAULT_AUTOMATION_PROVIDER = "manychat_free"`
- `DEFAULT_AUTOMATION_ACTIVATION_MODE = "post_publish_specific_reel"`
- `VALID_AUTOMATION_ACTIVATION_MODES = ("post_publish_specific_reel", "pre_publish")`
- `AFFILIATE_DISCLOSURE_MARKERS = ("#publi", "publicidade", "link de afiliado", "afiliado", "parceria paga")`
- `detect_keyword_dm_cta(payload: dict[str, Any]) -> bool`:
  - Avalia textos de `narrative_blocks` (todos os blocos), `caption.text` (ou `caption` str) e `overlays[i]["text"]`.
  - Retorna `True` apenas quando houver combinação determinística de chamada para comentar (ex.: `comente`, `digite`, `escreva`, `mande nos comentários`) associada à promessa de envio de link/DM (ex.: `link`, `dm`, `direct`, `no seu direct`, `te envio`, `receber o link`, `mando o link`).
  - CTAs genéricos de engajamento (ex.: `"comente o que achou"`, `"deixe sua opinião nos comentários"`) sem promessa de link/DM retornam `False`.
- `validate_comment_automation_contract(payload: dict[str, Any]) -> dict[str, Any] | None`:
  - Se `payload.get("comment_automation") is None`:
    - Se `detect_keyword_dm_cta(payload)` for `True`: lança `ValidationError` exigindo contrato `comment_automation`.
    - Se `False`: retorna `None` (tratado como `not_applicable`).
  - Quando `comment_automation` for fornecido explicitamente (mesmo sem CTA detectado) ou exigido:
    - Exige `dict` válido.
    - `keyword`: string não vazia após `strip()`.
    - `target_url`: string validada via `urllib.parse.urlparse` com `scheme == "https"` e `netloc` não vazio.
    - `dm_message`: string não vazia contendo ao menos um marcador de `AFFILIATE_DISCLOSURE_MARKERS` (case-insensitive).
    - `provider`: string não vazia após `strip()`, padrão `"manychat_free"`.
    - `activation_mode`: padrão `"post_publish_specific_reel"`, aceita `"post_publish_specific_reel"` ou `"pre_publish"`.
    - Trava dupla `pre_publish`:
      - Se `activation_mode == "pre_publish"` e `provider == "manychat_free"`: lança `ValidationError` (limitação do plano gratuito).
      - Se `activation_mode == "pre_publish"` e `provider != "manychat_free"`: exige `allow_paid_pre_publish is True` **e** `operator_confirmed_paid_plan is True`; caso contrário lança `ValidationError`.
    - Retorna contrato normalizado com os campos canônicos.
- Integração em `create_content_piece` e `transition_piece(..., "approved")`:
  - Em `create_content_piece` para `reels_short`, executa `validate_comment_automation_contract` e persiste o resultado normalizado em `enriched_payload["comment_automation"]` quando aplicável.
  - Em `transition_piece` para `approved` em `reels_short`, revalida `validate_comment_automation_contract(piece["payload"])` antes de aprovar.

---

### Core / `PublishingEngine` (`automation/core/publishing_engine.py`)

| Campo | Detalhe |
|---|---|
| Intenção | Revalidar contrato no agendamento, emitir instruções pós-publicação no plano e registrar sub-estados + alertas na confirmação e exportação |
| Requisitos | 1.1, 1.4, 2.2, 2.3, 3.1, 3.2, 3.3, 4.1, 4.2, 4.3, 4.4 |

**Contratos**: Service [x] / State [x]

##### Interfaces e Contratos
- Constantes:
  - `VALID_AUTOMATION_STATUSES = ("active_verified", "pending_manual_action", "not_applicable")`
  - `VALID_NATIVE_AI_LABEL_STATUSES = ("present", "added_via_edit", "pending_manual_app", "not_applicable")`
- `schedule_publication(...)`:
  - Para `piece["content_format"] == "reels_short"`, chama `validate_comment_automation_contract(piece["payload"])` antes de criar o item na fila, bloqueando peças legadas ou inconsistentes com CTA de palavra-chave sem contrato válido.
- `generate_publish_plan(..., allow_paid_pre_publish: bool = False, operator_confirmed_paid_plan: bool = False)`:
  - Se `piece["content_format"] == "reels_short"` e `comment_automation` tiver `activation_mode == "pre_publish"`, exige também `allow_paid_pre_publish is True` e `operator_confirmed_paid_plan is True` (além das travas do contrato), lançando `ValidationError` se ausentes.
  - Quando `channel == "instagram"` e `piece["content_format"] == "reels_short"`, anexa `plan["post_publish_instructions"]`:
    - `native_ai_label_check`:
      - `action`: `"verify_and_ensure_native_ai_label"`
      - `republish_allowed`: `False`
      - `steps`: passos ordenados cobrindo (1) conferir imediatamente após publicar se o rótulo nativo de IA apareceu, (2) tentar adicionar via edição do post se a opção estiver disponível, (3) caso indisponível, alertar imediatamente o operador com o caminho no aplicativo, sem republicar o vídeo.
    - `comment_automation_activation`:
      - Se `comment_automation` aplicável: `status: "required"`, `provider`, `activation_mode`, `keyword`, `steps` ordenados (vincular automação gratuita ao Reel específico recém-publicado, testar gatilho da `keyword`, reportar estado com evidência).
      - Se não aplicável: `status: "not_applicable"`.
- `confirm_publication(..., automation_status: str | None = None, native_ai_label_status: str | None = None)`:
  - Valida valores permitidos de `automation_status` e `native_ai_label_status` quando informados via parâmetro ou dentro de `evidence`.
  - Detecta conflito: se um campo for informado simultaneamente via parâmetro/flag CLI e dentro de `evidence` com valores diferentes, lança `ValidationError`.
  - Fallback determinístico quando omitidos e `status == "published"`:
    - Se `item["channel"] == "instagram"` e `item["content_format"] == "reels_short"`:
      - `native_ai_label_status` assume `"pending_manual_app"`.
      - `automation_status` assume `"pending_manual_action"` se a peça possuir `comment_automation` aplicável, ou `"not_applicable"` caso contrário.
    - Para outros canais/formatos: ambos assumem `"not_applicable"`.
  - Geração de `alerts`:
    - Lista estruturada de objetos `{ "code": str, "severity": "warning", "message": str, "action_required": str }`:
      - `POST_PUBLISH_AUTOMATION_PENDING` quando `automation_status == "pending_manual_action"`.
      - `POST_PUBLISH_NATIVE_AI_LABEL_PENDING` quando `native_ai_label_status == "pending_manual_app"`.
  - Persistência sem perda de estado:
    - Grava `automation_status`, `native_ai_label_status` e `alerts` dentro de `evidence` (`evidence_json` via `pub_store.confirm_queue_item`), mantendo `status == "published"`.
    - Registra `automation_status`, `native_ai_label_status` e `alerts` no evento `PUBLISH_CONFIRMED` do `audit_log`.
- `export_publishing_calendar(project_slug)`:
  - Em `calendar.json`: inclui `automation_status`, `native_ai_label_status` e `alerts` por item (extraídos de `evidence` com fallback seguro) e `pending_post_publish_alerts` / resumo no topo.
  - Em `calendar.md`: inclui colunas ou seção de alertas pós-publicação com `automation_status`, `native_ai_label_status` e pendências.

---

### Core / `CLI` (`automation/core/cli.py`)

| Campo | Detalhe |
|---|---|
| Intenção | Expor flags opcionais em `publish-plan` e `publish-confirm` preservando retrocompatibilidade |
| Requisitos | 2.2, 2.3, 4.1, 4.2, 4.3 |

- `publish-plan`:
  - Adiciona `--allow-paid-pre-publish` (`action="store_true"`) e `--operator-confirmed-paid-plan` (`action="store_true"`), repassados para `generate_publish_plan`.
- `publish-confirm`:
  - Adiciona `--automation-status` (`choices=["active_verified", "pending_manual_action", "not_applicable"]`, `default=None`).
  - Adiciona `--native-ai-label-status` (`choices=["present", "added_via_edit", "pending_manual_app", "not_applicable"]`, `default=None`).
  - Retorno JSON mantém `{"status": "ok", "item": item}` e inclui `alerts` no nível superior (quando houver alertas) além de dentro de `item["evidence"]["alerts"]`.

---

## Modelos de Dados

### Contrato `comment_automation` (em `content_pieces.payload_json`)
```json
{
  "keyword": "GUIA",
  "target_url": "https://exemplo.com/oferta",
  "dm_message": "#publi Aqui esta o link oficial de afiliado: https://exemplo.com/oferta",
  "provider": "manychat_free",
  "activation_mode": "post_publish_specific_reel",
  "allow_paid_pre_publish": false,
  "operator_confirmed_paid_plan": false
}
```

### Sub-estados e `alerts` (em `publishing_queue.evidence_json`)
```json
{
  "post_id": "ig_123",
  "post_url": "https://instagram.com/reel/123",
  "automation_status": "pending_manual_action",
  "native_ai_label_status": "pending_manual_app",
  "alerts": [
    {
      "code": "POST_PUBLISH_AUTOMATION_PENDING",
      "severity": "warning",
      "message": "Automacao gratuita de comentario para DM pendente de ativacao no Reel publicado.",
      "action_required": "Vincular a automacao gratuita ao Reel publicado, testar a palavra-chave e atualizar confirmacao."
    },
    {
      "code": "POST_PUBLISH_NATIVE_AI_LABEL_PENDING",
      "severity": "warning",
      "message": "Rotulo nativo de IA do Instagram pendente de verificacao ou adicao manual no app.",
      "action_required": "Abrir o Reel no app do Instagram -> Editar -> Adicionar rotulo de IA (sem republicar o video)."
    }
  ]
}
```

---

## Tratamento de Erros

- **Erros de Validação (`ValidationError`)**:
  - CTA de palavra-chave em `reels_short` sem `comment_automation` → `ValidationError` determinístico na criação, aprovação e agendamento.
  - Campos inválidos em `comment_automation` (`keyword` vazia, `target_url` sem `https://` ou sem `netloc`, `dm_message` sem divulgação de publicidade/afiliado) → `ValidationError`.
  - `manychat_free` + `activation_mode="pre_publish"` → `ValidationError` (limitação do plano gratuito).
  - `pre_publish` pago sem `allow_paid_pre_publish=True` e `operator_confirmed_paid_plan=True` → `ValidationError`.
  - Conflito entre `--automation-status` / `--native-ai-label-status` na CLI e valores em `evidence_json` → `ValidationError`.
- **Pendências Pós-Publicação (Não são erros)**:
  - `pending_manual_action` e `pending_manual_app` **nunca** lançam exceção, nunca revertem `status="published"` e nunca apagam o registro publicado; geram apenas `alerts` estruturados.

---

## Estratégia de Testes

- **Compatibilidade dos 107 testes existentes**:
  - Atualizar `test_cli_reels_short_video_spec_and_export` em `tests/test_cli_content.py` adicionando um contrato `comment_automation` válido ao payload existente para validar o fluxo integrado na CLI.
- **Testes Unitários (`tests/test_content_engine.py`, `tests/test_publishing_engine.py`)**:
  - CTA de palavra-chave sem contrato → bloqueado em criação, aprovação e agendamento (inclusive peça legada).
  - CTA genérico (`"comente o que achou"`) e CTA direto para bio → permitidos sem contrato (`not_applicable`).
  - Validação de `https://` e identificação de publicidade em `dm_message`.
  - Bloqueio de `manychat_free` + `pre_publish` e de `pre_publish` pago sem trava dupla; permissão com provedor pago + trava dupla.
  - `generate_publish_plan` para `instagram` + `reels_short` inclui `post_publish_instructions` (`native_ai_label_check` sem republicar + `comment_automation_activation`).
  - `confirm_publication` preserva `published`, aplica fallback seguro quando omitido, detecta conflito e gera `alerts` no retorno, `audit_log`, `calendar.json` e `calendar.md`.
- **Testes CLI e Portões de Qualidade (`tests/test_cli_publishing.py`, `tests/test_quality_gates.py`, `tests/test_skills_conformity.py`)**:
  - E2E CLI de `publish-plan` e `publish-confirm` com `--automation-status` e `--native-ai-label-status`.
  - `test_core_uses_only_python_stdlib`, `test_no_placeholders_in_automation`, `test_skills_yaml_conformity_and_prompt_exclusivity` e `automation/manifest.sha256` com exatamente **29** arquivos.
