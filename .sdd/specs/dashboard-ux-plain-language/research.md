# Log de Pesquisa e Decisões Arquiteturais — `dashboard-ux-plain-language`

## Resumo
- **Feature**: `dashboard-ux-plain-language`
- **Escopo de Descoberta**: Extensão (*Light Discovery*) sobre `automation/core/dashboard_engine.py` (1.300 linhas).
- **Principais Achados**:
  - `strategy_dimensions` armazena `brand_identity` com `name_candidates` (lista de 3 a 5 nomes) e coluna `status` (`draft`/`approved`); deve-se preferir `approved` e validar `isinstance(name_candidates, list)` antes de ler `[0]`.
  - `timezone(timedelta(hours=-3))` da Python Standard Library elimina dependência de `zoneinfo`/`tzdata` na VM ou Windows.
  - Manter `dashboard.json` completo/redigido e embutir um **ViewModel minimizado** em `dashboard.html` preserva 100% da compatibilidade com os testes de contrato existentes e impede vazamento de IDs numéricos, caminhos da VM, hashes, planos e payloads internos no HTML.

## Decisões de Design

### Decisão 1: Modularização em 4 Arquivos sob `automation/core/`
- **Contexto**: `dashboard_engine.py` atingiu 1.300 linhas misturando coleta SQLite, i18n/frescor, redação e template HTML/CSS/JS.
- **Abordagem Selecionada**:
  1. `_dashboard_i18n.py` — dicionário único (`PLAIN_LANGUAGE_TERMS`), datas humanas `-03:00` e nomes amigáveis.
  2. `_dashboard_collector.py` — leitura SQLite `URI ?mode=ro` + `sqlite_master`, frescor e redação recursiva.
  3. `_dashboard_template.py` — template HTML/CSS/JS/SVG inline (string tripla literal sem `{{`/`}}`).
  4. `dashboard_engine.py` — fachada pública, construção do ViewModel minimizado, neutralização JSON e escrita confinada.
- **Trade-offs**: Manifesto passa de `30` para `33` arquivos; ganho substancial de legibilidade e testabilidade isolada.

### Decisão 2: Minimização do JSON Embutido no `dashboard.html`
- **Contexto**: O HTML é entregue no Space do Meta Muse e não deve carregar dados internos desnecessários.
- **Abordagem Selecionada**: `dashboard.json` em disco mantém o payload completo redigido; `<script id="dashboard-data">` em `dashboard.html` recebe exclusivamente o ViewModel minimizado em português simples, omitindo comandos CLI, IDs numéricos de conta, caminhos absolutos, hashes completos, planos, links de afiliado crus e payloads internos.

### Decisão 3: Verificação Visual Desktop/Mobile
- **Contexto**: Não há Playwright/Chromium instalado no repositório.
- **Abordagem Selecionada**: Testes automatizados cobrem estrutura DOM, atributos ARIA, CSS responsivo (`>= 44px`, `white-space: nowrap`, overflow) e anti-jargão/minimização; inspeção visual por screenshots desktop e mobile fica documentada como validação manual pós-push no Meta Muse.
