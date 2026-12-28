# Documento de Requisitos — `infra-and-channels`

## Introdução

A especificação `infra-and-channels` (Feature 3) implementa sobre a fundação de segurança (`core-security-foundation`) e os artefatos aprovados de estratégia e marca (`strategy-and-brand`) a camada determinística de infraestrutura de links na Cloudflare Pages e o setup semiautomático/guiado dos canais de distribuição (**Instagram**, **Facebook**, **Threads** e **WhatsApp**), incluindo geração de bundle estático, governança de deploy via `SecurityGuard`, persistência de estado dos canais e a skill especialista `pp_infra_channels`.

### Fora de Escopo
- Analytics detalhado, UTMs avançados, encurtadores ou coleta automática de métricas/crons (Feature 4).
- Dossiê de produtos, roteiros, Google Flow ou produção de vídeo (Feature 5).
- Agendamento ou publicação real de posts/Reels/Stories/Threads (Feature 6).
- Chamadas reais de rede ou execução de `/opt/hatch/bin/*` dentro da suíte automatizada `pytest` (validado posteriormente no Smoke Test 3 na VM do Meta Muse com HITL).

---

## Requirements

### Requirement 1: Padrões Estruturais, Integridade, Testes Offline e CLI Autodescritiva
**Objective:** As a operador e desenvolvedor, I want que todos os módulos e subcomandos da Feature 3 mantenham os invariantes de segurança e qualidade das Features 1 e 2 e ofereçam ajuda clara na CLI, so that o agente Meta Muse opere com segurança determinística, zero regressão e sem erros de sintaxe de argumentos.

#### Acceptance Criteria
1. The Core Static Validator shall continuar aprovando que 100% dos módulos em `automation/core/` utilizam exclusivamente Python 3.12 Standard Library.
2. When qualquer novo subcomando da CLI da Feature 3 for executado, the CLI Module shall executar `verify-integrity` (`RN-SEC-01`) antes de processar a operação e respeitar todos os invariantes `RN-SEC-01` a `RN-SEC-06`.
3. The Quality Gate shall continuar aprovando ausência total de placeholders sob `automation/` e regressão zero nos 62 testes automatizados existentes das Features 1 e 2.
4. The CLI Module shall atualizar o `--help` de `--relative-path` em `visual-asset-register` deixando explícito que o caminho é relativo à pasta `assets/` do workspace (ex.: `avatar_test.png`, e não `assets/avatar_test.png`).
5. The CLI Module shall incluir exemplo literal claro do formato esperado no `--help` de todas as novas flags JSON e de caminho introduzidas na Feature 3.
6. The Automated Test Suite shall executar 100% offline e de forma determinística no `pytest`, sem nenhuma chamada real de rede ou invocação aos binários `/opt/hatch/bin/*`.

### Requirement 2: Portão de Pré-Condições e Consumo Exclusivo de Artefatos `approved`
**Objective:** As a operador responsável pela marca, I want que a geração de página de links e planos de canais consuma exclusivamente dimensões e ativos visuais aprovados e íntegros em disco, so that nenhum rascunho não revisado ou imagem adulterada após aprovação chegue ao ambiente público.

#### Acceptance Criteria
1. When a geração do bundle Cloudflare Pages ou dos planos/kits de canais for solicitada, the Infra and Channels Engine shall consumir exclusivamente registros `latest_approved` das dimensões estratégicas necessárias (`brand_identity`, `voice_and_compliance` e `business_core`), ignorando quaisquer versões em estado `draft`.
2. If qualquer dimensão estratégica obrigatória (`brand_identity`, `voice_and_compliance` ou `business_core`) não possuir versão `approved` no `business.db`, then the Infra and Channels Engine shall bloquear a operação com erro explícito de pré-condição.
3. When um ativo visual (`link_page_banner`, `profile_picture`, `facebook_cover` ou `logo`) for referenciado para o bundle ou para planos de canais, the Infra and Channels Engine shall verificar se o ativo possui status `approved` em `visual_assets` e recomputar seu hash SHA-256 em disco para confirmar correspondência exata com o hash registrado na aprovação.
4. If um ativo visual referenciado não estiver em status `approved` ou se o SHA-256 recomputado em disco divergir do hash registrado na aprovação, then the Infra and Channels Engine shall bloquear a operação com erro explícito impedindo uso de imagem não aprovada ou adulterada.

### Requirement 3: Trava de Destino Cloudflare Pages (`RN-SEC-04` Estendido) e Retrocompatibilidade
**Objective:** As a operador com múltiplos projetos na mesma conta Cloudflare, I want vincular explicitamente o nome do projeto Cloudflare Pages autorizado em `ProjectBinding`, so that nenhuma ação de deploy sobrescreva acidentalmente outro site Pages na mesma conta.

#### Acceptance Criteria
1. The Config and Binding Module shall suportar o campo `cloudflare_pages_project_name` vinculado ao projeto em `workspaces/<project_slug>/config.json` além do `account_id` do conector `cloudflare`.
2. When `cloudflare_pages_project_name` for configurado ou validado, the Config and Binding Module shall exigir o padrão exato `^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$` (1 a 63 caracteres: letras minúsculas, números e hífen, sem começar nem terminar com hífen).
3. While um `config.json` legado criado pelas Features 1 ou 2 não contiver `cloudflare_pages_project_name`, the Config and Binding Module shall manter retrocompatibilidade total na leitura do arquivo e permitir configurar ou atualizar o nome do projeto Pages por meio do subcomando dedicado `infra-bind-pages` (protegido por `verify-integrity` e auditado no `audit_log`), sendo essa mutação local permitida nos modos `zero`, `existing_readonly` e `existing_active` (mantendo bloqueado em `existing_readonly` qualquer plano de deploy `sensitive_write`).
4. If uma operação de plano de deploy Cloudflare Pages for solicitada sem `cloudflare_pages_project_name` vinculado ou para um nome de projeto diferente do autorizado em `ProjectBinding`, then the Security Guard shall bloquear a operação com `AccountScopeError` (`RN-SEC-04`).

### Requirement 4: Gerador Determinístico de Bundle Estático para Cloudflare Pages
**Objective:** As a afiliado, I want gerar um bundle HTML5 + CSS estático enxuto, acessível e seguro para minha página de links, so that eu possa publicar uma vitrine rápida e em conformidade com o CONAR sem dependências externas.

#### Acceptance Criteria
1. When a geração do bundle Cloudflare Pages for executada com pré-condições válidas, the Bundle Generator shall limpar/reconstruir deterministicamente o diretório `workspaces/<project_slug>/deploy/cloudflare_pages/` via `resolve_confined_path`, garantindo que extensões antigas (`banner.png` vs `banner.webp`) ou um `logo` anteriormente aprovado que tenha sido revogado não permaneçam como ficheiros órfãos no bundle.
2. The Bundle Generator shall gerar `index.html` em HTML5 com CSS inline 100% estático e enxuto (sem JavaScript externo, trackers ou analytics), aplicando as cores HEX da paleta validada em contraste WCAG 2.1 na dimensão `brand_identity` aprovada.
3. The Bundle Generator shall copiar o `link_page_banner` aprovado como arquivo irmão no bundle (`assets/banner.<ext>`), sem embutir imagem em Base64 inline no `index.html`.
4. Where o projeto possuir um ativo `logo` em status `approved` com SHA-256 validado em disco, the Bundle Generator shall copiá-lo como arquivo irmão no bundle (`assets/logo.<ext>`) e exibi-lo no cabeçalho do `index.html` acima do título/banner, sem Base64 inline.
5. When links/botões de afiliado ou perfis sociais (Instagram, Facebook, Threads, WhatsApp) forem incluídos no bundle, the Bundle Generator shall validar estritamente cada URL via `urllib.parse` exigindo `scheme == "https"` e `netloc` não vazio, e rejeitando URLs com credenciais embutidas (`@` no `netloc`), espaços ou caracteres de controlo (`\r`, `\n`, `\t`), bloqueando `http://`, `javascript:`, `data:` e strings vazias.
6. Where perfis sociais configurados estiverem presentes no projeto, the Bundle Generator shall renderizar uma barra opcional de links sociais utilizando exclusivamente URLs `https://` validadas.
7. The Bundle Generator shall incluir rodapé obrigatório de transparência comercial (aviso de link de afiliado / CONAR) utilizando a regra de transparência aprovada em `voice_and_compliance`.
8. The Bundle Generator shall aplicar `html.escape(..., quote=True)` em todos os textos dinâmicos e atributos HTML renderizados no `index.html` para prevenir injeção de HTML/XSS.
9. The Bundle Generator shall gerar `bundle_manifest.json` determinístico no diretório do bundle contendo a lista de arquivos gerados, seus respectivos hashes SHA-256 e o hash consolidado do bundle.

### Requirement 5: Plano e Governança de Deploy Cloudflare Pages (`sensitive_write`) e Registro de URL
**Objective:** As a operador responsável pela infraestrutura, I want gerar um plano de deploy governado pelo `SecurityGuard` e registrar a URL publicada após confirmação real, so that o deploy na VM via `/opt/hatch/bin/cloudflare` seja rastreável, idempotente e protegido por HITL.

#### Acceptance Criteria
1. When o plano de deploy para `/opt/hatch/bin/cloudflare` for gerado, the Infra and Channels Engine shall submeter a ação ao `SecurityGuard` como `sensitive_write`, validando `account_id` + `cloudflare_pages_project_name` (`RN-SEC-04`), `idempotency_key` única, `evidence_ids` contendo o hash do bundle e `hitl_approved=True` (`RN-SEC-05`).
2. If o projeto estiver em modo `existing_readonly`, then the Security Guard shall bloquear a geração do plano de deploy `sensitive_write` para o Cloudflare Pages.
3. When o operador confirmar a publicação real na Cloudflare Pages e informar a URL publicada, the Infra and Channels Engine shall validar que a URL utiliza esquema `https://` com `netloc` válido e registrar a URL no `business.db` e no `audit_log` (*append-only*).

### Requirement 6: Setup Semiautomático dos Canais Meta e Kit Guiado WhatsApp
**Objective:** As a operador de canais, I want gerar planos validados para o Instagram e checklists/kits guiados para Facebook, Threads e WhatsApp respeitando os limites reais dos conectores da VM, so that cada canal seja configurado de forma consistente e sem tentar comandos inexistentes nas CLIs.

#### Acceptance Criteria
1. When o plano de configuração do canal Instagram (`/opt/hatch/bin/instagram-cli`) for solicitado, the Infra and Channels Engine shall gerar planos determinísticos `sensitive_write` vinculados ao `--account-id` autorizado (`RN-SEC-04`) e governados por `RN-SEC-05` para `update-bio` (bio aprovada com comprimento `<= 150` caracteres), `add-link`/`update-link` (exigindo URL `https://` do Cloudflare Pages previamente registada no `business.db` e bloqueando com erro explícito de pré-condição caso não exista) e `set-profile-picture` (referenciando `profile_picture` aprovado com SHA-256 conferido em disco).
2. If o projeto estiver em modo `existing_readonly`, then the Security Guard shall bloquear os planos `sensitive_write` do canal Instagram.
3. When o preparo dos canais Facebook (`/opt/hatch/bin/facebook-cli`) ou Threads (`/opt/hatch/bin/threads-cli`) for solicitado, the Infra and Channels Engine shall respeitar os limites reais da VM (sem edição de perfil/bio/foto via CLI), gerando plano somente leitura (`read`) de checagem de conectividade e checklist guiado determinístico em JSON e Markdown confinado em `workspaces/<project_slug>/exports/channels/` com os textos exatos aprovados (`facebook_description`, `threads_bio`) e caminhos verificados dos ativos (`facebook_cover`, `profile_picture`).
4. When o kit do canal WhatsApp (sem conector nativo no catálogo da VM) for solicitado, the Infra and Channels Engine shall exigir uma URL `https://` do Cloudflare Pages previamente registada no `business.db` (bloqueando com erro explícito de pré-condição caso não exista) e gerar kit guiado determinístico em JSON e Markdown confinado em `workspaces/<project_slug>/exports/channels/` contendo nome do canal/perfil, descrição, mensagem de boas-vindas e o link `https://` da página publicada.

### Requirement 7: Persistência de Estado dos Canais (`business.db`) e Auditoria
**Objective:** As a operador, I want rastrear o progresso de configuração de cada canal e etapa no banco local do projeto, so that eu saiba exatamente o que está pendente, planejado, aplicado ou confirmado manualmente.

#### Acceptance Criteria
1. The State Store shall persistir em `business.db` o estado granular por `(project_slug, channel, step_key)` para os canais (`cloudflare_pages`, `instagram`, `facebook`, `threads`, `whatsapp`) seguindo o ciclo `pending` -> `planned` -> `applied` | `manual_confirmed`, além de permitir transições controladas de re-planeamento (`applied` -> `planned` e `manual_confirmed` -> `planned`) para re-deploys ou atualizações de perfil, com timestamp UTC e lista de evidências associadas.
2. When qualquer transição de estado de canal for gravada, the State Store shall registrar um evento correspondente no `audit_log` (*append-only*).
3. If uma transição direta para `applied` ou `manual_confirmed` for solicitada sem plano válido anterior compatível com `(channel, step_key)`, then the State Store shall rejeitar a transição com erro explícito.

### Requirement 8: Skill Especialista (`pp_infra_channels`) e Roteamento no `pp_orchestrator`
**Objective:** As a agente Meta Muse, I want dispor de uma skill especialista dedicada à Feature 3 e roteamento atualizado no orquestrador, so that eu execute os comandos padronizados da CLI e solicite aprovação HITL antes de qualquer comando real no `cloudflare` ou `instagram-cli`.

#### Acceptance Criteria
1. The Automation Skills Package shall incluir `automation/skills/pp_infra_channels/skill.yaml` com `name: pp_infra_channels`, `category: "Work and knowledge"` e `include_in_prompt: false`, além de `automation/skills/pp_infra_channels/SKILL.md` enxuto com comandos padronizados (`cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe <subcomando>`).
2. The `pp_infra_channels` Skill shall instruir explicitamente a obrigatoriedade de aprovação HITL do operador antes da execução de qualquer comando real nos conectores `/opt/hatch/bin/cloudflare` ou `/opt/hatch/bin/instagram-cli`.
3. The `pp_orchestrator` Skill (`automation/skills/pp_orchestrator/SKILL.md`) shall incluir o roteamento para `pp_infra_channels` após `validate-skill-access` para demandas de página de links Cloudflare Pages e setup de canais Meta/WhatsApp.
