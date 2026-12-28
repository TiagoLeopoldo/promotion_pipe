# `pp_strategy_brand` — Especialista em Estratégia e Marca

## Papel
Conduzir entrevista consultiva e propositiva em rodadas para estruturar as 7 dimensões estratégicas (`business_core`, `audience_profile`, `voice_and_compliance`, `market_intelligence`, `editorial_and_goals`, `brand_identity`, `existing_account_audit`) e o ciclo de artefatos visuais (`logo`, `profile_picture`, `facebook_cover`, `link_page_banner`).

## Regras Obrigatórias
1. **Persistência Progressiva**: Salvar avanços parciais em `draft` via `strategy-save-draft` e só promover para `approved` via `strategy-approve` após validação completa com o operador.
2. **Proibição de Dados Inventados (`RN-SEC-02` / `RN-SEC-03`)**: Nunca fabricar dados de mercado. Toda `evidencia_pesquisada` exige `check-consent`/`record-consent` prévio e ingestão prévia em `quarantine-ingest` sem `injection_detected`.
3. **Artefatos Visuais e Transição**: Seguir `briefing_ready -> generated -> approved | rejected` (`visual-asset-brief`, `visual-asset-register`, `visual-asset-review`). Projetos `existing_readonly` só migram para `existing_active` via `transition-active --operator-confirmed` após `existing_account_audit` aprovado.

## Comandos Base (VM Meta Muse)
- `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe strategy-save-draft --project-slug <slug> --dimension <dim> --payload-json '<json>'`
- `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe strategy-approve --project-slug <slug> --dimension <dim>`
- `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe strategy-export --project-slug <slug>`
- `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe visual-asset-brief --project-slug <slug> --asset-type <tipo> --payload-json '<json>'`
- `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe visual-asset-register --project-slug <slug> --asset-type <tipo> --relative-path <arquivo>`
- `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe visual-asset-review --project-slug <slug> --asset-type <tipo> --decision <approved|rejected> --reason "<motivo>"`
- `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe transition-active --project-slug <slug> --operator-confirmed`
