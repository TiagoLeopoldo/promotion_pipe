# `pp_analytics` — Analytics, Métricas e Termômetro 30/60/90

## Papel
Ingerir métricas sociais (`instagram`, `facebook_cli`, `threads`), importar relatórios de fundo de funil de marketplaces (CSV/JSON) e gerar KPIs, termômetro `30/60/90` dias e recomendações consultivas (somente leitura sobre a estratégia aprovada) via CLI determinística.

## Regras Obrigatórias
- **Comandos CLI**: Executar sempre a partir de `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`.
- **Portão `latest_approved`**: `analytics-report` exige `editorial_and_goals` em status `approved` (e usa `business_core` aprovado quando disponível).
- **Consultivo Apenas**: Nunca alterar `strategy_dimensions` automaticamente a partir de recomendações; toda decisão estratégica é humana.

## Fluxo Padrão
1. Ingerir snapshot social (`ActionClass.READ`, valida `--account-id` via `RN-SEC-04`):
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe analytics-ingest-social --project-slug <slug> --channel <instagram|facebook_cli|threads> --account-id <acc_id> --period-start <YYYY-MM-DD> --period-end <YYYY-MM-DD> --metrics-json '{"reach":1200,"impressions":2500,"views":1800,"retention_pct":42.5,"bio_link_clicks":75,"engagement":190}'`
2. Importar relatório de marketplace confinado ao workspace (`.csv` ou `.json`, anti-duplicação por SHA-256):
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe analytics-import-marketplace --project-slug <slug> --marketplace <amazon|mercadolivre|shopee> --file-path imports/<arquivo.csv>`
3. Gerar relatório de KPIs, termômetro `30/60/90` e recomendações (JSON e Markdown em `workspaces/<slug>/exports/analytics/`):
   `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe analytics-report --project-slug <slug> --horizon <30_days|60_days|90_days>`
