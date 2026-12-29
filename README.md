# `promotion_pipe` — Esteira Guiada de Marketing de Afiliados

O **`promotion_pipe`** é uma ferramenta criada para quem trabalha com **marketing digital e programas de afiliados** (Amazon, Mercado Livre, Shopee, entre outros) e quer profissionalizar a operação sem se perder em planilhas soltas ou tarefas manuais repetitivas.

> **Você no controle, sempre:** tudo o que a ferramenta gera — estratégia, textos, roteiros, legendas, calendário e planos de publicação — é **100% editável**. A esteira não substitui a sua criatividade nem toma decisões sozinha; ela existe para **guiar o passo a passo** e **automatizar o trabalho repetitivo** (organização, conferência de regras, arquivos e agendamentos).

---

## O que esta ferramenta faz?

Em vez de você precisar lembrar de dezenas de detalhes toda vez que vai divulgar um produto, o `promotion_pipe` organiza toda a sua operação em **5 etapas conectadas**:

1. **Estratégia e Identidade da Marca:** ajuda a definir seu nicho, público-alvo, tom de voz, regras do CONAR/IA, metas semanais e identidade visual (cores, bio e artes de perfil).
2. **Página de Links e Canais:** gera sua página de links pronta para publicar na Cloudflare Pages e organiza a configuração de Instagram, Facebook, Threads e WhatsApp.
3. **Produção de Conteúdo e Vídeo:** cadastra a ficha real do produto (sem inventar especificações ou preços fixos), valida roteiros de alta conversão (Reels/Shorts, carrosséis e posts de Threads), confere legendas e verifica a integridade das mídias (imagens e vídeos).
4. **Calendário e Publicação Segura:** agenda suas postagens no fuso horário de Brasília (`-03:00`), evita colisões de horário e prepara planos de publicação com a sua aprovação antes de qualquer envio (incluindo envio assistido no WhatsApp Web).
5. **Análise de Resultados:** junta métricas das redes sociais com relatórios de vendas dos marketplaces para mostrar o que está convertendo e o que precisa de ajuste (termômetro de 30, 60 e 90 dias).

---

## Não entendo de automação. Como usar na prática?

Você **não precisa saber programar** nem entender como a automação funciona por trás dos panos. O sistema foi feito para ser operado por **conversa no Meta Muse**:

1. Você conversa normalmente com o assistente (ex.: *"Quero criar um Reels para o produto X"* ou *"Vamos agendar os posts da semana"*).
2. O assistente usa a esteira do `promotion_pipe` nos bastidores para salvar seus dados, conferir se nada ficou faltando e preparar rascunhos.
3. **Nada vai ao ar sem o seu "ok":** toda etapa importante passa por rascunho (`draft`) e só avança quando você revisa, edita o que quiser e aprova. Em ações externas (como publicar um post ou enviar uma mensagem), o sistema sempre pede sua confirmação explícita antes de executar.

---

## Como instalar no Meta Muse (primeira vez)

Você não precisa abrir terminal nem instalar pacotes extras (`pip`): o projeto usa apenas o `python3` nativo da VM.

Para instalar pela primeira vez, abra um chat novo no Meta Muse e envie a mensagem abaixo (se o repositório for privado ou se você estiver usando um fork/cópia própria, autorize o acesso ao GitHub ou troque o link antes):

> *"Quero instalar o projeto `promotion_pipe` nesta VM do Meta Muse. Execute os passos abaixo e me mostre o resultado:*
> *1. Clone `[https://github.com/TiagoLeopoldo/promotion_pipe.git](https://github.com/TiagoLeopoldo/promotion_pipe.git)` em `~/workspace/promotion_pipe` (se a pasta já existir, apenas rode `git pull origin main` dentro dela).*
> *2. Execute o instalador seguro para sincronizar exclusivamente as 6 skills `pp_*` para `~/workspace/custom-skills/` (sem tocar em skills legadas ou de terceiros): `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe sync-skills --target-skills-dir ~/workspace/custom-skills`.*
> *3. Confirme no relatório JSON retornado que `status` é `ok`, `integrity_verified` é `true` e que as 6 skills `pp_*` estão presentes em `~/workspace/custom-skills/`.*
> *4. (Opcional) Consulte a versão oficial e compatibilidade com `python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe version` e `check-compatibility`.*

### Como atualizar o projeto depois

Sempre que houver uma versão nova no GitHub, peça no Muse para rodar `git pull origin main` em `~/workspace/promotion_pipe` e executar novamente o atualizador seguro (`sync-skills`):

```bash
cd ~/workspace/promotion_pipe
git pull origin main
python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe sync-skills --target-skills-dir ~/workspace/custom-skills
```

O comando `sync-skills` verifica `verify-integrity` antes e depois, valida a compatibilidade de versão, cria backup automático com timestamp em `~/workspace/.pp_skills_backups/` antes de substituir qualquer pasta alterada e executa **rollback automático** em caso de falha. Para simular antes de aplicar, adicione `--dry-run`.

---

## Como iniciar o seu projeto

Você pode começar de duas formas: **criando um projeto novo do zero** ou **conectando uma conta que você já usa**.

### Opção 1: Começar um projeto novo (do zero)

Ideal se você está criando um perfil novo ou testando um novo nicho.

Abra um chat no Meta Muse e envie:

> *"Quero iniciar um projeto novo no `promotion_pipe` em modo `zero`. O nome do projeto (`project_slug`) será `meu_projeto`. Use a skill `pp_orchestrator`, verifique a integridade do sistema, crie o workspace e me guie pela etapa de estratégia e marca (`pp_strategy_brand`)."*

### Opção 2: Começar com uma conta já existente

Ideal se você já tem Instagram, Threads, Facebook ou página de links funcionando.

Por segurança, todo projeto com conta já existente começa obrigatoriamente em modo **somente leitura (`existing_readonly`)**. Nesse modo, o sistema consegue **ler, auditar e planejar**, mas fica bloqueado de publicar ou alterar qualquer coisa na sua conta até você revisar tudo e liberar.

Abra um chat no Meta Muse e envie:

> *"Quero iniciar um projeto no `promotion_pipe` com uma conta já existente, em modo seguro (`existing_readonly`). O nome do projeto (`project_slug`) será `meu_projeto`. Use a skill `pp_orchestrator`, verifique a integridade, vincule minhas contas [informe seus IDs ou peça para o Muse listar em modo leitura] e me guie pela auditoria da conta existente e pela etapa de estratégia (`pp_strategy_brand`)."*

Quando você revisar e aprovar sua estratégia e confirmar que as contas vinculadas estão corretas, basta pedir ao assistente para **ativar o modo de escritas (`existing_active`)**.

---

## A forma ideal de utilizar a ferramenta

Para extrair o melhor resultado (mais qualidade de conteúdo e mais conversão em vendas), siga esta rotina recomendada:

1. **Capriche na base uma única vez (Etapa 1):** preencha bem o seu público, tom de voz e palavras que você não quer usar. A esteira reaproveita essas regras em todos os próximos conteúdos.
2. **Trate cada produto com dados reais (Etapa 3):** cadastre sempre as especificações verdadeiras, a faixa de preço aproximada e pelo menos **uma limitação honesta + dica de uso**. Isso aumenta muito a confiança de quem assiste.
3. **Revise e personalize à vontade:** encare os roteiros, legendas e horários sugeridos como um ponto de partida profissional. Peça ajustes no tom, troque palavras, mude horários ou rejeite qualquer etapa quantas vezes quiser — tudo fica salvo e editável.
4. **Use a aprovação humana como seu filtro final:** antes de publicar, confira sempre a mídia, a legenda e o link de afiliado. Só confirme o envio quando estiver satisfeito.
5. **Feche o ciclo semanalmente (Etapa 5):** uma vez por semana, importe os relatórios de vendas/cliques dos marketplaces e peça um diagnóstico para descobrir quais produtos e formatos dão mais retorno.

---

## Como funciona a produção de vídeo (sem complicação)

Para criar vídeos curtos (`reels_short`), a esteira trabalha com **dois modos** e já vem configurada com um padrão de qualidade pronto para usar:

1. **Modo padrão — Imagem + Edição Local (`image_local_edit`):**
   - O sistema orienta a geração/seleção de vários ângulos reais do produto em **imagem** (conferindo fotos e medidas do anúncio no mesmo dia) e faz toda a montagem localmente em código: zoom suave nos detalhes citados, textos animados, legenda sincronizada, narração frase por frase e música lo-fi.
   - **Vantagem:** custo **zero** de créditos do Google Flow.
2. **Modo opcional — Clipes no Google Flow + Edição Local (`flow_clips_local_edit`):**
   - Usado apenas quando o **movimento real do produto** for essencial para vender. Nesse caso, o Google Flow gera somente os clipes em movimento a partir das imagens-chave (*keyframes*), e o restante da montagem continua local em código.

### O que já vem padronizado em todo vídeo
Você não precisa configurar tudo do zero toda vez — a esteira já aplica automaticamente:
- **Produto fiel ao anúncio:** ângulos variados (sem repetir a mesma imagem em loop), sem inventar funções e **sem colocar preço dentro do vídeo** (o preço fica só na ficha interna para sua conferência).
- **Roteiro honesto:** problema, descoberta, tamanho/capacidade, limite honesto, veredito com nota e CTA de palavra-chave, com medidas faladas por extenso.
- **Movimento e texto limpos:** zoom moderado acompanhando a fala (sem deslize lateral), overlays minimalistas (uma informação por vez), `#publi` logo na primeira tela e selo discreto de IA/publicidade.
- **Legenda e áudio equilibrados:** legenda de acessibilidade branca com contorno escuro fino (sem caixa de fundo e sem cobrir os textos), narração em português (`pt-BR`) em destaque e beat lo-fi gratuito em **50% (`0.5`)** do volume da voz.

> **Tudo continua editável:** se quiser mudar algum detalhe em um vídeo específico (ou no seu projeto inteiro), basta pedir no chat.

### Exemplos curtos do que pedir no chat
- **Usar o padrão (sem gastar créditos do Flow):** *"Crie um Reels para o produto X no modo padrão (`image_local_edit`) usando as fotos e medidas do anúncio."*
- **Ativar o Flow só quando precisar de movimento real:** *"Para o produto Y, o movimento faz diferença na venda — use o modo `flow_clips_local_edit`."*
- **Ajustar um parâmetro:** *"Deixe o volume do lo-fi em `0.35` nesse vídeo, mantendo todo o resto no padrão."*

> **Lembrete após atualizar o repositório na VM:** sempre que puxar novidades do GitHub (`git pull origin main`), execute `python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe sync-skills --target-skills-dir ~/workspace/custom-skills` para manter as 6 skills `pp_*` e o manifesto sincronizados com segurança.

---

## Como funciona a resposta automática pós-publicação e o rótulo de IA

Quando você cria um vídeo curto (`reels_short`) para o Instagram, o sistema diferencia dois tipos de chamada final (CTA):

- **Direto para a bio ou página de links:** não precisa configurar nenhuma automação de comentários.
- **Pedindo para comentar uma palavra-chave para receber o link no Direct (DM):** antes de aprovar e agendar o vídeo, a esteira exige os dados da automação (palavra-chave, link `https://` válido e mensagem de DM com aviso de publicidade de afiliado).

### Fluxo no plano gratuito (sem assinatura automática)
- **Publica primeiro, ativa depois:** no plano gratuito (`manychat_free`), a automação é vinculada ao **Reel específico logo após ele ir ao ar** (`post_publish_specific_reel`). O sistema **nunca** assina planos pagos, não faz pagamentos nem sugere upgrades automaticamente.
- **Rótulo nativo de IA no Instagram:** assim que o Reel é publicado, o plano orienta conferir no app se o rótulo nativo de IA apareceu; se não aparecer, tentar adicionar pela opção **Editar** do post; e, se não estiver disponível, avisar você com o caminho no aplicativo — **sem nunca apagar nem republicar o vídeo**.
- **Alertas sem perder o registro:** se a automação ou o rótulo nativo de IA ainda dependerem de uma ação manual sua no app, o sistema mantém o post salvo como **`published`** e registra um **alerta claro** no calendário (`calendar.json` e `calendar.md`) e no histórico de auditoria até você concluir o ajuste.

> **Ressincronização na VM:** após atualizar o código via `git pull origin main`, execute `python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe sync-skills --target-skills-dir ~/workspace/custom-skills` para ressincronizar com segurança as 6 skills `pp_*`.

---

## Painel Interativo (`Space promotion_pipe`)

Sempre que você acionar o `promotion_pipe` no chat do Meta Muse (mesmo antes de cadastrar o primeiro projeto), a esteira atualiza e entrega o painel interativo offline (`workspaces/_dashboard/dashboard.html`) no Space `promotion_pipe`, em modo **100% somente leitura** e em **português simples** (com um resumo visual minimizado no HTML, sem expor IDs numéricos, caminhos internos ou comandos técnicos).

### As 7 abas orientadas a tarefa
1. **Hoje:** mostra como sua operação está hoje, a próxima publicação, o que precisa da sua atenção e o próximo passo recomendado.
2. **Posts e agenda:** acompanha as próximas publicações em horário local (`-03:00`) e o status do que já foi ao ar.
3. **Produtos e vídeos:** resume os produtos cadastrados, o andamento dos conteúdos, vídeos e respostas automáticas configuradas.
4. **Canais e página de links:** mostra as redes conectadas e o endereço publicado da sua página de links.
5. **Resultados:** exibe quando seus números foram atualizados e o acompanhamento de metas (`30/60/90` dias) quando houver dados suficientes.
6. **Histórico e segurança:** consulta somente leitura de ações registradas, autorizações de pesquisa e revisões de segurança.
7. **Como usar:** guia curto explicando cores, navegação e como usar os botões do painel.

### Como funcionam os botões guiados (1-2-3)
- **Botão principal (`Copiar pedido para ...`):** segue o fluxo *Toque para copiar → Cole no chat com o Muse → Confirme quando ele pedir*, com feedback acessível para leitores de tela (`Copiado. Agora cole no chat com o Muse.`) e fallback manual honesto caso o navegador bloqueie a cópia automática.

> **Ressincronização na VM:** após atualizar o código via `git pull origin main`, execute `python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe sync-skills --target-skills-dir ~/workspace/custom-skills` para sincronizar as 6 skills `pp_*` com verificação de integridade (`verify-integrity`).

---

## Segurança e transparência

* **Projetos isolados:** cada projeto fica guardado em sua própria pasta (`workspaces/<nome_do_projeto>/`), sem misturar dados ou contas.
* **Histórico completo:** todas as aprovações, rejeições e publicações ficam registradas em um log de auditoria.
* **Verificação de arquivos:** imagens e vídeos são conferidos antes de ir para a fila de publicação para evitar arquivos corrompidos ou trocados.

---

## Testes Locais e Cobertura (Linux / WSL)

> **Atenção — Runtime da VM do Meta Muse:** não instale `pytest`, `pytest-cov` ou qualquer pacote de `requirements-dev.txt` na VM de produção do Meta Muse. O núcleo em `automation/core/` utiliza exclusivamente a biblioteca padrão do Python 3.12 (`stdlib`).

Para validar alterações localmente em ambiente de desenvolvimento (Linux ou WSL):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

# Compilação de bytecode + integridade + suíte com cobertura por módulo
python -m compileall -q automation tests
python -m automation.core.cli --root-dir . verify-integrity
pytest -v --cov=automation.core --cov-report=term-missing
```

### Como ler o relatório de cobertura
- **`Stmts`:** total de linhas executáveis do módulo em `automation/core/`.
- **`Miss`:** linhas não exercitadas pelos testes durante a execução.
- **`Cover`:** percentual de cobertura do módulo (`(Stmts - Miss) / Stmts`).
- **`Missing`:** intervalos exatos de linhas sem cobertura para orientar novos testes de regressão.

---

## Versionamento, Release Manual e Rollback

### Versionamento Semântico e Compatibilidade
- O projeto segue **Versionamento Semântico (`MAJOR.MINOR.PATCH`)** com fonte única da verdade em `automation/core/versioning.py` (`CORE_VERSION`, `SKILLS_COMPATIBILITY_RANGE` e `WORKSPACE_SCHEMA_VERSION`), espelhada em `pyproject.toml` e validada automaticamente por testes de paridade.
- Para consultar versão e compatibilidade na VM (sem `pip install`):

```bash
python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe version
python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe check-compatibility
```

### Processo de Release Manual
1. Atualize `CORE_VERSION` (e, se aplicável, `SKILLS_COMPATIBILITY_RANGE` / `WORKSPACE_SCHEMA_VERSION`) em `automation/core/versioning.py` e `[project].version` em `pyproject.toml`.
2. Registre as mudanças no `CHANGELOG.md` seguindo o padrão *Keep a Changelog*.
3. Regenere o manifesto criptográfico e valide os portões locais:
   ```bash
   python3 -m automation.core.cli --root-dir . build-manifest
   python3 -m compileall -q automation tests
   pytest -v --cov=automation.core --cov-report=term-missing
   python3 -m automation.core.cli --root-dir . verify-integrity
   ```
4. Criação de tags Git ou publicação de release no GitHub ocorrem **somente por decisão humana explícita** (nunca de forma automática).

### Rollback Explícito das Skills `pp_*`
Caso precise reverter `~/workspace/custom-skills` para um estado anterior após uma atualização, utilize o caminho do backup timestamped informado no relatório JSON do `sync-skills`:

```bash
python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe rollback-skills \
  --target-skills-dir ~/workspace/custom-skills \
  --backup-path ~/workspace/.pp_skills_backups/pp_skills_backup_<TIMESTAMP>
```

O `rollback-skills` restaura exclusivamente as 6 skills `pp_*` conforme o `backup_manifest.json` validado, preservando intactas todas as skills legadas ou de terceiros (`RN-SEC-06`).

### Diagnóstico, Migração SQLite e Backup de Workspace

Para diagnosticar o ambiente, migrar bancos legados (`PRAGMA user_version = 0` → `1`) e realizar backups ou restaurações seguras de um workspace:

```bash
# 1. Diagnóstico somente leitura (integridade, compatibilidade, workspaces e ferramentas opcionais)
python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe doctor

# 2. Migração transacional e idempotente de workspace legado (user_version 0 -> 1)
python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe migrate-workspace \
  --project-slug meu_projeto

# 3. Backup online consistente (escopo v1: business.db + config.json + backup_manifest.json)
python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe backup-workspace \
  --project-slug meu_projeto

# 4. Restauração validada (use --dry-run para simular antes de aplicar)
python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe restore-workspace \
  --project-slug meu_projeto \
  --backup-path ~/workspace/.pp_workspace_backups/meu_projeto_backup_<TIMESTAMP> --dry-run
```

> **Escopo v1 do backup de workspace:** o `backup-workspace` protege o banco `business.db` (via API online `sqlite3.Connection.backup`), `config.json` e o manifesto SHA-256 (`backup_manifest.json`) fora de zonas protegidas. Diretórios auxiliares como `quarantine/`, `exports/` e `assets/` ficam fora do escopo v1.
