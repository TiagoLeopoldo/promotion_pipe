# Implementation Plan — `connector-contract-tests-and-hardening`

- [x] 1. Inspecionar assinaturas e blocos exatos dos ramos descobertos (Trava 1)
  - Ler a implementação atual de sanitização e detecção de injeção no guarda de segurança antes de qualquer edição ou criação de teste.
  - Ler as assinaturas e os blocos exatos das linhas descobertas nos módulos de inspeção de mídia, versionamento, internacionalização, painel, publicação, diagnóstico, infraestrutura/canais, analytics e persistência.
  - _Requirements: 4.1, 4.2, 4.3_

- [x] 2. Hardening cirúrgico TDD e suíte adversarial de segurança (Trava 2)
- [x] 2.1 Escrever testes adversariais que falham (Red) para `RN-SEC-03` e casos negativos legítimos
  - Criar os testes de quarentena para ofuscação `NFKC`/fullwidth, caracteres Unicode de categoria `Cf` (`\u200b`..`\u200d`, `\ufeff`, `\u202e`), alternância de casing, payloads multilinhas, comentários/tags HTML intra-palavra e de bloco (`ig<b>no</b>re`, `ignore<br>previous`) e ênfase Markdown inline, validando bloqueio também na checagem de evidência de mercado.
  - Incluir testes negativos com texto legítimo em português (acentos, preços, slugs com `_` e trechos comuns) comprovando zero falsos positivos.
  - _Requirements: 3.1, 5.1_

- [x] 2.2 Implementar hardening cirúrgico no sanitizador de quarentena e validar Red → Green
  - Atualizar exclusivamente a função de sanitização no guarda de segurança usando apenas Python 3.12 stdlib (`unicodedata`, `re`), preservando assinatura e contrato de retorno.
  - Remover caracteres de categoria `Cf` também do texto limpo (anti *bidi spoofing*) e avaliar os padrões de injeção sobre as visões normalizadas (remoção intra-palavra, separação por espaço em tags de bloco/markup e colapso de espaços/quebras de linha).
  - Confirmar que os testes de `2.1` e toda a suíte de segurança anterior passam sem regressão.
  - _Requirements: 3.1, 4.1, 5.2_

- [x] 2.3 Completar a suíte adversarial para todas as invariantes `RN-SEC-01` a `RN-SEC-06`
  - Exercitar `RN-SEC-01` (bloqueio de escrita em diretórios protegidos e detecção de adulteração de manifesto) e `RN-SEC-02` (consentimento ausente, não aprovado, expirado ou acima do teto de 24h).
  - Exercitar `RN-SEC-03` (escape via `..`, caminhos absolutos e *symlinks* apontando para fora do confinamento), `RN-SEC-04` (cruzamento *cross-project*, *cross-connector* e destino Cloudflare divergente), `RN-SEC-05` (reuso de `idempotency_key` com payload divergente, evidências vazias/em branco, ausência de HITL e mutação em modo somente leitura) e `RN-SEC-06` (skills legadas, maiúsculas, caracteres especiais e *traversal* no nome da skill).
  - _Requirements: 3.2, 3.3, 3.4, 3.5, 3.6, 5.1_

- [x] 3. Suíte offline de contratos de conectores e integrações (Trava 3)
- [x] 3.1 (P) Validar contratos offline de Instagram, Facebook e Threads sobre interfaces reais e CLI
  - Depende da conclusão da Tarefa 1; usa exclusivamente `tmp_path` e dados sintéticos sem rede.
  - Cobrir confirmação válida com evidência, rejeição de payload malformado/incompleto/ambíguo e JSON inválido na CLI, falhas determinísticas via `status` e `reason` (`auth_expired`, `permission_denied`, `timeout`, `connector_rate_limited` com `terminal_for_attempt: true`), bloqueio de duplicidade/transição inválida após publicação, automação comentário → DM pendente (`pending_manual_action` + alerta) e rótulo nativo de IA ausente (`pending_manual_app` + alerta).
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 5.1_

- [x] 3.2 (P) Validar contratos offline de Cloudflare Pages, WhatsApp guiado e Marketplaces
  - Depende da conclusão da Tarefa 1; usa exclusivamente `tmp_path` e dados sintéticos sem rede.
  - Cobrir Cloudflare Pages (plano de deploy, registro de URL HTTPS válida, rejeição de URL não-HTTPS/malformada, pré-condição ausente e falhas via confirmação de etapa), WhatsApp em modo guiado (`setup_kit` e bloqueio de envio direto não suportado) e importação de Marketplaces (`.csv`/`.json` válido e inválido: sem cabeçalho, colunas obrigatórias ausentes, encoding não-UTF-8, valores negativos/não numéricos, JSON malformado, extensão não suportada e duplicata por hash SHA-256).
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.5, 5.1_

- [x] 4. (P) Cobrir ramos críticos realmente descobertos nos módulos prioritários (Trava 4)
  - Depende da conclusão da Tarefa 1; sem alterar código de produção dos módulos testados.
  - Exercitar diretamente as linhas e ramos de erro/fallback ainda descobertos em inspeção de mídia (PNG/JPEG/WEBP/MP4 e proporção 9:16), versionamento/SemVer/skills, internacionalização/datas humanas, painel/termômetro, publicação/cadência/comandos nativos e diagnóstico `doctor`, além de ramos complementares mapeados em infraestrutura/canais, analytics, persistência e guarda de segurança, evitando testes cosméticos redundantes.
  - _Requirements: 4.2, 4.3, 5.1_

- [x] 5. Fronteira de escopo, manifesto, changelog e portões finais (Trava 5)
- [x] 5.1 Validar fronteira de escopo, regenerar manifesto e atualizar changelog
  - Confirmar que apenas o guarda de segurança foi alterado sob a camada de automação (parar e reportar caso algum teste revele falha real em outro módulo).
  - Regenerar o manifesto criptográfico via CLI oficial mantendo exatamente 39 arquivos protegidos e adicionar nota curta em `CHANGELOG.md` sob `## [Unreleased]` sem alterar `[0.1.0]`.
  - _Requirements: 4.1, 4.2, 5.3_

- [x] 5.2 Executar portões finais de compilação, testes, qualidade estática e integridade
  - Executar `compileall`, suíte completa com relatório de cobertura (`pytest -v --cov=automation.core --cov-report=term-missing`), portões de qualidade estática (AST stdlib-only, zero placeholders, zero segredos literais com tokens sintéticos montados dinamicamente) e `verify-integrity` (`39` arquivos).
  - Confirmar preservação integral de `workspaces/` real, arquivos de configuração/CI, especificações históricas e ausência de tags Git ou releases.
  - _Requirements: 5.1, 5.2, 5.3_
