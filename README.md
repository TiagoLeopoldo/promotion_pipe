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
> *2. Copie as 6 pastas de skills de `~/workspace/promotion_pipe/automation/skills/` para `~/workspace/custom-skills/` (`pp_orchestrator`, `pp_strategy_brand`, `pp_infra_channels`, `pp_analytics`, `pp_content_production` e `pp_publishing`), substituindo apenas essas 6 caso já existam — sem mexer em nenhuma outra pasta de `~/workspace/custom-skills/`.*
> *3. Rode `cd ~/workspace/promotion_pipe && python3 -m automation.core.cli --root-dir ~/workspace/promotion_pipe verify-integrity` e confirme que a verificação retornou `status: ok` com `29` arquivos validados.*
> *4. Confirme que as 6 skills `pp_*` estão presentes em `~/workspace/custom-skills/`."*

### Como atualizar o projeto depois

Sempre que houver uma versão nova no GitHub, peça no Muse para rodar `git pull origin main` em `~/workspace/promotion_pipe`, copiar novamente apenas as 6 pastas `pp_*` para `~/workspace/custom-skills/` e rodar `verify-integrity` para confirmar que está tudo íntegro.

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

## Segurança e transparência

* **Projetos isolados:** cada projeto fica guardado em sua própria pasta (`workspaces/<nome_do_projeto>/`), sem misturar dados ou contas.
* **Histórico completo:** todas as aprovações, rejeições e publicações ficam registradas em um log de auditoria.
* **Verificação de arquivos:** imagens e vídeos são conferidos antes de ir para a fila de publicação para evitar arquivos corrompidos ou trocados.
