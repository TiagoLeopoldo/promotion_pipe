# Plano de Implementação — `core-security-foundation`

> Sequência estruturada em **TDD estrito** (testes antes ou acoplados a cada módulo), respeitando a Arquitetura em Dois Planos e encerrando com a geração de `automation/manifest.sha256` e execução completa de `pytest`.

- [x] 1. Fundação do Repositório e Portões de Qualidade Estática
- [x] 1.1 (P) Configurar higiene de repositório e dependências de desenvolvimento
  - Criar configuração de ignore para dados operacionais de workspaces e ambiente virtual local
  - Configurar normalização forçada de quebras de linha LF para arquivos de texto, código, configurações e manifestos
  - Declarar dependências exclusivas de desenvolvimento e testes (`pytest` e `pyyaml`)
  - _Requirements: 1.1, 1.2, 1.3_

- [x] 1.2 (P) Implementar testes e validadores estáticos de código e placeholders
  - Criar teste estático via AST garantindo zero imports fora da biblioteca padrão do Python 3.12 e do próprio núcleo
  - Criar teste de varredura garantindo ausência de marcadores de placeholder (`TODO`, `TBD`, `FIXME`, tokens de template) exclusivamente sob a pasta de automação
  - _Requirements: 1.4, 1.5_

- [x] 2. Contratos Tipados, Configuração e Erros do Núcleo
- [x] 2.1 Escrever testes unitários e implementar contratos tipados e hierarquia de erros
  - Definir exceções determinísticas estruturadas com código, invariante violado, mensagem acionável e detalhes
  - Implementar modelos validados de vínculo por conector, consentimento de pesquisa, registro de quarentena e envelope de ação externa (com chave de idempotência opcional para leituras)
  - Garantir restrição estrita das classes de ação e da allowlist de conectores suportados
  - _Requirements: 2.3, 2.4, 2.5_

- [x] 2.2 Escrever testes unitários e implementar validação de configuração de projeto
  - Validar identificador de projeto estritamente em `snake_case`, rejeitando separadores de caminho, travessia e espaços
  - Validar modos de inicialização aceitando apenas projeto novo ou diagnóstico somente leitura
  - _Requirements: 2.1, 2.2, 2.6_

- [x] 3. Persistência Isolada por Projeto e Confinamento
- [x] 3.1 Escrever testes e implementar inicialização segura de workspace e confinamento de caminhos
  - Inicializar diretório do projeto, subpasta de quarentena, arquivo de configuração e banco SQLite local
  - Impedir sobrescrita destrutiva em projeto já existente com configuração divergente
  - Validar resolução de caminhos confinados ao diretório alvo em todas as escritas do workspace, bloqueando *path traversal*
  - _Requirements: 3.1, 3.2, 3.5, 6.1_

- [x] 3.2 Escrever testes e implementar schema SQLite, triggers append-only e transações atômicas
  - Criar tabelas de metadados do projeto, consentimentos de pesquisa, ações externas (com chave de idempotência única nullable) e log de auditoria
  - Configurar triggers SQLite `BEFORE UPDATE` e `BEFORE DELETE` abortando qualquer alteração ou remoção no log de auditoria
  - Persistir registro de ação externa e respectivo evento de auditoria em transação atômica única, convertendo conflito de unicidade em erro de idempotência duplicada
  - _Requirements: 3.3, 3.4, 5.3_

- [x] 4. Integridade do Plano de Automação (`RN-SEC-01`)
- [x] 4.1 Escrever testes de integridade e implementar geração e verificação de manifesto SHA-256
  - Cobrir cenários de normalização CRLF para LF, alteração de 1 byte, arquivo ausente, arquivo extra não registrado e manifesto corrompido
  - Gerar linhas no formato padrão Linux (`<sha256_hex>  <posix_relative_path>\n`) em ordem determinística, ignorando cache Python e o próprio manifesto
  - _Requirements: 4.1, 4.3_

- [x] 5. Guarda de Segurança Determinístico (`RN-SEC-01` a `RN-SEC-06`)
- [x] 5.1 Escrever testes de burla e implementar imutabilidade de runtime e isolamento de skills legadas
  - Bloquear tentativas de escrita em runtime nos diretórios de automação e skills customizadas (`RN-SEC-01`)
  - Validar allowlist estrita de skills com prefixo `pp_` em `snake_case`, bloqueando skills legadas e *path traversal* sem consultar ou alterar diretórios legados (`RN-SEC-06`)
  - _Requirements: 4.4, 8.1, 8.2_

- [x] 5.2 Escrever testes de burla e implementar portão de pesquisa externa e quarentena anti-injection
  - Validar consentimento de pesquisa em UTC com validade padrão de 60 minutos e teto rígido de 24 horas, retornando payload estruturado (`onde`, `o_que`, `objetivo`) quando bloqueado (`RN-SEC-02`)
  - Detectar padrões de *prompt injection*, sanitizar conteúdo externo na quarentena com nível não confiável e bloquear qualquer escrita ou alteração que referencie quarentena ou conteúdo infectado (`RN-SEC-03`)
  - _Requirements: 5.1, 5.2, 6.2, 6.3_

- [x] 5.3 Escrever testes de burla e implementar trava de contas por conector, idempotência, evidências e HITL
  - Validar conta alvo estritamente contra o mapeamento do conector específico na configuração do projeto (`RN-SEC-04`)
  - Exigir evidências não vazias, chave de idempotência inédita em escritas, aprovação HITL em escritas sensíveis e bloquear mutações em modo somente leitura (`RN-SEC-05`)
  - Auditar tentativas bloqueadas em workspaces existentes no log de auditoria sem consumir chave de idempotência
  - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6_

- [x] 6. Interface CLI Determinística e Integração
- [x] 6.1 Escrever testes isolados em diretório temporário e implementar os subcomandos da CLI
  - Expor opção global `--root-dir` e os 8 subcomandos com saída JSON estruturada e códigos de saída padronizados
  - Executar verificação de integridade obrigatoriamente antes de todos os subcomandos, exceto exclusivamente na geração do manifesto
  - _Requirements: 4.2, 9.1, 9.2, 9.3_

- [x] 7. Artefatos Base do Meta Muse, Manifesto e Verificação Final
- [x] 7.1 (P) Criar skill orquestradora e manual operacional isolado do Meta Muse
  - Definir metadados da skill orquestradora com inclusão no prompt ativada e instruções enxutas impondo os 6 invariantes e delegação via CLI
  - Criar manual operacional enxuto do Meta Muse sem modificar o arquivo de instruções AI-SDD na raiz do repositório
  - _Requirements: 10.1, 10.3, 10.4_

- [x] 7.2 (P) Implementar testes de conformidade de metadados de skills
  - Validar esquema YAML, correspondência do nome em `snake_case` com o diretório e exclusividade de inclusão no prompt para a skill orquestradora
  - _Requirements: 10.2_

- [x] 7.3 Gerar manifesto de integridade final e executar suíte completa de testes
  - Executar geração oficial do manifesto sobre o plano de automação finalizado
  - Rodar toda a suíte `pytest` confirmando aprovação integral de testes unitários, de segurança, estáticos e de conformidade
  - _Requirements: 1.4, 1.5, 4.1, 10.2_
